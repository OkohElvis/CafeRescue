import unittest
import os
from contextlib import AsyncExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app import main
from app.database import BACKEND_DIR, get_db
from app.models import Photo
from app.routers import photos


def image_bytes(image_format: str = "PNG") -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (12, 8), color="green").save(buffer, format=image_format)
    return buffer.getvalue()


class PhotoUploadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        stack = AsyncExitStack()
        self.addAsyncCleanup(stack.aclose)
        stack.enter_context(patch.dict(os.environ, {"CAFE_STAFF_ACCESS_CODE": "test-only-staff-code"}))
        verification_dir = BACKEND_DIR / ".verification"
        verification_dir.mkdir(exist_ok=True)
        temporary_dir = stack.enter_context(TemporaryDirectory(dir=verification_dir))
        self.upload_dir = Path(temporary_dir) / "uploads"
        engine = create_engine(
            f"sqlite:///{temporary_dir}/test.db",
            connect_args={"check_same_thread": False},
        )
        self.sessions = sessionmaker(bind=engine)
        stack.enter_context(patch.object(main, "engine", engine))
        stack.enter_context(patch.object(main, "SessionLocal", self.sessions))
        stack.enter_context(patch.object(photos, "UPLOAD_DIR", self.upload_dir))

        def test_db():
            with self.sessions() as db:
                yield db

        main.app.dependency_overrides[get_db] = test_db
        stack.callback(main.app.dependency_overrides.pop, get_db, None)
        await stack.enter_async_context(main.lifespan(main.app))
        self.client = await stack.enter_async_context(
            AsyncClient(transport=ASGITransport(app=main.app), base_url="http://testserver")
        )
        await self.client.post("/api/session")
        response = await self.client.post("/api/staff/login", json={"access_code": "test-only-staff-code"})
        self.assertEqual(response.status_code, 200, response.text)

    def assert_no_saved_photos(self) -> None:
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Photo)), 0)
        self.assertEqual(list(self.upload_dir.glob("*")), [])

    async def test_upload_and_retrieve_supported_formats(self) -> None:
        for image_format, mime, extension in [
            ("JPEG", "image/jpeg", "jpg"),
            ("PNG", "image/png", "png"),
            ("WEBP", "image/webp", "webp"),
        ]:
            with self.subTest(image_format=image_format):
                content = image_bytes(image_format)
                response = await self.client.post(
                    "/api/photos", files={"file": (f"food.{extension}", content, mime)}
                )
                self.assertEqual(response.status_code, 201, response.text)
                photo = response.json()["photo"]
                self.assertEqual(str(UUID(photo["id"])), photo["id"])
                self.assertEqual(photo["content_type"], mime)
                self.assertEqual(photo["size_bytes"], len(content))
                self.assertEqual(photo["filename"], f"food.{extension}")
                self.assertNotIn("storage_name", photo)
                saved = await self.client.get(f'/api/photos/{photo["id"]}/image')
                self.assertEqual(saved.status_code, 200)
                self.assertEqual(saved.content, content)
                self.assertEqual(saved.headers["content-type"], mime)
                with self.sessions() as db:
                    record = db.get(Photo, photo["id"])
                    self.assertIsNotNone(record)
                    self.assertEqual(
                        (self.upload_dir / record.storage_name).read_bytes(), content
                    )

    async def test_client_filename_is_not_a_storage_path(self) -> None:
        response = await self.client.post(
            "/api/photos",
            files={"file": ("../../food.png", image_bytes(), "image/png")},
        )
        self.assertEqual(response.status_code, 201)
        photo = response.json()["photo"]
        self.assertEqual(photo["filename"], "food.png")
        self.assertEqual([p.name for p in self.upload_dir.iterdir()], [f'{photo["id"]}.png'])

    async def test_empty_fake_and_truncated_images_are_rejected(self) -> None:
        for content in [b"", b"not an image", image_bytes()[:-15], image_bytes("JPEG")[:-20]]:
            with self.subTest(size=len(content)):
                response = await self.client.post(
                    "/api/photos", files={"file": ("photo.png", content, "image/png")}
                )
                self.assertEqual(response.status_code, 400, response.text)
                self.assertIsInstance(response.json()["detail"], str)
        self.assert_no_saved_photos()

    async def test_oversized_upload_is_rejected(self) -> None:
        response = await self.client.post(
            "/api/photos",
            files={"file": ("large.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")},
        )
        self.assertEqual(response.status_code, 413)
        self.assert_no_saved_photos()

    async def test_oversized_resolution_is_rejected(self) -> None:
        content = BytesIO()
        Image.new("1", (10_000, 5_001)).save(content, format="PNG")
        response = await self.client.post(
            "/api/photos", files={"file": ("large.png", content.getvalue(), "image/png")}
        )
        self.assertEqual(response.status_code, 413)
        self.assert_no_saved_photos()

    async def test_unsupported_format_and_mismatched_mime_are_rejected(self) -> None:
        for content, mime in [(image_bytes("GIF"), "image/gif"), (image_bytes(), "image/jpeg")]:
            with self.subTest(mime=mime):
                response = await self.client.post(
                    "/api/photos", files={"file": ("photo.jpg", content, mime)}
                )
                self.assertEqual(response.status_code, 415)
        self.assert_no_saved_photos()

    async def test_animation_is_rejected(self) -> None:
        content = BytesIO()
        Image.new("RGB", (12, 8), "red").save(
            content, format="PNG", save_all=True,
            append_images=[Image.new("RGB", (12, 8), "blue")],
        )
        response = await self.client.post(
            "/api/photos", files={"file": ("animation.png", content.getvalue(), "image/png")}
        )
        self.assertEqual(response.status_code, 415)
        self.assert_no_saved_photos()

    async def test_missing_file_and_missing_photo(self) -> None:
        self.assertEqual((await self.client.post("/api/photos")).status_code, 422)
        self.assertEqual((await self.client.get(f"/api/photos/{uuid4()}/image")).status_code, 404)
        self.assertEqual((await self.client.get("/api/photos/not-a-uuid/image")).status_code, 422)

    async def test_upload_cors_preflight(self) -> None:
        response = await self.client.options(
            "/api/photos",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"], "http://localhost:5173"
        )

    async def test_storage_failure_returns_a_clear_error(self) -> None:
        with patch.object(Path, "mkdir", side_effect=OSError("disk unavailable")):
            with self.assertLogs(photos.logger, level="ERROR"):
                response = await self.client.post(
                    "/api/photos", files={"file": ("food.png", image_bytes(), "image/png")}
                )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["detail"], "Could not save your photo. Please try again.")
        self.assert_no_saved_photos()

    async def test_database_failure_removes_the_saved_file(self) -> None:
        with patch.object(Session, "commit", side_effect=SQLAlchemyError("database unavailable")):
            with self.assertLogs(photos.logger, level="ERROR"):
                response = await self.client.post(
                    "/api/photos", files={"file": ("food.png", image_bytes(), "image/png")}
                )
        self.assertEqual(response.status_code, 500)
        self.assert_no_saved_photos()

    async def test_health_and_listings_remain_available(self) -> None:
        self.assertEqual((await self.client.get("/api/health")).json()["status"], "ok")
        self.assertEqual((await self.client.get("/api/listings")).json()["total"], 3)


if __name__ == "__main__":
    unittest.main()
