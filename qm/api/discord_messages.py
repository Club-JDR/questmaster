"""Admin-composed Discord messages and their target channels (``discord.send``).

Thin controllers over ``DiscordMessageService`` (send/edit/delete call Discord
inline: person-composed messages, not state sync, so no outbox) and the
postable-channel list kept by ``SettingsService``.
"""

from flask import Blueprint, g, jsonify

from core.models import DiscordMessage
from core.permissions import DISCORD_SEND
from core.repositories.discord_message import MESSAGE_PARTS
from core.repositories.list_filters import DiscordMessageFilters
from core.services.discord_message import DiscordMessageService
from core.services.setting import SettingsService
from qm.api.auth import api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.query_args import choices_arg, search_arg, text_arg
from qm.api.schemas import discord_message_schema, load_json_body, post_channel_schema

discord_messages_bp = Blueprint("api_discord_messages", __name__, url_prefix="/discord")

discord_message_service = DiscordMessageService()
settings_service = SettingsService()


def _message_dict(message: DiscordMessage) -> dict:
    """Serialise a stored message (the ``DiscordMessage`` schema).

    Args:
        message: DiscordMessage instance.

    Returns:
        The message, with empty lists for no embeds/buttons.
    """
    return {
        "id": message.id,
        "discord_msg_id": message.discord_msg_id,
        "channel_id": message.channel_id,
        "channel_label": message.channel_label,
        "content": message.content,
        "embeds": message.embed_list,
        "buttons": message.buttons or [],
        "sent_at": message.sent_at.isoformat() if message.sent_at else None,
    }


def _message_fields(body: dict) -> dict:
    return {key: body[key] for key in ("content", "embeds", "buttons")}


@discord_messages_bp.route("/messages/", methods=["GET"])
@api_permission_required(DISCORD_SEND)
def list_messages():
    """List the messages sent from the admin, newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the content and embed titles.
        channel_id: Keep the messages of this channel.
        with, without: One or more parts (``content``, ``embeds``, ``buttons``) the
            messages have / lack, each of them.

    Returns:
        Paginated JSON envelope of messages.

    Raises:
        ValidationError: If a part is unknown.
    """
    page, per_page = parse_pagination_args()
    filters = DiscordMessageFilters(
        search=search_arg(),
        channel_id=text_arg("channel_id"),
        with_parts=choices_arg("with", MESSAGE_PARTS),
        without_parts=choices_arg("without", MESSAGE_PARTS),
    )
    pagination = discord_message_service.list_paginated(
        page=page, per_page=per_page, filters=filters
    )
    return paginated_response(
        [_message_dict(m) for m in pagination.items], pagination.total, page, per_page
    )


@discord_messages_bp.route("/messages/", methods=["POST"])
@api_permission_required(DISCORD_SEND)
def send_message():
    """Send a message to a configured channel, then record it.

    Returns:
        Tuple of (JSON message, 201).

    Raises:
        ValidationError: If the body is invalid, the channel is not configured or
            the message has neither content nor an embed.
        DiscordAPIError: If Discord refuses the message (502, nothing recorded).
    """
    body = load_json_body(discord_message_schema)
    message = discord_message_service.send(body["channel_id"], _message_fields(body))
    return jsonify(_message_dict(message)), 201


@discord_messages_bp.route("/messages/<int:message_id>/", methods=["GET"])
@api_permission_required(DISCORD_SEND)
def get_message(message_id):
    """Get one recorded message.

    Args:
        message_id: DiscordMessage ID.

    Returns:
        JSON message.

    Raises:
        NotFoundError: If the message does not exist.
    """
    return jsonify(_message_dict(discord_message_service.get_by_id(message_id)))


@discord_messages_bp.route("/messages/<int:message_id>/", methods=["PUT"])
@api_permission_required(DISCORD_SEND)
def edit_message(message_id):
    """Replace a sent message (another channel re-sends it there and deletes the old one).

    Args:
        message_id: DiscordMessage ID.

    Returns:
        JSON updated message.

    Raises:
        NotFoundError: If the message does not exist.
        ValidationError: If the body is invalid (same rules as sending).
        DiscordAPIError: If Discord refuses the edit (502, nothing updated).
    """
    body = load_json_body(discord_message_schema)
    message = discord_message_service.edit(message_id, body["channel_id"], _message_fields(body))
    return jsonify(_message_dict(message))


@discord_messages_bp.route("/messages/<int:message_id>/", methods=["DELETE"])
@api_permission_required(DISCORD_SEND)
def delete_message(message_id):
    """Delete a message on Discord (best effort) and its record.

    Args:
        message_id: DiscordMessage ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the message does not exist.
    """
    discord_message_service.delete(message_id)
    return "", 204


@discord_messages_bp.route("/channels/", methods=["GET"])
@api_permission_required(DISCORD_SEND)
def list_channels():
    """List the channels messages may be sent to.

    Returns:
        JSON array of ``{"label", "channel_id"}``.
    """
    return jsonify(settings_service.get_post_channels())


@discord_messages_bp.route("/channels/", methods=["POST"])
@api_permission_required(DISCORD_SEND)
def add_channel():
    """Add a channel messages may be sent to.

    Returns:
        Tuple of (JSON channel list, 201).

    Raises:
        ValidationError: If the body is invalid or the channel is already listed.
    """
    body = load_json_body(post_channel_schema)
    settings_service.add_post_channel(
        label=body.get("label") or "", channel_id=body["channel_id"], updated_by_id=g.api_user.id
    )
    return jsonify(settings_service.get_post_channels()), 201


@discord_messages_bp.route("/channels/<channel_id>/", methods=["DELETE"])
@api_permission_required(DISCORD_SEND)
def remove_channel(channel_id):
    """Remove a channel from the list (messages already sent there are kept).

    Args:
        channel_id: Discord channel ID.

    Returns:
        Empty 204 response.
    """
    settings_service.remove_post_channel(channel_id, updated_by_id=g.api_user.id)
    return "", 204
