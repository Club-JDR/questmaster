"""DiscordTask model: one row of the transactional Discord outbox."""

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import JSONB

from core.extensions import db
from core.models.base import SerializableMixin

#: Task lifecycle states. ``failed`` is the dead-letter state (retries exhausted
#: or a permanent Discord error); ``cancelled`` is an admin's "Abandonner".
DISCORD_TASK_STATUSES = ("pending", "done", "failed", "cancelled")
#: Task type of a publish's Discord work (role, channel, pinned details, announcement).
SETUP_GAME_RESOURCES_TASK = "setup_game_resources"
#: Task type of the admins' channel alert about dead-lettered tasks.
FAILED_TASKS_ALERT_TASK = "alert_failed_tasks"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DiscordTask(db.Model, SerializableMixin):
    """A Discord action to perform, enqueued in the same transaction as its cause.

    Services insert these rows instead of calling Discord after ``commit()``, so
    a Discord action is recorded if and only if the state change that caused it
    is committed. The scheduler's drain job executes pending rows in ``id``
    (commit) order, with retries and backoff.

    Attributes:
        id: Primary key; also the execution order.
        task_type: Key into the outbox's executor registry (e.g. ``grant_game_access``).
        payload: JSON kwargs for the executor: stable identifiers only (game,
            user, message ids) — never ORM objects.
        game_id: Game the task belongs to (``SET NULL`` when the game is
            deleted). Tasks of the same game run strictly in order; tasks
            without a game are independent.
        status: ``pending``, ``done``, ``failed`` (dead letter) or ``cancelled``.
        attempts: Number of executions tried so far.
        next_attempt_at: Earliest time the drain may (re)try the task.
        last_error: Error message of the last failed attempt.
        created_at: Enqueue time.
        completed_at: When the task reached a final state.
    """

    __tablename__ = "discord_task"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    task_type = db.Column(db.String(50), nullable=False)
    payload = db.Column(JSONB, nullable=False, default=dict)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id", ondelete="SET NULL"), nullable=True)
    status = db.Column(db.String(12), nullable=False, default="pending", server_default="pending")
    attempts = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    next_attempt_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, server_default=db.func.now()
    )
    last_error = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, server_default=db.func.now()
    )
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # Observability only (admin list); executors resolve the game from the payload.
    game = db.relationship("Game")

    __table_args__ = (
        db.Index(
            "ix_discord_task_due",
            "next_attempt_at",
            "id",
            postgresql_where=db.text("status = 'pending'"),
        ),
        db.Index("ix_discord_task_game_id", "game_id"),
        db.Index("ix_discord_task_status", "status"),
    )

    def __repr__(self):
        return f"<DiscordTask id={self.id} type='{self.task_type}' status='{self.status}'>"
