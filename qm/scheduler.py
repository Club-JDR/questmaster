"""Background job scheduler for periodic tasks."""

import logging
import random
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.schedulers.background import BackgroundScheduler

from config.constants import MONTHLY_NEWS_HOUR, TODO_REMINDER_HOUR
from core.services.user import UserService
from core.utils.timezone import APP_TIMEZONE

logger = logging.getLogger(__name__)

FREQUENCY = 5
# How often (seconds) the users a request found missing from Redis are
# refreshed, and how many per run: the page is right on the next load, and the
# calls stay well under Discord's rate limit even after a Redis flush.
MISSING_PROFILE_REFRESH_SECONDS = 60
MISSING_PROFILE_REFRESH_BATCH = 20
INACTIVE_CHECK_BATCH_SIZE = 10
ROLE_MONITOR_FREQUENCY_HOURS = 12
# How often (minutes) to check for sessions entering the reminder window.
# Frequent enough that no session starting near the ~24h horizon slips through
# between two runs, without hammering the DB/Discord API.
SESSION_REMINDER_CHECK_FREQUENCY = 15
# How often (seconds) the Discord outbox is drained. Short, because players who
# register right after a publish expect channel access promptly; an idle drain
# is a single indexed query.
OUTBOX_DRAIN_FREQUENCY_SECONDS = 5
# Touched by each outbox drain, even a failed one: the container's healthcheck reads its
# age. A hung scheduler stops touching it; a down database or Redis does not (a restart
# would not help them).
ALIVE_FILE = Path(tempfile.gettempdir()) / "scheduler-alive"
# How often (minutes) the redirection hits counted in Redis are stored.
REDIRECT_HITS_FLUSH_MINUTES = 10
# Per-fire random drift (seconds) applied to the long-running jobs so repeated
# runs do not realign on the same instant. ±1h.
DAILY_JOB_JITTER = 3600
# Largest random delay (minutes) before a long job's *first* run, so the daily
# jobs do not all fire together ~24h after startup.
DAILY_JOB_START_SPREAD = 30


def refresh_user_profiles(app, batch_size=None):
    """Refresh a batch of active user profiles from Discord.

    Half of it goes to the GMs and players of the open and closed games, in turn: one who
    left the server is found within a known time. The rest is drawn at random.

    Users marked as inactive (not_player_as_of is set) are excluded.
    When Discord says the member left (404 Unknown Member), the user is marked inactive.

    Queries only user IDs first to avoid loading all ORM objects
    (and triggering init_on_load for every active user).

    Args:
        app: Flask application instance for context.
        batch_size: Number of users to refresh per run. When ``None`` (the
            scheduled default), the admin-configured batch size is resolved at
            run time so changes take effect without restarting the scheduler.
    """
    with app.app_context():
        service = UserService()
        if batch_size is None:
            from core.services.setting import SettingsService

            batch_size = SettingsService().get_profile_refresh_batch_size()
        user_ids = service.get_active_user_ids()
        if not user_ids:
            app.logger.info("[Scheduler] No active users to refresh")
            return

        sample_ids = _profiles_to_refresh(app, service, user_ids, batch_size)
        refreshed = sum(
            _refresh_profile(app, service, user_id, force_refresh=True) for user_id in sample_ids
        )
        app.logger.info(f"[Scheduler] Refreshed {refreshed} users at {datetime.now()}")


def _profiles_to_refresh(app, service: UserService, user_ids: list[str], count: int) -> list[str]:
    """Pick the profiles of a run: half in turn among the games' people, the rest at random."""
    queue = app.extensions["profile_refresh_queue"]
    in_turn = queue.next_in_turn(service.get_ids_in_live_games(), max(1, count // 2))
    others = list(set(user_ids) - set(in_turn))
    return in_turn + random.sample(others, min(count - len(in_turn), len(others)))


def refresh_missing_profiles(app, batch_size=MISSING_PROFILE_REFRESH_BATCH):
    """Refresh the users a request found missing from Redis (``ProfileRefreshQueue``).

    Requests never call Discord: they show the stored profile and queue the
    user, so the next page load is up to date. A user cached again since
    being queued costs no Discord call.

    Args:
        app: Flask application instance for context.
        batch_size: Largest number of queued users refreshed per run.
    """
    with app.app_context():
        queue = app.extensions["profile_refresh_queue"]
        user_ids = queue.pop(batch_size)
        if not user_ids:
            return
        service = UserService()
        refreshed = sum(
            _refresh_profile(app, service, user_id, force_refresh=False) for user_id in user_ids
        )
        app.logger.info(
            f"[Scheduler] Refreshed {refreshed}/{len(user_ids)} queued profiles, "
            f"{queue.size()} still queued"
        )


def _refresh_profile(app, service: UserService, user_id: str, force_refresh: bool) -> bool:
    """Fetch one user's Discord profile and store it.

    A 404 Unknown Member marks the user inactive (an Unknown Guild does not); a
    transient failure leaves the stored profile untouched rather than clobbering
    it with "Inconnu".

    Returns:
        True if the profile was stored.
    """
    try:
        profile = service.get_user_profile(user_id, force_refresh=force_refresh)
        if profile.get("not_found"):
            service.mark_inactive(user_id)
            app.logger.info(f"[Scheduler] Marked user {user_id} as inactive (404 Unknown Member)")
        elif profile.get("error"):
            app.logger.warning(f"[Scheduler] Skipping {user_id}: transient profile fetch error")
        else:
            service.persist_profile(user_id, profile)
            return True
    except Exception as e:
        app.logger.warning(f"[{datetime.now()}] Failed to refresh {user_id}: {e}")
    return False


def check_inactive_users(app, batch_size=INACTIVE_CHECK_BATCH_SIZE):
    """Re-check a batch of inactive users to see if they have rejoined.

    If the Discord API returns a valid profile, the not_player_as_of
    flag is cleared.

    Queries only user IDs first to avoid loading all ORM objects
    (and triggering init_on_load for every inactive user).

    Args:
        app: Flask application instance for context.
        batch_size: Number of inactive users to check per run.
    """
    with app.app_context():
        service = UserService()
        inactive_ids = service.get_inactive_user_ids()
        if not inactive_ids:
            app.logger.info("[Scheduler] No inactive users to re-check")
            return

        sample_ids = random.sample(inactive_ids, min(batch_size, len(inactive_ids)))
        reactivated = 0
        for user_id in sample_ids:
            try:
                profile = service.get_user_profile(user_id, force_refresh=True)
                if profile.get("error"):
                    # Transient failure (not a 404): cannot conclude the user rejoined.
                    continue
                if not profile.get("not_found"):
                    service.persist_profile(user_id, profile, reactivate=True)
                    reactivated += 1
                    app.logger.info(
                        f"[Scheduler] User {user_id} has rejoined, clearing inactive flag"
                    )
            except Exception as e:
                app.logger.warning(f"[Scheduler] Failed to re-check inactive user {user_id}: {e}")

        app.logger.info(
            f"[Scheduler] Checked {len(sample_ids)} inactive users, "
            f"reactivated {reactivated} at {datetime.now()}"
        )


def monitor_role_count(app):
    """Auto-enable direct channel permissions when the guild nears its role limit.

    A Discord guild is hard-capped at 250 roles. When the current role count reaches
    the admin-configured threshold, this switches new games to direct per-player
    channel permissions so no further roles are consumed. It never disables the
    setting automatically; an admin can turn it back off manually.

    Args:
        app: Flask application instance for context.
    """
    from core.services.discord import DiscordService
    from core.services.setting import SettingsService

    with app.app_context():
        settings = SettingsService()
        if settings.is_direct_permissions_enabled():
            app.logger.info(
                "[Scheduler] Direct permissions already enabled; skipping role-count check"
            )
            return

        try:
            count = DiscordService().count_roles()
        except Exception as e:
            app.logger.warning(f"[Scheduler] Could not fetch role count: {e}")
            return

        threshold = settings.get_role_auto_threshold()
        if count >= threshold:
            settings.set_direct_permissions(True)
            app.logger.info(
                f"[Scheduler] Role count {count} >= threshold {threshold}; "
                "direct channel permissions auto-enabled."
            )
        else:
            app.logger.info(
                f"[Scheduler] Role count {count} below threshold {threshold}; no change."
            )


def monitor_category_capacity(app):
    """Daily: reconcile category sizes and auto-provision near-full categories.

    Corrects each tracked category's channel count from Discord, then, for every
    game type, creates a fresh category when all of that type's categories are at
    or above the admin-configured auto-provision threshold.

    Args:
        app: Flask application instance for context.
    """
    from config.constants import GAME_TYPES
    from core.services.channel import ChannelService
    from core.services.discord import DiscordService

    with app.app_context():
        discord = DiscordService()
        channels = ChannelService()
        try:
            channels.reconcile_sizes(discord)
            for game_type in GAME_TYPES:
                created = channels.auto_provision_if_full(discord, game_type)
                if created:
                    app.logger.info(
                        f"[Scheduler] Auto-provisioned category {created.id} "
                        f"for type '{game_type}'."
                    )
        except Exception as e:
            app.logger.warning(f"[Scheduler] Category capacity check failed: {e}")


def send_session_reminders(app):
    """Enqueue the Discord reminder of sessions starting within the reminder horizon.

    The reminder is enqueued in the Discord outbox in the same transaction that
    sets ``GameSession.reminder_sent``, so it is never lost nor posted twice; the
    outbox drain sends it and retries on failure.

    Args:
        app: Flask application instance for context.
    """
    from core.services.game_session import GameSessionService

    with app.app_context():
        try:
            queued = GameSessionService().queue_reminders()
        except Exception as e:
            app.logger.warning(f"[Scheduler] Failed to queue session reminders: {e}")
            return
        app.logger.info(f"[Scheduler] Queued {queued} session reminder(s)")


def resume_paused_games(app):
    """Resume the campaigns whose pause ends today (from 9 a.m. in Paris).

    Args:
        app: Flask application instance for context.
    """
    from core.services.game_pause import GamePauseService

    with app.app_context():
        try:
            resumed = GamePauseService().resume_due()
            if resumed:
                app.logger.info(f"[Scheduler] Resumed {resumed} paused campaign(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Paused campaigns not resumed: {e}")


def drain_discord_outbox(app):
    """Execute the pending Discord outbox tasks that are due.

    Runs on its own single-worker executor: a slow daily job never delays it,
    and tasks still execute one at a time, in order. Each completed drain is the
    scheduler's heartbeat (``/api/v1/health/scheduler/``); each run, failed or
    not, touches ``ALIVE_FILE`` for the container's healthcheck.

    Args:
        app: Flask application instance for context.
    """
    from core.services.discord_outbox import DiscordOutboxService
    from core.services.scheduler_heartbeat import SchedulerHeartbeatService

    _touch_alive_file()
    with app.app_context():
        try:
            processed = DiscordOutboxService().drain()
        except Exception as e:
            app.logger.warning(f"[Scheduler] Discord outbox drain failed: {e}")
            return
        SchedulerHeartbeatService().beat()
        if processed:
            app.logger.info(f"[Scheduler] Executed {processed} Discord task(s)")


def _touch_alive_file() -> None:
    """Touch ``ALIVE_FILE``; a failure is logged and never stops the drain."""
    try:
        ALIVE_FILE.touch()
    except OSError:
        logger.warning("Scheduler alive file could not be touched", exc_info=True)


def flush_redirect_hits(app):
    """Add the public site's redirection hits counted in Redis to the database.

    Args:
        app: Flask application instance for context.
    """
    from core.services.redirect_hits import RedirectHitService

    with app.app_context():
        try:
            updated = RedirectHitService().flush()
        except Exception as e:
            app.logger.warning(f"[Scheduler] Redirect hits flush failed: {e}")
            return
        if updated:
            app.logger.info(f"[Scheduler] Stored the hits of {updated} redirection(s)")


def reconcile_game_access(app):
    """Daily: re-grant channel access to players Discord lost track of.

    Compares each open/closed game's players with the role members or channel
    overwrites on Discord, and enqueues the missing grants in the outbox.

    Args:
        app: Flask application instance for context.
    """
    from core.services.discord_reconcile import DiscordReconcileService

    with app.app_context():
        try:
            report = DiscordReconcileService().reconcile_game_access()
        except Exception as e:
            app.logger.warning(f"[Scheduler] Game access reconcile failed: {e}")
            return
        app.logger.info(
            f"[Scheduler] Reconciled {report.checked} game(s): {report.granted} grant(s) "
            f"queued, {report.extra} unexplained overwrite(s), "
            f"{report.missing_role} role(s) gone from Discord, {report.skipped} skipped, "
            f"{report.errors} error(s)"
        )


def prune_discord_tasks(app):
    """Daily: delete finished Discord outbox tasks older than the retention window.

    Dead-lettered (``failed``) tasks are kept until an admin handles them.

    Args:
        app: Flask application instance for context.
    """
    from core.services.discord_outbox import DiscordOutboxService

    with app.app_context():
        try:
            deleted = DiscordOutboxService().prune()
            app.logger.info(f"[Scheduler] Pruned {deleted} finished Discord task(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Discord task pruning failed: {e}")


def prune_app_logs(app):
    """Daily: delete application log rows older than the retention window.

    The retention window is ``LOG_RETENTION_DAYS`` (env ``QM_LOG_RETENTION_DAYS``,
    default 30 days).

    Args:
        app: Flask application instance for context.
    """
    from core.services.app_log import AppLogService

    with app.app_context():
        try:
            deleted = AppLogService().prune(app.config["LOG_RETENTION_DAYS"])
            app.logger.info(f"[Scheduler] Pruned {deleted} application log rows")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Application log pruning failed: {e}")


def prune_api_refresh_tokens(app):
    """Daily: delete API refresh tokens expired or revoked past the retention window.

    Args:
        app: Flask application instance for context.
    """
    from core.services.api_auth import ApiAuthService

    with app.app_context():
        try:
            deleted = ApiAuthService().prune()
            app.logger.info(f"[Scheduler] Pruned {deleted} stale API refresh token(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] API refresh token pruning failed: {e}")


def purge_inactive_members(app):
    """Daily: delete the data of the members inactive for three years.

    Args:
        app: Flask application instance for context.
    """
    from core.exceptions import ValidationError
    from core.services.member_purge import MemberPurgeService

    with app.app_context():
        try:
            deleted = MemberPurgeService().purge()
            app.logger.info(f"[Scheduler] Deleted {deleted} inactive member(s)")
        except ValidationError as e:
            app.logger.critical(
                f"[Scheduler] Inactive members not deleted: {e} "
                "See `flask purge-inactive-members`."
            )
        except Exception as e:
            app.logger.warning(f"[Scheduler] Inactive member purge failed: {e}")


def sync_membership_payments(app):
    """Hourly: re-read the HelloAsso checkouts still unconfirmed (a lost webhook).

    Args:
        app: Flask application instance for context.
    """
    from core.services.membership import MembershipService

    with app.app_context():
        try:
            confirmed = MembershipService().sync_pending()
            if confirmed:
                app.logger.info(f"[Scheduler] Confirmed {confirmed} membership payment(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Membership payment sync failed: {e}")


def end_memberships(app):
    """Daily: expire the memberships past their grace month, erase the old identities.

    Args:
        app: Flask application instance for context.
    """
    from core.services.membership import MembershipService

    with app.app_context():
        service = MembershipService()
        try:
            expired = service.expire_ended()
            erased = service.erase_old_identities()
            if expired or erased:
                app.logger.info(
                    f"[Scheduler] {expired} membership(s) expired, {erased} identity(ies) erased"
                )
        except Exception as e:
            app.logger.warning(f"[Scheduler] Membership season end failed: {e}")


def deliver_gratitude_letters(app):
    """Every few minutes: deliver the gratitude campaigns whose delivery time has come.

    Args:
        app: Flask application instance for context.
    """
    from core.services.gratitude import GratitudeService

    with app.app_context():
        try:
            delivered = GratitudeService().deliver_due()
            if delivered:
                app.logger.info(f"[Scheduler] Delivered {delivered} gratitude campaign(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Gratitude delivery failed: {e}")


def close_decisions(app):
    """Every minute: close the admins' votes that are over, their results to be posted.

    Over: at their end, or once every admin has voted if they were asked so.

    Args:
        app: Flask application instance for context.
    """
    from core.services.decision import DecisionService

    with app.app_context():
        try:
            closed = DecisionService().close_over()
            if closed:
                app.logger.info(f"[Scheduler] Closed {closed} decision(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Decisions not closed: {e}")


def close_project_validations(app):
    """Every five minutes: close the admins' projects' validations whose day has passed,
    counted, their outcomes to be posted.

    Args:
        app: Flask application instance for context.
    """
    from core.services.project_validation import ProjectValidationService

    with app.app_context():
        try:
            closed = ProjectValidationService().close_due()
            if closed:
                app.logger.info(f"[Scheduler] Closed {closed} project validation(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Project validations not closed: {e}")


def announce_posts(app):
    """Every minute: announce on Discord the site's articles now online, for those ticked.

    Args:
        app: Flask application instance for context.
    """
    from core.services.post_announcement import PostAnnouncementService

    with app.app_context():
        try:
            announced = PostAnnouncementService().announce_due()
            if announced:
                app.logger.info(f"[Scheduler] Queued {announced} article announcement(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Articles not announced: {e}")


def draft_monthly_news(app):
    """Every morning: on the 1st, draft the news of the month before, to be proofread.

    Args:
        app: Flask application instance for context.
    """
    from core.services.post_template import PostTemplateService

    with app.app_context():
        try:
            if PostTemplateService().draft_monthly_news():
                app.logger.info("[Scheduler] Monthly news drafted")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Monthly news not drafted: {e}")


def remind_todos(app):
    """Every morning: recall the admins' tasks near or past their deadline, or left idle.

    Args:
        app: Flask application instance for context.
    """
    from core.services.todo import TodoService

    with app.app_context():
        try:
            reminded = TodoService().remind_due()
            if reminded:
                app.logger.info(f"[Scheduler] Queued {reminded} todo reminder(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Todo reminders failed: {e}")


def remind_projects(app):
    """Hourly: at the hour the admins set, recall the projects' deadlines, requests and idle posts.

    Args:
        app: Flask application instance for context.
    """
    from core.services.project_reminder import ProjectReminderService

    with app.app_context():
        try:
            reminded = ProjectReminderService().remind_if_due()
            if reminded:
                app.logger.info(f"[Scheduler] Queued {reminded} project reminder(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Project reminders failed: {e}")


def prune_todos(app):
    """Daily: delete the admins' tasks finished over a year ago, counted in the recap.

    Args:
        app: Flask application instance for context.
    """
    from core.services.todo import TodoService

    with app.app_context():
        try:
            deleted = TodoService().prune()
            if deleted:
                app.logger.info(f"[Scheduler] Pruned {deleted} finished todo(s)")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Todo pruning failed: {e}")


def ask_about_minors(app):
    """Daily: once a year, a todo task lists the members in 15-17 for over a year.

    Args:
        app: Flask application instance for context.
    """
    from core.services.age_bracket import AgeBracketService

    with app.app_context():
        try:
            if AgeBracketService().ask_about_minors():
                app.logger.info("[Scheduler] Yearly age bracket check given to the admins")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Age bracket check failed: {e}")


def refresh_discord_directory(app):
    """Every minute: read the server's channels and roles when the admins' copy is due.

    Args:
        app: Flask application instance for context.
    """
    from core.services.discord_directory import DiscordDirectoryService

    with app.app_context():
        try:
            if DiscordDirectoryService().refresh_if_due():
                app.logger.info("[Scheduler] Discord channels and roles read")
        except Exception as e:
            app.logger.warning(f"[Scheduler] Discord directory refresh failed: {e}")


def _add_frequent_jobs(scheduler: BackgroundScheduler, app) -> None:
    """Schedule the short jobs, each on its own interval.

    Args:
        scheduler: Scheduler to add them to.
        app: Flask application instance.
    """
    jobs = (
        (
            drain_discord_outbox,
            {"seconds": OUTBOX_DRAIN_FREQUENCY_SECONDS, "executor": "outbox"},
        ),
        (refresh_user_profiles, {"minutes": FREQUENCY}),
        (refresh_missing_profiles, {"seconds": MISSING_PROFILE_REFRESH_SECONDS}),
        (resume_paused_games, {"minutes": SESSION_REMINDER_CHECK_FREQUENCY}),
        (send_session_reminders, {"minutes": SESSION_REMINDER_CHECK_FREQUENCY}),
        (flush_redirect_hits, {"minutes": REDIRECT_HITS_FLUSH_MINUTES}),
        (sync_membership_payments, {"hours": 1}),
        (deliver_gratitude_letters, {"minutes": 5}),
        (close_decisions, {"minutes": 1}),
        (close_project_validations, {"minutes": 5}),
        (announce_posts, {"minutes": 1}),
        (refresh_discord_directory, {"minutes": 1}),
    )
    for func, options in jobs:
        # Passing the function and ``args`` (instead of a ``lambda``) keeps the job's
        # real name in APScheduler's logs rather than "<lambda>".
        scheduler.add_job(
            func=func,
            args=[app],
            trigger="interval",
            id=func.__name__,
            name=func.__name__,
            replace_existing=True,
            **options,
        )


def _add_long_jobs(scheduler: BackgroundScheduler, app) -> None:
    """Schedule the daily (or so) jobs.

    Their first run is staggered by a random offset and each one drifts, so they
    never realign on the same instant.

    Args:
        scheduler: Scheduler to add them to.
        app: Flask application instance.
    """
    now = datetime.now(timezone.utc)
    jobs = (
        (check_inactive_users, 24),
        (monitor_role_count, ROLE_MONITOR_FREQUENCY_HOURS),
        (monitor_category_capacity, 24),
        (prune_app_logs, 24),
        (prune_discord_tasks, 24),
        (prune_todos, 24),
        (reconcile_game_access, 24),
        (prune_api_refresh_tokens, 24),
        (purge_inactive_members, 24),
        (end_memberships, 24),
        (ask_about_minors, 24),
    )
    for func, hours in jobs:
        scheduler.add_job(
            func=func,
            args=[app],
            trigger="interval",
            hours=hours,
            jitter=DAILY_JOB_JITTER,
            next_run_time=now + timedelta(minutes=random.randint(1, DAILY_JOB_START_SPREAD)),
            id=func.__name__,
            name=func.__name__,
            replace_existing=True,
        )


def _add_morning_jobs(scheduler: BackgroundScheduler, app) -> None:
    """Schedule the jobs people see the result of: at a fixed hour, in Paris.

    Args:
        scheduler: Scheduler to add them to.
        app: Flask application instance.
    """
    for func, hour in (
        (draft_monthly_news, MONTHLY_NEWS_HOUR),
        (remind_todos, TODO_REMINDER_HOUR),
    ):
        scheduler.add_job(
            func=func,
            args=[app],
            trigger="cron",
            hour=hour,
            timezone=APP_TIMEZONE,
            id=func.__name__,
            name=func.__name__,
            replace_existing=True,
        )
    # Its hour is a setting: it runs every hour and acts only at that one.
    scheduler.add_job(
        func=remind_projects,
        args=[app],
        trigger="cron",
        minute=0,
        timezone=APP_TIMEZONE,
        id="remind_projects",
        name="remind_projects",
        replace_existing=True,
    )


def start_scheduler(app):
    """Initialize and start the APScheduler background scheduler.

    Args:
        app: Flask application instance.
    """
    # A single worker serialises every job, so no two jobs ever run in parallel;
    # coalesce + max_instances=1 also stop a job from stacking up on itself if a
    # run is delayed. No misfire limit: a job waiting for the worker (behind a
    # slow profile refresh due at the same time) runs late, never skipped; the
    # default 1 s grace dropped every run of a job sharing another's cadence.
    # The Discord outbox gets its own single worker, so a slow job on the
    # default one never delays a drain.
    scheduler = BackgroundScheduler(
        executors={
            "default": ThreadPoolExecutor(max_workers=1),
            "outbox": ThreadPoolExecutor(max_workers=1),
        },
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None},
    )

    _add_frequent_jobs(scheduler, app)
    _add_long_jobs(scheduler, app)
    _add_morning_jobs(scheduler, app)
    scheduler.start()
    app.extensions["scheduler"] = scheduler

    # Shut down the scheduler when Flask stops (`scheduler_entrypoint.py` may have already).
    import atexit

    atexit.register(lambda: scheduler.running and scheduler.shutdown())
