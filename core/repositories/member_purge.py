"""Queries of the inactivity purge: who was last active when, and what refers to a member.

Written on tables, never on loaded users: loading one looks its Discord profile up.
"""

from datetime import datetime

from sqlalchemy import func, or_, select, update

from config.constants import FORMER_MEMBER_ID
from core.extensions import db
from core.models import (
    AppSetting,
    DiscordTask,
    Game,
    GameEvent,
    GameSession,
    GameViewer,
    Infraction,
    Kudos,
    PermissionGrant,
    User,
    UserSystemInterest,
    UserTrophy,
)
from core.models.game import players_table

_LIVE = ("open", "closed")


def _takes_part():
    """SQL condition: the (outer query's) user runs or plays the game."""
    played = (
        select(players_table.c.game_id)
        .where(players_table.c.player_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    return or_(Game.gm_id == User.id, Game.id.in_(played))


def _last_activity(recorded_since: datetime):
    """SQL expression of a member's last activity (``greatest`` ignores NULLs)."""
    in_game = _takes_part()
    game = select(func.max(Game.date)).where(in_game).correlate(User).scalar_subquery()
    session = (
        select(func.max(GameSession.end))
        .join(Game, Game.id == GameSession.game_id)
        .where(in_game)
        .correlate(User)
        .scalar_subquery()
    )
    viewer = (
        select(func.max(GameViewer.created_at))
        .where(GameViewer.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    event = (
        select(func.max(GameEvent.timestamp))
        .where(GameEvent.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    infraction = (
        select(func.max(Infraction.created_at))
        .where(Infraction.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    return func.greatest(
        # Never seen since it is recorded: they may have been until then, or until they left.
        func.coalesce(
            User.last_seen_at, func.timezone("UTC", User.not_player_as_of), recorded_since
        ),
        game,
        session,
        func.timezone("UTC", viewer),
        event,
        infraction,
    )


class MemberPurgeRepository:
    """Repository of the inactivity purge (never commits)."""

    def __init__(self, session=None):
        self.session = session or db.session

    def find_inactive(
        self, before: datetime, recorded_since: datetime, user_id: str | None = None
    ) -> list[tuple[str, datetime]]:
        """Find the members last active before a date, without a live game.

        Args:
            before: Last activity to be older than.
            recorded_since: When ``User.last_seen_at`` began to be recorded.
            user_id: Only this member, their row then locked until the commit.

        Returns:
            ``(user id, last activity)``, the longest inactive first.
        """
        last = _last_activity(recorded_since)
        live = (
            select(Game.id).where(Game.status.in_(_LIVE), _takes_part()).correlate(User).exists()
        )
        query = select(User.id, last).where(User.id != FORMER_MEMBER_ID, last < before, ~live)
        if user_id is not None:
            query = query.where(User.id == user_id).with_for_update(of=User)
        return [(row[0], row[1]) for row in self.session.execute(query.order_by(last, User.id))]

    def lock(self, user_id: str) -> bool:
        """Lock a member's row until the commit: nothing can refer to them meanwhile.

        Args:
            user_id: Their id.

        Returns:
            Whether they exist.
        """
        query = select(User.id).where(User.id == user_id).with_for_update()
        return self.session.execute(query).first() is not None

    def live_games(self, user_id: str) -> list[str]:
        """Find the open and closed games a member runs or plays.

        Args:
            user_id: Their id.

        Returns:
            The games' slugs.
        """
        query = (
            select(Game.slug)
            .join(User, _takes_part())
            .where(User.id == user_id, Game.status.in_(_LIVE))
            .order_by(Game.slug)
        )
        return list(self.session.scalars(query))

    def games_of(self, user_id: str, *, drafts: bool) -> list[Game]:
        """Get the games a member runs.

        Args:
            user_id: Their id.
            drafts: Their drafts, or all the others.

        Returns:
            The games.
        """
        status = Game.status == "draft" if drafts else Game.status != "draft"
        return self.session.query(Game).filter(Game.gm_id == user_id, status).all()

    def ensure_former_member(self, name: str, since: datetime) -> None:
        """Create the account deleted members' games are attributed to, if needed.

        Args:
            name: Its display name.
            since: Its "no longer a player" date (the scheduler then leaves it alone).
        """
        if self.session.execute(select(User.id).where(User.id == FORMER_MEMBER_ID)).first():
            return
        user = User(id=FORMER_MEMBER_ID, name=name)
        user.not_player_as_of = since
        user.can_post_games = False
        self.session.add(user)
        self.session.flush()

    def delete_member(self, user_id: str) -> None:
        """Delete a member and their data; their games must be reattributed already.

        Refresh tokens go with the row, site content and media keep no author, and their
        infractions stay under their id.

        Args:
            user_id: Their id.
        """
        self.session.flush()
        for table, condition in (
            (players_table, players_table.c.player_id == user_id),
            (GameViewer.__table__, GameViewer.user_id == user_id),
            (UserTrophy.__table__, UserTrophy.user_id == user_id),
            (UserSystemInterest.__table__, UserSystemInterest.user_id == user_id),
            (Kudos.__table__, (Kudos.giver_id == user_id) | (Kudos.receiver_id == user_id)),
            (
                PermissionGrant.__table__,
                (PermissionGrant.subject_type == "user") & (PermissionGrant.subject_id == user_id),
            ),
            (
                DiscordTask.__table__,
                (DiscordTask.status != "pending")
                & or_(
                    DiscordTask.payload["user_id"].astext == user_id,
                    DiscordTask.payload["player"].astext == user_id,
                ),
            ),
        ):
            self.session.execute(table.delete().where(condition))
        for column in (
            GameEvent.user_id,
            Infraction.admin_id,
            AppSetting.updated_by_id,
            PermissionGrant.granted_by_id,
        ):
            model = column.class_
            self.session.execute(
                update(model)
                .where(column == user_id)
                .values({column.key: None})
                .execution_options(synchronize_session=False)
            )
        self.session.execute(User.__table__.delete().where(User.id == user_id))
        self.session.expire_all()
