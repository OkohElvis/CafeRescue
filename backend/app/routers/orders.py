import secrets
from time import time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.database import get_db
from app.models import BrowserSession, Order
from app.payment_schemas import CheckoutRequest, CheckoutResponse, CollectRequest, OrderResponse, OrdersResponse
from app.services.access import rate_limit, require_staff, require_student
from app.services import orders, stripe_payments as payments

router = APIRouter(tags=["orders"])
DB = Annotated[Session, Depends(get_db)]
Student = Annotated[BrowserSession, Depends(require_student)]
Staff = Annotated[BrowserSession, Depends(require_staff)]


def owned_order(db: Session, order_id: UUID, student: BrowserSession) -> Order:
    order = db.scalar(select(Order).where(Order.id == str(order_id), Order.student_id == student.id))
    if order is None:
        raise HTTPException(404, "Order not found in this browser's orders.")
    return order


@router.post("/checkout/create-session", response_model=CheckoutResponse)
def create_checkout(body: CheckoutRequest, student: Student, db: DB):
    payments.client()  # Fail configuration checks before reserving inventory.
    student_id = student.id
    rate_limit(db, f"checkout:{student_id}", 20, 300)
    order = orders.reserve(db, student_id, body)
    order = orders.checkout(db, order)
    return CheckoutResponse(order_id=order.id, checkout_url=order.checkout_url if order.status == "pending_payment" else None)


@router.get("/orders", response_model=OrdersResponse)
def my_orders(student: Student, db: DB):
    rows = db.scalars(select(Order).where(Order.student_id == student.id).order_by(Order.created_at.desc())).all()
    return OrdersResponse(orders=[orders.public_order(row) for row in rows], total=len(rows))


@router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: UUID, student: Student, db: DB):
    return orders.public_order(owned_order(db, order_id, student))


@router.post("/orders/{order_id}/retry", response_model=CheckoutResponse)
def retry_checkout(order_id: UUID, student: Student, db: DB):
    rate_limit(db, f"checkout:{student.id}", 20, 300)
    order = orders.checkout(db, owned_order(db, order_id, student))
    return CheckoutResponse(order_id=order.id, checkout_url=order.checkout_url if order.status == "pending_payment" else None)


@router.post("/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_checkout(order_id: UUID, student: Student, db: DB):
    rate_limit(db, f"cancel:{student.id}", 20, 300)
    order = owned_order(db, order_id, student)
    orders.reconcile(db, order, cancel=True)
    return orders.public_order(order)


@router.get("/staff/orders", response_model=OrdersResponse)
def staff_orders(staff: Staff, db: DB):
    rows = db.scalars(select(Order).where(
        Order.cafe_id == staff.staff_cafe_id, Order.status.in_(["ready_for_collection", "collected"]),
    ).order_by(Order.created_at.desc())).all()
    return OrdersResponse(orders=[orders.public_order(row) for row in rows], total=len(rows))


@router.post("/orders/{order_id}/collect", response_model=OrderResponse)
def collect_order(order_id: UUID, body: CollectRequest, staff: Staff, db: DB):
    # Limit per order across staff sessions, plus a café-wide ceiling. Creating
    # another browser session cannot reset the code's attempt counter.
    rate_limit(db, f"collect-cafe:{staff.staff_cafe_id}", 100, 300)
    rate_limit(db, f"collect-order:{order_id}", 5, 300)
    order = db.scalar(select(Order).where(Order.id == str(order_id), Order.cafe_id == staff.staff_cafe_id))
    if order is None:
        raise HTTPException(404, "Order not found for this café.")
    if order.status != "ready_for_collection":
        raise HTTPException(409, "Only paid orders awaiting collection can be collected.")
    if not order.collection_code or not secrets.compare_digest(body.collection_code.upper().encode(), order.collection_code.encode()):
        raise HTTPException(422, "Collection code does not match.")
    changed = db.execute(update(Order).where(Order.id == order.id, Order.status == "ready_for_collection")
                         .values(status="collected", collected_at=time()))
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "This order has already been collected.")
    db.commit()
    db.refresh(order)
    return orders.public_order(order)


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request, db: DB):
    payload = await request.body()
    if len(payload) > 1024 * 1024:
        raise HTTPException(413, "Webhook payload too large.")
    event = payments.verify_event(payload, request.headers.get("stripe-signature", ""))
    await run_in_threadpool(orders.process_event, db, event)
    return {"received": True}
