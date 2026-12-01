"""Gratitude campaigns and their letters (members only; admins with ``gratitude.manage``).

A member reads the open and past campaigns, writes, rewrites and withdraws
their letters while one is open, and reads the letters delivered to them on
their profile. The admins set the campaigns up, approve or reject the letters
of a moderated one and may deliver them before the scheduled time. A letter's
report, toast and removal by a moderator are the kudos' endpoints.
"""

from flask import Blueprint, g, jsonify, request

from core.models import GratitudeCampaign, Kudos
from core.permissions import GRATITUDE_MANAGE, MODERATION_MANAGE
from core.services.gratitude import (
    GratitudeService,
    LetterDraft,
    campaign_status,
    letter_status,
)
from core.utils.timezone import now_utc
from qm.api.auth import (
    api_login_required,
    api_permission_required,
    load_current_user,
    not_while_viewing_as,
)
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.profiles import message_html
from qm.api.schemas import (
    gratitude_campaign_schema,
    letter_schema,
    letter_update_schema,
    load_json_body,
)

gratitude_bp = Blueprint("api_gratitude", __name__)

gratitude_service = GratitudeService()


#: Who reads a letter: its writer, its receiver (an anonymous writer hidden) or a moderator.
GIVER, RECEIVER, MODERATOR = "giver", "receiver", "moderator"


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def campaign_ref(campaign: GratitudeCampaign) -> dict:
    """What a letter or a band shows of its campaign (the ``GratitudeCampaignRef`` schema).

    Args:
        campaign: The campaign.

    Returns:
        Its id, name, emoji, colour and closing date.
    """
    return {
        "id": campaign.id,
        "name": campaign.name,
        "emoji": campaign.emoji,
        "color": campaign.color,
        "closes_at": _iso(campaign.closes_at),
    }


def campaign_json(campaign: GratitudeCampaign, *, counts: dict | None = None) -> dict:
    """Serialize a campaign (the ``GratitudeCampaign`` schema).

    Args:
        campaign: The campaign.
        counts: Its letters per moderation status, for the admins (None otherwise).

    Returns:
        Its settings, dates and current ``status``.
    """
    return {
        **campaign_ref(campaign),
        "intro": campaign.intro,
        "opens_at": _iso(campaign.opens_at),
        "delivers_at": _iso(campaign.delivers_at),
        "delivered_at": _iso(campaign.delivered_at),
        "moderated": campaign.moderated,
        "allow_anonymous": campaign.allow_anonymous,
        "max_letters": campaign.max_letters,
        "status": campaign_status(campaign, now_utc()),
        "counts": counts,
    }


def letter_json(letter: Kudos, reader: str) -> dict:
    """Serialize a letter (the ``Letter`` schema).

    Args:
        letter: The letter, its giver, receiver and campaign loaded.
        reader: ``giver``, ``receiver`` (an anonymous writer is hidden: ``giver``
            null) or ``moderator``.

    Returns:
        Its campaign, people, text, anonymity, moderation status, date and report flag.
    """
    hidden = letter.anonymous and reader == RECEIVER
    return {
        "id": letter.id,
        "campaign": campaign_ref(letter.campaign),
        "giver": None if hidden else letter.giver.to_public_dict(),
        "receiver": letter.receiver.to_public_dict(),
        "message": letter.message,
        "message_html": message_html(letter.message),
        "anonymous": letter.anonymous,
        "status": letter_status(letter),
        "created_at": letter.created_at.isoformat(),
        "reported": letter.reported_at is not None and reader != GIVER,
    }


def _can_manage(user) -> bool:
    return user.has_permission(GRATITUDE_MANAGE)


# ------------------------------------------------------------------ campaigns


@gratitude_bp.route("/gratitude/campaigns/", methods=["GET"])
@api_login_required
def list_campaigns():
    """List the campaigns, the latest to open first.

    Members get the open and past ones; ``gratitude.manage`` also the upcoming
    ones, with their letters counted per status.

    Returns:
        JSON array of ``GratitudeCampaign``.
    """
    can_manage = _can_manage(load_current_user())
    campaigns = gratitude_service.listed(can_manage=can_manage)
    return jsonify(
        [
            campaign_json(c, counts=gratitude_service.counts(c.id) if can_manage else None)
            for c in campaigns
        ]
    )


@gratitude_bp.route("/gratitude/campaigns/", methods=["POST"])
@api_permission_required(GRATITUDE_MANAGE)
def create_campaign():
    """Create a campaign (``gratitude.manage``).

    Returns:
        Tuple of (JSON ``GratitudeCampaign``, 201).

    Raises:
        ValidationError: A field is wrong, the name taken (``NAME_TAKEN``), the
            dates out of order (``INVALID_PERIOD``).
    """
    data = load_json_body(gratitude_campaign_schema)
    campaign = gratitude_service.create(data, g.api_user.id)
    return jsonify(campaign_json(campaign, counts=gratitude_service.counts(campaign.id))), 201


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/", methods=["GET"])
@api_login_required
def get_campaign(campaign_id):
    """A campaign's page: its settings, the caller's letters and how many more they may write.

    Args:
        campaign_id: The campaign.

    Returns:
        JSON ``GratitudeCampaignPage``.

    Raises:
        NotFoundError: If it does not exist, or is upcoming and the caller does
            not hold ``gratitude.manage``.
    """
    caller = load_current_user()
    can_manage = _can_manage(caller)
    campaign = gratitude_service.get(campaign_id, can_manage=can_manage)
    counts = gratitude_service.counts(campaign.id) if can_manage else None
    return jsonify(
        {
            **campaign_json(campaign, counts=counts),
            "my_letters": [
                letter_json(letter, GIVER)
                for letter in gratitude_service.written(campaign.id, caller.id)
            ],
            "remaining": gratitude_service.remaining(campaign, caller.id),
        }
    )


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/", methods=["PATCH"])
@api_permission_required(GRATITUDE_MANAGE)
def update_campaign(campaign_id):
    """Change a campaign (``gratitude.manage``).

    Args:
        campaign_id: The campaign.

    Returns:
        JSON ``GratitudeCampaign``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: A field is wrong, the name taken, the dates out of
            order, or the moderation changed once delivered (``CAMPAIGN_DELIVERED``).
    """
    data = load_json_body(gratitude_campaign_schema, partial=True)
    campaign = gratitude_service.update(campaign_id, data, g.api_user.id)
    return jsonify(campaign_json(campaign, counts=gratitude_service.counts(campaign.id)))


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/", methods=["DELETE"])
@api_permission_required(GRATITUDE_MANAGE)
def delete_campaign(campaign_id):
    """Delete a campaign without letters (``gratitude.manage``).

    Args:
        campaign_id: The campaign.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If it does not exist.
        ResourceInUseError: If letters were written in it.
    """
    gratitude_service.delete(campaign_id, g.api_user.id)
    return "", 204


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/deliver/", methods=["POST"])
@api_permission_required(GRATITUDE_MANAGE)
def deliver_campaign(campaign_id):
    """Deliver a campaign's letters now, writing closed (``gratitude.manage``).

    Args:
        campaign_id: The campaign.

    Returns:
        JSON ``GratitudeCampaign``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: Writing still open or already delivered (``CAMPAIGN_NOT_CLOSED``).
    """
    campaign = gratitude_service.deliver(campaign_id, g.api_user.id)
    return jsonify(campaign_json(campaign, counts=gratitude_service.counts(campaign.id)))


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/approve-pending/", methods=["POST"])
@api_permission_required(GRATITUDE_MANAGE)
def approve_pending_letters(campaign_id):
    """Approve every letter of a campaign still waiting (``gratitude.manage``).

    Args:
        campaign_id: The campaign.

    Returns:
        JSON ``{"approved": int}``.

    Raises:
        NotFoundError: If it does not exist.
    """
    return jsonify({"approved": gratitude_service.approve_pending(campaign_id, g.api_user.id)})


# -------------------------------------------------------------------- letters


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/letters/", methods=["GET"])
@api_permission_required(GRATITUDE_MANAGE)
def list_campaign_letters(campaign_id):
    """A campaign's letters, the oldest first, their writers named (``gratitude.manage``).

    Query parameters:
        status: ``pending``, ``approved`` or ``rejected`` (default: all).
        page: Page number (default: 1).
        per_page: Items per page (default: 20, max: 100).

    Args:
        campaign_id: The campaign.

    Returns:
        Paginated list of ``Letter``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: If the status is unknown (``INVALID_STATUS``).
    """
    page, per_page = parse_pagination_args()
    result = gratitude_service.letters_of(
        campaign_id, request.args.get("status") or None, page, per_page
    )
    items = [letter_json(letter, MODERATOR) for letter in result.items]
    return paginated_response(items, result.total, page, per_page)


@gratitude_bp.route("/gratitude/campaigns/<int:campaign_id>/letters/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def write_letter(campaign_id):
    """Write a member a letter in an open campaign.

    Body: ``{"receiver_id": ..., "message": ..., "anonymous"?: false}``.

    Args:
        campaign_id: The campaign.

    Returns:
        Tuple of (JSON ``Letter``, 201).

    Raises:
        NotFoundError: If the campaign or the member does not exist.
        ValidationError: Campaign not open (``CAMPAIGN_NOT_OPEN``), oneself or a
            former member (``INVALID_RECEIVER``), anonymity not allowed
            (``ANONYMOUS_NOT_ALLOWED``), the limit reached (``LETTER_LIMIT_REACHED``),
            the text empty (``MESSAGE_REQUIRED``) or too long (``MESSAGE_TOO_LONG``).
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
        DuplicateLetterError: Already wrote to them (``LETTER_ALREADY_WRITTEN``).
        RateLimitedError: Too many letters in a short time.
    """
    data = load_json_body(letter_schema)
    draft = LetterDraft(data["receiver_id"], data["message"], data["anonymous"])
    letter = gratitude_service.write(campaign_id, g.current_user["sub"], draft)
    return jsonify(letter_json(letter, GIVER)), 201


@gratitude_bp.route("/gratitude/letters/<int:letter_id>/", methods=["PATCH"])
@api_login_required
@not_while_viewing_as
def rewrite_letter(letter_id):
    """Rewrite a letter one wrote while its campaign is open (moderated again).

    Body: ``{"message": ..., "anonymous"?: false}``.

    Args:
        letter_id: The letter.

    Returns:
        JSON ``Letter``.

    Raises:
        NotFoundError: If it does not exist or is someone else's.
        ValidationError: Campaign not open, anonymity not allowed, the text empty or too long.
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
        RateLimitedError: Too many letters in a short time.
    """
    data = load_json_body(letter_update_schema)
    letter = gratitude_service.rewrite(
        letter_id, g.current_user["sub"], data["message"], data["anonymous"]
    )
    return jsonify(letter_json(letter, GIVER))


@gratitude_bp.route("/gratitude/letters/<int:letter_id>/", methods=["DELETE"])
@api_login_required
@not_while_viewing_as
def withdraw_letter(letter_id):
    """Withdraw a letter one wrote.

    Args:
        letter_id: The letter.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If it does not exist or is someone else's.
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
    """
    gratitude_service.withdraw(letter_id, g.current_user["sub"])
    return "", 204


def _moderate(letter_id: int, *, approve: bool):
    letter = gratitude_service.moderate(letter_id, g.api_user.id, approve=approve)
    return jsonify(letter_json(letter, MODERATOR))


@gratitude_bp.route("/gratitude/letters/<int:letter_id>/approve/", methods=["POST"])
@api_permission_required(GRATITUDE_MANAGE)
def approve_letter(letter_id):
    """Approve a letter of a moderated campaign (``gratitude.manage``).

    Args:
        letter_id: The letter.

    Returns:
        JSON ``Letter``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: If its campaign is not moderated (``NOT_MODERATED``).
    """
    return _moderate(letter_id, approve=True)


@gratitude_bp.route("/gratitude/letters/<int:letter_id>/reject/", methods=["POST"])
@api_permission_required(GRATITUDE_MANAGE)
def reject_letter(letter_id):
    """Reject a letter of a moderated campaign: it is not delivered (``gratitude.manage``).

    Args:
        letter_id: The letter.

    Returns:
        JSON ``Letter``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: If its campaign is not moderated (``NOT_MODERATED``).
    """
    return _moderate(letter_id, approve=False)


@gratitude_bp.route("/users/<user_id>/gratitude/", methods=["GET"])
@api_login_required
def list_received_letters(user_id):
    """The letters delivered to a member: the member themselves, or a moderator.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON array of ``Letter``, the latest campaign first (an anonymous
        writer hidden from the member, named to a moderator).

    Raises:
        NotFoundError: If the member does not exist.
        UnauthorizedError: If the caller is someone else (``KUDOS_PRIVATE``).
    """
    caller = load_current_user()
    letters = gratitude_service.received(
        user_id, caller.id, caller.has_permission(MODERATION_MANAGE)
    )
    reader = RECEIVER if caller.id == user_id else MODERATOR
    return jsonify([letter_json(letter, reader) for letter in letters])
