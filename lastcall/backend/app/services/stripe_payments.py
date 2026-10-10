"""All Stripe SDK calls live here. Order/inventory decisions live in orders.py."""
import os
from fastapi import HTTPException


class PaymentError(Exception):
    def __init__(self, *, definitive: bool = False):
        self.definitive = definitive


def sdk():
    try:
        import stripe
    except ImportError as exc:
        raise HTTPException(503, "Payments need the Stripe SDK. Install backend requirements first.") from exc
    return stripe


def client():
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if not key.startswith("sk_test_"):
        raise HTTPException(503, "Payments are not configured. Set a Stripe test secret key on the backend.")
    if not os.getenv("STRIPE_WEBHOOK_SECRET", "").startswith("whsec_"):
        raise HTTPException(503, "Configure the Stripe webhook signing secret before accepting test payments.")
    stripe = sdk()
    # RequestsClient supports per-request timeouts; UrllibClient does not.
    return stripe.StripeClient(key, http_client=stripe.RequestsClient(timeout=15), max_network_retries=1)


def create_session(params: dict, order_id: str):
    stripe = sdk()
    try:
        return client().v1.checkout.sessions.create(params, options={"idempotency_key": f"lastcall-order-{order_id}"})
    except (stripe.InvalidRequestError, stripe.AuthenticationError, stripe.PermissionError) as exc:
        raise PaymentError(definitive=True) from exc
    except stripe.StripeError as exc:
        # A connection error/5xx can happen AFTER Stripe created the session.
        raise PaymentError() from exc


def retrieve_session(session_id: str):
    stripe = sdk()
    try:
        return client().v1.checkout.sessions.retrieve(session_id)
    except stripe.StripeError as exc:
        raise PaymentError() from exc


def expire_session(session_id: str):
    stripe = sdk()
    try:
        return client().v1.checkout.sessions.expire(session_id)
    except stripe.InvalidRequestError:
        # Payment may have completed between retrieval and expiration.
        return retrieve_session(session_id)
    except stripe.StripeError as exc:
        raise PaymentError() from exc


def find_created_session(order_id: str, created_at: float, expires_at: float):
    """Recover a session whose create response was lost, including after restart."""
    stripe = sdk()
    try:
        sessions = client().v1.checkout.sessions.list({
            "created": {"gte": int(created_at) - 5, "lte": int(expires_at)}, "limit": 100,
        })
        return next((item for item in sessions.auto_paging_iter() if item.get("client_reference_id") == order_id), None)
    except stripe.StripeError as exc:
        raise PaymentError() from exc


def verify_event(payload: bytes, signature: str):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if not secret.startswith("whsec_"):
        raise HTTPException(503, "Stripe webhook signing secret is not configured.")
    stripe = sdk()
    try:
        return stripe.Webhook.construct_event(payload, signature, secret)
    except (ValueError, TypeError, AttributeError, stripe.SignatureVerificationError) as exc:
        raise HTTPException(400, "Invalid Stripe webhook signature or payload.") from exc
