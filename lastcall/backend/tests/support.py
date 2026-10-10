"""API integration tests using ASGI directly; no sockets or HTTP client needed."""
import json
import os
import unittest
from contextlib import AsyncExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.database import BACKEND_DIR, get_db
from app.routers import photos


class ASGITestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        stack = AsyncExitStack()
        self.addAsyncCleanup(stack.aclose)
        stack.enter_context(patch.dict(os.environ, {"CAFE_STAFF_ACCESS_CODE": "test-only-staff-code"}))
        self.cookie = ""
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
        await self.request("POST", "/api/session")
        status, data, _ = await self.request("POST", "/api/staff/login", {"access_code": "test-only-staff-code"})
        self.assertEqual(status, 200, data)

    async def request(self, method, path, body=None, headers=None):
        """Exercise routing, request parsing, validation, dependencies, and CORS."""
        headers = dict(headers or {})
        headers.setdefault("cookie", self.cookie)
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
        if b"set-cookie" in result_headers:
            self.cookie = result_headers[b"set-cookie"].decode().split(";")[0]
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

