import json
import logging
import secrets
from time import time
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.config import CAFE_ID, cafe_name, collection_location, frontend_url
from app.models import Listing, Order
from app.payment_schemas import CheckoutRequest, OrderResponse
from app.services import stripe_payments as payments

logger = logging.getLogger(__name__)
RESERVATION_SECONDS = 31 * 60  # Stripe requires at least 30 minutes at creation.


def public_order(order: Order) -> OrderResponse:
    result = OrderResponse.model_validate(order)
    if order.status not in ("ready_for_collection", "collected"):
        result.collection_code = None
    if order.status != "pending_payment":
        result.checkout_url = None
    return result


def reserve(db: Session, student_id: str, body: CheckoutRequest) -> Order:
    # SQLite's write transaction serializes both the idempotency check and stock
    # deduction. Network requests are always made after this short transaction.
    db.rollback()
    db.execute(text("BEGIN IMMEDIATE"))
    existing = db.scalar(select(Order).where(Order.student_id == student_id, Order.request_id == str(body.request_id)))
    if existing:
        if existing.listing_id != str(body.listing_id) or existing.quantity != body.quantity:
            db.rollback()
            raise HTTPException(409, "This checkout request was already used for a different selection.")
        db.commit()
        return existing
    listing = db.get(Listing, str(body.listing_id))
    if listing is None or listing.cafe_id != CAFE_ID:
        db.rollback()
        raise HTTPException(404, "Offer not found.")
    total = listing.price_cents * body.quantity
    if listing.currency != "eur" or total < 50 or total > 99999999:
        db.rollback()
        raise HTTPException(422, "Checkout requires a EUR total between €0.50 and €999,999.99.")
    changed = db.execute(update(Listing).where(
        Listing.id == listing.id, Listing.quantity_available >= body.quantity,
    ).values(quantity_available=Listing.quantity_available - body.quantity))
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "There is not enough stock for that quantity. Refresh the offers and try again.")
    now = time()
    order_id = str(uuid4())
    params = {
        "mode": "payment", "payment_method_types": ["card"],
        "client_reference_id": order_id,
        "metadata": {"order_id": order_id, "cafe_id": listing.cafe_id},
        "payment_intent_data": {"metadata": {"order_id": order_id}},
        "line_items": [{"quantity": body.quantity, "price_data": {
            "currency": "eur", "unit_amount": listing.price_cents,
            "product_data": {"name": listing.name, "description": f"Collect at {collection_location()}"},
        }}],
        "success_url": f"{frontend_url()}/orders/{order_id}",
        "cancel_url": f"{frontend_url()}/orders/{order_id}?cancelled=1",
        "expires_at": int(now) + RESERVATION_SECONDS,
    }
    order = Order(id=order_id, student_id=student_id, request_id=str(body.request_id),
                  cafe_id=listing.cafe_id, cafe_name=cafe_name(), collection_location=collection_location(),
                  listing_id=listing.id, product_name=listing.name, photo_id=listing.photo_id,
                  quantity=body.quantity, unit_price_cents=listing.price_cents, total_price_cents=total,
                  checkout_params=json.dumps(params), created_at=now, reservation_expires_at=params["expires_at"])
    db.add(order)
    db.commit()
    return order


def matches(order: Order, session) -> bool:
    return (
        session.get("livemode") is False
        and session.get("mode") == "payment"
        and session.get("client_reference_id") == order.id
        and session.get("metadata", {}).get("order_id") == order.id
        and session.get("metadata", {}).get("cafe_id") == order.cafe_id
        and session.get("amount_total") == order.total_price_cents
        and session.get("currency") == "eur"
        and isinstance(session.get("id"), str) and session["id"].startswith("cs_test_")
        and order.stripe_checkout_session_id in (None, session["id"])
    )


def bind_session(db: Session, order: Order, session) -> None:
    if not matches(order, session):
        raise HTTPException(409, "Payment session does not match this order.")
    bound = db.execute(update(Order).where(Order.id == order.id,
        (Order.stripe_checkout_session_id.is_(None)) | (Order.stripe_checkout_session_id == session["id"])
    ).values(stripe_checkout_session_id=session["id"], checkout_url=session.get("url")))
    if not bound.rowcount:
        db.rollback()
        raise HTTPException(409, "A different payment session is already associated with this order.")
    db.commit()
    db.refresh(order)


def release(db: Session, order_id: str, status: str) -> None:
    # The conditional transition is also the inventory lock: only one caller can
    # release a reservation. Paid/collected orders can never return stock here.
    row = db.execute(update(Order).where(Order.id == order_id, Order.status == "pending_payment")
                     .values(status=status, checkout_url=None).returning(Order.listing_id, Order.quantity)).first()
    if row:
        db.execute(update(Listing).where(Listing.id == row.listing_id)
                   .values(quantity_available=Listing.quantity_available + row.quantity))
    db.commit()


def checkout(db: Session, order: Order) -> Order:
    if order.status != "pending_payment":
        return order
    if order.reservation_expires_at <= time():
        reconcile(db, order)
        return order
    if order.stripe_checkout_session_id:
        return order
    order_id, params = order.id, json.loads(order.checkout_params)
    db.rollback()
    try:
        session = payments.create_session(params, order_id)
    except payments.PaymentError as exc:
        if exc.definitive:
            # A prior ambiguous request may have created a session. Confirm its
            # absence before releasing; never equate a timeout with non-payment.
            recovered = payments.find_created_session(order_id, order.created_at, order.reservation_expires_at)
            if recovered is not None:
                bind_session(db, order, recovered)
                return order
            release(db, order_id, "payment_failed")
        raise HTTPException(502, "Could not start Stripe Checkout. Open My Orders to retry or cancel this reservation.") from exc
    bind_session(db, order, session)
    return order


def reconcile(db: Session, order: Order, *, cancel: bool = False) -> None:
    if order.status != "pending_payment":
        return
    order_id, session_id = order.id, order.stripe_checkout_session_id
    created_at, expires_at = order.created_at, order.reservation_expires_at
    db.rollback()
    if session_id:
        session = payments.retrieve_session(session_id)
    else:
        # Wait for any in-flight creation request before treating absence as
        # definitive. Normal cancellation retries are available on My Orders.
        if time() < created_at + 90:
            raise HTTPException(409, "Checkout is still starting. Wait a moment, then retry or cancel.")
        session = payments.find_created_session(order_id, created_at, expires_at)
        if session is None:
            release(db, order_id, "cancelled" if cancel else "expired")
            db.refresh(order)
            return
    if not matches(order, session):
        raise HTTPException(409, "Payment session does not match this order.")
    if session.get("status") == "open":
        session = payments.expire_session(session["id"])
        if not matches(order, session):
            raise HTTPException(409, "Payment session does not match this order.")
    bind_session(db, order, session)
    if session.get("status") == "expired" and session.get("payment_status") == "unpaid":
        release(db, order_id, "cancelled" if cancel else "expired")
    # A complete/paid session stays reserved until its verified webhook arrives.
    db.refresh(order)


def process_event(db: Session, event) -> None:
    supported = {"checkout.session.completed", "checkout.session.async_payment_succeeded",
                 "checkout.session.async_payment_failed", "checkout.session.expired"}
    if event.get("type") not in supported:
        return
    if event.get("livemode") is not False:
        raise HTTPException(400, "Only Stripe test-mode events are accepted.")
    session = event.get("data", {}).get("object", {})
    order_id = session.get("metadata", {}).get("order_id")
    if not order_id:
        return  # Other Checkout integrations can share the same Stripe account.
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(409, "Order not found. Retry this event after order creation completes.")
    if not matches(order, session):
        raise HTTPException(400, "Stripe event does not match the order, amount, currency or session.")
    # A verified event may recover a session whose creation response was lost.
    bind_session(db, order, session)
    if event["type"] in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if session.get("payment_status") != "paid" or session.get("status") != "complete":
            return
        if order.status in ("ready_for_collection", "collected"):
            return
        if order.status != "pending_payment":
            raise HTTPException(409, "Payment received for a released order; staff reconciliation is required.")
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
        db.execute(update(Order).where(Order.id == order.id, Order.status == "pending_payment").values(
            status="ready_for_collection", collection_code=code, paid_at=time(),
            stripe_payment_intent_id=session.get("payment_intent"), checkout_url=None,
        ))
        db.commit()  # Inventory was deducted once, when the order was reserved.
    elif event["type"] == "checkout.session.expired" and session.get("status") == "expired" and session.get("payment_status") == "unpaid":
        release(db, order.id, "expired")
    elif event["type"] == "checkout.session.async_payment_failed" and session.get("payment_status") == "unpaid":
        release(db, order.id, "payment_failed")


def cleanup_reservations(sessions) -> None:
    try:
        with sessions() as db:
            ids = list(db.scalars(select(Order.id).where(
                Order.status == "pending_payment", Order.reservation_expires_at <= time(),
            )))
    except Exception:
        logger.warning("Could not load overdue reservations; will retry")
        return
    for order_id in ids:
        try:
            with sessions() as db:
                reconcile(db, db.get(Order, order_id))
        except Exception:
            # Keep inventory reserved during outages and retry on the next tick.
            # Do not log SDK exceptions; they can contain payment/customer data.
            logger.warning("Could not reconcile reservation %s; will retry", order_id)
