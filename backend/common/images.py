from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

# Pillow format name -> how to save it again.
_SAVE_OPTIONS = {
    "JPEG": {"quality": 90, "optimize": True},
    "PNG": {"optimize": True},
    "WEBP": {"quality": 90},
}


def strip_metadata(image_file):
    """Return a copy of the image without its metadata (EXIF, GPS position, camera, ...).

    A photo taken with a phone often carries the exact GPS position of the place where it
    was taken. A request photo is shown to workers, so keeping that position would give away
    the exact location of the client (FC2). The picture itself is unchanged: only the
    orientation stored in the EXIF data is applied to the pixels before the data is dropped.
    The file is returned as it is if it is not an image Pillow can re-encode.
    """
    try:
        image_file.seek(0)
        original = Image.open(image_file)
        image_format = original.format
        if image_format not in _SAVE_OPTIONS:
            return image_file
        pixels = ImageOps.exif_transpose(original)
        if pixels.mode == "P":  # palette images keep their colors only through a conversion
            pixels = pixels.convert("RGBA")
        clean = Image.frombytes(pixels.mode, pixels.size, pixels.tobytes())
        buffer = BytesIO()
        clean.save(buffer, format=image_format, **_SAVE_OPTIONS[image_format])
    except (OSError, ValueError):
        image_file.seek(0)
        return image_file
    return ContentFile(buffer.getvalue(), name=getattr(image_file, "name", "photo"))
