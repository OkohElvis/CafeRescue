"""Pi multipart uploads and staff review, with OpenRouter mocked throughout."""
import asyncio
import importlib.util
import json
import os
from io import BytesIO
from pathlib import Path
from time import time
from unittest.mock import patch
from urllib.error import URLError
from uuid import uuid4

from PIL import Image
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Photo, PhotoClassification, PiUpload
from app.routers import photos
from app.services import classification
from app.services.images import MAX_UPLOAD_BYTES
from support import ASGITestCase
from test_classification import detection, provider_stream

TOKEN = "test-only-pi-upload-token-with-32-characters"


def image_bytes(color="green"):
    image = BytesIO()
    Image.new("RGB", (12, 8), color).save(image, "PNG")
    return image.getvalue()


class PiUploadTests(ASGITestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        environment = patch.dict(os.environ, {
            "PI_UPLOAD_TOKEN": TOKEN,
            "OPENROUTER_API_KEY": "mock-key-not-a-secret",
            "OPENROUTER_MODEL": "openai/gpt-4.1-mini",
        })
        environment.start()
        self.addCleanup(environment.stop)
        with self.sessions() as db:
            db.execute(text("PRAGMA foreign_keys=ON"))

    async def receive(self, upload_id=None, content=None, mime="image/png", headers=None):
        upload_id = str(upload_id or uuid4())
        body = (
            f'--pi-boundary\r\nContent-Disposition: form-data; name="upload_id"\r\n\r\n{upload_id}\r\n'
            '--pi-boundary\r\nContent-Disposition: form-data; name="file"; filename="../../pi-food.png"\r\n'
            f'Content-Type: {mime}\r\n\r\n'
        ).encode() + (image_bytes() if content is None else content) + b'\r\n--pi-boundary--\r\n'
        return await self.request("POST", "/api/pi/photos", body, {
            "content-type": "multipart/form-data; boundary=pi-boundary",
            "authorization": f"Bearer {TOKEN}", "cookie": "", **(headers or {}),
        })

    async def photo(self, **kwargs):
        status, body, _ = await self.receive(**kwargs)
        self.assertEqual(status, 201, body)
        self.assertFalse(body["duplicate"])
        return body["photo"]["id"]

    async def inbox(self):
        status, body, headers = await self.request("GET", "/api/pi/photos")
        self.assertEqual(status, 200, body)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        return body

    async def test_device_receipt_uses_existing_storage_without_ai_or_publishing(self):
        with patch.object(classification, "urlopen") as provider:
            photo_id = await self.photo()
        provider.assert_not_called()
        status, body, headers = await self.request("GET", f"/api/photos/{photo_id}/image")
        self.assertEqual(status, 200)
        self.assertEqual(body, image_bytes())
        self.assertEqual(headers[b"content-type"], b"image/png")
        inbox = await self.inbox()
        self.assertTrue(inbox["device_configured"])
        self.assertEqual(inbox["total"], 1)
        entry = inbox["photos"][0]
        self.assertEqual(entry["status"], "queued")
        self.assertEqual(entry["photo"]["filename"], "pi-food.png")
        self.assertTrue(entry["received_at"].endswith("Z"))
        self.assertNotIn(TOKEN, json.dumps(inbox))
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 3)

    async def test_device_and_staff_access_are_separate(self):
        self.assertEqual((await self.receive(headers={"authorization": ""}))[0], 401)
        self.assertEqual((await self.receive(headers={"authorization": "Bearer incorrect"}))[0], 401)
        self.assertEqual((await self.receive(headers={"authorization": "", "cookie": self.cookie}))[0], 401)
        with patch.dict(os.environ, {"PI_UPLOAD_TOKEN": ""}):
            self.assertEqual((await self.receive())[0], 503)
            self.assertFalse((await self.inbox())["device_configured"])
        photo_id = await self.photo()
        device_headers = {"cookie": "", "authorization": f"Bearer {TOKEN}"}
        for method, path, body in [
            ("GET", "/api/pi/photos", None),
            ("POST", f"/api/pi/photos/{photo_id}/dismiss", None),
            ("POST", f"/api/photos/{photo_id}/classify", None),
            ("POST", "/api/listings", {"photo_id": photo_id, "items": [self.item()]}),
        ]:
            self.assertEqual((await self.request(method, path, body, device_headers))[0], 401)
        await self.request("POST", "/api/session", headers={"cookie": ""})
        self.assertEqual((await self.request("GET", "/api/pi/photos"))[0], 403)

    async def test_retries_and_conflicting_content(self):
        upload_id = uuid4()
        first = await self.receive(upload_id)
        second = await self.receive(upload_id)
        self.assertEqual([first[0], second[0]], [201, 200])
        self.assertEqual(first[1]["photo"], second[1]["photo"])
        self.assertTrue(second[1]["duplicate"])
        self.assertEqual((await self.receive(upload_id, image_bytes("red")))[0], 409)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Photo)), 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(PiUpload)), 1)
        self.assertEqual(len(list(photos.UPLOAD_DIR.iterdir())), 1)

    async def test_concurrent_retry_creates_one_photo_and_one_receipt(self):
        upload_id = uuid4()
        first, second = await asyncio.gather(self.receive(upload_id), self.receive(upload_id))
        self.assertEqual(sorted([first[0], second[0]]), [200, 201], [first, second])
        self.assertEqual(first[1]["photo"], second[1]["photo"])
        self.assertEqual((await self.inbox())["total"], 1)
        self.assertEqual(len(list(photos.UPLOAD_DIR.iterdir())), 1)

    async def test_invalid_images_and_ids_do_not_leave_receipts_or_files(self):
        for content, mime, expected in [
            (b"", "image/png", 400), (b"not an image", "image/png", 400),
            (image_bytes(), "image/jpeg", 415), (b"x" * (MAX_UPLOAD_BYTES + 1), "image/png", 413),
        ]:
            self.assertEqual((await self.receive(content=content, mime=mime))[0], expected)
        self.assertEqual((await self.receive(upload_id="not-a-uuid"))[0], 422)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Photo)), 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(PiUpload)), 0)
        self.assertFalse(photos.UPLOAD_DIR.exists())

    async def test_database_failure_rolls_back_receipt_photo_and_file(self):
        with patch.object(Session, "commit", side_effect=SQLAlchemyError("simulated failure")):
            with self.assertLogs("app.routers.pi", level="ERROR"):
                self.assertEqual((await self.receive())[0], 500)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Photo)), 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(PiUpload)), 0)
        self.assertEqual(list(photos.UPLOAD_DIR.iterdir()), [])

    async def test_batch_results_failures_cache_review_and_marketplace(self):
        first, failed, empty = [await self.photo() for _ in range(3)]
        predictions = [detection("Sandwich", 3, "Sandwiches"), detection("Croissant", None)]
        with patch.object(classification, "urlopen", side_effect=[provider_stream(predictions), URLError("offline"), provider_stream([])]) as provider:
            results = [await self.request("POST", f"/api/photos/{pid}/classify") for pid in [first, failed, empty]]
            self.assertEqual([result[0] for result in results], [200, 502, 200])
            # Returning to either review page never charges again.
            self.assertEqual((await self.request("POST", f"/api/photos/{first}/classify"))[1]["items"], predictions)
            self.assertEqual((await self.request("POST", f"/api/photos/{empty}/classify"))[1]["items"], [])
            self.assertEqual(provider.call_count, 3)
        entries = {entry["photo"]["id"]: entry for entry in (await self.inbox())["photos"]}
        self.assertEqual([entries[pid]["status"] for pid in [first, failed, empty]], ["ready", "queued", "no_food"])
        self.assertEqual(entries[first]["detected_products"], 2)
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 3)
        payload = {"photo_id": first, "items": [self.item(name="Sandwich", quantity_available=3), self.item(name="Croissant", quantity_available=7, price_cents=150)]}
        status, published, _ = await self.request("POST", "/api/listings", payload)
        self.assertEqual(status, 201)
        self.assertEqual([item["quantity_available"] for item in published["listings"]], [3, 7])
        self.assertTrue(all(item["photo_id"] == first for item in published["listings"]))
        self.assertEqual((await self.request("POST", "/api/listings", payload))[1], published)
        # A failed classification can use the unchanged manual publishing API.
        self.assertEqual((await self.request("POST", "/api/listings", {"photo_id": failed, "items": [self.item(name="Manual muffin")]}))[0], 201)
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 6)
        self.assertEqual((await self.inbox())["total"], 1)
        self.assertEqual((await self.request("POST", f"/api/pi/photos/{empty}/dismiss"))[0], 200)
        self.assertEqual((await self.inbox())["total"], 0)

    async def test_processing_claims_recover_and_browser_photos_stay_out_of_inbox(self):
        await self.upload()
        fresh, abandoned = await self.photo(), await self.photo()
        with self.sessions() as db:
            for pid, started_at in [(fresh, time()), (abandoned, time() - 301)]:
                db.add(PhotoClassification(photo_id=pid, token=str(uuid4()), model="test", started_at=started_at))
            db.commit()
        inbox = await self.inbox()
        self.assertEqual(inbox["total"], 2)
        statuses = {entry["photo"]["id"]: entry["status"] for entry in inbox["photos"]}
        self.assertEqual(statuses, {fresh: "processing", abandoned: "queued"})

    async def test_dismiss_is_idempotent_and_upload_retry_does_not_restore_it(self):
        upload_id = uuid4()
        pid = await self.photo(upload_id=upload_id)
        for _ in range(2):
            self.assertEqual((await self.request("POST", f"/api/pi/photos/{pid}/dismiss"))[0], 200)
        self.assertEqual((await self.receive(upload_id))[0], 200)
        self.assertEqual((await self.inbox())["total"], 0)
        self.assertEqual((await self.request("GET", f"/api/photos/{pid}/image"))[0], 200)
        self.assertEqual((await self.request("POST", f"/api/pi/photos/{uuid4()}/dismiss"))[0], 404)

    async def test_sender_script_request_is_accepted_by_real_endpoint(self):
        spec = importlib.util.spec_from_file_location("pi_sender", Path(__file__).resolve().parents[2] / "scripts/upload_pi.py")
        sender = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sender)
        path = photos.UPLOAD_DIR.parent / "pi-capture.png"
        path.write_bytes(image_bytes())
        requests = []
        def intercept(request, **kwargs):
            requests.append(request)
            self.assertEqual(kwargs["timeout"], 60)
            return BytesIO(b'{"duplicate":false,"photo":{"id":"placeholder"}}')
        with patch.object(sender, "urlopen", side_effect=intercept):
            sender.upload(path, "http://backend.test/api/", TOKEN)
            sender.upload(path, "http://backend.test/api/", TOKEN)
        responses = []
        for request in requests:
            self.assertEqual(request.full_url, "http://backend.test/api/pi/photos")
            responses.append(await self.request("POST", "/api/pi/photos", request.data, {
                "cookie": "", "authorization": request.get_header("Authorization"),
                "content-type": request.get_header("Content-type"),
            }))
        self.assertEqual([response[0] for response in responses], [201, 200])
        self.assertEqual(responses[0][1]["photo"], responses[1][1]["photo"])
