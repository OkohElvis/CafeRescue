# LastCall

LastCall is a click-and-collect marketplace for surplus campus café food, built for HackUCD 2026. Café staff list unsold portions, and students can buy them through Stripe test-mode Checkout and show a collection code at the counter.

- **Students** browse available offers, choose a quantity and track their orders.
- **Café staff** manage stock, publish offers and verify collection codes. Staff can enter offers manually or review AI suggestions from phone photos and Raspberry Pi uploads.

## Repository layout

| Folder | Contents |
| --- | --- |
| [frontend/](frontend/) | React and TypeScript marketplace and staff dashboard, built with Vite |
| [backend/](backend/) | FastAPI API, SQLite storage and Python tests |
| [scripts/](scripts/) | Raspberry Pi photo uploader |
| [docs/](docs/) | Development guide, integration setup and API reference |

## Run locally

Use Python 3.11+ and Node.js 24 LTS (Node.js 22.12+ also works on the 22.x line). Run each block in a separate terminal from the repository root.

**Backend**

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Frontend**

```sh
cd frontend
npm ci
cp -n .env.example .env
npm run dev
```

Open the [marketplace](http://localhost:5173) to browse the demo offers seeded in an empty database. The [interactive API docs](http://localhost:8000/docs) are available while the backend runs.

Set `CAFE_STAFF_ACCESS_CODE` in `backend/.env` to a private code of at least 12 characters, then restart the backend to open the [staff dashboard](http://localhost:5173/staff).

## Integrations

- [Stripe test checkout and collection](docs/development.md#stripe-click-and-collect-setup)
- [OpenRouter photo classification](docs/development.md#openrouter-classification) and [Dublin menu price suggestions](docs/development.md#automatic-dublin-menu-prices)
- [Raspberry Pi photo uploads](docs/development.md#raspberry-pi-uploads-and-batch-processing)

## Checks

From `backend/` with the virtual environment activated, install `requirements-dev.txt` and run `python -m unittest discover -s tests -v`. From `frontend/`, run `npm test` and `npm run build`.
