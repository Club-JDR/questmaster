"""Signed, expiring links to preview unpublished public site content.

The QuestMaster admin builds the link (``SITE_BASE_URL/apercu/<token>/``); the
public site hands the token to ``/api/v1/public/preview/``, which checks it with
``SITE_PREVIEW_SECRET``. No session is involved, so a preview link can be
opened (or shared with another editor) without logging in on the site.
"""

from itsdangerous import BadSignature, URLSafeTimedSerializer

PREVIEW_SALT = "site-content-preview"
PREVIEW_MAX_AGE = 3600  # seconds


def make_preview_token(kind: str, content_id: int, secret: str) -> str:
    """Sign a preview token for a page or a post.

    Args:
        kind: Content kind (``page`` or ``post``).
        content_id: ID of the content.
        secret: Shared signing secret.

    Returns:
        URL-safe signed token.
    """
    serializer = URLSafeTimedSerializer(secret, salt=PREVIEW_SALT)
    return serializer.dumps({"kind": kind, "id": content_id})


def read_preview_token(
    token: str, secret: str, max_age: int = PREVIEW_MAX_AGE
) -> tuple[str, int] | None:
    """Check a preview token and return what it grants access to.

    Args:
        token: Token from the preview URL.
        secret: Shared signing secret.
        max_age: Validity in seconds.

    Returns:
        ``(kind, content_id)``, or None if the token is forged, malformed or
        expired.
    """
    serializer = URLSafeTimedSerializer(secret, salt=PREVIEW_SALT)
    try:
        data = serializer.loads(token, max_age=max_age)
    except BadSignature:  # also covers SignatureExpired
        return None
    if not isinstance(data, dict) or not isinstance(data.get("id"), int):
        return None
    return data.get("kind"), data["id"]
