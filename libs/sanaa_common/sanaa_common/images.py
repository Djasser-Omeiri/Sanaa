from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

from sanaa_common.exceptions import ApplicationError

# Pillow format name -> how to save it again.
_SAVE_OPTIONS = {
    "JPEG": {"quality": 90, "optimize": True},
    "PNG": {"optimize": True},
    "WEBP": {"quality": 90},
}


PHOTO_REJECTED = "This photo could not be processed. Use another JPEG, PNG or WebP photo."


def strip_metadata(image_file):
    """Return a copy of the image without its metadata (EXIF, GPS position, camera, ...).

    A photo taken with a phone often carries the exact GPS position of the place where it
    was taken. A request photo is shown to workers, so keeping that position would give away
    the exact location of the client (FC2). The picture itself is unchanged: only the
    orientation stored in the EXIF data is applied to the pixels before the data is dropped.

    It fails closed: a file that cannot be re-encoded (a truncated or damaged image, a format
    other than JPEG, PNG or WebP) is rejected with a 400 error. The original is never stored,
    because it could still carry the GPS position.
    """
    try:
        image_file.seek(0)
        original = Image.open(image_file)
        image_format = original.format
        if image_format not in _SAVE_OPTIONS:
            raise ValueError(f"unsupported image format {image_format}")
        pixels = ImageOps.exif_transpose(original)
        if pixels.mode == "P":  # palette images keep their colors only through a conversion
            pixels = pixels.convert("RGBA")
        clean = Image.frombytes(pixels.mode, pixels.size, pixels.tobytes())
        buffer = BytesIO()
        clean.save(buffer, format=image_format, **_SAVE_OPTIONS[image_format])
    except Exception as error:  # any failure rejects the photo, whatever Pillow raises
        raise ApplicationError(PHOTO_REJECTED) from error
    return ContentFile(buffer.getvalue(), name=getattr(image_file, "name", "photo"))
