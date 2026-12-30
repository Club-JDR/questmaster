"""Application-wide constants and enumerations."""

import os
from datetime import timedelta

# Game Types
GAME_TYPE_ONESHOT = "oneshot"
GAME_TYPE_CAMPAIGN = "campaign"
GAME_TYPES = (GAME_TYPE_ONESHOT, GAME_TYPE_CAMPAIGN)

# Game Status
GAME_STATUS_DRAFT = "draft"
GAME_STATUS_OPEN = "open"
GAME_STATUS_CLOSED = "closed"
GAME_STATUS_ARCHIVED = "archived"
GAME_STATUS = (
    GAME_STATUS_DRAFT,
    GAME_STATUS_OPEN,
    GAME_STATUS_CLOSED,
    GAME_STATUS_ARCHIVED,
)
GAME_STATUS_LABELS = {
    GAME_STATUS_OPEN: "ouverte",
    GAME_STATUS_CLOSED: "fermée",
    GAME_STATUS_ARCHIVED: "archivée",
}

# System interests (lightweight matchmaking on system public pages)
SYSTEM_INTEREST_ROLE_PLAYER = "player"
SYSTEM_INTEREST_ROLE_GM = "gm"
SYSTEM_INTEREST_ROLES = (SYSTEM_INTEREST_ROLE_PLAYER, SYSTEM_INTEREST_ROLE_GM)

# Moderation infractions
# Severity is stored as an integer so new levels can be inserted between the
# existing ones without a database enum migration. A "note" (0) is not an
# infraction: it records context worth keeping for later moderation decisions.
INFRACTION_SEVERITY_NOTE = 0
INFRACTION_SEVERITY_REMINDER = 1
INFRACTION_SEVERITY_WARNING = 2
INFRACTION_SEVERITY_LABELS = {
    INFRACTION_SEVERITY_NOTE: "Note",
    INFRACTION_SEVERITY_REMINDER: "Rappel à l'ordre",
    INFRACTION_SEVERITY_WARNING: "Avertissement",
}

# Memberships (adhésions). A season is a calendar year; one tier per season for now.
MEMBERSHIP_STATUS_PENDING = "pending"  # checkout started, not paid
MEMBERSHIP_STATUS_ACTIVE = "active"
MEMBERSHIP_STATUS_EXPIRED = "expired"
MEMBERSHIP_STATUS_CANCELLED = "cancelled"
MEMBERSHIP_STATUS_REFUNDED = "refunded"
MEMBERSHIP_STATUSES = (
    MEMBERSHIP_STATUS_PENDING,
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_EXPIRED,
    MEMBERSHIP_STATUS_CANCELLED,
    MEMBERSHIP_STATUS_REFUNDED,
)
# What an admin may set (``pending`` only comes from a checkout).
MEMBERSHIP_ADMIN_STATUSES = (
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_EXPIRED,
    MEMBERSHIP_STATUS_CANCELLED,
    MEMBERSHIP_STATUS_REFUNDED,
)
MEMBERSHIP_DEFAULT_TIER_LABEL = "Adhésion"
MEMBERSHIP_ROLE_NAME_TEMPLATE = "Adhérent·es {season}"
# Posted in the members' channel once a membership is paid ({user}: the mention).
MEMBERSHIP_WELCOME_TEMPLATE = (
    "Bienvenue à {user}, qui rejoint les adhérent·es {season} du club ! 🎉"
)
# Posted in the members' channel when a season's first tier opens ({reminder}: the
# previous season's members, mentioned, or nothing).
MEMBERSHIP_SEASON_OPEN_TEMPLATE = "{reminder}Les adhésions {season} sont ouvertes : {url} 🎲"
MEMBERSHIP_SEASON_END_REMINDER = "{role}, votre adhésion {season} se termine le 31 décembre. "
# Members keep their season's role this long after 31 December, time to join again.
MEMBERSHIP_GRACE_DAYS = 31
# Members' identity (names, email, Discord id) is erased this many years after their
# season ended; amounts and dates stay for the accounts.
MEMBERSHIP_IDENTITY_RETENTION_YEARS = 3
# Joining is refused after an infraction at least this severe within the window.
MEMBERSHIP_BLOCKING_SEVERITY_DEFAULT = INFRACTION_SEVERITY_WARNING
MEMBERSHIP_INFRACTION_WINDOW_MONTHS_DEFAULT = 6
MEMBERSHIP_INFRACTION_WINDOW_MONTHS_MAX = 36
# Largest donation on top of the membership (cents): a typo guard, not a policy.
MEMBERSHIP_DONATION_MAX_CENTS = 100_000
PAYMENT_PROVIDER_HELLOASSO = "helloasso"
PAYMENT_PROVIDER_MANUAL = "manual"
PAYMENT_STATE_PENDING = "pending"
PAYMENT_STATE_PAID = "paid"
PAYMENT_STATE_REFUNDED = "refunded"
# How a manual entry was paid (``Payment.method``; HelloAsso's payments have none).
PAYMENT_METHOD_CASH = "cash"
PAYMENT_METHOD_CHEQUE = "cheque"
PAYMENT_METHOD_TRANSFER = "transfer"
PAYMENT_MANUAL_METHODS = (PAYMENT_METHOD_CASH, PAYMENT_METHOD_CHEQUE, PAYMENT_METHOD_TRANSFER)

# Public site content (pages, posts, media, redirects)
CONTENT_STATUS_DRAFT = "draft"
CONTENT_STATUS_PUBLISHED = "published"
CONTENT_STATUSES = (CONTENT_STATUS_DRAFT, CONTENT_STATUS_PUBLISHED)
CONTENT_STATUS_LABELS = {
    CONTENT_STATUS_DRAFT: "Brouillon",
    CONTENT_STATUS_PUBLISHED: "Publié",
}
MEDIA_KIND_IMAGE = "image"
MEDIA_KIND_DOCUMENT = "document"
MEDIA_KINDS = (MEDIA_KIND_IMAGE, MEDIA_KIND_DOCUMENT)
REDIRECT_STATUS_CODES = (301, 302)
CONTENT_KIND_PAGE = "page"
CONTENT_KIND_POST = "post"
CONTENT_SLUG_MAX_LENGTH = 80
# The public site's news list: articles per page.
SITE_POSTS_PER_PAGE = 12
# Templates of the news articles: what stands for the month (in every text), and what is built
# from its games (in the content alone)
POST_TEMPLATE_NAME_MAX_LENGTH = 80
POST_TEMPLATE_WORD_MONTH = "mois"
POST_TEMPLATE_WORD_YEAR = "annee"
POST_TEMPLATE_WORDS = (POST_TEMPLATE_WORD_MONTH, POST_TEMPLATE_WORD_YEAR)
POST_TEMPLATE_BLOCK_GAMES = "parties_du_mois"
POST_TEMPLATE_BLOCK_EVENTS = "evenements"
POST_TEMPLATE_BLOCK_FIGURES = "chiffres_du_mois"
POST_TEMPLATE_BLOCKS = (
    POST_TEMPLATE_BLOCK_GAMES,
    POST_TEMPLATE_BLOCK_EVENTS,
    POST_TEMPLATE_BLOCK_FIGURES,
)
# The monthly news: drafted on the 1st, at this hour in Paris; a few days later at worst, if
# the scheduler was down
MONTHLY_NEWS_HOUR = 9
MONTHLY_NEWS_LAST_DAY = 7
# First path segments the public site already routes: a page slug must not
# shadow them (pages are served at /<slug>/).
SITE_RESERVED_SLUGS = frozenset(
    {
        "actualites",
        "apercu",
        "media",
        "static",
        "healthz",
        "sitemap.xml",
        "robots.txt",
        "adherer",
        "connexion",
    }
)
# Image widths generated for every uploaded image (WebP), largest is the main file.
MEDIA_IMAGE_WIDTHS = (320, 640, 1280, 1920)
MEDIA_IMAGE_MIMES = ("image/jpeg", "image/png", "image/webp", "image/gif", "image/avif")
MEDIA_DOCUMENT_MIMES = ("application/pdf",)

# Game Frequencies
GAME_FREQ_WEEKLY = "weekly"
GAME_FREQ_BI_WEEKLY = "bi-weekly"
GAME_FREQ_MONTHLY = "monthly"
GAME_FREQ_OTHER = "other"
GAME_FREQUENCIES = (
    GAME_FREQ_WEEKLY,
    GAME_FREQ_BI_WEEKLY,
    GAME_FREQ_MONTHLY,
    GAME_FREQ_OTHER,
)

# Experience Levels
GAME_XP_ALL = "all"
GAME_XP_BEGINNERS = "beginners"
GAME_XP_SEASONED = "seasoned"
GAME_XP = (GAME_XP_ALL, GAME_XP_BEGINNERS, GAME_XP_SEASONED)

# Character Creation
GAME_CHAR_WITH_GM = "with_gm"
GAME_CHAR_SELF = "self"
GAME_CHAR_PREGEN = "pregen"
GAME_CHAR_CHOICE = "choice"
GAME_CHAR = (
    GAME_CHAR_WITH_GM,
    GAME_CHAR_SELF,
    GAME_CHAR_PREGEN,
    GAME_CHAR_CHOICE,
)

# Restrictions
RESTRICTION_ALL = "all"
RESTRICTION_16_PLUS = "16+"
RESTRICTION_18_PLUS = "18+"
RESTRICTIONS = (RESTRICTION_ALL, RESTRICTION_16_PLUS, RESTRICTION_18_PLUS)

# Ambiences
AMBIENCE_CHILL = "chill"
AMBIENCE_SERIOUS = "serious"
AMBIENCE_COMIC = "comic"
AMBIENCE_EPIC = "epic"
AMBIENCES = (
    AMBIENCE_CHILL,
    AMBIENCE_SERIOUS,
    AMBIENCE_COMIC,
    AMBIENCE_EPIC,
)

# Event Actions
EVENT_ACTION_CREATE = "create"
EVENT_ACTION_EDIT = "edit"
EVENT_ACTION_DELETE = "delete"
EVENT_ACTION_ARCHIVE = "archive"
EVENT_ACTION_CREATE_SESSION = "create-session"
EVENT_ACTION_EDIT_SESSION = "edit-session"
EVENT_ACTION_DELETE_SESSION = "delete-session"
EVENT_ACTION_REGISTER = "register"
EVENT_ACTION_UNREGISTER = "unregister"
EVENT_ACTION_ALERT = "alert"
EVENT_ACTIONS = (
    EVENT_ACTION_CREATE,
    EVENT_ACTION_EDIT,
    EVENT_ACTION_DELETE,
    EVENT_ACTION_ARCHIVE,
    EVENT_ACTION_CREATE_SESSION,
    EVENT_ACTION_EDIT_SESSION,
    EVENT_ACTION_DELETE_SESSION,
    EVENT_ACTION_REGISTER,
    EVENT_ACTION_UNREGISTER,
    EVENT_ACTION_ALERT,
)

# A paused campaign resumes by itself on its return day, from this hour in Paris (its
# players are mentioned: not at midnight).
PAUSE_END_HOUR = 9

# Discord
DISCORD_API_BASE_URL = "https://discord.com/api/v10"
# The E2E stack's fake Discord (e2e/fake_discord/). Only honored with QM_E2E=1, so a
# stray variable never sends the bot token elsewhere.
E2E_DISCORD_URL = os.environ.get("QM_E2E_DISCORD_URL") if os.environ.get("QM_E2E") == "1" else None
if E2E_DISCORD_URL:
    DISCORD_API_BASE_URL = f"{E2E_DISCORD_URL}/api/v10"
PLAYER_ROLE_PERMISSION = "563362270661696"
GM_ROLE_PERMISSION = "2815265163693120"
# See the channel, write in it and read its history: a 15-17 in the « téléphone rouge ».
HELPLINE_PERMISSION = "68608"
# (connect, read) timeout for every outbound Discord/CDN call, so a stalled
# connection can never pin a gunicorn worker thread forever.
DISCORD_REQUEST_TIMEOUT = (3.05, 10)
# Max pooled connections to discord.com kept alive by the shared requests.Session,
# reused across calls instead of paying a fresh TCP+TLS handshake every time.
DISCORD_POOL_MAXSIZE = 10
# Upper bound (seconds) on how long a 429 response's `retry_after` is honored by
# sleeping the request thread. Discord's global rate limit can return a value well
# above gunicorn's 30 s worker timeout; sleeping that long would kill the worker
# instead of failing the call, so a `retry_after` past this cap raises DiscordAPIError
# rather than blocking.
DISCORD_RATE_LIMIT_MAX_WAIT = 5
# Max consecutive 429s a single Discord._request call will wait out before giving up.
# Its own budget, independent of any real-attempt retry count: rate limiting is
# expected/routine, not a failure, so it must never crowd out (or be miscounted
# against) retries reserved for actual request/response handling.
DISCORD_RATE_LIMIT_MAX_RETRIES = 3

# How precisely a member's last activity (``User.last_seen_at``) is recorded.
USER_ACTIVITY_PRECISION = timedelta(hours=1)

# Discord role limits
# A Discord guild is hard-capped at 250 roles. When the count nears this limit,
# the scheduler auto-enables direct per-player channel permissions for new games
# so that no further roles are consumed. The threshold at which this kicks in is
# admin-configurable (DB-backed); this constant is only its default value.
DISCORD_ROLE_LIMIT = 250
DISCORD_ROLE_AUTO_THRESHOLD_DEFAULT = 230
# How long (seconds) to cache the guild role count shown on the admin settings page.
DISCORD_ROLE_COUNT_CACHE_TIMEOUT = 3600

# Discord channel categories
DISCORD_CATEGORY_CHANNEL_LIMIT = 50  # Discord hard cap: channels per category.
# Fill level at which a fresh category is auto-provisioned (90% of the limit by
# default). Admin-configurable (DB-backed); this constant is only the fallback.
DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT = 45
DISCORD_CHANNEL_TYPE_TEXT = 0  # Discord channel type: GUILD_TEXT.
# Discord JSON error codes (the body's ``code``) of a 404 saying the person is
# gone: not on the server (Unknown Member) or no such account (Unknown User).
# Any other 404 (Unknown Guild: wrong server id, bot removed) says nothing of them.
DISCORD_ERROR_UNKNOWN_MEMBER = 10007
DISCORD_ERROR_UNKNOWN_USER = 10013
DISCORD_CHANNEL_TYPE_CATEGORY = 4  # Discord channel type: GUILD_CATEGORY.
DISCORD_CHANNEL_TYPE_ANNOUNCEMENT = 5  # Discord channel type: GUILD_ANNOUNCEMENT.
DISCORD_CHANNEL_TYPE_FORUM = 15  # Discord channel type: GUILD_FORUM.
# The server's channels and roles, read by the scheduler for the admin pages' pickers: read again
# once older than this, or within a minute of an admin's « Relire » (its flag lives this long).
DISCORD_DIRECTORY_MAX_AGE_MINUTES = 60
DISCORD_DIRECTORY_REFRESH_FLAG_SECONDS = 600
# Pages of 100 archived posts of the moderation forum the same reading keeps, the latest first.
MODERATION_POSTS_ARCHIVED_PAGES = 3

# Category name templates, keyed by game type. ``{n}`` is the per-type sequence number.
CATEGORY_NAME_TEMPLATES = {
    GAME_TYPE_CAMPAIGN: "🎲 CAMPAGNES {n} 📖",
    GAME_TYPE_ONESHOT: "🎲 ONE SHOTS {n} 📖",
}

# Discord hard cap: characters per message (newlines included).
# Games an admin may write to at once (BroadcastDialog.vue has the same number).
GAME_BROADCAST_MAX = 200
DISCORD_MESSAGE_MAX_LENGTH = 2000
# A report goes in an embed (4096) that also says who, where and which game.
ALERT_MESSAGE_MAX_LENGTH = 3500
# What a report from the game page is about (its template), as the admins read it.
ALERT_REASONS = {
    "gm_issue": "Problème avec le MJ",
    "absence": "Absence sans prévenir",
    "lateness": "Retards répétés",
    "behaviour": "Comportement inapproprié",
    "safety": "Limite franchie, malaise",
    "cancelled": "Session annulée ou non tenue",
    "listing": "Annonce trompeuse ou incomplète",
    "other": "Autre",
}

# Discord message components (buttons)
DISCORD_COMPONENT_ACTION_ROW = 1  # Component type: action row (button container).
DISCORD_COMPONENT_BUTTON = 2  # Component type: button.
DISCORD_COMPONENT_TEXT_INPUT = 4  # Component type: text input (modals).
DISCORD_COMPONENT_LABEL = 18  # Component type: label wrapping a modal's input.
DISCORD_COMPONENT_CHECKBOX_GROUP = 22  # Component type: checkboxes (modals).
DISCORD_COMPONENT_STRING_SELECT = 3  # Component type: a list to pick from (messages, modals).
DISCORD_COMPONENT_USER_SELECT = 5  # Component type: a member to pick (messages, modals).
DISCORD_FORUM_TAGS_MAX = 20  # Discord cap: tags a forum offers.
DISCORD_CHECKBOX_GROUP_MAX = 10  # Discord cap: options of a checkbox group.
DISCORD_BUTTON_STYLE_PRIMARY = 1
DISCORD_BUTTON_STYLE_SECONDARY = 2
DISCORD_BUTTON_STYLE_SUCCESS = 3
DISCORD_BUTTON_STYLE_DANGER = 4
DISCORD_BUTTON_STYLE_LINK = 5  # Button style: link (opens a URL, no interaction).
DISCORD_EMBED_DESCRIPTION_MAX = 4096  # Discord cap: characters in an embed's description.
# ``custom_id`` of the button ending a campaign's pause, under its message.
DISCORD_RESUME_BUTTON_ID = "game:resume"
DISCORD_MAX_BUTTONS_PER_ROW = 5  # Discord cap: buttons per action row.
DISCORD_BUTTON_LABEL_MAX = 80  # Discord cap: characters in a button label.
DISCORD_EMBED_LIMIT = 10  # Discord cap: embeds per message.
DISCORD_NAME_MAX = 100  # Discord cap: characters in a role, channel or choice name.
DISCORD_AUTOCOMPLETE_MAX = 25  # Discord cap: choices offered while an option is typed.

# Game channels are named after the slug and player roles are "PJ_<slug>", both
# of which must fit Discord's 100-char name limit. Bound the slug well under that
# to leave room for the "PJ_" prefix and any "-N" uniqueness suffix.
MAX_SLUG_LENGTH = 90

# QuestMaster's own address (the links in Discord messages): Settings.QUESTMASTER_BASE_URL.

# Discord Embed Colors
EMBED_COLOR_BLUE = 0x2196F3
EMBED_COLOR_GREEN = 0x4CB944
EMBED_COLOR_YELLOW = 0xFFCF48
EMBED_COLOR_RED = 0xF34242
EMBED_COLOR_DEFAULT = 0x5865F2

# Badge IDs
BADGE_OS_ID = 1
BADGE_OS_GM_ID = 2
BADGE_CAMPAIGN_ID = 3
BADGE_CAMPAIGN_GM_ID = 4

# Discord
DEFAULT_AVATAR = "/static/img/avatar.webp"
AVATAR_BASE_URL = "https://cdn.discordapp.com/avatars/{}/{}"

# Fallback display name for a User whose Discord profile can no longer be
# resolved (left the server, deleted account, etc.). Never a real, contactable
# person, so it must be excluded from any "who can I ask" recommendation list.
USER_PLACEHOLDER_NAME = "Inconnu"
# The account deleted members' games are attributed to. No Discord id is zero.
FORMER_MEMBER_ID = "0" * 17
FORMER_MEMBER_NAME = "Ancien membre"
# Inactivity purge (core/services/member_purge.py), as the privacy page says.
INACTIVE_MEMBER_RETENTION = timedelta(days=3 * 365 + 1)
# Members deleted per daily run.
MEMBER_PURGE_BATCH = 20
# More due than this is a mistake until an operator says otherwise.
MEMBER_PURGE_ABNORMAL = 50

# Guided-tour hints (the front's first-time suggestions): each one is shown once per account.
# first_visit: the dashboard; first_game: a game page; first_manage: a game page of one's own game;
# first_post: the new-game form, for a GM.
ONBOARDING_HINTS = ("first_visit", "first_game", "first_manage", "first_post")

# Saved searches of the games list (per member): how many, and the longest name and query.
SAVED_SEARCHES_MAX = 20
SAVED_SEARCH_NAME_MAX = 60
SAVED_SEARCH_QUERY_MAX = 500

# A member's availability: time windows per ISO weekday (1 = Monday), Europe/Paris, read on a
# session's start and end. An end at or before the start runs past midnight. At most this many a day.
AVAILABILITY_WINDOWS_PER_DAY = 2

# The most systems, and VTTs, a member's player preferences may list (far above the club's catalogue).
PLAYER_PREFERENCE_IDS_MAX = 200

# The games list's "fits me" criteria (``?fit=``), read from the member's player preferences.
FIT_SYSTEMS = "systems"
FIT_AMBIENCES = "ambiences"
FIT_VTTS = "vtts"
FIT_AVAILABILITY = "availability"
FIT_CRITERIA = (FIT_SYSTEMS, FIT_AMBIENCES, FIT_VTTS, FIT_AVAILABILITY)

# The header's quick search: shortest term, and how many hits of each kind.
QUICK_SEARCH_MIN_LENGTH = 2
QUICK_SEARCH_GAMES = 5
QUICK_SEARCH_OTHERS = 3

# Members' age brackets (core/services/age_bracket.py): the first two are given by whoever
# welcomes a member, an adult may give a finer one.
AGE_BRACKET_MINOR = "15-17"
AGE_BRACKET_ADULT = "18+"
AGE_BRACKET_LABELS = {
    AGE_BRACKET_MINOR: "15-17 ans",
    AGE_BRACKET_ADULT: "18 ans et plus",
    "18-24": "18-24 ans",
    "25-34": "25-34 ans",
    "35-44": "35-44 ans",
    "45+": "45 ans et plus",
}
AGE_BRACKETS_WELCOME = (AGE_BRACKET_MINOR, AGE_BRACKET_ADULT)
AGE_BRACKETS_ADULT = tuple(key for key in AGE_BRACKET_LABELS if key != AGE_BRACKET_MINOR)
# A 15-17 is asked again after this long; the admins' task about it comes as often.
AGE_BRACKET_RECHECK = timedelta(days=365)

# What a member may say of themselves on their profile (core/services/profile_facts.py).
GENDER_LABELS = {
    "woman": "Femme",
    "man": "Homme",
    "non_binary": "Non-binaire",
    "other": "Autre",
}
# Experience of tabletop RPGs: a level rather than years, which would have to be updated.
EXPERIENCE_LABELS = {
    1: "Débutant·e",
    2: "Quelques parties",
    3: "Habitué·e",
    4: "Expérimenté·e",
    5: "Vétéran·e",
}
# An answer (age bracket, gender, experience) given by fewer members is left out of the club
# statistics: it would point at someone.
MEMBER_STATS_MIN = 5

# How members get the GM role (core/services/gm_role.py): from the staff only, by asking
# for it (a task of the admins), or by themselves, at once.
GM_ROLE_GIVEN = "given"
GM_ROLE_REQUEST = "request"
GM_ROLE_SELF_SERVICE = "self_service"
GM_ROLE_MODES = (GM_ROLE_GIVEN, GM_ROLE_REQUEST, GM_ROLE_SELF_SERVICE)

# Member profiles and their kudos (a table-mate's thumbs-up, maybe with a message).
KUDOS_MESSAGE_MAX_LENGTH = 2000
KUDOS_REPORT_MAX_LENGTH = 1000
KUDOS_SORTS = ("date", "game", "member")  # Orders of the received and sent lists.
PROFILE_NETWORK_LINKS = 12  # People drawn on the profile's network graph.
KUDOS_UNSEEN_LIMIT = 20  # Unseen kudos the toasts load at once.

# Gratitude letters: kind words members write each other during a campaign (Christmas,
# Valentine's Day…), delivered all at once when it ends, maybe anonymously.
GRATITUDE_MESSAGE_MAX_LENGTH = 5000
GRATITUDE_INTRO_MAX_LENGTH = 2000
# What a campaign is going through: not open yet, open for writing, closed (the
# admins check the letters), delivered.
GRATITUDE_UPCOMING = "upcoming"
GRATITUDE_OPEN = "open"
GRATITUDE_CLOSED = "closed"
GRATITUDE_DELIVERED = "delivered"
# A letter's moderation: waiting for the admins, approved, rejected.
LETTER_PENDING = "pending"
LETTER_APPROVED = "approved"
LETTER_REJECTED = "rejected"
LETTER_STATUSES = (LETTER_PENDING, LETTER_APPROVED, LETTER_REJECTED)

# Admin todo
TODO_TITLE_MAX_LENGTH = 120
# The longest report fits, with its context.
TODO_BODY_MAX_LENGTH = 4000
TODO_COMMENT_MAX_LENGTH = 500
# A subtask is an option of a checkbox group in a Discord modal: 100 characters at most.
TODO_STEP_MAX_LENGTH = 100
TODO_MAX_STEPS = 20
# What a member whose message became a task is answered once it is done.
TODO_REPLY_MAX_LENGTH = 500
TODO_REPLY_GIF_MAX_LENGTH = 500
# Sent when the admin has set no reply of their own (assets/public/).
TODO_CLUB_GIF = "/static/img/todo-done.gif"
# On a member's message once it is a task (:notepad_spiral:), then while someone has it.
TODO_NOTED_EMOJI = "\U0001f5d2\ufe0f"
TODO_TAKEN_EMOJI = "👀"
# First subtask of each report: the reporter is told by hand.
TODO_REPORT_STEP = "Prévenir la personne que son signalement est pris en compte"
# A finished task is kept this long, then only counted (see ``TodoRecap``).
TODO_RETENTION_DAYS = 365
# Where a task comes from.
TODO_SOURCE_MANUAL = "manual"
TODO_SOURCE_MESSAGE = "message"
TODO_SOURCE_REPORT = "report"
TODO_SOURCE_SYSTEM = "system"
TODO_SOURCE_DEPARTURE = "departure"
TODO_SOURCE_AGE = "age"
TODO_SOURCE_AGE_REQUEST = "age_request"
TODO_SOURCE_GM_ROLE = "gm_role"
TODO_SOURCE_NEWS = "news"
TODO_SOURCES = (
    TODO_SOURCE_MANUAL,
    TODO_SOURCE_MESSAGE,
    TODO_SOURCE_REPORT,
    TODO_SOURCE_SYSTEM,
    TODO_SOURCE_DEPARTURE,
    TODO_SOURCE_AGE,
    TODO_SOURCE_AGE_REQUEST,
    TODO_SOURCE_GM_ROLE,
    TODO_SOURCE_NEWS,
)
# What a task is going through (derived from its assignee and its end).
# What a task template recognises: a member's message, or a report, by what it is about
TODO_ORIGIN_MESSAGE = "message"
TODO_ORIGIN_REPORT_PERSON = "report_person"
TODO_ORIGIN_REPORT_THANKS = "report_thanks"
TODO_ORIGIN_REPORT_OTHER = "report_other"
TODO_ORIGINS = (
    TODO_ORIGIN_MESSAGE,
    TODO_ORIGIN_REPORT_PERSON,
    TODO_ORIGIN_REPORT_THANKS,
    TODO_ORIGIN_REPORT_OTHER,
)
# A template's button: a link whose address may name the task and the person reported
# (Discord takes 80 characters of label, 512 of address)
TODO_BUTTON_TASK = "{tache}"
TODO_BUTTON_PERSON = "{personne}"
TODO_BUTTON_LABEL_MAX_LENGTH = 40
TODO_BUTTON_URL_MAX_LENGTH = 300
# The page that fills itself from the task (``?tache=``) and tells it once the system exists
TODO_SYSTEM_PAGE = "/admin/systems/new"
TODO_TEMPLATE_NAME_MAX_LENGTH = 80
TODO_TEMPLATE_KEYWORD_MAX_LENGTH = 60
TODO_TEMPLATE_MAX_KEYWORDS = 30
# A report has one subtask of its own (TODO_REPORT_STEP)
TODO_TEMPLATE_MAX_STEPS = TODO_MAX_STEPS - 1
# How long a member's message is kept while the admin fills the form (Discord's limit: 15 min)
TODO_QUOTE_CACHE_TIMEOUT = 15 * 60

# Pictures of a member's message kept with a system request, and their preview's width
TODO_MAX_PICTURES = 4
TODO_PICTURE_PREVIEW_WIDTH = 320

TODO_UNASSIGNED = "unassigned"
TODO_TAKEN = "taken"
TODO_DONE = "done"
# The lists of tasks the admin page shows.
TODO_VIEW_OPEN = "open"
TODO_VIEW_MINE = "mine"
TODO_VIEWS = (TODO_VIEW_OPEN, TODO_UNASSIGNED, TODO_VIEW_MINE, TODO_DONE)
# What a task's log records.
TODO_LOG_CREATED = "created"
TODO_LOG_REPORTED = "reported"
TODO_LOG_ALERTED = "alerted"
TODO_LOG_DEPARTED = "departed"
TODO_LOG_RETURNED = "returned"
TODO_LOG_EDITED = "edited"
TODO_LOG_TAKEN = "taken"
TODO_LOG_RELEASED = "released"
TODO_LOG_FINISHED = "finished"
TODO_LOG_REOPENED = "reopened"
TODO_LOG_COMMENTED = "commented"
TODO_LOG_STEP_ADDED = "step_added"
TODO_LOG_STEP_REMOVED = "step_removed"
TODO_LOG_STEP_CHECKED = "step_checked"
TODO_LOG_STEP_UNCHECKED = "step_unchecked"
TODO_LOG_POSTED = "posted"
TODO_LOG_UNPOSTED = "unposted"
# What a project's task waits on (detail: their titles, one a line; None: nothing any more),
# and the task it waited on last, once done.
TODO_LOG_AFTER_SET = "after_set"
TODO_LOG_UNBLOCKED = "unblocked"
TODO_LOG_DUE_SET = "due_set"
TODO_LOG_DUE_REMOVED = "due_removed"
TODO_LOG_REMINDED = "reminded"
TODO_LOG_REPLIED = "replied"
TODO_LOG_SYSTEM_CREATED = "system_created"
TODO_LOG_REPLY_FAILED = "reply_failed"
TODO_LOG_GM_ROLE_GIVEN = "gm_role_given"
TODO_LOG_MODERATION_POST = "moderation_post"
TODO_ACTIONS = (
    TODO_LOG_CREATED,
    TODO_LOG_REPORTED,
    TODO_LOG_ALERTED,
    TODO_LOG_DEPARTED,
    TODO_LOG_RETURNED,
    TODO_LOG_EDITED,
    TODO_LOG_TAKEN,
    TODO_LOG_RELEASED,
    TODO_LOG_FINISHED,
    TODO_LOG_REOPENED,
    TODO_LOG_COMMENTED,
    TODO_LOG_STEP_ADDED,
    TODO_LOG_STEP_REMOVED,
    TODO_LOG_STEP_CHECKED,
    TODO_LOG_STEP_UNCHECKED,
    TODO_LOG_POSTED,
    TODO_LOG_UNPOSTED,
    TODO_LOG_AFTER_SET,
    TODO_LOG_UNBLOCKED,
    TODO_LOG_DUE_SET,
    TODO_LOG_DUE_REMOVED,
    TODO_LOG_REMINDED,
    TODO_LOG_REPLIED,
    TODO_LOG_REPLY_FAILED,
    TODO_LOG_SYSTEM_CREATED,
    TODO_LOG_GM_ROLE_GIVEN,
    TODO_LOG_MODERATION_POST,
)
# Reminders go out once a day, at this hour in Paris: this many days before the deadline,
# then once past it; without a deadline, after this many days with no change, again and again.
TODO_REMINDER_HOUR = 10
TODO_REMINDER_DAYS_BEFORE = 2
TODO_REMINDER_IDLE_DAYS = 7
# Why a reminder went out.
TODO_REMINDER_SOON = "soon"
TODO_REMINDER_LATE = "late"
TODO_REMINDER_IDLE = "idle"

# The admins' projects: one per post of their projects' forum (``PROJECTS_FORUM_ID``).
PROJECT_TITLE_MAX_LENGTH = 100  # A post's title takes 100 characters.
PROJECT_OPENING_MAX_LENGTH = 1800
PROJECT_NOTE_MAX_LENGTH = 500
PROJECT_KIND_MAX_LENGTH = 20  # A forum tag's name takes 20 characters.
# Each type and each status is a tag of the forum, which offers 20 at most.
PROJECT_IDLE_DAYS_DEFAULT = 21
PROJECT_IDLE_DAYS_MAX = 365
# How many days before its deadline a project is recalled in its post (then once the day after
# it passes). Its steps are tasks of the todo, recalled there.
PROJECT_DEADLINE_SOON_DAYS = 2
# The hour, in Paris, the reminders go out until an admin sets another one.
PROJECT_REMINDER_HOUR_DEFAULT = 10
# How many of a post's last messages the idle check reads.
PROJECT_IDLE_READ_LIMIT = 50
# A request for the admins' opinion: a recap, one open at a time per project; a consultation and
# a validation take the four answers below.
PROJECT_RECAP_MAX_LENGTH = 1500
PROJECT_COMMENT_MAX_LENGTH = 500
PROJECT_CONCLUSION_MAX_LENGTH = 500
PROJECT_REQUEST_CONSULTATION = "consultation"
PROJECT_REQUEST_VALIDATION = "validation"
PROJECT_REQUEST_LABELS = {
    PROJECT_REQUEST_CONSULTATION: "Consultation",
    PROJECT_REQUEST_VALIDATION: "Validation",
}
PROJECT_REQUEST_KINDS = tuple(PROJECT_REQUEST_LABELS)
PROJECT_AGREE = "agree"
# Not blocking: a remark, the comment usually saying it.
PROJECT_SUGGESTION = "suggestion"
# « Let's talk about it in the post »: its reason is required, and posted there.
PROJECT_OBJECTION = "objection"
PROJECT_NO_OPINION = "no_opinion"
PROJECT_ANSWER_LABELS = {
    PROJECT_AGREE: "D'accord",
    PROJECT_SUGGESTION: "Suggestion",
    PROJECT_OBJECTION: "Objection",
    PROJECT_NO_OPINION: "Sans avis",
}
PROJECT_ANSWERS = tuple(PROJECT_ANSWER_LABELS)
# A validation is counted with the admins' decisions' rules (``DECISION_*``): D'accord and
# Suggestion are for, Objection against, Sans avis not counted. Its outcome is a decision's.
PROJECT_FOR = (PROJECT_AGREE, PROJECT_SUGGESTION)
PROJECT_AGAINST = (PROJECT_OBJECTION,)
# Where a project stands: the first two are open, the last two closed. A project starts under
# way; « En attente » (paused) is set with its reason by « Mettre en attente », and left by
# « Reprendre »: no reminder meanwhile.
PROJECT_ACTIVE = "active"
PROJECT_PAUSED = "paused"
PROJECT_DONE = "done"
PROJECT_DROPPED = "dropped"
PROJECT_STATUS_LABELS = {
    PROJECT_ACTIVE: "En cours",
    PROJECT_PAUSED: "En attente",
    PROJECT_DONE: "Terminé",
    PROJECT_DROPPED: "Abandonné",
}
PROJECT_STATUSES = tuple(PROJECT_STATUS_LABELS)
PROJECT_OPEN_STATUSES = (PROJECT_ACTIVE, PROJECT_PAUSED)
PROJECT_CLOSED_STATUSES = (PROJECT_DONE, PROJECT_DROPPED)
PROJECT_MAX_KINDS = DISCORD_FORUM_TAGS_MAX - len(PROJECT_STATUSES)
# The lists of the admin page.
PROJECT_VIEW_OPEN = "open"
PROJECT_VIEW_MINE = "mine"
PROJECT_VIEW_CLOSED = "closed"
# The open validations the admin looking has not answered.
PROJECT_VIEW_TO_ANSWER = "to_answer"
# The open projects on hold (« En attente »).
PROJECT_VIEW_WAITING = "waiting"
PROJECT_VIEWS = (
    PROJECT_VIEW_OPEN,
    PROJECT_VIEW_MINE,
    PROJECT_VIEW_TO_ANSWER,
    PROJECT_VIEW_WAITING,
    PROJECT_VIEW_CLOSED,
)
# « Informer »: a piece of news posted in a project's post and kept in its log.
PROJECT_INFO_MAX_LENGTH = 1500
# A project's log.
PROJECT_LOG_CREATED = "created"
PROJECT_LOG_IMPORTED = "imported"
PROJECT_LOG_EDITED = "edited"
PROJECT_LOG_KIND_SET = "kind_set"
PROJECT_LOG_IDLE_SET = "idle_set"
PROJECT_LOG_LEAD_SET = "lead_set"
PROJECT_LOG_LEAD_REMOVED = "lead_removed"
PROJECT_LOG_FINISHED = "finished"
PROJECT_LOG_DROPPED = "dropped"
PROJECT_LOG_REOPENED = "reopened"
PROJECT_LOG_INTERESTED = "interested"
PROJECT_LOG_UNINTERESTED = "uninterested"
# The milestones' lines, from before their steps became tasks of the todo: kept in the logs.
PROJECT_LOG_MILESTONE_ADDED = "milestone_added"
PROJECT_LOG_MILESTONE_CHANGED = "milestone_changed"
PROJECT_LOG_MILESTONE_REMOVED = "milestone_removed"
PROJECT_LOG_MILESTONE_DONE = "milestone_done"
PROJECT_LOG_MILESTONE_UNDONE = "milestone_undone"
PROJECT_LOG_DUE_SET = "due_set"
PROJECT_LOG_DUE_REMOVED = "due_removed"
PROJECT_LOG_TASK_DONE = "task_done"
# By QuestMaster: one of its tasks went past its day, recalled in the admins' channel.
PROJECT_LOG_TASK_LATE = "task_late"
# By QuestMaster: a deadline near or past (a milestone's, before), a post left idle.
PROJECT_LOG_REMINDED_SOON = "reminded_soon"
PROJECT_LOG_REMINDED_LATE = "reminded_late"
PROJECT_LOG_REMINDED_IDLE = "reminded_idle"
PROJECT_LOG_REMINDED_VALIDATION = "reminded_validation"
PROJECT_LOG_VALIDATION_ASKED = "validation_asked"
PROJECT_LOG_VALIDATION_ANSWERED = "validation_answered"
PROJECT_LOG_VALIDATION_CLOSED = "validation_closed"
PROJECT_LOG_VALIDATION_COUNTED = "validation_counted"
PROJECT_LOG_VALIDATION_CONCLUDED = "validation_concluded"
PROJECT_LOG_TASK_ADDED = "task_added"
# Put on hold (its reason), resumed (its message, if any), informed (the news).
PROJECT_LOG_ON_HOLD = "on_hold"
PROJECT_LOG_RESUMED = "resumed"
PROJECT_LOG_INFORMED = "informed"
PROJECT_ACTIONS = (
    PROJECT_LOG_CREATED,
    PROJECT_LOG_IMPORTED,
    PROJECT_LOG_EDITED,
    PROJECT_LOG_KIND_SET,
    PROJECT_LOG_IDLE_SET,
    PROJECT_LOG_LEAD_SET,
    PROJECT_LOG_LEAD_REMOVED,
    PROJECT_LOG_FINISHED,
    PROJECT_LOG_DROPPED,
    PROJECT_LOG_REOPENED,
    PROJECT_LOG_INTERESTED,
    PROJECT_LOG_UNINTERESTED,
    PROJECT_LOG_MILESTONE_ADDED,
    PROJECT_LOG_MILESTONE_CHANGED,
    PROJECT_LOG_MILESTONE_REMOVED,
    PROJECT_LOG_MILESTONE_DONE,
    PROJECT_LOG_MILESTONE_UNDONE,
    PROJECT_LOG_REMINDED_SOON,
    PROJECT_LOG_REMINDED_LATE,
    PROJECT_LOG_REMINDED_IDLE,
    PROJECT_LOG_REMINDED_VALIDATION,
    PROJECT_LOG_VALIDATION_ASKED,
    PROJECT_LOG_VALIDATION_ANSWERED,
    PROJECT_LOG_VALIDATION_CLOSED,
    PROJECT_LOG_VALIDATION_COUNTED,
    PROJECT_LOG_VALIDATION_CONCLUDED,
    PROJECT_LOG_TASK_ADDED,
    PROJECT_LOG_TASK_DONE,
    PROJECT_LOG_TASK_LATE,
    PROJECT_LOG_DUE_SET,
    PROJECT_LOG_DUE_REMOVED,
    PROJECT_LOG_ON_HOLD,
    PROJECT_LOG_RESUMED,
    PROJECT_LOG_INFORMED,
)
# Posted in the members' channel when a campaign's letters are delivered.
GRATITUDE_DELIVERED_TEMPLATE = (
    "{emoji}**{name}** : les lettres sont distribuées ! {letters} pour {members}. "
    "Lisez les vôtres sur votre profil : {url} 💌"
)

# Pagination
GAMES_PER_PAGE = 12  # Default card-grid page size; admin-overridable at runtime.
GAMES_PER_PAGE_MAX = 60  # Upper bound for the admin-configurable card-grid page size.
API_DEFAULT_PAGE = 1
API_DEFAULT_PER_PAGE = 20
API_MAX_PER_PAGE = 100
ADMIN_PAGE_SIZE = 25

# User profile refresh (scheduler, admin-configurable). The refresh job fetches
# each sampled profile from Discord sequentially, so a large batch bursts many
# requests back-to-back and trips Discord's per-route rate limits. Keep it modest.
PROFILE_REFRESH_BATCH_SIZE_DEFAULT = 20  # Active users refreshed per run.
PROFILE_REFRESH_BATCH_SIZE_MAX = 100  # Upper bound for the admin-configurable batch size.

# Dashboard (admin-configurable limits use the *_DEFAULT values as fallbacks).
DASHBOARD_AGENDA_LIMIT_DEFAULT = 10  # Upcoming sessions listed in the agenda.
DASHBOARD_OPEN_LIMIT_DEFAULT = 8  # Latest open announcements shown on the dashboard.
DASHBOARD_LIMIT_MAX = 30  # Upper bound for the admin-configurable dashboard limits.
DASHBOARD_AGENDA_PAST = 3  # Recent past sessions shown before the upcoming ones (context).
DASHBOARD_RYTHME_MONTHS = 12  # Months in the "Année" window (and its "Rythme" chart).
DASHBOARD_TOP_SYSTEMS = 3  # Number of systems listed in each "Top systèmes" ranking.
DASHBOARD_STATS_CACHE_TIMEOUT = 300  # Seconds to cache a user's computed dashboard stats.

# Game sessions
# Upper bound (hours) for a single play session. Guards against date-entry typos
# (e.g. an "end" a day/month/year off) that would otherwise poison play-time stats.
MAX_SESSION_DURATION_HOURS = 24
# How far ahead (hours) of a session's start the scheduler sends a Discord
# reminder in the game channel. GameSession.reminder_sent guards against
# sending it more than once.
SESSION_REMINDER_HORIZON_HOURS = 24

# Global statistics (app-wide /stats page).
STATS_TOP_GLOBAL = 10  # Items listed in each global "Top systèmes / VTTs" ranking.
STATS_CLUB_CACHE_TIMEOUT = 900  # Seconds to cache the club stats of one period.

# Statistics periods (/stats/, dashboard "Mes statistiques", GET /api/v1/stats/?period=).
# A session counts toward a period when its start falls in the window.
STATS_PERIOD_MONTH = "month"  # Current calendar month (Europe/Paris).
STATS_PERIOD_QUARTER = "quarter"  # Current month and the 2 before it.
STATS_PERIOD_YEAR = "year"  # Current month and the 11 before it.
STATS_PERIOD_ALL = "all"  # Everything, no window.
STATS_PERIODS = (STATS_PERIOD_MONTH, STATS_PERIOD_QUARTER, STATS_PERIOD_YEAR, STATS_PERIOD_ALL)
STATS_QUARTER_MONTHS = 3  # Calendar months in the quarter period, the current one included.
STATS_PERIOD_DEFAULT = STATS_PERIOD_ALL
# Years a calendar month may be asked for.
STATS_YEAR_MIN = 1970
STATS_YEAR_MAX = 2999
# The windows of a system page's « Activité au club » table, in column order.
SYSTEM_ACTIVITY_PERIODS = (STATS_PERIOD_QUARTER, STATS_PERIOD_YEAR, STATS_PERIOD_ALL)
STATS_PERIOD_LABELS = {
    STATS_PERIOD_MONTH: "Mois",
    STATS_PERIOD_QUARTER: "3 mois",
    STATS_PERIOD_YEAR: "Année",
    STATS_PERIOD_ALL: "Depuis le début",
}
RESTRICTION_LABELS = {
    RESTRICTION_ALL: "Tout public",
    RESTRICTION_16_PLUS: "16 ans et +",
    RESTRICTION_18_PLUS: "18 ans et +",
}

# Time Formats
DEFAULT_TIMEFORMAT = "%Y-%m-%d %H:%M"

# Error Messages
MSG_ADMIN_ACCESS_REQUIRED = "Admin access required."

# Cache Timeouts (seconds)
CACHE_USER_PROFILE_TIMEOUT = 60 * 60 * 24  # 24 hours
# Up to 6 h added to each profile's TTL, so profiles cached together expire apart.
CACHE_USER_PROFILE_JITTER = 6 * 60 * 60
CACHE_USER_PROFILE_404_TIMEOUT = 60 * 60 * 24 * 7  # 7 days

# Cache-clearing targets (admin settings page + `flask clear-cache`); keys
# match qm.cli.CACHE_TARGETS.
CACHE_TARGET_LABELS = {
    "systems": "Systèmes",
    "vtts": "VTT",
    "club-stats": "Statistiques du club",
    "badges": "Badges",
    "stats": "Statistiques personnelles",
    "discord": "Discord",
    "site": "Site vitrine",
}

# API browser sessions (refresh token in an HttpOnly cookie, see core/services/api_auth.py)
API_REFRESH_TOKEN_LIFETIME = timedelta(days=30)  # idle timeout: each rotation renews it
API_REFRESH_REUSE_GRACE = timedelta(seconds=30)  # repeats allowed, see ApiAuthService
API_REFRESH_TOKEN_RETENTION = timedelta(days=7)  # expired/revoked rows kept this long
API_REFRESH_COOKIE_NAME = "qm_refresh"  # "__Secure-" prefixed when the cookie is Secure
API_REFRESH_COOKIE_PATH = "/api/v1/auth/"
API_LOGIN_STATE_COOKIE_NAME = "qm_login_state"
API_LOGIN_STATE_COOKIE_PATH = "/api/v1/auth/discord/"
API_LOGIN_STATE_MAX_AGE_SECONDS = 600
# Which Discord account a login was refused for, read (and removed) by front/qm/authError.ts.
API_LOGIN_REFUSED_COOKIE_NAME = "qm_login_refused"
API_LOGIN_REFUSED_MAX_AGE_SECONDS = 60

# Upper bounds of a game's seats and of a session's hours (API, form defaults; the
# Vue forms' inputs say the same).
PARTY_SIZE_MAX = 99
SESSION_LENGTH_MAX = 24

# Widest range the public calendar answers (a month grid shows six weeks at most).
CALENDAR_RANGE_MAX_DAYS = 62

# Live game updates (server-sent events, asgi_events.py; published by
# core/services/live_updates.py after a commit). Signals only: {"game": <id>, "rev": <ms>}.
LIVE_EVENTS_CHANNEL = "QuestMaster:live"
LIVE_EVENTS_PATH = "/api/v1/events/"
# A comment on every open stream this often: under the proxies' read timeout, and how
# soon a closed tab's stream is noticed.
LIVE_EVENTS_HEARTBEAT_SECONDS = 20
# Each stream gets its own reconnection delay in this range, so that a restart does not
# bring every tab back at once.
LIVE_EVENTS_RETRY_MS = (3_000, 15_000)
# Open streams per `events` process (one per tab); more are refused (503).
LIVE_EVENTS_MAX_STREAMS = 1_000

# The admins' decisions (/decision): votes, and what they lead to
DECISION_SUBJECT_MAX_LENGTH = 120
DECISION_DETAIL_MAX_LENGTH = 1000
DECISION_LINK_MAX_LENGTH = 300
# The end proposed, the shortest and the longest vote
DECISION_DEFAULT_DAYS = 3
DECISION_MIN_HOURS = 24
DECISION_MAX_DAYS = 30
# Votes for or against under which nothing is decided: the setting's default and its highest
# value (a setting, kept by each decision)
DECISION_MIN_VOTES = 3
DECISION_MIN_VOTES_MAX = 20
# What adopts a decision, among the votes for and against (a setting, kept by each decision)
DECISION_SIMPLE = "simple"
DECISION_TWO_THIRDS = "two_thirds"
DECISION_THREE_QUARTERS = "three_quarters"
DECISION_UNANIMITY = "unanimity"
DECISION_MAJORITIES = (
    DECISION_SIMPLE,
    DECISION_TWO_THIRDS,
    DECISION_THREE_QUARTERS,
    DECISION_UNANIMITY,
)
DECISION_FOR = "for"
DECISION_AGAINST = "against"
DECISION_ABSTAIN = "abstain"
DECISION_CHOICES = (DECISION_FOR, DECISION_AGAINST, DECISION_ABSTAIN)
DECISION_ADOPTED = "adopted"
DECISION_REJECTED = "rejected"
DECISION_NO_QUORUM = "no_quorum"
DECISION_CANCELLED = "cancelled"
DECISION_OUTCOMES = (
    DECISION_ADOPTED,
    DECISION_REJECTED,
    DECISION_NO_QUORUM,
    DECISION_CANCELLED,
)
# Why an admin corrected the votes of a closed decision (required, kept in its history)
DECISION_EDIT_REASON_MAX_LENGTH = 500

# The help centre (/aide/): the club's FAQ (written by the admins) and the user guide (files in
# qm/help/, copied at each deploy by `flask sync-help-guide`).
HELP_SOURCE_FAQ = "faq"
HELP_SOURCE_GUIDE = "guide"
HELP_SOURCE_RULES = "rules"  # The published rules' articles, copied at each publication.
HELP_SOURCES = (HELP_SOURCE_FAQ, HELP_SOURCE_GUIDE, HELP_SOURCE_RULES)
# Who an article is for: it sorts and labels; the admins' guide is read by the admins alone.
HELP_AUDIENCE_ALL = "all"
HELP_AUDIENCE_PLAYER = "player"
HELP_AUDIENCE_GM = "gm"
HELP_AUDIENCE_ADMIN = "admin"
HELP_AUDIENCES = (HELP_AUDIENCE_ALL, HELP_AUDIENCE_PLAYER, HELP_AUDIENCE_GM, HELP_AUDIENCE_ADMIN)
HELP_SLUG_MAX_LENGTH = 80
HELP_TITLE_MAX_LENGTH = 200
HELP_CATEGORY_MAX_LENGTH = 60
# A short answer fits in a Discord embed with nine others (6,000 characters a message).
HELP_SUMMARY_MAX_LENGTH = 500
# The detail fits in one embed's description (4,096).
HELP_BODY_MAX_LENGTH = 4000
HELP_WORDING_MAX_LENGTH = 100
HELP_MAX_WORDINGS = 30
HELP_MAX_RELATED = 6
HELP_LINK_MAX_LENGTH = 200
# The club's synonyms, one group per line, in the settings' table.
HELP_SYNONYMS_MAX_LENGTH = 4000
# Searches: shortest term, results, words of a question read.
HELP_SEARCH_MIN_LENGTH = 2
HELP_SEARCH_MAX_LENGTH = 200
HELP_SEARCH_LIMIT = 10
HELP_SEARCH_MAX_WORDS = 12
QUICK_SEARCH_HELP = 3
# An unanswered search is kept this long since it was last asked.
HELP_UNANSWERED_RETENTION_DAYS = 180
# Slugs the help centre's own pages take (front /aide/…, API /help/…).
HELP_RESERVED_SLUGS = frozenset({"commandes-discord", "search", "visites"})

# The club's rules (R2): two documents of numbered articles, published as versions.
RULES_GENERAL = "general"
RULES_GM = "gm"
RULES_DOCUMENTS = (RULES_GENERAL, RULES_GM)
RULES_NAMES = {RULES_GENERAL: "Règlement du Club JDR", RULES_GM: "Règlement des MJ"}
#: What comes before an article's number: « Article 3 », « Article MJ3 ».
RULES_NUMBERING = {RULES_GENERAL: "Article ", RULES_GM: "Article MJ"}
#: The public pages, on QuestMaster.
RULES_PATHS = {RULES_GENERAL: "/reglement/", RULES_GM: "/reglement/mj/"}
RULE_EMOJI_MAX_LENGTH = 16
RULE_TITLE_MAX_LENGTH = 150
RULE_SUMMARY_MAX_LENGTH = 1000
RULE_BODY_MAX_LENGTH = 4000  # Shown whole in an embed by « Détail ».
RULES_MAX_ARTICLES = 30
# The sanctions table (R6): under an article, the breaches of it, each with its successive
# sanctions (the first time, the second…).
SANCTION_REMINDER = "reminder"
SANCTION_WARNING = "warning"
SANCTION_ROLE = "role"
SANCTION_KICK = "kick"
SANCTION_BAN = "ban"
#: A sanction's levels, the least severe first, and their names.
SANCTION_LEVELS = {
    SANCTION_REMINDER: "Rappel à l'ordre",
    SANCTION_WARNING: "Avertissement",
    SANCTION_ROLE: "Retrait du rôle Joueur·euses",
    SANCTION_KICK: "Kick",
    SANCTION_BAN: "Ban",
}
#: How the table reads, under the rules on Discord and on their pages.
SANCTIONS_SCALE = (
    "Ordre de gravité : rappel à l'ordre < avertissement < 2 avertissements < kick ou ban. "
    "Les avertissements se cumulent, quelle que soit l'infraction."
)
RULE_BREACHES_MAX = 10
RULE_BREACH_LABEL_MAX_LENGTH = 150
RULE_SANCTION_STEPS_MAX = 4
RULE_SANCTION_DETAIL_MAX_LENGTH = 60
RULE_BREACH_ID_LENGTH = 8
