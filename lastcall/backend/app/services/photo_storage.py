from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Photo, PiUpload
from app.services.images import validate_image


def save_photo(db: Session, directory: Path, content: bytes, filename: str | None,
               declared_type: str | None, *, receipt: PiUpload | None = None) -> Photo:
    """Save an image and its optional Pi receipt in the same transaction."""
    content_type, extension = validate_image(content, declared_type)
    photo_id = receipt.photo_id if receipt else str(uuid4())
    photo = Photo(
        id=photo_id,
        filename=Path((filename or "photo").replace("\\", "/")).name[:255] or "photo",
        storage_name=f"{photo_id}{extension}",
        content_type=content_type,
        size_bytes=len(content),
    )
    destination = directory / photo.storage_name
    created_file = False
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as output:
            created_file = True
            output.write(content)
        db.add(photo)
        if receipt:
            db.flush()  # Insert the photo before its device receipt.
            db.add(receipt)
        db.commit()
    except (OSError, SQLAlchemyError):
        db.rollback()
        if created_file:
            with suppress(OSError):
                destination.unlink(missing_ok=True)
        raise
    return photo
