"""API integration tests using ASGI directly; no sockets or HTTP client needed."""
import json
import unittest
from contextlib import AsyncExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from PIL import Image
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app import main
from app.database import BACKEND_DIR, get_db, initialize_database
from app.models import Listing
from app.routers import photos
from app.services.seed import seed_demo_listings


class StaffListingsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stack = AsyncExitStack()
        self.addAsyncCleanup(stack.aclose)
        verification = BACKEND_DIR / ".verification"
        verification.mkdir(exist_ok=True)
        directory = stack.enter_context(TemporaryDirectory(dir=verification))
        self.database_url = f"sqlite:///{directory}/test.db"
        engine = create_engine(self.database_url, connect_args={"check_same_thread": False})
        self.sessions = sessionmaker(bind=engine)
        stack.enter_context(patch.object(main, "engine", engine))
        stack.enter_context(patch.object(main, "SessionLocal", self.sessions))
        stack.enter_context(patch.object(photos, "UPLOAD_DIR", Path(directory) / "uploads"))

        def test_db():
            with self.sessions() as db:
                yield db

        main.app.dependency_overrides[get_db] = test_db
        stack.callback(main.app.dependency_overrides.pop, get_db, None)
        await stack.enter_async_context(main.lifespan(main.app))

    async def request(self, method, path, body=None, headers=None):
        """Exercise routing, request parsing, validation, dependencies, and CORS."""
        headers = dict(headers or {})
        if isinstance(body, dict):
            headers["content-type"] = "application/json"
            body = json.dumps(body).encode()
        content = body or b""
        headers["content-length"] = str(len(content))
        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1", "method": method, "scheme": "http", "path": path,
            "raw_path": path.encode(), "query_string": b"", "root_path": "",
            "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
            "server": ("testserver", 80), "client": ("127.0.0.1", 1234),
        }
        sent = []
        received = False

        async def receive():
            nonlocal received
            if not received:
                received = True
                return {"type": "http.request", "body": content, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        await main.app(scope, receive, send)
        start = next(message for message in sent if message["type"] == "http.response.start")
        result_headers = dict(start["headers"])
        result = b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")
        if b"application/json" in result_headers.get(b"content-type", b""):
            result = json.loads(result)
        return start["status"], result, result_headers

    async def upload(self):
        image = BytesIO()
        Image.new("RGB", (12, 8), "green").save(image, "PNG")
        self.image_content = image.getvalue()
        body = (b'--food-boundary\r\nContent-Disposition: form-data; name="file"; filename="food.png"\r\n'
                b'Content-Type: image/png\r\n\r\n' + self.image_content + b'\r\n--food-boundary--\r\n')
        status, data, _ = await self.request("POST", "/api/photos", body, {"content-type": "multipart/form-data; boundary=food-boundary"})
        self.assertEqual(status, 201, data)
        return data["photo"]["id"]

    def item(self, **overrides):
        return {"name": "Vegetable focaccia", "description": "Roasted vegetables", "quantity_available": 3, "price_cents": 290, "currency": "eur", **overrides}

    async def test_health_and_existing_seed_listings(self):
        status, data, _ = await self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"status": "ok", "service": "lastcall-api"})
        status, data, _ = await self.request("GET", "/api/listings")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 3)
        self.assertTrue(all(item["photo_id"] is None for item in data["listings"]))

    async def test_photo_to_published_batch_and_restart_persistence(self):
        photo_id = await self.upload()
        status, result, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": [self.item(), self.item(name="  Blueberry muffin  ", quantity_available=4, price_cents=105)]})
        self.assertEqual(status, 201, result)
        self.assertEqual(result["total"], 2)
        self.assertTrue(all(item["photo_id"] == photo_id for item in result["listings"]))
        self.assertEqual(result["listings"][1]["name"], "Blueberry muffin")
        self.assertEqual(result["listings"][1]["price_cents"], 105)
        self.assertTrue(result["listings"][0]["created_at"].endswith(("Z", "+00:00")))
        status, marketplace, _ = await self.request("GET", "/api/listings")
        self.assertEqual(status, 200)
        self.assertEqual(marketplace["total"], 5)
        self.assertEqual({item["id"] for item in result["listings"]}, {item["id"] for item in marketplace["listings"] if item["photo_id"] == photo_id})
        status, content, _ = await self.request("GET", f"/api/photos/{photo_id}/image")
        self.assertEqual(status, 200)
        self.assertEqual(content, self.image_content)
        restarted_engine = create_engine(self.database_url)
        try:
            initialize_database(restarted_engine)
            with Session(restarted_engine) as db:
                seed_demo_listings(db)
                self.assertEqual(db.scalar(select(func.count()).select_from(Listing)), 5)
                self.assertEqual(db.get(Listing, result["listings"][0]["id"]).photo_id, photo_id)
        finally:
            restarted_engine.dispose()

    async def test_invalid_batch_is_atomic(self):
        photo_id = await self.upload()
        for bad_item in [self.item(name="  "), self.item(quantity_available=0), self.item(quantity_available=True), self.item(quantity_available=1.5), self.item(price_cents=-1), self.item(price_cents=2.5), self.item(currency="usd"), self.item(name="x" * 201), self.item(quantity_available=10001)]:
            with self.subTest(item=bad_item):
                status, _, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": [self.item(), bad_item]})
                self.assertEqual(status, 422)
        _, result, _ = await self.request("GET", "/api/listings")
        self.assertEqual(result["total"], 3)

    async def test_missing_photo_and_batch_limits(self):
        for body, expected in [
            ({"photo_id": str(uuid4()), "items": [self.item()]}, 404),
            ({"photo_id": "invalid", "items": [self.item()]}, 422),
            ({"photo_id": str(uuid4()), "items": []}, 422),
            ({"photo_id": str(uuid4()), "items": [self.item()] * 31}, 422),
        ]:
            self.assertEqual((await self.request("POST", "/api/listings", body))[0], expected)

    async def test_stock_update_sold_out_restock_and_stale_edit(self):
        _, data, _ = await self.request("GET", "/api/listings")
        listing = data["listings"][0]
        path = f'/api/listings/{listing["id"]}'
        status, sold_out, _ = await self.request("PATCH", path, {"quantity_available": 0, "expected_quantity": listing["quantity_available"]})
        self.assertEqual(status, 200, sold_out)
        self.assertEqual(sold_out["listing"]["quantity_available"], 0)
        status, _, _ = await self.request("PATCH", path, {"quantity_available": 2, "expected_quantity": listing["quantity_available"]})
        self.assertEqual(status, 409)
        status, restocked, _ = await self.request("PATCH", path, {"quantity_available": 6, "expected_quantity": 0})
        self.assertEqual(status, 200)
        self.assertEqual(restocked["listing"]["quantity_available"], 6)
        _, marketplace, _ = await self.request("GET", "/api/listings")
        self.assertEqual(next(item for item in marketplace["listings"] if item["id"] == listing["id"])["quantity_available"], 6)

    async def test_stock_validation_and_missing_listing(self):
        for body, expected in [({"quantity_available": -1, "expected_quantity": 0}, 422), ({"quantity_available": True, "expected_quantity": 0}, 422), ({"quantity_available": 1.5, "expected_quantity": 0}, 422), ({"quantity_available": 1}, 422), ({"quantity_available": 1, "expected_quantity": 0}, 404)]:
            self.assertEqual((await self.request("PATCH", f"/api/listings/{uuid4()}", body))[0], expected)

    async def test_database_failure_rolls_back_entire_batch(self):
        photo_id = await self.upload()
        with patch.object(Session, "commit", side_effect=SQLAlchemyError("unavailable")):
            status, data, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": [self.item(), self.item(name="Muffin")]})
        self.assertEqual(status, 500)
        self.assertIsInstance(data["detail"], str)
        _, result, _ = await self.request("GET", "/api/listings")
        self.assertEqual(result["total"], 3)

    async def test_stock_database_failure_preserves_quantity(self):
        _, data, _ = await self.request("GET", "/api/listings")
        listing = data["listings"][0]
        with patch.object(Session, "commit", side_effect=SQLAlchemyError("unavailable")):
            status, _, _ = await self.request("PATCH", f'/api/listings/{listing["id"]}', {"quantity_available": 0, "expected_quantity": listing["quantity_available"]})
        self.assertEqual(status, 500)
        _, result, _ = await self.request("GET", "/api/listings")
        self.assertEqual(next(item for item in result["listings"] if item["id"] == listing["id"])["quantity_available"], listing["quantity_available"])

    async def test_patch_cors(self):
        status, _, headers = await self.request("OPTIONS", f"/api/listings/{uuid4()}", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "content-type"})
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"access-control-allow-origin"], b"http://localhost:5173")
        self.assertIn(b"PATCH", headers[b"access-control-allow-methods"])

    def test_existing_database_upgrade_preserves_data_and_is_repeatable(self):
        engine = create_engine("sqlite:///:memory:")
        try:
            with engine.begin() as connection:
                connection.execute(text("CREATE TABLE listings (id VARCHAR(36) PRIMARY KEY, name VARCHAR(200), description TEXT, quantity_available INTEGER, price_cents INTEGER, currency VARCHAR(3), created_at DATETIME)"))
                connection.execute(text("INSERT INTO listings VALUES ('legacy-id', 'Existing food', '', 8, 250, 'eur', '2026-10-10 12:00:00')"))
            initialize_database(engine)
            initialize_database(engine)
            with Session(engine) as db:
                item = db.get(Listing, "legacy-id")
                self.assertEqual(item.name, "Existing food")
                self.assertEqual(item.quantity_available, 8)
                self.assertEqual(item.price_cents, 250)
                self.assertIsNone(item.photo_id)
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
