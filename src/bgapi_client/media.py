from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

MAX_REMOTE_URL_LENGTH = 2048
MAX_THUMBNAIL_BASE64_LENGTH = 512 * 1024
MAX_THUMBNAIL_BYTES = 256 * 1024
MAX_VOICE_DURATION_SECONDS = 3600
IMAGE_OBJECT_NAMES = frozenset({"RC:ImgMsg"})
VOICE_OBJECT_NAMES = frozenset({"RC:HQVCMsg", "RC:VcMsg"})


def safe_remote_url(value: Any) -> str | None:
    """Return an HTTP(S) URL, or ``None`` for anything unsafe.

    The helper never resolves, fetches, or executes a URL. It only rejects
    values that are clearly unsuitable for display or download by the caller.
    """

    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > MAX_REMOTE_URL_LENGTH:
        return None
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in text):
        return None
    try:
        parsed = urlsplit(text)
    except ValueError:
        return None
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return text


def _optional_text(value: Any, limit: int = 4096) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text[:limit]


def normalize_thumbnail(value: bytes | bytearray | str | None) -> str:
    """Return a validated Base64 thumbnail string.

    Bytes are encoded. A string must already be Base64 and is re-encoded in a
    canonical form. Data URLs and other schemes are not accepted.
    """

    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray)):
        raw = bytes(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return ""
        if text.startswith("data:"):
            raise ValueError("data: URLs are not accepted; pass raw Base64 or bytes")
        if len(text) > MAX_THUMBNAIL_BASE64_LENGTH:
            raise ValueError("thumbnail is too large")
        try:
            raw = base64.b64decode(text + "=" * (-len(text) % 4), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("thumbnail must be valid Base64") from exc
    else:
        raise TypeError("thumbnail must be bytes, Base64 text, or None")
    if len(raw) > MAX_THUMBNAIL_BYTES:
        raise ValueError("thumbnail is too large")
    return base64.b64encode(raw).decode("ascii")


def normalize_preview(value: bytes | bytearray | str | None) -> str:
    """Canonical alias for :func:`normalize_thumbnail`."""
    return normalize_thumbnail(value)


def _optional_int(value: Any, *, minimum: int = 0, maximum: int | None = None) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if number < minimum:
        return None
    if maximum is not None and number > maximum:
        return maximum
    return number


@dataclass(frozen=True, slots=True)
class ImageMedia:
    """Parsed image metadata from an ``RC:ImgMsg`` payload.

    The payload is data only. This class does not fetch the URL or write the
    thumbnail to disk.
    """

    url: str | None = None
    thumbnail_base64: str | None = None
    width: int | None = None
    height: int | None = None
    is_full: bool = False
    local_path: str | None = None
    extra: str | None = None

    @property
    def preview_base64(self) -> str | None:
        """Canonical name for the inline Base64 preview payload."""
        return self.thumbnail_base64

    def preview_bytes(self, *, max_bytes: int = MAX_THUMBNAIL_BYTES) -> bytes | None:
        """Decode the Base64 preview with an explicit size limit."""
        return self.thumbnail_bytes(max_bytes=max_bytes)

    def thumbnail_bytes(self, *, max_bytes: int = MAX_THUMBNAIL_BYTES) -> bytes | None:
        """Decode the thumbnail with an explicit size limit.

        Raises ``ValueError`` if the payload is invalid or larger than
        ``max_bytes``. The default limit is 256 KiB.
        """

        if not self.thumbnail_base64:
            return None
        encoded = self.thumbnail_base64
        if len(encoded) > MAX_THUMBNAIL_BASE64_LENGTH:
            raise ValueError("thumbnail is too large")
        try:
            raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("thumbnail is not valid Base64") from exc
        if len(raw) > max_bytes:
            raise ValueError(f"thumbnail exceeds {max_bytes} bytes")
        return raw


@dataclass(frozen=True, slots=True)
class VoiceMedia:
    """Parsed voice metadata from an ``RC:HQVCMsg``/``RC:VcMsg`` payload."""

    url: str | None = None
    duration: int | None = None
    codec: str | None = None
    extra: str | None = None


def image_media_from_content(content: dict[str, Any] | None) -> ImageMedia | None:
    if not isinstance(content, dict) or not content:
        return None
    url = None
    for key in ("imageUri", "imageUrl", "remoteUrl", "url"):
        url = safe_remote_url(content.get(key))
        if url:
            break
    thumbnail = content.get("content")
    if isinstance(thumbnail, str):
        thumbnail = thumbnail.strip() or None
    else:
        thumbnail = None
    if not (
        url
        or thumbnail
        or content.get("localPath")
        or any(key in content for key in ("imageUri", "imageUrl", "remoteUrl", "url"))
    ):
        return None
    return ImageMedia(
        url=url,
        thumbnail_base64=thumbnail,
        width=_optional_int(content.get("thumWidth"), maximum=100_000),
        height=_optional_int(content.get("thumHeight"), maximum=100_000),
        is_full=bool(content.get("isFull", False)),
        local_path=_optional_text(content.get("localPath")),
        extra=_optional_text(content.get("extra")),
    )


def voice_media_from_content(content: dict[str, Any] | None) -> VoiceMedia | None:
    if not isinstance(content, dict) or not content:
        return None
    url = safe_remote_url(content.get("remoteUrl") or content.get("url"))
    duration = _optional_int(
        content.get("duration"),
        minimum=0,
        maximum=MAX_VOICE_DURATION_SECONDS,
    )
    codec = _optional_text(content.get("type") or content.get("codec"), limit=32)
    if url is None and duration is None:
        return None
    return VoiceMedia(url=url, duration=duration, codec=codec, extra=_optional_text(content.get("extra")))


def image_content(
    image_url: str,
    *,
    preview: bytes | bytearray | str | None = None,
    thumbnail: bytes | bytearray | str | None = None,
    width: int | None = None,
    height: int | None = None,
    is_full: bool = False,
    extra: str | None = None,
) -> dict[str, Any]:
    """Build an ``RC:ImgMsg`` content object.

    ``image_url`` is the full-size URL. ``preview`` is the optional inline
    Base64 preview (raw bytes are encoded). ``thumbnail`` is a compatibility
    alias; pass only one. If no preview is supplied, an empty preview string
    is sent and the receiver may still load the full URL.
    """

    if preview is not None and thumbnail is not None:
        raise ValueError("pass preview or thumbnail, not both")
    value = preview if preview is not None else thumbnail
    url = safe_remote_url(image_url)
    if url is None:
        raise ValueError("image_url must be an http(s) URL")
    content: dict[str, Any] = {
        "content": normalize_preview(value),
        "imageUri": url,
        "isFull": bool(is_full),
    }
    if width is not None:
        content["thumWidth"] = _optional_int(width, maximum=100_000)
    if height is not None:
        content["thumHeight"] = _optional_int(height, maximum=100_000)
    if extra is not None:
        content["extra"] = str(extra)[:4096]
    return content


def voice_content(
    voice_url: str,
    *,
    duration: int,
    codec: str = "aac",
    extra: str | None = None,
) -> dict[str, Any]:
    """Build an ``RC:HQVCMsg`` content object."""

    url = safe_remote_url(voice_url)
    if url is None:
        raise ValueError("voice_url must be an http(s) URL")
    seconds = _optional_int(duration, minimum=1, maximum=MAX_VOICE_DURATION_SECONDS)
    if seconds is None:
        raise ValueError("duration must be a positive number of seconds")
    label = str(codec or "aac").strip().lower()
    if not label or len(label) > 16 or not label.isalnum():
        raise ValueError("codec must be a short alphanumeric label")
    content: dict[str, Any] = {
        "remoteUrl": url,
        "duration": seconds,
        "type": label,
    }
    if extra is not None:
        content["extra"] = str(extra)[:4096]
    return content
