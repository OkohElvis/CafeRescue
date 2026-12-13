import os

# This prototype serves one café. Ownership is still recorded and checked.
CAFE_ID = "campus-hub"


def cafe_name() -> str:
    return os.getenv("CAFE_NAME", "Campus Café")


def collection_location() -> str:
    return os.getenv("CAFE_COLLECTION_LOCATION", "UCD Belfield · Campus Hub counter")


def frontend_url() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def allowed_origins() -> list[str]:
    return [value.strip() for value in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if value.strip()]
