"""Admin todo models: a task of the admins, its subtasks, its log, and what outlives it."""

from datetime import datetime, timezone

from config.constants import TODO_SOURCE_MANUAL
from core.extensions import db
from core.models.base import SerializableMixin

#: The key a task's subtasks, log, dependencies and leftovers point to.
_TODO_ID = "todo.id"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


#: Which tasks of a project a task waits on (``blocker_id``): it is not posted nor recalled
#: before they are all done.
todo_dependency = db.Table(
    "todo_dependency",
    db.Column(
        "todo_id", db.Integer, db.ForeignKey(_TODO_ID, ondelete="CASCADE"), primary_key=True
    ),
    db.Column(
        "blocker_id",
        db.Integer,
        db.ForeignKey(_TODO_ID, ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)


class Todo(db.Model, SerializableMixin):
    """A task of the admins, mirrored by one bot message in their Discord channel.

    Attributes:
        id: Primary key.
        title: What is to be done.
        body: What QuestMaster quotes: the member's message, a report's text, an alert
            (None for a task written by hand; admins never edit it).
        source: Where it comes from (one of ``TODO_SOURCES``).
        links: Where it leads: ``{"kind", "url"}`` each, the url a QuestMaster path or a
            full address.
        origin_channel_id: Discord channel of the member's message it was made from.
        origin_message_id: That message: one task at most.
        origin_author: Who wrote it, by name (they may have no account).
        origin_author_id: Their Discord id (None for a task older than it).
        button: Its template's button, ``{"label", "url"}`` (None: no such button).
        reply: What that message was answered, ``{"text", "gif"}`` (None: nothing yet).
        due_on: Optional deadline, a day in Paris.
        created_by_id: Who created it (None once their account is deleted).
        assignee_id: The admin who took it (None: to be taken).
        done_at: When it was finished (None while open).
        done_by_id: Who finished it.
        created_at: When it was created.
        changed_at: Last change (a comment is one, a reminder is not).
        reminded_at: Last reminder for the current deadline.
        channel_id: Discord channel of its message.
        message_id: Discord id of its message (None: not posted, or removed).
        project_id: The admins' project it serves (None: none).
        in_channel: Whether its message is in the admins' channel (a project's task may
            stay out of it, recalled in its project's post).
        blockers: The tasks of its project it waits on (« Après… »), the oldest first.
        dependents: The tasks that wait on it.
        infractions: The infractions it led to, the oldest first.
    """

    __tablename__ = "todo"

    _exclude_fields = []
    _relationship_fields = ["steps", "logs", "pictures"]

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(), nullable=False)
    body = db.Column(db.Text, nullable=True)
    source = db.Column(
        db.String(16),
        nullable=False,
        default=TODO_SOURCE_MANUAL,
        server_default=TODO_SOURCE_MANUAL,
    )
    links = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    origin_channel_id = db.Column(db.String(), nullable=True)
    origin_message_id = db.Column(db.String(), nullable=True, unique=True)
    origin_author = db.Column(db.String(), nullable=True)
    origin_author_id = db.Column(db.String(), nullable=True)
    button = db.Column(db.JSON(none_as_null=True), nullable=True)
    reply = db.Column(db.JSON(none_as_null=True), nullable=True)
    due_on = db.Column(db.Date, nullable=True)
    created_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    assignee_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    done_at = db.Column(db.DateTime(timezone=True), nullable=True)
    done_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    changed_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    reminded_at = db.Column(db.DateTime(timezone=True), nullable=True)
    channel_id = db.Column(db.String(), nullable=True)
    message_id = db.Column(db.String(), nullable=True)
    project_id = db.Column(
        db.Integer, db.ForeignKey("project.id", ondelete="SET NULL"), nullable=True, index=True
    )
    in_channel = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    created_by = db.relationship("User", foreign_keys=[created_by_id])
    project = db.relationship("Project", back_populates="tasks")
    assignee = db.relationship("User", foreign_keys=[assignee_id])
    done_by = db.relationship("User", foreign_keys=[done_by_id])
    steps = db.relationship(
        "TodoStep",
        order_by="TodoStep.id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    logs = db.relationship(
        "TodoLog",
        order_by="TodoLog.id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    pictures = db.relationship(
        "TodoPicture",
        order_by="TodoPicture.id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    blockers = db.relationship(
        "Todo",
        secondary=todo_dependency,
        primaryjoin=lambda: Todo.id == todo_dependency.c.todo_id,
        secondaryjoin=lambda: Todo.id == todo_dependency.c.blocker_id,
        order_by=lambda: Todo.id,
        backref=db.backref("dependents", order_by=lambda: Todo.id),
        passive_deletes=True,
    )
    # The infractions outlive the task (``ON DELETE SET NULL``).
    infractions = db.relationship(
        "Infraction", back_populates="todo", order_by="Infraction.created_at", passive_deletes=True
    )

    __table_args__ = (db.Index("ix_todo_done_at", "done_at"),)

    def __repr__(self):
        return f"<Todo id={self.id} title={self.title!r}>"


class TodoStep(db.Model, SerializableMixin):
    """A subtask: a checkbox of a task.

    Attributes:
        id: Primary key; also the display order.
        todo_id: The task.
        label: What is to be done.
        done: Whether it is ticked.
    """

    __tablename__ = "todo_step"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    todo_id = db.Column(
        db.Integer, db.ForeignKey(_TODO_ID, ondelete="CASCADE"), nullable=False, index=True
    )
    label = db.Column(db.String(), nullable=False)
    done = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    def __repr__(self):
        return f"<TodoStep id={self.id} todo_id={self.todo_id} done={self.done}>"


class TodoPicture(db.Model, SerializableMixin):
    """A picture of the member's message, copied while the task needs it.

    Discord's addresses expire within a day: the outbox downloads it once the task is created.

    Attributes:
        id: Primary key; also the order.
        todo_id: The task.
        name: File name on Discord.
        url: Where Discord gave it.
        content: The file (None: not downloaded yet).
        preview: A small WebP copy.
    """

    __tablename__ = "todo_picture"

    _exclude_fields = ["content", "preview"]
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    todo_id = db.Column(
        db.Integer, db.ForeignKey(_TODO_ID, ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(), nullable=False)
    url = db.Column(db.String(), nullable=False)
    content = db.deferred(db.Column(db.LargeBinary, nullable=True))
    preview = db.Column(db.LargeBinary, nullable=True)

    def __repr__(self):
        return f"<TodoPicture id={self.id} todo_id={self.todo_id}>"


class TodoLog(db.Model, SerializableMixin):
    """A line of a task's log: who did what, when; a comment is one.

    Attributes:
        id: Primary key; also the order.
        todo_id: The task.
        user_id: Who acted (None: QuestMaster, or a deleted account).
        action: What was done (one of ``TODO_ACTIONS``).
        detail: What it was about: a comment's text, a subtask's label, the deadline
            (ISO date), the number of subtasks left unticked, the reminder's reason.
        created_at: When.
    """

    __tablename__ = "todo_log"

    _exclude_fields = []
    _relationship_fields = ["user"]

    id = db.Column(db.Integer, primary_key=True)
    todo_id = db.Column(
        db.Integer, db.ForeignKey(_TODO_ID, ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = db.Column(db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    action = db.Column(db.String(20), nullable=False)
    detail = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)

    user = db.relationship("User")

    def __repr__(self):
        return f"<TodoLog id={self.id} todo_id={self.todo_id} action='{self.action}'>"


class TodoReplySetting(db.Model, SerializableMixin):
    """What an admin answers a member whose request is done, proposed at each such task.

    Attributes:
        user_id: The admin.
        text: Their message, if any.
        gif_url: Their GIF's address, if any.
    """

    __tablename__ = "todo_reply_setting"

    _exclude_fields = []
    _relationship_fields = []

    user_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    text = db.Column(db.Text, nullable=True)
    gif_url = db.Column(db.String(), nullable=True)

    def __repr__(self):
        return f"<TodoReplySetting user_id='{self.user_id}'>"


class TodoRecap(db.Model, SerializableMixin):
    """How many tasks an admin finished in a month, kept once the tasks are deleted.

    Attributes:
        id: Primary key.
        month: First day of the month, in Paris.
        source: Where they came from (one of ``TODO_SOURCES``).
        user_id: Who finished them (None once their account is deleted).
        count: How many.
    """

    __tablename__ = "todo_recap"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.Date, nullable=False, index=True)
    source = db.Column(db.String(16), nullable=False)
    user_id = db.Column(db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    count = db.Column(db.Integer, nullable=False)

    def __repr__(self):
        return f"<TodoRecap month={self.month} source='{self.source}' count={self.count}>"


class TodoTemplate(db.Model, SerializableMixin):
    """What a common request brings to its task: subtasks, and maybe a button.

    Attributes:
        id: Primary key.
        name: What it is about, for the admins.
        origins: Where such a request comes from (some of ``TODO_ORIGINS``).
        keywords: Words one of which it must hold (empty: any request of these origins).
        steps: The subtasks' labels.
        button_label: Text of the button it gives the task, if any.
        button_url: Where that button leads: a QuestMaster path or an https address, in which
            ``TODO_BUTTON_TASK`` and ``TODO_BUTTON_PERSON`` stand for their ids.
        enabled: Whether it is looked for.
    """

    __tablename__ = "todo_template"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False, unique=True)
    origins = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    keywords = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    steps = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    button_label = db.Column(db.String(), nullable=True)
    button_url = db.Column(db.String(), nullable=True)
    enabled = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    def __repr__(self):
        return f"<TodoTemplate id={self.id} name={self.name!r}>"
