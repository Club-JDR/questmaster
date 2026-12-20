"""A fake Discord REST API for the E2E stack: no dependency, all state in memory.

It answers what the app calls (``core/client/``) the way Discord does, refusals included
(unknown channel, role, member or message, missing bot token), keeps the resulting server
(roles, channels, messages, pins) and a journal of the bot's requests, so a scenario can
assert both. ``e2e/discord.ts`` reads them through ``/__fake__/``, which Discord has not:

- ``POST /__fake__/reset``: replace the server's members, channels and roles, forget the rest;
- ``GET /__fake__/state``: roles, channels, members, messages, slash commands' follow-ups,
  and the journal;
- ``PUT``/``DELETE /__fake__/members/<id>/roles/<role>``: change a member's roles without
  the bot (a moderator's hand on Discord);
- ``POST /__fake__/messages``: ``{channel_id, content, author}``, a message a member wrote;
- ``POST /__fake__/failures``: ``{method, path, status, times}``, the next ``times``
  requests whose path matches the regular expression ``path`` get ``status``.
"""

import base64
import json
import re
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

PORT = 8200
PREFIX = "/api/v10"
CATEGORY = 4
TEXT = 0
MEMBER_OVERWRITE = 1
BOT_ID = "200000000000000000"

Answer = tuple[int, object]


class FakeError(Exception):
    """A Discord refusal."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class FakeDiscord:
    """The server's state and the actions changing it."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        # Never an id of a former run: the database may outlive this process.
        self.next_id = time.time_ns() // 10
        self.reset({})

    def reset(self, world: dict) -> None:
        """Start over from ``{"members": [...], "channels": [...], "roles": [...]}``."""
        self.roles = {r["id"]: dict(r) for r in world.get("roles", [])}
        self.channels = {c["id"]: self._channel(c) for c in world.get("channels", [])}
        self.members = {m["id"]: dict(m) for m in world.get("members", [])}
        self.messages: dict[str, dict] = {}
        self.journal: list[dict] = []
        self.failures: list[dict] = []
        self.followups: list[dict] = []

    @staticmethod
    def _channel(data: dict) -> dict:
        return {"parent_id": None, "permission_overwrites": [], **data}

    def new_id(self) -> str:
        self.next_id += 1
        return str(self.next_id)

    @staticmethod
    def get(rows: dict[str, dict], key: str, kind: str) -> dict:
        if key not in rows:
            raise FakeError(404, f"Unknown {kind}")
        return rows[key]

    def failure(self, method: str, path: str) -> int | None:
        """Status of the failure queued for this request, if any."""
        for queued in self.failures:
            asked = queued["times"] > 0 and queued["method"] == method
            if asked and re.search(queued["path"], path):
                queued["times"] -= 1
                return queued["status"]
        return None

    # -- Members and roles ----------------------------------------------------

    def get_member(self, _body: dict, _guild: str, user: str) -> Answer:
        member = self.get(self.members, user, "Member")
        return 200, {
            "user": {"id": user, "username": member["username"], "avatar": None},
            "nick": member["name"],
            "roles": member["roles"],
        }

    def set_member_role(self, _body: dict, _guild: str, user: str, role: str) -> Answer:
        member = self.get(self.members, user, "Member")
        self.get(self.roles, role, "Role")
        if role not in member["roles"]:
            member["roles"].append(role)
        return 204, None

    def unset_member_role(self, _body: dict, _guild: str, user: str, role: str) -> Answer:
        member = self.get(self.members, user, "Member")
        self.get(self.roles, role, "Role")
        member["roles"] = [r for r in member["roles"] if r != role]
        return 204, None

    def list_roles(self, _body: dict, _guild: str) -> Answer:
        return 200, list(self.roles.values())

    def create_role(self, body: dict, _guild: str) -> Answer:
        role = {"id": self.new_id(), **body}
        self.roles[role["id"]] = role
        return 200, role

    def edit_role(self, body: dict, _guild: str, role: str) -> Answer:
        self.get(self.roles, role, "Role").update(body)
        return 200, self.roles[role]

    def delete_role(self, _body: dict, _guild: str, role: str) -> Answer:
        self.get(self.roles, role, "Role")
        del self.roles[role]
        for member in self.members.values():
            member["roles"] = [r for r in member["roles"] if r != role]
        return 204, None

    def role_counts(self, _body: dict, _guild: str) -> Answer:
        held = [r for m in self.members.values() for r in m["roles"]]
        return 200, {role: held.count(role) for role in self.roles}

    # -- Channels -------------------------------------------------------------

    def list_channels(self, _body: dict, _guild: str) -> Answer:
        return 200, list(self.channels.values())

    def create_channel(self, body: dict, guild: str) -> Answer:
        if body.get("parent_id"):
            self._check_category(body["parent_id"])
        for overwrite in body.get("permission_overwrites", []):
            self._check_overwrite(guild, overwrite["id"], overwrite["type"])
        channel = self._channel({"id": self.new_id(), **body})
        self.channels[channel["id"]] = channel
        return 201, channel

    def _check_category(self, parent: str) -> None:
        if self.get(self.channels, parent, "Channel")["type"] != CATEGORY:
            raise FakeError(400, "Invalid Form Body: parent_id is not a category")

    def _check_overwrite(self, guild: str, target: str, kind: int) -> None:
        if kind == MEMBER_OVERWRITE:
            self.get(self.members, target, "Member")
        elif target != guild:
            self.get(self.roles, target, "Role")

    def get_channel(self, _body: dict, channel: str) -> Answer:
        return 200, self.get(self.channels, channel, "Channel")

    def edit_channel(self, body: dict, channel: str) -> Answer:
        row = self.get(self.channels, channel, "Channel")
        if body.get("parent_id"):
            self._check_category(body["parent_id"])
        row.update(body)
        return 200, row

    def delete_channel(self, _body: dict, channel: str) -> Answer:
        row = self.get(self.channels, channel, "Channel")
        del self.channels[channel]
        self.messages = {k: m for k, m in self.messages.items() if m["channel_id"] != channel}
        return 200, row

    def set_overwrite(self, body: dict, channel: str, target: str) -> Answer:
        row = self.get(self.channels, channel, "Channel")
        self._check_overwrite("", target, body["type"])
        self._drop_overwrite(row, target)
        row["permission_overwrites"].append({"id": target, **body})
        return 204, None

    def delete_overwrite(self, _body: dict, channel: str, target: str) -> Answer:
        self._drop_overwrite(self.get(self.channels, channel, "Channel"), target)
        return 204, None

    @staticmethod
    def _drop_overwrite(channel: dict, target: str) -> None:
        kept = [o for o in channel["permission_overwrites"] if o["id"] != target]
        channel["permission_overwrites"] = kept

    # -- Messages -------------------------------------------------------------

    def create_message(self, body: dict, channel: str) -> Answer:
        if self.get(self.channels, channel, "Channel")["type"] != TEXT:
            raise FakeError(400, "Cannot send messages in a non-text channel")
        if not body.get("content") and not body.get("embeds"):
            raise FakeError(400, "Cannot send an empty message")
        answered = body.get("message_reference")
        if answered and self.messages.get(answered["message_id"], {}).get("channel_id") != channel:
            raise FakeError(400, "Invalid Form Body: Unknown message")
        message = {
            "id": self.new_id(),
            "channel_id": channel,
            "author": {"id": BOT_ID, "bot": True},
            "pinned_at": None,
            **body,
        }
        self.messages[message["id"]] = message
        return 200, message

    def _message(self, channel: str, message: str) -> dict:
        row = self.get(self.messages, message, "Message")
        if row["channel_id"] != channel:
            raise FakeError(404, "Unknown Message")
        return row

    def get_message(self, _body: dict, channel: str, message: str) -> Answer:
        return 200, self._message(channel, message)

    def edit_message(self, body: dict, channel: str, message: str) -> Answer:
        row = self._message(channel, message)
        row.update(body)
        return 200, row

    def delete_message(self, _body: dict, channel: str, message: str) -> Answer:
        self._message(channel, message)
        del self.messages[message]
        return 204, None

    def write_message(self, body: dict) -> Answer:
        """A member's own message."""
        self.get(self.channels, body["channel_id"], "Channel")
        message = {"id": self.new_id(), "pinned_at": None, **body}
        self.messages[message["id"]] = message
        return 200, message

    def react(self, _body: dict, channel: str, message: str, emoji: str) -> Answer:
        reactions = self._message(channel, message).setdefault("reactions", [])
        if emoji not in reactions:
            reactions.append(emoji)
        return 204, None

    def unreact(self, _body: dict, channel: str, message: str, emoji: str) -> Answer:
        reactions = self._message(channel, message).get("reactions", [])
        if emoji not in reactions:
            raise FakeError(404, "Unknown Emoji")
        reactions.remove(emoji)
        return 204, None

    def pin(self, _body: dict, channel: str, message: str) -> Answer:
        self._message(channel, message)["pinned_at"] = datetime.now(UTC).isoformat()
        return 204, None

    def list_pins(self, _body: dict, channel: str) -> Answer:
        self.get(self.channels, channel, "Channel")
        pinned = [
            {"pinned_at": m["pinned_at"], "message": m}
            for m in self.messages.values()
            if m["channel_id"] == channel and m["pinned_at"]
        ]
        pinned.sort(key=lambda item: item["pinned_at"], reverse=True)
        return 200, {"items": pinned, "has_more": False}

    # -- Interactions: the follow-up of a deferred slash command --------------

    def create_followup(self, body: dict, application: str, token: str) -> Answer:
        if not body.get("content"):
            raise FakeError(400, "Cannot send an empty message")
        followup = {"id": self.new_id(), "application_id": application, "token": token, **body}
        self.followups.append(followup)
        return 200, followup

    # -- Login (OAuth2): the code is the member's id --------------------------

    def oauth_token(self, code: str) -> Answer:
        if code not in self.members:
            raise FakeError(400, "invalid_grant")
        return 200, {"access_token": f"user-{code}", "token_type": "Bearer"}

    def current_user(self, authorization: str) -> Answer:
        user = authorization.removeprefix("Bearer user-")
        member = self.members.get(user)
        if member is None:
            raise FakeError(401, "401: Unauthorized")
        return 200, {
            "id": user,
            "username": member["username"],
            "global_name": member["name"],
            "avatar": None,
        }

    # -- Control --------------------------------------------------------------

    def state(self) -> dict:
        return {
            "roles": list(self.roles.values()),
            "channels": list(self.channels.values()),
            "members": list(self.members.values()),
            "messages": list(self.messages.values()),
            "journal": self.journal,
            "followups": self.followups,
        }


DISCORD = FakeDiscord()
Route = tuple[str, re.Pattern, Callable[..., Answer]]


def _route(method: str, pattern: str, handler: Callable[..., Answer]) -> Route:
    regex = re.sub(r"\{\w+\}", r"([^/]+)", pattern)
    return method, re.compile(f"^{regex}$"), handler


# First match wins: a literal path comes before the pattern it would also match.
ROUTES: list[Route] = [
    _route("GET", "/guilds/{g}/members/{u}", DISCORD.get_member),
    _route("PUT", "/guilds/{g}/members/{u}/roles/{r}", DISCORD.set_member_role),
    _route("DELETE", "/guilds/{g}/members/{u}/roles/{r}", DISCORD.unset_member_role),
    _route("GET", "/guilds/{g}/roles/member-counts", DISCORD.role_counts),
    _route("GET", "/guilds/{g}/roles", DISCORD.list_roles),
    _route("POST", "/guilds/{g}/roles", DISCORD.create_role),
    _route("PATCH", "/guilds/{g}/roles/{r}", DISCORD.edit_role),
    _route("DELETE", "/guilds/{g}/roles/{r}", DISCORD.delete_role),
    _route("GET", "/guilds/{g}/channels", DISCORD.list_channels),
    _route("POST", "/guilds/{g}/channels", DISCORD.create_channel),
    _route("GET", "/channels/{c}", DISCORD.get_channel),
    _route("PATCH", "/channels/{c}", DISCORD.edit_channel),
    _route("DELETE", "/channels/{c}", DISCORD.delete_channel),
    _route("PUT", "/channels/{c}/permissions/{t}", DISCORD.set_overwrite),
    _route("DELETE", "/channels/{c}/permissions/{t}", DISCORD.delete_overwrite),
    _route("GET", "/channels/{c}/messages/pins", DISCORD.list_pins),
    _route("PUT", "/channels/{c}/messages/pins/{m}", DISCORD.pin),
    _route("POST", "/channels/{c}/messages", DISCORD.create_message),
    _route("GET", "/channels/{c}/messages/{m}", DISCORD.get_message),
    _route("PATCH", "/channels/{c}/messages/{m}", DISCORD.edit_message),
    _route("DELETE", "/channels/{c}/messages/{m}", DISCORD.delete_message),
    _route("PUT", "/channels/{c}/messages/{m}/reactions/{e}/@me", DISCORD.react),
    _route("DELETE", "/channels/{c}/messages/{m}/reactions/{e}/@me", DISCORD.unreact),
    _route("POST", "/webhooks/{a}/{t}", DISCORD.create_followup),
]


# A picture of one pixel.
PICTURE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJg"
    "gg=="
)


class Handler(BaseHTTPRequestHandler):
    """HTTP side: Discord's API under ``/api/v10``, the scenarios' under ``/__fake__``."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *_args: object) -> None:
        """Quiet: the journal holds the requests."""

    def _picture(self) -> None:
        """A file of Discord's CDN, for the messages the scenarios write."""
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(PICTURE)))
        self.end_headers()
        self.wfile.write(PICTURE)

    def _handle(self) -> None:
        if self.path == "/cdn/picture.png":
            self._picture()
            return
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        path = unquote(urlsplit(self.path).path)
        with DISCORD.lock:
            try:
                if path.startswith("/__fake__/"):
                    status, answer = self._control(path.removeprefix("/__fake__"), raw)
                else:
                    status, answer = self._discord(path.removeprefix(PREFIX), raw)
            except FakeError as error:
                status, answer = error.status, {"message": error.message, "code": 0}
            payload = b"" if answer is None else json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if status != 204:
            self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    def _control(self, path: str, raw: str) -> Answer:
        if (self.command, path) == ("GET", "/state"):
            return 200, DISCORD.state()
        if (self.command, path) == ("POST", "/reset"):
            DISCORD.reset(json.loads(raw))
            return 204, None
        if (self.command, path) == ("POST", "/failures"):
            DISCORD.failures.append(json.loads(raw))
            return 204, None
        if (self.command, path) == ("POST", "/messages"):
            return DISCORD.write_message(json.loads(raw))
        match = re.fullmatch(r"/members/([^/]+)/roles/([^/]+)", path)
        if match and self.command == "PUT":
            return DISCORD.set_member_role({}, "", *match.groups())
        if match and self.command == "DELETE":
            return DISCORD.unset_member_role({}, "", *match.groups())
        raise FakeError(404, "Unknown control route")

    def _discord(self, path: str, raw: str) -> Answer:
        authorization = self.headers.get("Authorization") or ""
        if path == "/oauth2/token":
            return DISCORD.oauth_token(parse_qs(raw).get("code", [""])[0])
        if path == "/users/@me":
            return DISCORD.current_user(authorization)
        if not authorization.startswith("Bot "):
            raise FakeError(401, "401: Unauthorized")
        body = json.loads(raw) if raw else {}
        entry = {"method": self.command, "path": path, "body": body, "status": 500}
        DISCORD.journal.append(entry)
        try:
            status, answer = self._dispatch(path, body)
        except FakeError as error:
            entry["status"] = error.status
            raise
        entry["status"] = status
        return status, answer

    def _dispatch(self, path: str, body: dict) -> Answer:
        failure = DISCORD.failure(self.command, path)
        if failure is not None:
            raise FakeError(failure, "Failure asked by the test")
        for method, regex, handler in ROUTES:
            match = regex.match(path)
            if match and method == self.command:
                return handler(body, *match.groups())
        raise FakeError(404, f"The fake Discord has no {self.command} {path}")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
