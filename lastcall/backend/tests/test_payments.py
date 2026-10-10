"""Temporary SQLite + real ASGI; Stripe network responses are always mocked."""
import asyncio
import hashlib
import hmac
import importlib.util
import json
import os
import threading
import unittest
from contextlib import ExitStack
from copy import deepcopy
from time import time
from unittest.mock import patch
from uuid import uuid4
from urllib.parse import parse_qs

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import BrowserSession, Listing, Order
from app.payment_schemas import CheckoutRequest
from app.services import orders, stripe_payments as payments
from support import ASGITestCase


class PaymentTests(ASGITestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.staff_cookie = self.cookie
        self.cookie = ""
        await self.request("POST", "/api/session")
        self.student_cookie = self.cookie
        _, listings, _ = await self.request("GET", "/api/listings")
        self.listing = listings["listings"][0]
        self.provider = {}
        self.provider_lock = threading.Lock()
        self.calls = []
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.real_client = payments.client
        self.stack.enter_context(patch.object(payments, "client", return_value=object()))
        self.create = self.stack.enter_context(patch.object(payments, "create_session", side_effect=self.create_session))
        self.retrieve = self.stack.enter_context(patch.object(payments, "retrieve_session", side_effect=lambda key: deepcopy(self.provider[key])))
        self.expire = self.stack.enter_context(patch.object(payments, "expire_session", side_effect=self.expire_session))
        self.find = self.stack.enter_context(patch.object(payments, "find_created_session", side_effect=lambda key, *_: deepcopy(self.provider.get(f"cs_test_{key}"))))

    def create_session(self, params, order_id):
        with self.provider_lock:
            self.calls.append(deepcopy(params))
            key = f"cs_test_{order_id}"
            if key not in self.provider:
                line = params["line_items"][0]
                self.provider[key] = {
                    "id": key, "object": "checkout.session", "livemode": False,
                    "mode": "payment", "client_reference_id": order_id, "metadata": params["metadata"],
                    "amount_total": line["quantity"] * line["price_data"]["unit_amount"], "currency": "eur",
                    "status": "open", "payment_status": "unpaid", "payment_intent": None,
                    "url": f"https://checkout.stripe.com/test/{order_id}", "expires_at": params["expires_at"],
                }
            return deepcopy(self.provider[key])

    def expire_session(self, key):
        with self.provider_lock:
            if self.provider[key]["status"] == "open":
                self.provider[key].update(status="expired", url=None)
            return deepcopy(self.provider[key])

    def body(self, **changes):
        return {"listing_id": self.listing["id"], "quantity": 1, "request_id": str(uuid4()), **changes}

    async def buy(self, **changes):
        status, result, _ = await self.request("POST", "/api/checkout/create-session", self.body(**changes))
        self.assertEqual(status, 200, result)
        return result["order_id"]

    def stock(self):
        with self.sessions() as db:
            return db.get(Listing, self.listing["id"]).quantity_available

    async def webhook(self, order_id, *, kind="checkout.session.completed", **changes):
        key = f"cs_test_{order_id}"
        session = deepcopy(self.provider[key])
        if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            session.update(status="complete", payment_status="paid", payment_intent="pi_test_payment", url=None)
        elif kind == "checkout.session.expired":
            session.update(status="expired", payment_status="unpaid", url=None)
        session.update(changes)
        event = {"id": f"evt_{uuid4()}", "type": kind, "livemode": False, "data": {"object": session}}
        with patch.object(payments, "verify_event", return_value=event) as verify:
            result = await self.request("POST", "/api/stripe/webhook", event, {"stripe-signature": "mocked-in-this-test"})
            verify.assert_called_once()
        return result

    async def new_student_cookie(self):
        previous = self.cookie
        self.cookie = ""
        await self.request("POST", "/api/session")
        result = self.cookie
        self.cookie = previous
        return result

    async def test_purchase_delayed_webhook_collection_and_duplicate_events(self):
        initial = self.stock()
        order_id = await self.buy(quantity=2)
        self.assertEqual(self.stock(), initial - 2)
        _, pending, headers = await self.request("GET", f"/api/orders/{order_id}")
        self.assertEqual(pending["status"], "pending_payment")
        self.assertIsNone(pending["collection_code"])
        self.assertEqual(headers[b"cache-control"], b"no-store")
        params = self.calls[0]
        self.assertEqual(params["line_items"][0]["price_data"]["unit_amount"], self.listing["price_cents"])
        self.assertEqual(params["payment_method_types"], ["card"])
        self.assertEqual(params["mode"], "payment")
        self.assertNotIn("shipping_address_collection", params)
        self.assertEqual((await self.webhook(order_id))[0], 200)
        _, paid, _ = await self.request("GET", f"/api/orders/{order_id}")
        self.assertEqual(paid["status"], "ready_for_collection")
        self.assertEqual(len(paid["collection_code"]), 10)
        self.assertEqual(paid["total_price_cents"], 2 * self.listing["price_cents"])
        self.assertEqual(paid["cafe_name"], self.listing["cafe_name"])
        _, cafe, _ = await self.request("GET", "/api/staff/orders", headers={"cookie": self.staff_cookie})
        self.assertEqual(cafe["orders"][0]["id"], order_id)
        self.assertEqual((await self.webhook(order_id))[0], 200)
        _, same, _ = await self.request("GET", f"/api/orders/{order_id}")
        self.assertEqual(same["collection_code"], paid["collection_code"])
        self.assertEqual(self.stock(), initial - 2)
        status, collected, _ = await self.request("POST", f"/api/orders/{order_id}/collect", {"collection_code": paid["collection_code"].lower()}, {"cookie": self.staff_cookie})
        self.assertEqual(status, 200, collected)
        self.assertEqual(collected["status"], "collected")
        self.assertIsNotNone(collected["collected_at"])
        self.assertEqual((await self.webhook(order_id))[0], 200)
        self.assertEqual((await self.request("GET", f"/api/orders/{order_id}"))[1]["status"], "collected")
        self.assertEqual(self.stock(), initial - 2)

    async def test_cancel_expires_stripe_session_and_releases_once(self):
        initial = self.stock()
        order_id = await self.buy()
        status, result, _ = await self.request("POST", f"/api/orders/{order_id}/cancel")
        self.assertEqual(status, 200, result)
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["checkout_url"])
        self.assertEqual(self.stock(), initial)
        await self.request("POST", f"/api/orders/{order_id}/cancel")
        await self.webhook(order_id, kind="checkout.session.expired")
        self.assertEqual(self.stock(), initial)

    async def test_expiry_cleanup_after_restart_is_idempotent(self):
        initial = self.stock()
        order_id = await self.buy()
        with self.sessions() as db:
            db.execute(update(Order).where(Order.id == order_id).values(reservation_expires_at=time() - 1))
            db.commit()
        await asyncio.to_thread(orders.cleanup_reservations, self.sessions)
        await asyncio.to_thread(orders.cleanup_reservations, self.sessions)
        self.assertEqual(self.stock(), initial)
        self.assertEqual((await self.request("GET", f"/api/orders/{order_id}"))[1]["status"], "expired")

    async def test_cleanup_and_cancel_never_release_paid_session_waiting_for_webhook(self):
        initial = self.stock()
        order_id = await self.buy()
        self.provider[f"cs_test_{order_id}"].update(status="complete", payment_status="paid", url=None)
        with self.sessions() as db:
            db.execute(update(Order).where(Order.id == order_id).values(reservation_expires_at=time() - 1))
            db.commit()
        await asyncio.to_thread(orders.cleanup_reservations, self.sessions)
        status, result, _ = await self.request("POST", f"/api/orders/{order_id}/cancel")
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "pending_payment")
        self.assertIsNone(result["collection_code"])
        self.assertEqual(self.stock(), initial - 1)
        await self.webhook(order_id)
        self.assertEqual((await self.request("GET", f"/api/orders/{order_id}"))[1]["status"], "ready_for_collection")

    async def test_insufficient_stock_validation_and_price_tampering(self):
        initial = self.stock()
        for changes, expected in [({"quantity": initial + 1}, 409), ({"quantity": 0}, 422), ({"quantity": True}, 422), ({"quantity": 1.5}, 422), ({"price_cents": 1}, 422), ({"listing_id": str(uuid4())}, 404)]:
            status, _, _ = await self.request("POST", "/api/checkout/create-session", self.body(**changes))
            self.assertEqual(status, expected, changes)
        self.assertEqual(self.stock(), initial)
        self.create.assert_not_called()

    async def test_concurrent_students_cannot_reserve_same_last_unit(self):
        with self.sessions() as db:
            db.execute(update(Listing).where(Listing.id == self.listing["id"]).values(quantity_available=1)); db.commit()
        other = await self.new_student_cookie()
        results = await asyncio.gather(
            self.request("POST", "/api/checkout/create-session", self.body()),
            self.request("POST", "/api/checkout/create-session", self.body(), {"cookie": other}),
        )
        self.assertEqual(sorted(result[0] for result in results), [200, 409], results)
        self.assertEqual(self.stock(), 0)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Order)), 1)

    async def test_duplicate_checkout_concurrent_and_reused_key(self):
        initial, body = self.stock(), self.body(quantity=2)
        results = await asyncio.gather(*[self.request("POST", "/api/checkout/create-session", body) for _ in range(2)])
        self.assertEqual([result[0] for result in results], [200, 200], results)
        self.assertEqual(results[0][1], results[1][1])
        self.assertEqual(self.stock(), initial - 2)
        self.assertEqual(len(self.provider), 1)
        status, _, _ = await self.request("POST", "/api/checkout/create-session", {**body, "quantity": 1})
        self.assertEqual(status, 409)

    async def test_invalid_code_rate_limiting_and_duplicate_collection(self):
        order_id = await self.buy()
        path = f"/api/orders/{order_id}/collect"
        staff = {"cookie": self.staff_cookie}
        self.assertEqual((await self.request("POST", path, {"collection_code": "WRONG"}, staff))[0], 409)
        await self.webhook(order_id)
        for code in ["WRONG", "🥐", "123", "WRONG"]:
            self.assertEqual((await self.request("POST", path, {"collection_code": code}, staff))[0], 422)
        self.assertEqual((await self.request("POST", path, {"collection_code": "WRONG"}, staff))[0], 429)
        second = await self.buy()
        await self.webhook(second)
        code = (await self.request("GET", f"/api/orders/{second}"))[1]["collection_code"]
        self.assertEqual((await self.request("POST", f"/api/orders/{second}/collect", {"collection_code": code}, staff))[0], 200)
        self.assertEqual((await self.request("POST", f"/api/orders/{second}/collect", {"collection_code": code}, staff))[0], 409)

    async def test_student_ownership_staff_authorization_and_cross_cafe(self):
        order_id = await self.buy()
        other = {"cookie": await self.new_student_cookie()}
        self.assertEqual((await self.request("GET", "/api/orders", headers=other))[1]["total"], 0)
        for method, path in [("GET", f"/api/orders/{order_id}"), ("POST", f"/api/orders/{order_id}/cancel"), ("POST", f"/api/orders/{order_id}/retry")]:
            self.assertEqual((await self.request(method, path, headers=other))[0], 404)
        self.assertEqual((await self.request("GET", "/api/orders", headers={"cookie": ""}))[0], 401)
        self.assertEqual((await self.request("GET", "/api/staff/orders"))[0], 403)
        self.assertEqual((await self.request("POST", f"/api/orders/{order_id}/collect", {"collection_code": "anything"}))[0], 403)
        await self.webhook(order_id)
        with self.sessions() as db:
            db.execute(update(Order).where(Order.id == order_id).values(cafe_id="another-cafe")); db.commit()
        self.assertEqual((await self.request("GET", "/api/staff/orders", headers={"cookie": self.staff_cookie}))[1]["total"], 0)
        self.assertEqual((await self.request("POST", f"/api/orders/{order_id}/collect", {"collection_code": "anything"}, {"cookie": self.staff_cookie}))[0], 404)

    async def test_staff_login_logout_cookie_flags_and_csrf(self):
        self.assertEqual((await self.request("POST", "/api/staff/login", {"access_code": "wrong"}))[0], 403)
        status, _, headers = await self.request("POST", "/api/staff/login", {"access_code": "test-only-staff-code"})
        self.assertEqual(status, 200)
        self.assertIn(b"HttpOnly", headers[b"set-cookie"])
        self.assertIn(b"SameSite=lax", headers[b"set-cookie"])
        self.assertEqual((await self.request("GET", "/api/staff/orders"))[0], 200)
        self.assertEqual((await self.request("POST", "/api/staff/logout"))[0], 200)
        self.assertEqual((await self.request("GET", "/api/staff/orders"))[0], 403)
        self.assertEqual((await self.request("POST", "/api/session", headers={"origin": "https://attacker.example"}))[0], 403)
        self.assertEqual((await self.request("POST", "/api/session", headers={"origin": "http://localhost:5173"}))[0], 200)

    async def test_existing_staff_writes_require_access(self):
        self.assertEqual((await self.request("PATCH", f'/api/listings/{self.listing["id"]}', {"quantity_available": 9, "expected_quantity": self.stock()}))[0], 403)
        self.assertEqual((await self.request("POST", "/api/listings", {"photo_id": str(uuid4()), "items": [self.item()]}))[0], 403)
        self.assertEqual((await self.request("POST", f"/api/photos/{uuid4()}/classify"))[0], 403)

    async def test_bad_webhook_rejected_and_unpaid_completed_not_fulfilled(self):
        order_id = await self.buy()
        initial = self.stock()
        for change in [{"amount_total": 1}, {"currency": "usd"}, {"id": "cs_test_wrong"}, {"livemode": True}, {"client_reference_id": "wrong"}, {"metadata": {"order_id": order_id, "cafe_id": "another-cafe"}}]:
            self.assertEqual((await self.webhook(order_id, **change))[0], 400, change)
        self.assertEqual((await self.webhook(order_id, payment_status="unpaid"))[0], 200)
        self.assertEqual((await self.request("GET", f"/api/orders/{order_id}"))[1]["status"], "pending_payment")
        self.assertEqual(self.stock(), initial)
        with patch.object(payments, "verify_event", side_effect=HTTPException(400, "Invalid signature")):
            self.assertEqual((await self.request("POST", "/api/stripe/webhook", {}))[0], 400)

    async def test_creation_failure_releases_and_ambiguous_timeout_recovers(self):
        initial = self.stock()
        self.create.side_effect = payments.PaymentError(definitive=True)
        self.assertEqual((await self.request("POST", "/api/checkout/create-session", self.body()))[0], 502)
        self.assertEqual(self.stock(), initial)
        _, result, _ = await self.request("GET", "/api/orders")
        self.assertEqual(result["orders"][0]["status"], "payment_failed")

        def lost_response(params, order_id):
            self.create_session(params, order_id)
            raise payments.PaymentError()
        self.create.side_effect = lost_response
        body = self.body()
        self.assertEqual((await self.request("POST", "/api/checkout/create-session", body))[0], 502)
        self.assertEqual(self.stock(), initial - 1)
        self.create.side_effect = self.create_session
        status, _, _ = await self.request("POST", "/api/checkout/create-session", body)
        self.assertEqual(status, 200)
        self.assertEqual(self.stock(), initial - 1)

    async def test_unknown_session_after_crash_is_found_before_expiry_release(self):
        initial = self.stock()
        order_id = await self.buy()
        with self.sessions() as db:
            db.execute(update(Order).where(Order.id == order_id).values(stripe_checkout_session_id=None, checkout_url=None, created_at=time()-2000, reservation_expires_at=time()-1)); db.commit()
        await asyncio.to_thread(orders.cleanup_reservations, self.sessions)
        self.assertEqual(self.stock(), initial)
        self.assertEqual(self.provider[f"cs_test_{order_id}"]["status"], "expired")

    async def test_cleanup_provider_outage_keeps_reservation(self):
        order_id = await self.buy()
        initial = self.stock()
        with self.sessions() as db:
            db.execute(update(Order).where(Order.id == order_id).values(reservation_expires_at=time()-1)); db.commit()
        self.retrieve.side_effect = payments.PaymentError()
        with self.assertLogs("app.services.orders", level="WARNING"):
            await asyncio.to_thread(orders.cleanup_reservations, self.sessions)
        self.assertEqual(self.stock(), initial)
        self.assertEqual((await self.request("GET", f"/api/orders/{order_id}"))[1]["status"], "pending_payment")

    async def test_database_reservation_failure_rolls_back_stock(self):
        initial = self.stock()
        with self.sessions() as db:
            owner = db.scalar(select(BrowserSession.id))
            with patch.object(db, "commit", side_effect=SQLAlchemyError("failed commit")):
                with self.assertRaises(SQLAlchemyError):
                    orders.reserve(db, owner, CheckoutRequest.model_validate(self.body()))
            db.rollback()
        self.assertEqual(self.stock(), initial)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Order)), 0)

    async def test_async_failure_and_expired_events_release_once(self):
        initial = self.stock()
        order_id = await self.buy()
        for _ in range(2):
            self.assertEqual((await self.webhook(order_id, kind="checkout.session.async_payment_failed"))[0], 200)
        self.assertEqual(self.stock(), initial)
        second = await self.buy()
        for _ in range(2):
            self.assertEqual((await self.webhook(second, kind="checkout.session.expired"))[0], 200)
        self.assertEqual(self.stock(), initial)

    async def test_paid_webhook_recovers_unbound_session_after_creation_response_loss(self):
        order_id = await self.buy()
        with self.sessions() as db:
            db.execute(update(Order).where(Order.id == order_id).values(stripe_checkout_session_id=None, checkout_url=None)); db.commit()
        self.assertEqual((await self.webhook(order_id))[0], 200)
        self.assertEqual((await self.request("GET", f"/api/orders/{order_id}"))[1]["status"], "ready_for_collection")

    def test_live_and_missing_keys_are_rejected(self):
        for key in ["", "sk_live_test_only_fake"]:
            with patch.dict(os.environ, {"STRIPE_SECRET_KEY": key}):
                with self.assertRaises(HTTPException) as caught:
                    self.real_client()
                self.assertEqual(caught.exception.status_code, 503)


@unittest.skipUnless(importlib.util.find_spec("stripe"), "Official Stripe SDK is not installed in this environment")
class StripeCheckoutIntegrationTests(ASGITestCase):
    async def test_checkout_route_uses_real_sdk_and_signed_webhook(self):
        import stripe
        _, listings, _ = await self.request("GET", "/api/listings")
        listing = listings["listings"][0]
        secret = "whsec_unit_test_only"
        provider_session = {}

        def respond(transport, method, url, headers, post_data=None):
            self.assertEqual(method, "post")
            self.assertEqual(url, "https://api.stripe.com/v1/checkout/sessions")
            params = parse_qs(post_data)
            order_id = params["client_reference_id"][0]
            self.assertIn(f"lastcall-order-{order_id}", headers.values())
            self.assertEqual(params["line_items[0][price_data][unit_amount]"][0], str(listing["price_cents"]))
            self.assertEqual(params["line_items[0][quantity]"][0], "2")
            provider_session.update({
                "id": f"cs_test_{order_id}", "object": "checkout.session", "livemode": False,
                "mode": "payment", "client_reference_id": order_id,
                "metadata": {"order_id": order_id, "cafe_id": listing["cafe_id"]},
                "amount_total": 2 * listing["price_cents"], "currency": "eur",
                "status": "open", "payment_status": "unpaid",
                "url": "https://checkout.stripe.com/test-regression",
            })
            return json.dumps(provider_session).encode(), 200, {}

        # Mock only outbound HTTP. Client creation, SDK encoding, API routing,
        # reservations, response validation, and signature verification are real.
        with patch.dict(os.environ, {"STRIPE_SECRET_KEY": "sk_test_unit_test_only", "STRIPE_WEBHOOK_SECRET": secret}), \
             patch.object(stripe.RequestsClient, "request", autospec=True, side_effect=respond):
            status, checkout, headers = await self.request("POST", "/api/checkout/create-session", {
                "listing_id": listing["id"], "quantity": 2, "request_id": str(uuid4()),
            }, {"origin": "http://localhost:5173"})
            self.assertEqual(status, 200, checkout)
            self.assertEqual(checkout["checkout_url"], provider_session["url"])
            self.assertEqual(headers[b"access-control-allow-origin"], b"http://localhost:5173")
            self.assertEqual(headers[b"access-control-allow-credentials"], b"true")
            order_id = checkout["order_id"]
            _, pending, _ = await self.request("GET", f"/api/orders/{order_id}")
            self.assertEqual(pending["status"], "pending_payment")
            self.assertIsNone(pending["collection_code"])
            provider_session.update(status="complete", payment_status="paid", payment_intent="pi_test_fixture", url=None)
            payload = json.dumps({"id": "evt_test_paid", "object": "event", "livemode": False,
                                  "type": "checkout.session.completed", "data": {"object": provider_session}}).encode()
            timestamp = int(time())
            signature = hmac.new(secret.encode(), str(timestamp).encode() + b"." + payload, hashlib.sha256).hexdigest()
            for _ in range(2):
                result, response, _ = await self.request("POST", "/api/stripe/webhook", payload,
                    {"stripe-signature": f"t={timestamp},v1={signature}", "content-type": "application/json"})
                self.assertEqual(result, 200, response)
            _, paid, _ = await self.request("GET", f"/api/orders/{order_id}")
            self.assertEqual(paid["status"], "ready_for_collection")
            self.assertEqual(len(paid["collection_code"]), 10)
            with self.sessions() as db:
                self.assertEqual(db.get(Listing, listing["id"]).quantity_available, listing["quantity_available"] - 2)


@unittest.skipUnless(importlib.util.find_spec("stripe"), "Official Stripe SDK is not installed in this environment")
class StripeSDKTests(unittest.TestCase):
    def test_real_sdk_signature_verification_and_tampering(self):
        secret = "whsec_unit_test_only"
        payload = b'{"id":"evt_test","object":"event","type":"checkout.session.completed","livemode":false,"data":{"object":{}}}'
        timestamp = int(time())
        def signature(at, body):
            digest = hmac.new(secret.encode(), str(at).encode()+b"."+body, hashlib.sha256).hexdigest()
            return f"t={at},v1={digest}"
        with patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": secret}):
            self.assertEqual(payments.verify_event(payload, signature(timestamp, payload))["id"], "evt_test")
            for body, sig in [(payload+b" ", signature(timestamp, payload)), (payload, "invalid"), (payload, signature(timestamp-600, payload))]:
                with self.assertRaises(HTTPException) as caught:
                    payments.verify_event(body, sig)
                self.assertEqual(caught.exception.status_code, 400)

    def test_official_sdk_session_params_and_idempotency(self):
        import stripe
        # Exercise the actual SDK's request encoding with a mocked HTTP transport.
        transport = stripe.RequestsClient(timeout=15)
        payload = json.dumps({"id": "cs_test_fixture", "object": "checkout.session", "url": "https://checkout.stripe.com/test", "livemode": False}).encode()
        with patch.dict(os.environ, {"STRIPE_SECRET_KEY": "sk_test_unit_test_only", "STRIPE_WEBHOOK_SECRET": "whsec_unit_test_only"}), \
             patch.object(stripe, "RequestsClient", return_value=transport), \
             patch.object(transport, "request", return_value=(payload, 200, {})) as request:
            result = payments.create_session({"mode": "payment", "payment_method_types": ["card"]}, "fixture-order")
            self.assertEqual(result["id"], "cs_test_fixture")
            arguments = request.call_args
            self.assertIn("lastcall-order-fixture-order", str(arguments))
            self.assertIn("mode=payment", str(arguments))
