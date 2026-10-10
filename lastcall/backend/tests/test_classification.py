"""Mocked OpenRouter integration; no credentials, network calls, or charges."""
import asyncio
import base64
import json
import os
import unittest
from http.client import IncompleteRead
from io import BytesIO
from time import sleep, time
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Listing, Photo, PhotoClassification, PhotoPublication
from app.routers import photos
from app.services import classification
from app.services.images import validate_image
from support import ASGITestCase


def detection(name="Croissant", quantity=5, category="Pastries"):
    return {"name": name, "quantity_estimate": quantity, "description": f"Visible {name.lower()}", "category": category}


def provider_response(items, **choice_fields):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"items": items})}, **choice_fields}]}


def provider_stream(items):
    return BytesIO(json.dumps(provider_response(items)).encode())


class ClassificationTests(ASGITestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        environment = patch.dict(os.environ, {"OPENROUTER_API_KEY": "mock-key-not-a-secret", "OPENROUTER_MODEL": "openai/gpt-4.1-mini"})
        environment.start()
        self.addCleanup(environment.stop)

    async def classify(self, photo_id):
        return await self.request("POST", f"/api/photos/{photo_id}/classify")

    async def test_a_one_product_and_actual_request_contract(self):
        photo_id = await self.upload()
        with patch.object(classification, "urlopen", return_value=provider_stream([detection()])) as provider:
            status, result, _ = await self.classify(photo_id)
        self.assertEqual(status, 200, result)
        self.assertEqual(result, {"items": [detection()]})
        request = provider.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, classification.OPENROUTER_URL)
        self.assertEqual(provider.call_args.kwargs["timeout"], 45)
        self.assertEqual(payload["model"], "openai/gpt-4.1-mini")
        image = payload["messages"][1]["content"][1]["image_url"]["url"]
        self.assertTrue(image.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(image.split(",", 1)[1]), self.image_content)
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        self.assertTrue(payload["provider"]["require_parameters"])
        self.assertEqual(payload["response_format"]["type"], "json_schema")
        self.assertNotIn("mock-key", json.dumps(result))
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 3)

    async def test_b_multiple_distinct_products(self):
        photo_id = await self.upload()
        items = [detection("Sandwich", 3, "Sandwiches"), detection("Muffin", 2, "Bakery"), detection("Croissant", 4)]
        with patch.object(classification, "urlopen", return_value=provider_stream(items)):
            status, result, _ = await self.classify(photo_id)
        self.assertEqual(status, 200)
        self.assertEqual(result["items"], items)
        self.assertEqual([item["quantity_estimate"] for item in result["items"]], [3, 2, 4])

    async def test_c_no_food_is_empty_and_cached(self):
        photo_id = await self.upload()
        with patch.object(classification, "urlopen", return_value=provider_stream([])) as provider:
            first = await self.classify(photo_id)
            second = await self.classify(photo_id)
        self.assertEqual(first[0], 200)
        self.assertEqual(first[1], {"items": []})
        self.assertEqual(second[1], first[1])
        self.assertEqual(provider.call_count, 1)
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 3)

    async def test_d_partially_obscured_food_has_null_quantity(self):
        photo_id = await self.upload()
        with patch.object(classification, "urlopen", return_value=provider_stream([detection("Pastry", None)])):
            status, result, _ = await self.classify(photo_id)
        self.assertEqual(status, 200)
        self.assertIsNone(result["items"][0]["quantity_estimate"])
        status, _, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": [self.item(quantity_available=None)]})
        self.assertEqual(status, 422)

    async def test_e_staff_corrections_only_confirmed_items_saved(self):
        photo_id = await self.upload()
        with patch.object(classification, "urlopen", return_value=provider_stream([detection(), detection("Not actually food", 1, "Other")])):
            self.assertEqual((await self.classify(photo_id))[0], 200)
        corrected = [self.item(name="Croissant", quantity_available=7, price_cents=150, category="Pastries"), self.item(name="Missed salad", quantity_available=2, price_cents=400, category="Prepared meals")]
        status, result, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": corrected})
        self.assertEqual(status, 201)
        self.assertEqual([item["name"] for item in result["listings"]], ["Croissant", "Missed salad"])
        self.assertEqual([item["quantity_available"] for item in result["listings"]], [7, 2])
        self.assertEqual([item["category"] for item in result["listings"]], ["Pastries", "Prepared meals"])
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 5)

    async def test_f_four_products_saved_together(self):
        photo_id = await self.upload()
        items = [self.item(name=name, quantity_available=quantity, price_cents=price, category=category) for name, quantity, price, category in [("Sandwich", 3, 350, "Sandwiches"), ("Croissant", 2, 150, "Pastries"), ("Muffin", 4, 200, "Bakery"), ("Salad", 1, 400, "Prepared meals")]]
        status, result, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": items})
        self.assertEqual(status, 201)
        self.assertEqual(result["total"], 4)
        self.assertEqual(len({row["id"] for row in result["listings"]}), 4)
        for expected, actual in zip(items, result["listings"]):
            self.assertEqual(actual["photo_id"], photo_id)
            for field in ["name", "quantity_available", "price_cents", "category"]:
                self.assertEqual(actual[field], expected[field])

    async def test_g_duplicate_and_concurrent_confirmation(self):
        photo_id = await self.upload()
        body = {"photo_id": photo_id, "items": [self.item(name=f"Food {i}") for i in range(4)]}
        first, second = await asyncio.gather(self.request("POST", "/api/listings", body), self.request("POST", "/api/listings", body))
        self.assertEqual(first[0], 201, first[1])
        self.assertEqual(second[0], 201, second[1])
        self.assertEqual(first[1], second[1])
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 7)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(PhotoPublication)), 1)
        # Replaying a confirmation must not restore inventory already sold.
        item = first[1]["listings"][0]
        await self.request("PATCH", f'/api/listings/{item["id"]}', {"quantity_available": 0, "expected_quantity": item["quantity_available"]})
        self.assertEqual((await self.request("POST", "/api/listings", body))[1], first[1])
        with self.sessions() as db:
            self.assertEqual(db.get(Listing, item["id"]).quantity_available, 0)
        changed = {"photo_id": photo_id, "items": [self.item(name="Different food")]}
        self.assertEqual((await self.request("POST", "/api/listings", changed))[0], 409)

    async def test_cache_survives_new_session_and_does_not_need_key(self):
        photo_id = await self.upload()
        with patch.object(classification, "urlopen", return_value=provider_stream([detection()])) as provider:
            first = await self.classify(photo_id)
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}):
                second = await self.classify(photo_id)
        self.assertEqual(first[1], second[1])
        self.assertEqual(second[0], 200)
        self.assertEqual(provider.call_count, 1)

    async def test_concurrent_classification_spends_once(self):
        photo_id = await self.upload()
        def slow_response(*args, **kwargs):
            sleep(0.08)
            return provider_stream([detection()])
        with patch.object(classification, "urlopen", side_effect=slow_response) as provider:
            results = await asyncio.gather(self.classify(photo_id), self.classify(photo_id))
            cached = await self.classify(photo_id)
        self.assertEqual(sorted(result[0] for result in results), [200, 409])
        self.assertEqual(cached[0], 200)
        self.assertEqual(provider.call_count, 1)

    async def test_abandoned_classification_can_be_retried(self):
        photo_id = await self.upload()
        with self.sessions() as db:
            db.add(PhotoClassification(photo_id=photo_id, token=str(uuid4()), model="old-model", started_at=time() - 301))
            db.commit()
        with patch.object(classification, "urlopen", return_value=provider_stream([detection()])) as provider:
            self.assertEqual((await self.classify(photo_id))[0], 200)
            provider.assert_called_once()

    async def test_invalid_or_incomplete_ai_is_rejected_not_cached(self):
        photo_id = await self.upload()
        invalid_contents = ['not json', '{}', '{"items": null}', '{"items": [], "extra": true}', json.dumps({"items": [{"name": "Muffin"}]}), json.dumps({"items": [detection(quantity=True)]}), json.dumps({"items": [detection(quantity="5")]}), json.dumps({"items": [detection(quantity=0)]}), json.dumps({"items": [{**detection(), "allergens": ["nuts"]}]}), json.dumps({"items": [detection(name=" ")]}), json.dumps({"items": [detection()] * 101})]
        invalid_envelopes = [provider_response([], finish_reason="length"), {"choices": []}, {"error": {"message": "secret provider details"}}, provider_response([], message={"content": None, "refusal": "No"})]
        invalid_envelopes += [provider_response([], message={"content": content}) for content in invalid_contents]
        for envelope in invalid_envelopes:
            with self.subTest(envelope=envelope):
                with patch.object(classification, "urlopen", return_value=BytesIO(json.dumps(envelope).encode())):
                    status, result, _ = await self.classify(photo_id)
                self.assertEqual(status, 502)
                self.assertNotIn("secret provider details", result["detail"])
                with self.sessions() as db:
                    self.assertIsNone(db.get(PhotoClassification, photo_id))
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 3)

    async def test_upstream_errors_and_timeouts_allow_manual_fallback(self):
        photo_id = await self.upload()
        errors = [(TimeoutError(), 504), (URLError(TimeoutError()), 504), (URLError("offline"), 502), (IncompleteRead(b"broken"), 502)]
        errors += [(HTTPError(classification.OPENROUTER_URL, code, "secret provider details", {}, None), expected) for code, expected in [(401, 503), (402, 503), (403, 503), (429, 503), (500, 502), (400, 502)]]
        for error, expected in errors:
            with self.subTest(error=type(error).__name__):
                with patch.object(classification, "urlopen", side_effect=error) as provider:
                    status, result, _ = await self.classify(photo_id)
                self.assertEqual(status, expected)
                provider.assert_called_once()
                self.assertNotIn("secret provider details", result["detail"])
                with self.sessions() as db:
                    self.assertIsNone(db.get(PhotoClassification, photo_id))
        status, result, _ = await self.request("POST", "/api/listings", {"photo_id": photo_id, "items": [self.item()]})
        self.assertEqual(status, 201, result)

    async def test_no_credentials_no_missing_photo_no_api_call(self):
        photo_id = await self.upload()
        with patch.object(classification, "urlopen") as provider:
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}):
                self.assertEqual((await self.classify(photo_id))[0], 503)
            self.assertEqual((await self.classify(uuid4()))[0], 404)
            self.assertEqual((await self.classify("bad-id"))[0], 422)
            provider.assert_not_called()

    async def test_stored_photo_missing_or_modified_rejected_before_network(self):
        photo_id = await self.upload()
        with self.sessions() as db:
            stored = photos.UPLOAD_DIR / db.get(Photo, photo_id).storage_name
        for content, expected in [(b"bad photo", 400), (b"x" * (10 * 1024 * 1024 + 1), 413)]:
            stored.write_bytes(content)
            with patch.object(classification, "urlopen") as provider:
                self.assertEqual((await self.classify(photo_id))[0], expected)
                provider.assert_not_called()
        stored.unlink()
        self.assertEqual((await self.classify(photo_id))[0], 404)

    async def test_failed_publication_rolls_back_idempotency_record_and_can_retry(self):
        photo_id = await self.upload()
        body = {"photo_id": photo_id, "items": [self.item(), self.item(name="Muffin")]}
        with patch.object(Session, "commit", side_effect=SQLAlchemyError("offline")):
            self.assertEqual((await self.request("POST", "/api/listings", body))[0], 500)
        with self.sessions() as db:
            self.assertIsNone(db.get(PhotoPublication, photo_id))
            self.assertEqual(db.scalar(select(func.count()).select_from(Listing)), 3)
        self.assertEqual((await self.request("POST", "/api/listings", body))[0], 201)

    async def test_classification_database_failures_do_not_publish(self):
        photo_id = await self.upload()
        with patch.object(Session, "commit", side_effect=SQLAlchemyError("offline")):
            with patch.object(classification, "urlopen") as provider:
                self.assertEqual((await self.classify(photo_id))[0], 500)
                provider.assert_not_called()
        real_commit = Session.commit
        commits = 0

        def fail_cache_commit(session):
            nonlocal commits
            commits += 1
            if commits == 2:
                raise SQLAlchemyError("offline during result save")
            real_commit(session)

        with patch.object(Session, "commit", fail_cache_commit):
            with patch.object(classification, "urlopen", return_value=provider_stream([detection()])):
                self.assertEqual((await self.classify(photo_id))[0], 500)
        with self.sessions() as db:
            self.assertIsNone(db.get(PhotoClassification, photo_id))
            self.assertEqual(db.scalar(select(func.count()).select_from(Listing)), 3)

    async def test_oversized_and_non_json_provider_responses(self):
        photo_id = await self.upload()
        for raw in (b"not json", b"x" * (classification.MAX_RESPONSE_BYTES + 1)):
            with patch.object(classification, "urlopen", return_value=BytesIO(raw)):
                self.assertEqual((await self.classify(photo_id))[0], 502)


class SharedImageValidationTests(unittest.TestCase):
    def encoded_image(self, format="PNG"):
        output = BytesIO()
        Image.new("RGB", (12, 8), "green").save(output, format=format)
        return output.getvalue()

    def test_supported_images_keep_original_bytes_and_types(self):
        for format, mime, extension in [("PNG", "image/png", ".png"), ("JPEG", "image/jpeg", ".jpg"), ("WEBP", "image/webp", ".webp")]:
            with self.subTest(format=format):
                self.assertEqual(validate_image(self.encoded_image(format), mime), (mime, extension))

    def test_invalid_truncated_empty_mismatched_unsupported_and_large_images(self):
        examples = [(b"", "image/png", 400), (b"not food", "image/png", 400), (self.encoded_image()[:-15], "image/png", 400), (self.encoded_image("JPEG")[:-20], "image/jpeg", 400), (self.encoded_image(), "image/jpeg", 415), (self.encoded_image("GIF"), "image/gif", 415), (b"x" * (10 * 1024 * 1024 + 1), "image/png", 413)]
        for content, mime, status in examples:
            with self.subTest(size=len(content), mime=mime):
                with self.assertRaises(HTTPException) as raised:
                    validate_image(content, mime)
                self.assertEqual(raised.exception.status_code, status)

    def test_animation_and_excessive_resolution_are_rejected(self):
        animated = BytesIO()
        Image.new("RGB", (12, 8), "red").save(animated, format="PNG", save_all=True, append_images=[Image.new("RGB", (12, 8), "blue")])
        with self.assertRaises(HTTPException) as raised:
            validate_image(animated.getvalue(), "image/png")
        self.assertEqual(raised.exception.status_code, 415)
        large = BytesIO()
        Image.new("1", (10000, 5001)).save(large, format="PNG")
        with self.assertRaises(HTTPException) as raised:
            validate_image(large.getvalue(), "image/png")
        self.assertEqual(raised.exception.status_code, 413)
