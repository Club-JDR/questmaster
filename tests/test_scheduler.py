"""Tests for the background scheduler functions."""

from unittest.mock import MagicMock, patch

import pytest

from config.constants import DEFAULT_AVATAR
from core.exceptions import ValidationError
from qm.scheduler import (
    MISSING_PROFILE_REFRESH_BATCH,
    MISSING_PROFILE_REFRESH_SECONDS,
    OUTBOX_DRAIN_FREQUENCY_SECONDS,
    REDIRECT_HITS_FLUSH_MINUTES,
    announce_posts,
    check_inactive_users,
    close_decisions,
    close_project_validations,
    deliver_gratitude_letters,
    draft_monthly_news,
    drain_discord_outbox,
    end_memberships,
    flush_redirect_hits,
    monitor_category_capacity,
    monitor_role_count,
    prune_api_refresh_tokens,
    prune_app_logs,
    prune_discord_tasks,
    prune_todos,
    purge_inactive_members,
    reconcile_game_access,
    refresh_missing_profiles,
    refresh_user_profiles,
    remind_projects,
    remind_todos,
    resume_paused_games,
    send_session_reminders,
    start_scheduler,
    sync_membership_payments,
)

USER_ID = "11111111111111111"


def _error_profile():
    """Return a transient-failure profile (non-404 fetch error)."""
    return {
        "name": "Inconnu",
        "avatar": DEFAULT_AVATAR,
        "username": None,
        "raw": None,
        "error": True,
    }


def _not_found_profile():
    """Return a 404 (user left the guild) profile."""
    return {
        "name": "Inconnu",
        "avatar": DEFAULT_AVATAR,
        "raw": None,
        "not_found": True,
        "error": True,
    }


class TestRefreshUserProfiles:
    @patch("qm.scheduler.UserService")
    def test_force_refreshes_each_active_user(self, mock_service_cls, test_app):
        """Each sampled active user is fetched with force_refresh=True."""
        mock_service = mock_service_cls.return_value
        mock_service.get_active_user_ids.return_value = [USER_ID]
        mock_service.get_ids_in_live_games.return_value = []
        mock_service.get_user_profile.return_value = {"name": "Active", "avatar": DEFAULT_AVATAR}

        refresh_user_profiles(test_app, batch_size=100)

        mock_service.get_active_user_ids.assert_called_once()
        mock_service.get_user_profile.assert_called_once_with(USER_ID, force_refresh=True)

    @patch("qm.scheduler.UserService")
    def test_marks_user_inactive_on_404(self, mock_service_cls, test_app):
        """When get_user_profile returns not_found, the user is marked inactive."""
        mock_service = mock_service_cls.return_value
        mock_service.get_active_user_ids.return_value = [USER_ID]
        mock_service.get_ids_in_live_games.return_value = []
        mock_service.get_user_profile.return_value = _not_found_profile()

        refresh_user_profiles(test_app, batch_size=100)

        mock_service.mark_inactive.assert_called_once_with(USER_ID)
        mock_service.persist_profile.assert_not_called()

    @patch("qm.scheduler.UserService")
    def test_persists_profile_on_success(self, mock_service_cls, test_app):
        """A successful fetch persists the name via the service (not a no-op)."""
        profile = {"name": "NewName", "avatar": "/new/avatar.png", "username": "newname"}
        mock_service = mock_service_cls.return_value
        mock_service.get_active_user_ids.return_value = [USER_ID]
        mock_service.get_ids_in_live_games.return_value = []
        mock_service.get_user_profile.return_value = profile

        refresh_user_profiles(test_app, batch_size=100)

        mock_service.persist_profile.assert_called_once_with(USER_ID, profile)
        mock_service.mark_inactive.assert_not_called()

    @patch("qm.scheduler.UserService")
    def test_transient_error_does_not_write(self, mock_service_cls, test_app):
        """A non-404 fetch error neither persists nor marks the user inactive."""
        mock_service = mock_service_cls.return_value
        mock_service.get_active_user_ids.return_value = [USER_ID]
        mock_service.get_ids_in_live_games.return_value = []
        mock_service.get_user_profile.return_value = _error_profile()

        refresh_user_profiles(test_app, batch_size=100)

        mock_service.persist_profile.assert_not_called()
        mock_service.mark_inactive.assert_not_called()

    @patch("core.services.setting.SettingsService")
    @patch("qm.scheduler.UserService")
    def test_uses_configured_batch_size_by_default(
        self, mock_service_cls, mock_settings_cls, test_app
    ):
        """With no explicit batch_size, the admin-configured value is used."""
        mock_service = mock_service_cls.return_value
        mock_service.get_active_user_ids.return_value = [USER_ID]
        mock_service.get_ids_in_live_games.return_value = []
        mock_service.get_user_profile.return_value = {"name": "Active", "avatar": DEFAULT_AVATAR}
        mock_settings_cls.return_value.get_profile_refresh_batch_size.return_value = 5

        refresh_user_profiles(test_app)

        mock_settings_cls.return_value.get_profile_refresh_batch_size.assert_called_once()

    @patch("qm.scheduler.UserService")
    def test_no_op_when_no_active_users(self, mock_service_cls, test_app):
        """Should not call get_user_profile when there are no active users."""
        mock_service = mock_service_cls.return_value
        mock_service.get_active_user_ids.return_value = []

        refresh_user_profiles(test_app, batch_size=100)

        mock_service.get_user_profile.assert_not_called()

    @patch("qm.scheduler.UserService")
    def test_half_of_a_batch_goes_to_the_games_people_in_turn(self, mock_service_cls, test_app):
        mock_service = mock_service_cls.return_value
        playing = ["1", "2", "3", "4", "5"]
        mock_service.get_active_user_ids.return_value = [*playing, *map(str, range(10, 30))]
        mock_service.get_ids_in_live_games.return_value = playing
        mock_service.get_user_profile.return_value = {"name": "A", "avatar": DEFAULT_AVATAR}
        test_app.extensions["profile_refresh_queue"].last = None

        runs = []
        for _ in range(2):
            mock_service.get_user_profile.reset_mock()
            refresh_user_profiles(test_app, batch_size=6)
            runs.append([call.args[0] for call in mock_service.get_user_profile.call_args_list])

        assert [run[:3] for run in runs] == [["1", "2", "3"], ["4", "5", "1"]]
        assert [len(set(run)) for run in runs] == [6, 6]


class TestRefreshMissingProfiles:
    @staticmethod
    def _queue(monkeypatch, test_app, user_ids):
        queue = MagicMock()
        queue.pop.return_value = user_ids
        queue.size.return_value = 0
        monkeypatch.setitem(test_app.extensions, "profile_refresh_queue", queue)
        return queue

    @patch("qm.scheduler.UserService")
    def test_stores_each_queued_profile(self, mock_service_cls, monkeypatch, test_app):
        """Queued users are fetched (Redis first: no forced refresh) and stored."""
        queue = self._queue(monkeypatch, test_app, [USER_ID])
        profile = {"name": "Seen", "avatar": "/seen.png"}
        mock_service = mock_service_cls.return_value
        mock_service.get_user_profile.return_value = profile

        refresh_missing_profiles(test_app)

        queue.pop.assert_called_once_with(MISSING_PROFILE_REFRESH_BATCH)
        mock_service.get_user_profile.assert_called_once_with(USER_ID, force_refresh=False)
        mock_service.persist_profile.assert_called_once_with(USER_ID, profile)

    @patch("qm.scheduler.UserService")
    def test_marks_a_queued_unknown_user_inactive(self, mock_service_cls, monkeypatch, test_app):
        self._queue(monkeypatch, test_app, [USER_ID])
        mock_service = mock_service_cls.return_value
        mock_service.get_user_profile.return_value = _not_found_profile()

        refresh_missing_profiles(test_app)

        mock_service.mark_inactive.assert_called_once_with(USER_ID)
        mock_service.persist_profile.assert_not_called()

    @patch("qm.scheduler.UserService")
    def test_no_op_on_an_empty_queue(self, mock_service_cls, monkeypatch, test_app):
        self._queue(monkeypatch, test_app, [])

        refresh_missing_profiles(test_app)

        mock_service_cls.return_value.get_user_profile.assert_not_called()


class TestCheckInactiveUsers:
    @patch("qm.scheduler.UserService")
    def test_reactivates_when_user_rejoined(self, mock_service_cls, test_app):
        """If an inactive user's profile resolves, persist it and reactivate."""
        profile = {"name": "ReturnedUser", "avatar": "/avatar.png"}
        mock_service = mock_service_cls.return_value
        mock_service.get_inactive_user_ids.return_value = [USER_ID]
        mock_service.get_user_profile.return_value = profile

        check_inactive_users(test_app, batch_size=100)

        mock_service.persist_profile.assert_called_once_with(USER_ID, profile, reactivate=True)

    @patch("qm.scheduler.UserService")
    def test_keeps_flag_when_still_404(self, mock_service_cls, test_app):
        """If an inactive user still 404s, do not reactivate."""
        mock_service = mock_service_cls.return_value
        mock_service.get_inactive_user_ids.return_value = [USER_ID]
        mock_service.get_user_profile.return_value = _not_found_profile()

        check_inactive_users(test_app, batch_size=100)

        mock_service.persist_profile.assert_not_called()

    @patch("qm.scheduler.UserService")
    def test_transient_error_does_not_reactivate(self, mock_service_cls, test_app):
        """A non-404 fetch error must not reactivate the user."""
        mock_service = mock_service_cls.return_value
        mock_service.get_inactive_user_ids.return_value = [USER_ID]
        mock_service.get_user_profile.return_value = _error_profile()

        check_inactive_users(test_app, batch_size=100)

        mock_service.persist_profile.assert_not_called()

    @patch("qm.scheduler.UserService")
    def test_no_op_when_no_inactive_users(self, mock_service_cls, test_app):
        """Should not call get_user_profile when there are no inactive users."""
        mock_service = mock_service_cls.return_value
        mock_service.get_inactive_user_ids.return_value = []

        check_inactive_users(test_app, batch_size=100)

        mock_service.get_user_profile.assert_not_called()


class TestMonitorRoleCount:
    @patch("core.services.discord.DiscordService")
    @patch("core.services.setting.SettingsService")
    def test_enables_direct_permissions_past_threshold(
        self, mock_settings_cls, mock_discord_cls, test_app
    ):
        """When the role count reaches the threshold, direct permissions are enabled."""
        settings = mock_settings_cls.return_value
        settings.is_direct_permissions_enabled.return_value = False
        settings.get_role_auto_threshold.return_value = 230
        mock_discord_cls.return_value.count_roles.return_value = 240

        monitor_role_count(test_app)

        settings.set_direct_permissions.assert_called_once_with(True)

    @patch("core.services.discord.DiscordService")
    @patch("core.services.setting.SettingsService")
    def test_no_change_below_threshold(self, mock_settings_cls, mock_discord_cls, test_app):
        """Below the threshold, the setting is left untouched."""
        settings = mock_settings_cls.return_value
        settings.is_direct_permissions_enabled.return_value = False
        settings.get_role_auto_threshold.return_value = 230
        mock_discord_cls.return_value.count_roles.return_value = 100

        monitor_role_count(test_app)

        settings.set_direct_permissions.assert_not_called()

    @patch("core.services.discord.DiscordService")
    @patch("core.services.setting.SettingsService")
    def test_no_op_when_already_enabled(self, mock_settings_cls, mock_discord_cls, test_app):
        """When already enabled, no role count is fetched and nothing changes."""
        settings = mock_settings_cls.return_value
        settings.is_direct_permissions_enabled.return_value = True

        monitor_role_count(test_app)

        mock_discord_cls.return_value.count_roles.assert_not_called()
        settings.set_direct_permissions.assert_not_called()


class TestMonitorCategoryCapacity:
    @patch("core.services.discord.DiscordService")
    @patch("core.services.channel.ChannelService")
    def test_reconciles_then_provisions_each_type(
        self, mock_channels_cls, mock_discord_cls, test_app
    ):
        """Sizes are reconciled first, then each game type is checked for provisioning."""
        from config.constants import GAME_TYPES

        channels = mock_channels_cls.return_value
        channels.auto_provision_if_full.return_value = None

        monitor_category_capacity(test_app)

        channels.reconcile_sizes.assert_called_once()
        assert channels.auto_provision_if_full.call_count == len(GAME_TYPES)

    @patch("core.services.discord.DiscordService")
    @patch("core.services.channel.ChannelService")
    def test_swallows_discord_errors(self, mock_channels_cls, mock_discord_cls, test_app):
        """A Discord failure is logged and swallowed, never raised."""
        from core.exceptions import DiscordAPIError

        channels = mock_channels_cls.return_value
        channels.reconcile_sizes.side_effect = DiscordAPIError("boom", status_code=500)

        # Should not raise.
        monitor_category_capacity(test_app)

        channels.auto_provision_if_full.assert_not_called()


class TestSendSessionReminders:
    @patch("core.services.game_session.GameSessionService")
    def test_queues_reminders_through_the_service(self, mock_service_cls, test_app):
        mock_service_cls.return_value.queue_reminders.return_value = 2

        send_session_reminders(test_app)

        mock_service_cls.return_value.queue_reminders.assert_called_once_with()

    @patch("core.services.game_session.GameSessionService")
    def test_failure_is_logged_not_raised(self, mock_service_cls, test_app):
        mock_service_cls.return_value.queue_reminders.side_effect = Exception("db down")

        # Should not raise.
        send_session_reminders(test_app)


class TestDrainDiscordOutbox:
    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_drains_the_outbox(self, mock_outbox_cls, test_app):
        mock_outbox_cls.return_value.drain.return_value = 3

        drain_discord_outbox(test_app)

        mock_outbox_cls.return_value.drain.assert_called_once_with()

    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_failure_is_logged_not_raised(self, mock_outbox_cls, test_app):
        mock_outbox_cls.return_value.drain.side_effect = Exception("db down")

        # Should not raise.
        drain_discord_outbox(test_app)

    @patch("core.services.scheduler_heartbeat.SchedulerHeartbeatService")
    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_a_drain_beats(self, mock_outbox_cls, mock_heartbeat_cls, test_app):
        mock_outbox_cls.return_value.drain.return_value = 0

        drain_discord_outbox(test_app)

        mock_heartbeat_cls.return_value.beat.assert_called_once_with()

    @patch("core.services.scheduler_heartbeat.SchedulerHeartbeatService")
    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_a_failed_drain_does_not_beat(self, mock_outbox_cls, mock_heartbeat_cls, test_app):
        mock_outbox_cls.return_value.drain.side_effect = Exception("db down")

        drain_discord_outbox(test_app)

        mock_heartbeat_cls.return_value.beat.assert_not_called()

    @pytest.mark.parametrize("failure", [None, Exception("db down")])
    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_every_drain_touches_the_alive_file(
        self, mock_outbox_cls, failure, test_app, tmp_path
    ):
        """Even a failed drain: a down database is no reason to restart the scheduler."""
        mock_outbox_cls.return_value.drain.side_effect = failure
        mock_outbox_cls.return_value.drain.return_value = 0
        alive = tmp_path / "scheduler-alive"

        with patch("qm.scheduler.ALIVE_FILE", alive):
            drain_discord_outbox(test_app)

        assert alive.exists()

    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_an_untouchable_alive_file_does_not_stop_the_drain(
        self, mock_outbox_cls, test_app, tmp_path
    ):
        mock_outbox_cls.return_value.drain.return_value = 0

        with patch("qm.scheduler.ALIVE_FILE", tmp_path / "missing-dir" / "scheduler-alive"):
            drain_discord_outbox(test_app)

        mock_outbox_cls.return_value.drain.assert_called_once_with()


class TestPruneDiscordTasks:
    @patch("core.services.discord_outbox.DiscordOutboxService")
    def test_prunes_finished_tasks(self, mock_outbox_cls, test_app):
        mock_outbox_cls.return_value.prune.return_value = 7

        prune_discord_tasks(test_app)

        mock_outbox_cls.return_value.prune.assert_called_once_with()


class TestStartScheduler:
    @patch("qm.scheduler.BackgroundScheduler")
    def test_drain_runs_on_its_own_executor(self, mock_scheduler_cls, test_app):
        start_scheduler(test_app)

        scheduler_kwargs = mock_scheduler_cls.call_args.kwargs
        assert set(scheduler_kwargs["executors"]) == {"default", "outbox"}
        # A job queued behind another on the single worker runs late, never skipped.
        assert scheduler_kwargs["job_defaults"]["misfire_grace_time"] is None
        jobs = {
            call.kwargs["id"]: call.kwargs
            for call in mock_scheduler_cls.return_value.add_job.call_args_list
        }
        assert jobs["drain_discord_outbox"]["executor"] == "outbox"
        assert jobs["deliver_gratitude_letters"]["minutes"] == 5
        assert jobs["close_decisions"]["minutes"] == 1
        assert jobs["close_project_validations"]["minutes"] == 5
        assert jobs["drain_discord_outbox"]["seconds"] == OUTBOX_DRAIN_FREQUENCY_SECONDS
        assert {"prune_discord_tasks", "prune_todos", "resume_paused_games"} <= set(jobs)
        assert jobs["purge_inactive_members"]["hours"] == 24
        assert jobs["refresh_missing_profiles"]["seconds"] == MISSING_PROFILE_REFRESH_SECONDS
        assert jobs["reconcile_game_access"]["hours"] == 24
        assert jobs["flush_redirect_hits"]["minutes"] == REDIRECT_HITS_FLUSH_MINUTES
        assert jobs["announce_posts"]["minutes"] == 1
        for name, hour in (("draft_monthly_news", 9), ("remind_todos", 10)):
            assert (jobs[name]["trigger"], jobs[name]["hour"]) == ("cron", hour)
            assert str(jobs[name]["timezone"]) == "Europe/Paris"
        # Its hour is a setting: every hour, acting only at that one.
        assert (jobs["remind_projects"]["trigger"], jobs["remind_projects"]["minute"]) == (
            "cron",
            0,
        )


class TestFlushRedirectHits:
    @patch("core.services.redirect_hits.RedirectHitService")
    def test_a_failure_is_logged_not_raised(self, mock_hits_cls, test_app):
        mock_hits_cls.return_value.flush.side_effect = RuntimeError("redis down")

        flush_redirect_hits(test_app)

        mock_hits_cls.return_value.flush.assert_called_once_with()


class TestSchedulerEntrypoint:
    def test_sigterm_waits_for_the_running_jobs(self, test_app):
        import signal

        import scheduler_entrypoint

        scheduler = MagicMock(running=True)
        handlers = {}

        def pause():
            handlers[signal.SIGTERM](signal.SIGTERM, None)

        with (
            patch.dict(test_app.extensions, {"scheduler": scheduler}),
            patch("scheduler_entrypoint.create_app", return_value=test_app),
            patch("scheduler_entrypoint.signal.signal", side_effect=handlers.__setitem__),
            patch("scheduler_entrypoint.signal.pause", side_effect=pause, create=True),
            pytest.raises(SystemExit),
        ):
            scheduler_entrypoint.main()

        scheduler.shutdown.assert_called_once_with(wait=True)


# The daily and frequent jobs that only call a service: (job, service class, method, result, logged).
SERVICE_JOBS = [
    (
        reconcile_game_access,
        "core.services.discord_reconcile.DiscordReconcileService",
        "reconcile_game_access",
        MagicMock(checked=4, granted=1, extra=0, skipped=0, errors=0),
        "Reconciled 4 game(s): 1 grant(s)",
    ),
    (prune_app_logs, "core.services.app_log.AppLogService", "prune", 12, "Pruned 12 application"),
    (
        prune_api_refresh_tokens,
        "core.services.api_auth.ApiAuthService",
        "prune",
        3,
        "Pruned 3 stale API refresh",
    ),
    (
        purge_inactive_members,
        "core.services.member_purge.MemberPurgeService",
        "purge",
        2,
        "Deleted 2 inactive member(s)",
    ),
    (
        sync_membership_payments,
        "core.services.membership.MembershipService",
        "sync_pending",
        1,
        "Confirmed 1 membership payment(s)",
    ),
    (
        deliver_gratitude_letters,
        "core.services.gratitude.GratitudeService",
        "deliver_due",
        1,
        "Delivered 1 gratitude campaign(s)",
    ),
    (
        remind_todos,
        "core.services.todo.TodoService",
        "remind_due",
        2,
        "Queued 2 todo reminder(s)",
    ),
    (prune_todos, "core.services.todo.TodoService", "prune", 3, "Pruned 3 finished todo(s)"),
    (
        remind_projects,
        "core.services.project_reminder.ProjectReminderService",
        "remind_if_due",
        2,
        "Queued 2 project reminder(s)",
    ),
    (
        close_decisions,
        "core.services.decision.DecisionService",
        "close_over",
        1,
        "Closed 1 decision(s)",
    ),
    (
        close_project_validations,
        "core.services.project_validation.ProjectValidationService",
        "close_due",
        2,
        "Closed 2 project validation(s)",
    ),
    (
        announce_posts,
        "core.services.post_announcement.PostAnnouncementService",
        "announce_due",
        2,
        "Queued 2 article announcement(s)",
    ),
    (
        draft_monthly_news,
        "core.services.post_template.PostTemplateService",
        "draft_monthly_news",
        object(),
        "Monthly news drafted",
    ),
    (
        resume_paused_games,
        "core.services.game_pause.GamePauseService",
        "resume_due",
        1,
        "Resumed 1 paused campaign(s)",
    ),
]


class TestServiceJobs:
    @pytest.mark.parametrize(("job", "service", "method", "result", "logged"), SERVICE_JOBS)
    def test_runs_the_service_and_logs_the_outcome(
        self, test_app, job, service, method, result, logged
    ):
        with patch(service) as service_cls, patch.object(test_app, "logger") as logger:
            getattr(service_cls.return_value, method).return_value = result
            job(test_app)

        getattr(service_cls.return_value, method).assert_called_once()
        assert logged in logger.info.call_args.args[0]
        logger.warning.assert_not_called()

    @pytest.mark.parametrize(("job", "service", "method", "result", "logged"), SERVICE_JOBS)
    def test_a_failure_is_logged_not_raised(self, test_app, job, service, method, result, logged):
        with patch(service) as service_cls, patch.object(test_app, "logger") as logger:
            getattr(service_cls.return_value, method).side_effect = RuntimeError("db down")
            job(test_app)

        assert "db down" in logger.warning.call_args.args[0]
        logger.info.assert_not_called()

    @pytest.mark.parametrize(
        ("job", "service", "method"),
        [
            (
                sync_membership_payments,
                "core.services.membership.MembershipService",
                "sync_pending",
            ),
            (deliver_gratitude_letters, "core.services.gratitude.GratitudeService", "deliver_due"),
            (remind_todos, "core.services.todo.TodoService", "remind_due"),
            (prune_todos, "core.services.todo.TodoService", "prune"),
            (
                remind_projects,
                "core.services.project_reminder.ProjectReminderService",
                "remind_if_due",
            ),
            (close_decisions, "core.services.decision.DecisionService", "close_over"),
            (
                close_project_validations,
                "core.services.project_validation.ProjectValidationService",
                "close_due",
            ),
            (
                announce_posts,
                "core.services.post_announcement.PostAnnouncementService",
                "announce_due",
            ),
            (
                draft_monthly_news,
                "core.services.post_template.PostTemplateService",
                "draft_monthly_news",
            ),
            (resume_paused_games, "core.services.game_pause.GamePauseService", "resume_due"),
        ],
    )
    def test_nothing_done_logs_nothing(self, test_app, job, service, method):
        with patch(service) as service_cls, patch.object(test_app, "logger") as logger:
            getattr(service_cls.return_value, method).return_value = 0
            job(test_app)

        logger.info.assert_not_called()

    def test_a_refused_purge_alerts(self, test_app):
        with (
            patch("core.services.member_purge.MemberPurgeService") as service_cls,
            patch.object(test_app, "logger") as logger,
        ):
            service_cls.return_value.purge.side_effect = ValidationError("Too many members.")
            purge_inactive_members(test_app)

        assert "flask purge-inactive-members" in logger.critical.call_args.args[0]


class TestEndMemberships:
    @patch("core.services.membership.MembershipService")
    def test_expires_then_erases_and_logs_both(self, service_cls, test_app):
        service_cls.return_value.expire_ended.return_value = 2
        service_cls.return_value.erase_old_identities.return_value = 1

        with patch.object(test_app, "logger") as logger:
            end_memberships(test_app)

        assert "2 membership(s) expired, 1 identity(ies) erased" in logger.info.call_args.args[0]

    @patch("core.services.membership.MembershipService")
    def test_nothing_ended_logs_nothing(self, service_cls, test_app):
        service_cls.return_value.expire_ended.return_value = 0
        service_cls.return_value.erase_old_identities.return_value = 0

        with patch.object(test_app, "logger") as logger:
            end_memberships(test_app)

        logger.info.assert_not_called()

    @patch("core.services.membership.MembershipService")
    def test_a_failure_is_logged_not_raised(self, service_cls, test_app):
        service_cls.return_value.expire_ended.side_effect = RuntimeError("db down")

        with patch.object(test_app, "logger") as logger:
            end_memberships(test_app)

        assert "db down" in logger.warning.call_args.args[0]
