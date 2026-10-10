"""Dublin price research with mocked search results; no paid network requests."""
import asyncio
import json
import os
from io import BytesIO
from time import sleep, time
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import PhotoClassification, PhotoPriceResearch
from app.services import classification, pricing
from support import ASGITestCase
from test_classification import detection, provider_stream as classification_stream


def sample(cafe="First Demo Café", cents=350, product="Croissant", url="https://first.example.ie/menu"):
    return {
        "cafe_name": cafe, "product_name": product, "price_cents": cents, "url": url,
        "evidence_quote": f"{product} €{cents // 100}.{cents % 100:02d}",
    }


def sample_pair(product="Croissant"):
    return [sample(product=product), sample("Second Demo Café", 401, product, "https://second.example.ie/menu")]


def response_body(entries=None):
    entries = entries if entries is not None else [{"item_index": 0, "samples": sample_pair()}]
    return {"choices": [{"finish_reason": "stop", "message": {
        "content": json.dumps({"items": entries}),
        "annotations": [{"type": "url_citation", "url_citation": {
            "url": row["url"], "title": f'{row["cafe_name"]} menu',
            "content": f'{row["cafe_name"]}, Dublin, Ireland. {row["evidence_quote"]}',
        }} for entry in entries for row in entry["samples"]],
    }}]}


def stream(body=None):
    return BytesIO(json.dumps(response_body() if body is None else body).encode())


class PricingTests(ASGITestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        environment = patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-only-openrouter-key",
            "OPENROUTER_MODEL": "openai/gpt-4.1-mini", "OPENROUTER_PRICING_MODEL": "",
        })
        environment.start()
        self.addCleanup(environment.stop)

    async def classified_photo(self, products=None):
        pid = await self.upload()
        with patch.object(classification, "urlopen", return_value=classification_stream([detection()] if products is None else products)):
            self.assertEqual((await self.request("POST", f"/api/photos/{pid}/classify"))[0], 200)
        return pid

    async def prices(self, pid, **kwargs):
        return await self.request("POST", f"/api/photos/{pid}/prices", **kwargs)

    async def test_search_contract_average_evidence_cache_and_confirmed_price(self):
        pid = await self.classified_photo()
        with patch.object(pricing, "urlopen", return_value=stream()) as provider:
            status, body, _ = await self.prices(pid)
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}):
                cached = await self.prices(pid)
        self.assertEqual(status, 200, body)
        self.assertEqual(body, cached[1])
        self.assertEqual(provider.call_count, 1)
        item = body["items"][0]
        self.assertEqual(item["average_price_cents"], 376)  # 375.5 cents rounded half up.
        self.assertEqual(len(item["samples"]), 2)
        self.assertEqual(body["currency"], "eur")
        self.assertEqual(body["location"], "Dublin")
        self.assertTrue(body["researched_at"].endswith("Z"))
        request = provider.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "openai/gpt-4.1-mini")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-only-openrouter-key")
        self.assertEqual(provider.call_args.kwargs["timeout"], 60)
        self.assertEqual(payload["tools"][0]["type"], "openrouter:web_search")
        self.assertEqual(payload["tools"][0]["parameters"]["engine"], "exa")
        self.assertEqual(payload["max_tool_calls"], 4)
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        self.assertNotIn("image_url", json.dumps(payload))
        self.assertNotIn("test-only-openrouter-key", json.dumps(body))
        self.assertEqual((await self.request("GET", "/api/listings"))[1]["total"], 3)
        # A staff correction is authoritative; the researched value is not forced.
        status, saved, _ = await self.request("POST", "/api/listings", {"photo_id": pid, "items": [self.item(price_cents=175)]})
        self.assertEqual(status, 201)
        self.assertEqual(saved["listings"][0]["price_cents"], 175)

    async def test_multiple_products_keep_independent_prices_and_indices(self):
        pid = await self.classified_photo([detection(), detection("Sandwich", None, "Sandwiches")])
        sandwich_samples = sample_pair("Sandwich")
        sandwich_samples[0].update(price_cents=600, evidence_quote="Sandwich €6.00")
        sandwich_samples[1].update(price_cents=700, evidence_quote="Sandwich €7.00")
        body = response_body([{"item_index": 1, "samples": sandwich_samples}, {"item_index": 0, "samples": sample_pair()}])
        with patch.object(pricing, "urlopen", return_value=stream(body)):
            status, result, _ = await self.prices(pid)
        self.assertEqual(status, 200)
        self.assertEqual([item["item_index"] for item in result["items"]], [0, 1])
        self.assertEqual([item["average_price_cents"] for item in result["items"]], [376, 650])
        self.assertEqual([item["name"] for item in result["items"]], ["Croissant", "Sandwich"])

    async def test_no_food_needs_no_key_or_search(self):
        pid = await self.classified_photo([])
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}), patch.object(pricing, "urlopen") as provider:
            status, result, _ = await self.prices(pid)
        self.assertEqual(status, 200)
        self.assertEqual(result["items"], [])
        provider.assert_not_called()

    async def test_missing_key_preserves_classification_and_manual_entry(self):
        pid = await self.classified_photo()
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}):
            self.assertEqual((await self.prices(pid))[0], 503)
        self.assertEqual((await self.request("POST", f"/api/photos/{pid}/classify"))[0], 200)
        with self.sessions() as db:
            self.assertIsNone(db.get(PhotoPriceResearch, pid))

    async def test_missing_sources_or_one_cafe_leave_price_unset_and_are_cached(self):
        for samples in [[], [sample()], [sample(), sample()]]:
            pid = await self.classified_photo()
            with patch.object(pricing, "urlopen", return_value=stream(response_body([{"item_index": 0, "samples": samples}]))) as provider:
                status, result, _ = await self.prices(pid)
                await self.prices(pid)
            self.assertEqual(status, 200)
            self.assertIsNone(result["items"][0]["average_price_cents"])
            self.assertIn("Enter a price manually", result["items"][0]["note"])
            self.assertEqual(provider.call_count, 1)

    async def test_ungrounded_prices_urls_locations_and_currencies_do_not_autofill(self):
        for change in ["no_annotations", "wrong_url", "wrong_price", "wrong_quote", "wrong_product", "wrong_city", "wrong_currency", "same_domain", "same_cafe"]:
            with self.subTest(change=change):
                body = response_body()
                message = body["choices"][0]["message"]
                research = json.loads(message["content"])
                row = research["items"][0]["samples"][1]
                citation = message["annotations"][1]["url_citation"]
                if change == "no_annotations": message["annotations"] = []
                if change == "wrong_url": row["url"] = "https://fabricated.example.ie/menu"
                if change == "wrong_price": row["price_cents"] = 999
                if change == "wrong_quote": row["evidence_quote"] = "Croissant €9.99"
                if change == "wrong_product": row["product_name"] = "Salad"
                if change == "wrong_city": citation["content"] = citation["content"].replace("Dublin", "Cork")
                if change == "wrong_currency":
                    citation["content"] = citation["content"].replace("€", "£")
                    row["evidence_quote"] = row["evidence_quote"].replace("€", "£")
                if change == "same_domain":
                    row["url"] = citation["url"] = "https://first.example.ie/other-menu"
                if change == "same_cafe": row["cafe_name"] = "First Demo Café"
                message["content"] = json.dumps(research)
                pid = await self.classified_photo()
                with patch.object(pricing, "urlopen", return_value=stream(body)):
                    status, result, _ = await self.prices(pid)
                self.assertEqual(status, 200, result)
                self.assertIsNone(result["items"][0]["average_price_cents"])

    async def test_invalid_incomplete_or_mismatched_research_is_rejected(self):
        for change in ["truncated", "invalid_json", "missing_item", "extra_item", "duplicate_item", "float_price", "unsafe_url"]:
            body = response_body()
            message = body["choices"][0]["message"]
            research = json.loads(message["content"])
            if change == "truncated": body["choices"][0]["finish_reason"] = "length"
            if change == "missing_item": research["items"] = []
            if change == "extra_item": research["items"].append({"item_index": 12, "samples": []})
            if change == "duplicate_item": research["items"].append(research["items"][0])
            if change == "float_price": research["items"][0]["samples"][0]["price_cents"] = 3.5
            if change == "unsafe_url": research["items"][0]["samples"][0]["url"] = "javascript:alert(1)"
            message["content"] = "not json" if change == "invalid_json" else json.dumps(research)
            pid = await self.classified_photo()
            with patch.object(pricing, "urlopen", return_value=stream(body)):
                self.assertEqual((await self.prices(pid))[0], 502, change)
            with self.sessions() as db:
                self.assertIsNone(db.get(PhotoPriceResearch, pid))
                self.assertIsNotNone(db.get(PhotoClassification, pid))

    async def test_provider_errors_timeout_and_explicit_retry(self):
        pid = await self.classified_photo()
        for error, status in [(TimeoutError(), 504), (URLError("offline"), 502), (HTTPError("https://provider.test", 402, "private provider details", {}, BytesIO()), 503)]:
            with patch.object(pricing, "urlopen", side_effect=error):
                response = await self.prices(pid)
            self.assertEqual(response[0], status)
            self.assertNotIn("private provider details", str(response[1]))
        with patch.object(pricing, "urlopen", return_value=stream()):
            self.assertEqual((await self.prices(pid))[0], 200)

    async def test_concurrent_requests_only_make_one_provider_call(self):
        pid = await self.classified_photo()
        def slow(*args, **kwargs):
            sleep(0.08)
            return stream()
        with patch.object(pricing, "urlopen", side_effect=slow) as provider:
            first, second = await asyncio.gather(self.prices(pid), self.prices(pid))
            cached = await self.prices(pid)
        self.assertEqual(sorted([first[0], second[0]]), [200, 409])
        self.assertEqual(cached[0], 200)
        self.assertEqual(provider.call_count, 1)

    async def test_cache_expires_after_a_day_and_stale_claim_is_recoverable(self):
        pid = await self.classified_photo()
        with patch.object(pricing, "urlopen", side_effect=lambda *args, **kwargs: stream()) as provider:
            self.assertEqual((await self.prices(pid))[0], 200)
            with self.sessions() as db:
                db.get(PhotoPriceResearch, pid).started_at = time() - 86401
                db.commit()
            self.assertEqual((await self.prices(pid))[0], 200)
            self.assertEqual(provider.call_count, 2)
            with self.sessions() as db:
                row = db.get(PhotoPriceResearch, pid)
                row.result_json = None
                row.started_at = time() - 301
                db.commit()
            self.assertEqual((await self.prices(pid))[0], 200)
            self.assertEqual(provider.call_count, 3)

    async def test_database_error_leaves_manual_flow_and_retry_available(self):
        pid = await self.classified_photo()
        original_commit = Session.commit
        commits = 0
        def fail_result_commit(db):
            nonlocal commits
            commits += 1
            if commits == 2: raise SQLAlchemyError("simulated result save failure")
            return original_commit(db)
        with patch.object(pricing, "urlopen", return_value=stream()), patch.object(Session, "commit", fail_result_commit):
            self.assertEqual((await self.prices(pid))[0], 500)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(PhotoPriceResearch)), 0)
            self.assertIsNotNone(db.get(PhotoClassification, pid))

    async def test_staff_only_and_requires_existing_classification(self):
        self.assertEqual((await self.prices(str(uuid4())))[0], 404)
        pid = await self.upload()
        self.assertEqual((await self.prices(pid))[0], 409)
        self.assertEqual((await self.prices(pid, headers={"cookie": ""}))[0], 401)
        await self.request("POST", "/api/session", headers={"cookie": ""})
        self.assertEqual((await self.prices(pid))[0], 403)

    def test_euro_parser_handles_units_without_floating_point(self):
        self.assertEqual(pricing.quoted_cents("Croissant € 3.50, muffin 4,20 EUR, bun EUR 2.5, roll €4"), {350, 420, 250, 400})
        self.assertEqual(pricing.quoted_cents("Five muffins £3.50 or $4.50"), set())
