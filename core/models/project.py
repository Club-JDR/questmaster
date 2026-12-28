"""Admin project models: a project of the admins, its type, milestones, validations, who is
interested, its log."""

from datetime import datetime, timezone

from config.constants import PROJECT_IDEA, PROJECT_IDLE_DAYS_DEFAULT, PROJECT_REQUEST_VALIDATION
from core.extensions import db
from core.models.base import SerializableMixin

# Repeated by the columns and relationships below.
_USER_ID = "user.id"
_PROJECT_ID = "project.id"
_SET_NULL = "SET NULL"
_OWNED = "all, delete-orphan"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProjectKind(db.Model, SerializableMixin):
    """A type of project, which the admins edit: a tag of their projects' forum.

    Attributes:
        id: Primary key.
        name: Its name, the tag's.
        tag_id: Discord id of that tag (None: not created yet).
    """

    __tablename__ = "project_kind"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False, unique=True)
    tag_id = db.Column(db.String(), nullable=True)

    def __repr__(self):
        return f"<ProjectKind id={self.id} name={self.name!r}>"


class Project(db.Model, SerializableMixin):
    """A project of the admins, discussed in one post of their projects' forum.

    Attributes:
        id: Primary key.
        title: What it is, the post's title.
        kind_id: Its type.
        status: Where it stands (one of ``PROJECT_STATUSES``).
        lead_id: The admin in charge of it (None: nobody).
        idle_days: After how many days without a message in its post it is idle.
        opening: The first message of the post the bot opens (None for an imported post).
        end_note: What its end says: a summary, or why it was abandoned.
        created_by_id: Who created it (None once their account is deleted).
        created_at: When it was created.
        ended_at: When it was finished or abandoned (None while open).
        post_id: Discord id of its post, a thread of the forum (None: not opened yet).
        last_message_at: When someone last wrote in its post, as the morning's check read it
            (None: not read yet, or nobody wrote).
        idle_reminded_at: When the bot last asked, in its post, whether it goes on.
        waiting_for: What a project « En attente » waits for, the reason it was put on hold
            (None otherwise).
        tasks: The tasks of the todo made for it.
    """

    __tablename__ = "project"

    _exclude_fields = []
    _relationship_fields = ["kind", "lead", "milestones", "validations", "interests", "logs"]

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(), nullable=False)
    kind_id = db.Column(
        db.Integer, db.ForeignKey("project_kind.id", ondelete="RESTRICT"), nullable=False
    )
    status = db.Column(
        db.String(16), nullable=False, default=PROJECT_IDEA, server_default=PROJECT_IDEA
    )
    lead_id = db.Column(db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True)
    idle_days = db.Column(
        db.Integer,
        nullable=False,
        default=PROJECT_IDLE_DAYS_DEFAULT,
        server_default=str(PROJECT_IDLE_DAYS_DEFAULT),
    )
    opening = db.Column(db.Text, nullable=True)
    end_note = db.Column(db.Text, nullable=True)
    created_by_id = db.Column(
        db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True
    )
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    ended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    post_id = db.Column(db.String(), nullable=True, unique=True)
    last_message_at = db.Column(db.DateTime(timezone=True), nullable=True)
    idle_reminded_at = db.Column(db.DateTime(timezone=True), nullable=True)
    waiting_for = db.Column(db.String(), nullable=True)

    kind = db.relationship("ProjectKind")
    lead = db.relationship("User", foreign_keys=[lead_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    milestones = db.relationship(
        "ProjectMilestone",
        order_by="(ProjectMilestone.due_on, ProjectMilestone.id)",
        cascade=_OWNED,
        passive_deletes=True,
    )
    validations = db.relationship(
        "ProjectValidation",
        back_populates="project",
        order_by="ProjectValidation.id",
        cascade=_OWNED,
        passive_deletes=True,
    )
    interests = db.relationship(
        "ProjectInterest",
        order_by="ProjectInterest.id",
        cascade=_OWNED,
        passive_deletes=True,
    )
    logs = db.relationship(
        "ProjectLog",
        order_by="ProjectLog.id",
        cascade=_OWNED,
        passive_deletes=True,
    )
    tasks = db.relationship(
        "Todo", back_populates="project", order_by="Todo.id", passive_deletes=True
    )

    __table_args__ = (db.Index("ix_project_status", "status"),)

    def __repr__(self):
        return f"<Project id={self.id} title={self.title!r}>"


class ProjectMilestone(db.Model, SerializableMixin):
    """A step of a project, with its day, and its own person in charge if any.

    Attributes:
        id: Primary key.
        project_id: The project.
        title: What is to be done.
        due_on: Its day, in Paris.
        lead_id: The admin in charge of it (None: the project's).
        done_at: When it was checked (None: still to do).
        done_by_id: Who checked it.
        created_at: When it was added.
        soon_reminded: Whether the bot recalled it before its day (reset when the day moves).
        late_reminded: Whether the bot said it passed (reset when the day moves).
    """

    __tablename__ = "project_milestone"

    _exclude_fields = []
    _relationship_fields = ["lead", "done_by"]

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(
        db.Integer, db.ForeignKey(_PROJECT_ID, ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(), nullable=False)
    due_on = db.Column(db.Date, nullable=False)
    lead_id = db.Column(db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True)
    done_at = db.Column(db.DateTime(timezone=True), nullable=True)
    done_by_id = db.Column(db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    soon_reminded = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    late_reminded = db.Column(db.Boolean, nullable=False, default=False, server_default="false")

    lead = db.relationship("User", foreign_keys=[lead_id])
    done_by = db.relationship("User", foreign_keys=[done_by_id])

    def __repr__(self):
        return f"<ProjectMilestone id={self.id} project_id={self.project_id} title={self.title!r}>"


class ProjectValidation(db.Model, SerializableMixin):
    """A request for the admins' opinion on a project: a recap, each answer kept.

    A consultation is closed
    by the project's lead (any admin without one) writing its conclusion. A validation is
    counted with the decisions' rules, frozen when asked, and closes itself after its day (or
    once every admin answered, if so asked); its conclusion is optional. One is open at a time
    per project.

    Attributes:
        id: Primary key; also the order.
        project_id: The project.
        kind: One of ``PROJECT_REQUEST_KINDS``.
        recap: What is to be agreed.
        due_on: The day answers are expected by, in Paris.
        asked_by_id: Who asked for it.
        created_at: When.
        closed_at: When it was closed (None: open).
        closed_by_id: Who closed it.
        conclusion: What its closer concluded (optional for a validation).
        majority: A validation's majority, one of ``DECISION_MAJORITIES`` (None otherwise).
        min_votes: A validation's votes for or against under which it decides nothing (None
            otherwise).
        closes_early: Whether a validation closes once every admin answered.
        outcome: A closed validation's ``DECISION_ADOPTED``, ``DECISION_REJECTED`` or
            ``DECISION_NO_QUORUM`` (None otherwise).
        message_id: Its message in the project's post, with the answers' buttons.
        reminded: Whether the bot recalled it to those who had not answered.
    """

    __tablename__ = "project_validation"

    _exclude_fields = []
    _relationship_fields = ["asked_by", "closed_by", "answers"]

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(
        db.Integer, db.ForeignKey(_PROJECT_ID, ondelete="CASCADE"), nullable=False, index=True
    )
    kind = db.Column(
        db.String(16),
        nullable=False,
        default=PROJECT_REQUEST_VALIDATION,
        server_default=PROJECT_REQUEST_VALIDATION,
    )
    recap = db.Column(db.Text, nullable=False)
    due_on = db.Column(db.Date, nullable=True)
    asked_by_id = db.Column(
        db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True
    )
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    closed_by_id = db.Column(
        db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True
    )
    conclusion = db.Column(db.Text, nullable=True)
    message_id = db.Column(db.String(), nullable=True)
    reminded = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    majority = db.Column(db.String(16), nullable=True)
    min_votes = db.Column(db.Integer, nullable=True)
    closes_early = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    outcome = db.Column(db.String(16), nullable=True)

    project = db.relationship("Project", back_populates="validations")
    asked_by = db.relationship("User", foreign_keys=[asked_by_id])
    closed_by = db.relationship("User", foreign_keys=[closed_by_id])
    answers = db.relationship(
        "ProjectValidationAnswer",
        order_by="ProjectValidationAnswer.id",
        cascade=_OWNED,
        passive_deletes=True,
    )

    def __repr__(self):
        return f"<ProjectValidation id={self.id} project_id={self.project_id}>"


class ProjectValidationAnswer(db.Model, SerializableMixin):
    """An admin's answer to a validation, changeable while it is open.

    Attributes:
        id: Primary key; also the order.
        validation_id: The validation.
        user_id: The admin (None once their account is deleted).
        choice: One of ``PROJECT_ANSWERS``.
        comment: What they add, if anything.
        answered_at: When they last answered.
    """

    __tablename__ = "project_validation_answer"

    _exclude_fields = []
    _relationship_fields = ["user"]

    id = db.Column(db.Integer, primary_key=True)
    validation_id = db.Column(
        db.Integer, db.ForeignKey("project_validation.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True)
    choice = db.Column(db.String(16), nullable=False)
    comment = db.Column(db.Text, nullable=True)
    answered_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)

    user = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint(
            "validation_id", "user_id", name="uq_project_validation_answer_validation_user"
        ),
    )

    def __repr__(self):
        return (
            f"<ProjectValidationAnswer validation_id={self.validation_id} choice={self.choice!r}>"
        )


class ProjectInterest(db.Model, SerializableMixin):
    """An admin interested in a project.

    Attributes:
        id: Primary key; also the order.
        project_id: The project.
        user_id: The admin.
    """

    __tablename__ = "project_interest"

    _exclude_fields = []
    _relationship_fields = ["user"]

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(
        db.Integer, db.ForeignKey(_PROJECT_ID, ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(db.String(), db.ForeignKey(_USER_ID, ondelete="CASCADE"), nullable=False)

    user = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint("project_id", "user_id", name="uq_project_interest_project_user"),
    )

    def __repr__(self):
        return f"<ProjectInterest project_id={self.project_id} user_id='{self.user_id}'>"


class ProjectLog(db.Model, SerializableMixin):
    """A line of a project's log: who did what, when.

    Attributes:
        id: Primary key; also the order.
        project_id: The project.
        user_id: Who acted (None: QuestMaster, or a deleted account).
        action: What was done (one of ``PROJECT_ACTIONS``).
        detail: What it was about: the new status, the idle period, the type's name, the admin
            in charge, the end's note, the reason it was put on hold, the news shared.
        created_at: When.
    """

    __tablename__ = "project_log"

    _exclude_fields = []
    _relationship_fields = ["user"]

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(
        db.Integer, db.ForeignKey(_PROJECT_ID, ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = db.Column(db.String(), db.ForeignKey(_USER_ID, ondelete=_SET_NULL), nullable=True)
    action = db.Column(db.String(20), nullable=False)
    detail = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)

    user = db.relationship("User")

    def __repr__(self):
        return f"<ProjectLog id={self.id} project_id={self.project_id} action='{self.action}'>"
