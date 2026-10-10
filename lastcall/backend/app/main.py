from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextlib import suppress
import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal, engine, initialize_database
from app.routers.listings import router as listings_router
from app.routers.photos import router as photos_router
from app.routers.pi import router as pi_router
from app.routers.pricing import router as pricing_router
from app.routers.classification import router as classification_router
from app.schemas import HealthResponse
from app.services.seed import seed_demo_listings
from app.config import allowed_origins
from app.routers.orders import router as orders_router
from app.routers.sessions import router as sessions_router
from app.services.orders import cleanup_reservations
from app.services.stripe_payments import PaymentError


async def reservation_maintenance():
    while True:
        await asyncio.sleep(60)
        await asyncio.to_thread(cleanup_reservations, SessionLocal)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Importing the routers registers the models with Base.metadata.
    initialize_database(engine)
    with SessionLocal() as db:
        seed_demo_listings(db)
    maintenance = asyncio.create_task(reservation_maintenance())
    try:
        yield
    finally:
        maintenance.cancel()
        with suppress(asyncio.CancelledError):
            await maintenance
        engine.dispose()


app = FastAPI(title="LastCall API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Accept", "Content-Type"],
)
app.include_router(listings_router, prefix="/api")
app.include_router(photos_router, prefix="/api")
app.include_router(pi_router, prefix="/api")
app.include_router(pricing_router, prefix="/api")
app.include_router(classification_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(sessions_router, prefix="/api")


@app.middleware("http")
async def browser_protection(request, call_next):
    origin = request.headers.get("origin")
    if request.method in ("POST", "PATCH", "DELETE") and request.url.path != "/api/stripe/webhook":
        if (origin and origin not in allowed_origins()) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "This origin is not allowed."}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith(("/api/orders", "/api/staff", "/api/session", "/api/checkout", "/api/pi")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(PaymentError)
async def payment_error(request, exc):
    return JSONResponse({"detail": "Stripe is temporarily unavailable. Your reservation is safe; retry from My Orders."}, status_code=502)


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    return JSONResponse({"detail": "Could not save the update. Please retry; existing orders are preserved."}, status_code=503)


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    return HealthResponse()
