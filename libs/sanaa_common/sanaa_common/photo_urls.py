"""Links to uploaded photos (A3.2, FC2).

The media folder is never served directly. Every photo is reached through a small Django view
(one in workers for portfolio photos, one in jobs for request photos). The API gives a link
only to a user who is allowed to see the photo, and the link is signed and expires after one
hour, so an old or copied link stops working. A signed link is used (not a login header)
because an <img> tag in the browser cannot send the JWT header.
"""

import mimetypes

from django.core import signing
from django.http import FileResponse

PHOTO_LINK_MAX_AGE = 60 * 60  # seconds


def photo_url(kind: str, photo_id: int) -> str:
    """The path of the view that serves one photo. kind is "post" or "request"."""
    token = signing.dumps(photo_id, salt=f"sanaa.photo.{kind}")
    return f"/api/v1/photos/{kind}/{token}"


def photo_id_from_token(kind: str, token: str) -> int | None:
    """The photo id inside a link, or None if the link is forged, for another kind or expired."""
    try:
        return signing.loads(token, salt=f"sanaa.photo.{kind}", max_age=PHOTO_LINK_MAX_AGE)
    except signing.BadSignature:  # also covers SignatureExpired
        return None


def photo_response(image_field) -> FileResponse:
    """The file of an ImageField as an HTTP answer (a browser may keep it for one link life)."""
    content_type = mimetypes.guess_type(image_field.name)[0] or "application/octet-stream"
    response = FileResponse(image_field.open("rb"), content_type=content_type)
    response["Cache-Control"] = f"private, max-age={PHOTO_LINK_MAX_AGE}"
    return response
