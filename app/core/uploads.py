import base64
import binascii
import hashlib
import re
import time
import uuid
from urllib.parse import urlparse

import httpx
from fastapi import UploadFile

from app.core.config import BASE_DIR, settings

UPLOAD_ROOT = BASE_DIR / "uploads"
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB


def _looks_like_image(data: bytes, content_type: str) -> bool:
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def validate_and_read_image(file: UploadFile) -> tuple[bytes, str, str]:
    """Validate image MIME type, size (<= 2 MB), and magic bytes, returning (data, ext, content_type)."""
    content_type = file.content_type or ""
    ext = ALLOWED_IMAGE_TYPES.get(content_type)
    if ext is None:
        raise ValueError("Only JPG, PNG, or WEBP images are allowed")

    file.file.seek(0)
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image not more than 2 MB ")
    if not _looks_like_image(data, content_type):
        raise ValueError("File is not a valid image")
    return data, ext, content_type


def save_image(file: UploadFile, folder: str) -> str:
    data, ext, _ = validate_and_read_image(file)
    target_dir = UPLOAD_ROOT / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (target_dir / filename).write_bytes(data)
    return f"{folder}/{filename}"


def delete_file(relative_path: str) -> None:
    path = (UPLOAD_ROOT / relative_path).resolve()
    if UPLOAD_ROOT.resolve() in path.parents and path.exists():
        path.unlink()


def cloudinary_is_configured() -> bool:
    """Return True when Cloudinary cloud name, API key, and secret are all present."""
    return bool(
        settings.CLOUDINARY_CLOUD_NAME
        and settings.CLOUDINARY_API_KEY
        and settings.CLOUDINARY_API_SECRET
    )


def _sign_cloudinary_params(params: dict[str, str], api_secret: str) -> str:
    """Generate SHA-1 signature required by Cloudinary signed Upload/Destroy REST APIs."""
    to_sign = "&".join(f"{k}={v}" for k, v in sorted(params.items()) if v != "")
    return hashlib.sha1(f"{to_sign}{api_secret}".encode("utf-8")).hexdigest()


def _upload_bytes_to_cloudinary(
    data: bytes,
    ext: str,
    content_type: str,
    folder: str | None = None,
    public_id: str | None = None,
) -> str:
    """Upload validated image bytes to Cloudinary and return the HTTPS secure_url."""
    if not cloudinary_is_configured():
        raise ValueError(
            "Cloudinary credentials are missing in .env "
            "(CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)."
        )

    target_folder = (folder or settings.CLOUDINARY_ATTENDANCE_FOLDER).strip("/")
    asset_id = public_id or uuid.uuid4().hex
    timestamp = str(int(time.time()))

    sign_params = {
        "folder": target_folder,
        "public_id": asset_id,
        "timestamp": timestamp,
    }
    signature = _sign_cloudinary_params(sign_params, settings.CLOUDINARY_API_SECRET)
    upload_url = (
        f"https://api.cloudinary.com/v1_1/{settings.CLOUDINARY_CLOUD_NAME}/image/upload"
    )

    try:
        response = httpx.post(
            upload_url,
            data={
                "api_key": settings.CLOUDINARY_API_KEY,
                "folder": target_folder,
                "public_id": asset_id,
                "timestamp": timestamp,
                "signature": signature,
            },
            files={"file": (f"{asset_id}{ext}", data, content_type)},
            timeout=20.0,
        )
    except httpx.HTTPError as exc:
        raise ValueError(f"Failed to upload image to Cloudinary: {exc}") from exc

    if response.status_code >= 400:
        detail = response.text
        try:
            detail = response.json().get("error", {}).get("message", detail)
        except Exception:
            pass
        raise ValueError(f"Cloudinary upload failed: {detail}")

    payload = response.json()
    secure_url = payload.get("secure_url") or payload.get("url")
    if not secure_url:
        raise ValueError("Cloudinary upload did not return an image URL.")
    return secure_url


def upload_image_to_cloudinary(
    file: UploadFile,
    folder: str | None = None,
    public_id: str | None = None,
) -> str:
    """Validate UploadFile image and store it on Cloudinary, returning the HTTPS secure_url."""
    data, ext, content_type = validate_and_read_image(file)
    return _upload_bytes_to_cloudinary(data, ext, content_type, folder=folder, public_id=public_id)


def upload_base64_image_to_cloudinary(
    image_data: str,
    folder: str | None = None,
    public_id: str | None = None,
) -> str:
    """Decode a base64 / data-URI image (or pass through an existing HTTPS URL) to Cloudinary."""
    raw = (image_data or "").strip()
    if not raw:
        raise ValueError("Empty image data provided.")
    if raw.startswith(("http://", "https://")):
        return raw

    content_type = None
    b64_payload = raw
    if raw.startswith("data:"):
        header, _, b64_payload = raw.partition(",")
        mime_match = re.match(r"^data:([^;]+);base64$", header.strip(), flags=re.IGNORECASE)
        if not mime_match:
            raise ValueError("Invalid data URI image format. Expected data:image/<type>;base64,...")
        content_type = mime_match.group(1).lower()

    try:
        data = base64.b64decode(b64_payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 image payload.") from exc

    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image not more than 2 MB ")

    if content_type is None:
        # Detect content type from magic bytes when raw base64 is sent without data URI prefix
        for candidate_ct in ALLOWED_IMAGE_TYPES:
            if _looks_like_image(data, candidate_ct):
                content_type = candidate_ct
                break

    ext = ALLOWED_IMAGE_TYPES.get(content_type or "")
    if ext is None or not _looks_like_image(data, content_type):
        raise ValueError("Only JPG, PNG, or WEBP images are allowed")

    return _upload_bytes_to_cloudinary(data, ext, content_type, folder=folder, public_id=public_id)


def _extract_cloudinary_public_id(image_url: str) -> str | None:
    """Extract Cloudinary public_id (including folder, without extension) from a delivery URL."""
    parsed = urlparse(image_url)
    marker = "/image/upload/"
    if marker not in parsed.path:
        return None
    after_upload = parsed.path.split(marker, 1)[1].lstrip("/")
    # Drop optional version segment like v1733123456/
    after_upload = re.sub(r"^v\d+/", "", after_upload)
    if "." in after_upload:
        after_upload = after_upload.rsplit(".", 1)[0]
    return after_upload or None


def delete_cloudinary_image(image_url: str) -> bool:
    """Delete an uploaded image from Cloudinary using its delivery URL."""
    if not cloudinary_is_configured():
        return False
    public_id = _extract_cloudinary_public_id(image_url)
    if not public_id:
        return False

    timestamp = str(int(time.time()))
    signature = _sign_cloudinary_params(
        {"public_id": public_id, "timestamp": timestamp},
        settings.CLOUDINARY_API_SECRET,
    )
    destroy_url = (
        f"https://api.cloudinary.com/v1_1/{settings.CLOUDINARY_CLOUD_NAME}/image/destroy"
    )
    try:
        response = httpx.post(
            destroy_url,
            data={
                "api_key": settings.CLOUDINARY_API_KEY,
                "public_id": public_id,
                "timestamp": timestamp,
                "signature": signature,
            },
            timeout=15.0,
        )
        return response.status_code < 400 and response.json().get("result") == "ok"
    except httpx.HTTPError:
        return False