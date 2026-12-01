"""Membership endpoints: joining (the member), the HelloAsso webhook, tiers and lists (admins).

Thin controllers over ``MembershipService``, which owns the eligibility rules and
never trusts what HelloAsso sends: the webhook only says which checkout to re-read.
"""

import csv
import io

from flask import Blueprint, Response, g, jsonify, request

from config.constants import MEMBERSHIP_DONATION_MAX_CENTS, MEMBERSHIP_STATUSES
from core.exceptions import UnauthorizedError
from core.models import Membership, MembershipTier
from core.services.membership import (
    CheckoutChoices,
    ManualMembership,
    MemberIdentity,
    MembershipExportRow,
    MembershipService,
    current_season,
    payment_method,
)
from core.utils.timezone import to_local
from core.web.markdown import render_markdown
from qm.api.auth import api_login_required, api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import (
    load_json_body,
    manual_membership_schema,
    membership_checkout_schema,
    membership_tier_schema,
    membership_update_schema,
)

memberships_bp = Blueprint("api_memberships", __name__)

membership_service = MembershipService()

_VIEW = "membership.view"
_MANAGE = "membership.manage"


def _tier_dict(tier: MembershipTier | None) -> dict | None:
    """Serialise a tier (the ``MembershipTier`` schema)."""
    if tier is None:
        return None
    return {
        "id": tier.id,
        "season": tier.season,
        "label": tier.label,
        "price_cents": tier.price_cents,
        "description": tier.description,
        "description_html": str(render_markdown(tier.description)) if tier.description else None,
        "rules_url": tier.rules_url,
        "is_active": tier.is_active,
        "has_discord_role": bool(tier.discord_role_id),
    }


def _own_membership_dict(membership: Membership | None) -> dict | None:
    """Serialise the member's own membership (``OwnMembership``)."""
    if membership is None:
        return None
    return {
        "id": membership.id,
        "season": membership.season,
        "status": membership.status,
        "first_name": membership.first_name,
        "last_name": membership.last_name,
        "email": membership.email,
        "activated_at": membership.activated_at.isoformat() if membership.activated_at else None,
        "expires_on": membership.expires_on.isoformat() if membership.expires_on else None,
    }


def _admin_membership_dict(membership: Membership) -> dict:
    """Serialise a membership for the admins (``AdminMembership``)."""
    return {
        **_own_membership_dict(membership),
        "user": membership.user.to_public_dict() if membership.user else None,
        "tier": _tier_dict(membership.tier),
        "payment_method": payment_method(membership),
        "created_at": membership.created_at.isoformat(),
    }


def _ensure_not_viewing_as() -> None:
    """Refuse a payment in an admin's view-as session: it would be the member's."""
    if g.current_user.get("act"):
        raise UnauthorizedError(
            "Not available while viewing as a member.", action="membership_checkout"
        )


@memberships_bp.route("/memberships/me/", methods=["GET"])
@api_login_required
def get_own_membership():
    """Return the caller's view of the season to join (this year's, or next year's once open).

    Returns:
        JSON ``MembershipOverview``: ``season``, the open ``tier`` (null when joining
        is closed), the caller's ``membership`` (null if none), ``reasons`` they
        may not join (``NO_BADGE``, ``RECENT_INFRACTION``) and the ``donation_max_cents``;
        the tier's ``rules_url`` links the internal rules to accept.
    """
    overview = membership_service.get_overview(g.current_user["sub"])
    return jsonify(
        {
            "season": overview.season,
            "tier": _tier_dict(overview.tier),
            "membership": _own_membership_dict(overview.membership),
            "reasons": overview.reasons,
            "donation_max_cents": MEMBERSHIP_DONATION_MAX_CENTS,
        }
    )


@memberships_bp.route("/memberships/me/checkout/", methods=["POST"])
@api_login_required
def start_checkout():
    """Open a HelloAsso checkout for the caller.

    Body: ``first_name``, ``last_name``, ``email``, ``accepts_rules`` (must be true)
    and an optional ``donation_cents``.

    Returns:
        JSON ``{"redirect_url": str}``: HelloAsso's payment page.
    """
    _ensure_not_viewing_as()
    body = load_json_body(membership_checkout_schema)
    choices = CheckoutChoices(
        accepts_rules=body.pop("accepts_rules", False),
        donation_cents=body.pop("donation_cents", 0),
    )
    url = membership_service.start_checkout(g.current_user["sub"], MemberIdentity(**body), choices)
    return jsonify({"redirect_url": url})


@memberships_bp.route("/memberships/me/checkout/<int:intent_id>/confirm/", methods=["POST"])
@api_login_required
def confirm_checkout(intent_id: int):
    """Re-read the caller's checkout from HelloAsso (the return page; not authoritative itself).

    Args:
        intent_id: The ``checkoutIntentId`` HelloAsso put in the return URL.

    Returns:
        JSON ``OwnMembership``; 404 when the checkout is not the caller's.
    """
    membership = membership_service.confirm_own_checkout(g.current_user["sub"], intent_id)
    if membership is None:
        return jsonify({"error": "Checkout not found", "code": "NOT_FOUND"}), 404
    return jsonify(_own_membership_dict(membership))


@memberships_bp.route("/webhooks/helloasso/", methods=["POST"])
def helloasso_webhook():
    """HelloAsso's notification: re-read the checkout it names, whatever it claims.

    Returns:
        ``{"ok": true}`` (200), also for a call about nothing of ours; 502 when
        HelloAsso cannot be read back, so it calls again; 429 when the address
        calls too often.
    """
    payload = request.get_json(silent=True)
    membership_service.handle_notification(
        payload if isinstance(payload, dict) else {}, request.remote_addr
    )
    return jsonify({"ok": True})


@memberships_bp.route("/membership-tiers/", methods=["GET"])
@api_permission_required(_VIEW)
def list_tiers():
    """List every season's tiers, newest first.

    Returns:
        JSON list of ``MembershipTier``.
    """
    return jsonify([_tier_dict(tier) for tier in membership_service.list_tiers()])


@memberships_bp.route("/membership-tiers/", methods=["POST"])
@api_permission_required(_MANAGE)
def create_tier():
    """Open a season's tier; the bot then creates its « Adhérent·es <season> » role.

    Returns:
        JSON ``MembershipTier`` (201).
    """
    body = load_json_body(membership_tier_schema)
    tier = membership_service.create_tier(body["season"], body["price_cents"], body.get("label"))
    extra = {key: body[key] for key in ("description", "rules_url", "is_active") if key in body}
    if extra.get("description") or extra.get("rules_url") or extra.get("is_active") is False:
        tier = membership_service.update_tier(tier.id, extra)
    return jsonify(_tier_dict(tier)), 201


@memberships_bp.route("/membership-tiers/<int:tier_id>/", methods=["PATCH"])
@api_permission_required(_MANAGE)
def update_tier(tier_id: int):
    """Change a tier's price, label, text or rules link, or open / close it.

    Args:
        tier_id: Tier id.

    Returns:
        JSON ``MembershipTier``.
    """
    body = load_json_body(membership_tier_schema, partial=True)
    body.pop("season", None)  # a tier never changes season
    return jsonify(_tier_dict(membership_service.update_tier(tier_id, body)))


@memberships_bp.route("/memberships/", methods=["GET"])
@api_permission_required(_VIEW)
def list_memberships():
    """List a season's memberships by last name, paginated.

    Query parameters:
        season: Calendar year (the current season by default).
        status: Keep one status.
        page, per_page: Pagination.

    Returns:
        Paginated JSON envelope of ``AdminMembership``, with the ``season``.
    """
    page, per_page = parse_pagination_args()
    season = request.args.get("season", type=int) or current_season()
    status = request.args.get("status")
    if status not in MEMBERSHIP_STATUSES:
        status = None
    pagination = membership_service.list_season(season, status, page, per_page)
    return paginated_response(
        [_admin_membership_dict(m) for m in pagination.items],
        pagination.total,
        page,
        per_page,
        season=season,
    )


@memberships_bp.route("/memberships/", methods=["POST"])
@api_permission_required(_MANAGE)
def add_membership():
    """Record a membership paid outside HelloAsso (cash, cheque, transfer): active at once.

    Returns:
        JSON ``AdminMembership`` (201).
    """
    body = load_json_body(manual_membership_schema)
    entry = ManualMembership(
        season=body["season"],
        identity=MemberIdentity(body["first_name"], body["last_name"], body["email"]),
        amount_cents=body["amount_cents"],
        method=body["method"],
        donation_cents=body["donation_cents"],
        user_id=body["user_id"] or None,
    )
    membership = membership_service.add_member(entry, g.current_user["sub"])
    return jsonify(_admin_membership_dict(membership)), 201


@memberships_bp.route("/memberships/<int:membership_id>/", methods=["PATCH"])
@api_permission_required(_MANAGE)
def update_membership(membership_id: int):
    """Correct a membership's identity or change its status (the role follows).

    Args:
        membership_id: Membership id.

    Returns:
        JSON ``AdminMembership``.
    """
    body = load_json_body(membership_update_schema, partial=True)
    membership = membership_service.update_member(membership_id, body, g.current_user["sub"])
    return jsonify(_admin_membership_dict(membership))


#: The export's status column, in the bureau's words.
_EXPORT_STATUS = {
    "pending": "Paiement en attente",
    "active": "Active",
    "expired": "Expirée",
    "cancelled": "Annulée",
    "refunded": "Remboursée",
}
#: The export's payment column.
_EXPORT_METHOD = {
    "helloasso": "HelloAsso",
    "cash": "Espèces",
    "cheque": "Chèque",
    "transfer": "Virement",
}
_EXPORT_HEADER = (
    "Nom",
    "Prénom",
    "E-mail",
    "Nom Discord",
    "ID Discord",
    "Saison",
    "Statut",
    "Adhésion le",
    "Paiement",
    "Montant payé (€)",
    "Dont don (€)",
)


def _euros(cents: int) -> str:
    """Format cents as French euros for a spreadsheet (« 15,00 »)."""
    return f"{cents / 100:.2f}".replace(".", ",")


#: What makes a spreadsheet read a cell as a formula.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _cell(text: str) -> str:
    """A member-typed value, never read as a formula by a spreadsheet (CSV injection)."""
    return f"'{text}" if text[:1] in _FORMULA_STARTS else text


def _export_line(row: MembershipExportRow) -> list[str]:
    """One CSV line of the export."""
    activated = to_local(row.activated_at).strftime("%d/%m/%Y") if row.activated_at else ""
    return [
        _cell(row.last_name),
        _cell(row.first_name),
        _cell(row.email),
        _cell(row.discord_name),
        row.discord_id,
        str(row.season),
        _EXPORT_STATUS.get(row.status, row.status),
        activated,
        _EXPORT_METHOD.get(row.method or "", ""),
        _euros(row.paid_cents),
        _euros(row.donation_cents),
    ]


@memberships_bp.route("/memberships/export/", methods=["GET"])
@api_permission_required(_VIEW)
def export_memberships():
    """Export a season's memberships as CSV (``;``-separated, UTF-8 with BOM, for Excel).

    Query parameters:
        season: Calendar year (the current season by default).
        status: Keep one status (all by default).

    Returns:
        The CSV file, as an attachment named ``adherents-<season>.csv``.
    """
    season = request.args.get("season", type=int) or current_season()
    status = request.args.get("status")
    if status not in MEMBERSHIP_STATUSES:
        status = None
    rows = membership_service.export_season(season, status, g.current_user["sub"])
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(_EXPORT_HEADER)
    writer.writerows(_export_line(row) for row in rows)
    return Response(
        "\ufeff" + buffer.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="adherents-{season}.csv"',
            "Cache-Control": "no-store",
        },
    )
