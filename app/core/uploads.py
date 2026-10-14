import uuid

from fastapi import UploadFile

from app.core.config import BASE_DIR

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


def save_image(file: UploadFile, folder: str) -> str:
    ext = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if ext is None:
        raise ValueError("Only JPG, PNG, or WEBP images are allowed")

    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image not more than 2 MB ")
    if not _looks_like_image(data, file.content_type):
        raise ValueError("File is not a valid image")

    target_dir = UPLOAD_ROOT / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"  
    (target_dir / filename).write_bytes(data)
    return f"{folder}/{filename}"


def delete_file(relative_path: str) -> None:
    path = (UPLOAD_ROOT / relative_path).resolve()
    if UPLOAD_ROOT.resolve() in path.parents and path.exists():
        path.unlink()