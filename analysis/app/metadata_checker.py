"""Image validation and EXIF/text metadata inspection using Pillow."""

from io import BytesIO
from PIL import ExifTags, Image, UnidentifiedImageError

from app.schemas import MetadataReport

FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}

AI_MARKER_KEYWORDS = (
    "midjourney",
    "stable diffusion",
    "automatic1111",
    "comfyui",
    "dall-e",
    "dalle",
    "adobe firefly",
    "firefly",
    "imagen",
    "flux",
    "novelai",
    "c2pa",
    "ai generated",
    "ai-generated",
)


class InvalidImageError(ValueError):
    """Raised when uploaded bytes cannot be decoded as a supported image."""


def _find_ai_markers(text_blobs: list[str]) -> list[str]:
    """Scan extracted metadata text values for known AI generator markers."""
    combined = " ".join(text_blobs).lower()
    found: list[str] = []
    for keyword in AI_MARKER_KEYWORDS:
        if keyword in combined and keyword not in found:
            found.append(keyword)
    return found


def inspect_image(image_bytes: bytes) -> MetadataReport:
    """Validate image bytes and extract dimensions, EXIF fields, and AI markers."""
    if not image_bytes:
        raise InvalidImageError("Uploaded file is empty.")

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            img.verify()

        with Image.open(BytesIO(image_bytes)) as img:
            img_format = (img.format or "").upper()
            mime_type = FORMAT_TO_MIME.get(img_format)
            if not mime_type:
                raise InvalidImageError(
                    f"Unsupported image format '{img_format or 'unknown'}'. "
                    "Use JPEG, PNG, WEBP, or GIF."
                )

            width, height = img.size
            exif = img.getexif()
            exif_dict: dict[str, str] = {}
            if exif:
                for tag_id, value in exif.items():
                    tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                    exif_dict[str(tag_name)] = str(value)

            info_blobs = [f"{k}: {v}" for k, v in img.info.items() if isinstance(v, (str, bytes))]
            exif_blobs = [f"{k}: {v}" for k, v in exif_dict.items()]
            markers = _find_ai_markers(info_blobs + exif_blobs)

            return MetadataReport(
                format=img_format,
                mime_type=mime_type,
                width=width,
                height=height,
                file_size_bytes=len(image_bytes),
                has_exif=bool(exif_dict),
                camera_make=exif_dict.get("Make"),
                camera_model=exif_dict.get("Model"),
                software=exif_dict.get("Software"),
                ai_metadata_markers=markers,
            )
    except InvalidImageError:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidImageError("Invalid or corrupted image file.") from exc
