from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import SessionLocal, engine, initialize_database
from app.routers.listings import router as listings_router
from app.routers.photos import router as photos_router
from app.schemas import HealthResponse
from app.services.seed import seed_demo_listings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Importing the routers registers the models with Base.metadata.
    initialize_database(engine)
    with SessionLocal() as db:
        seed_demo_listings(db)
    yield
    engine.dispose()


app = FastAPI(title="LastCall API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Accept", "Content-Type"],
)
app.include_router(listings_router, prefix="/api")
app.include_router(photos_router, prefix="/api")


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    return HealthResponse()
