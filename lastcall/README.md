# LastCall

Single-café surplus food prototype for HackUCD 2026. This foundation provides a
FastAPI/SQLite API and a React marketplace that requests demo listings from it.
The staff dashboard shows current offers and stock. Staff can take or select a
food photo, review several food types, and publish them to the marketplace.
The subscription screen remains a placeholder.

The marketplace uses the supplied Café Rescue design: a responsive photo-card
layout, forest-green accents, category filters, offer details, and floating
navigation. Prices, quantities, and availability come from the listings API.

## Requirements

- Python 3.11 or newer.
- Node.js 24 LTS (recommended), or Node 22.12+; npm is included with Node.
- Package registry access for the initial dependency installation.

On this Mac, `/usr/bin/python3` is 3.9.6. Use `/opt/homebrew/bin/python3` (3.14.8)
to create the virtual environment. On another machine, `python3` is fine when
`python3 --version` reports at least 3.11.

## Run locally

Run each server in its own terminal. Commands below start from the CafeRescue
repository root. `cp -n` preserves an existing `.env` file.

Backend:

```sh
cd lastcall/backend
/opt/homebrew/bin/python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API: http://localhost:8000/api/health

Interactive API documentation: http://localhost:8000/docs

Frontend, in another terminal from the repository root:

```sh
cd lastcall/frontend
npm install
cp -n .env.example .env
npm run dev
```

Open http://localhost:5173. Vite uses a strict port so it fails clearly if 5173
is occupied instead of selecting a port that CORS does not allow.

For subsequent runs, activate the existing backend virtual environment and run
Uvicorn; run `npm run dev` in the frontend. Reinstall dependencies only when they
change. `package-lock.json` records the frontend dependency versions; use
`npm ci` for repeatable frontend installs.

Frontend checks after dependencies are installed:

```sh
cd lastcall/frontend
npm run typecheck
npm run build
npm test
```

## Configuration and data

`backend/.env` configures `DATABASE_URL=sqlite:///./lastcall.db`. Relative database
paths resolve from the backend directory, even when Uvicorn is launched from
elsewhere. The database and tables are created during application startup.
Startup also adds the optional `listings.photo_id` column to older databases,
preserving existing rows. No database reset is needed for the staff dashboard.

An empty database is seeded with three clearly labelled demo listings:

| Listing | Quantity | Price in cents |
| --- | ---: | ---: |
| Demo — Butter croissant | 5 | 150 |
| Demo — Vegetable sandwich | 3 | 250 |
| Demo — Blueberry muffin | 4 | 100 |

Existing nonempty databases are left intact on restart. If all rows are removed,
the next startup seeds them again. Prices are stored and sent as integer cents;
the frontend divides by 100 only for currency display. All timestamps are UTC
and the API includes the timezone when serializing SQLite timestamps.

`frontend/.env` configures `VITE_API_URL=http://localhost:8000/api`. The API client
in `src/services/api.ts` is the only frontend source that knows the server base
URL. Restart Vite after changing `.env`. Values prefixed with `VITE_` are public;
future secret keys belong exclusively in the backend environment.

Local environment files, virtual environments, dependencies, build output, and
SQLite databases and uploaded photos are ignored by Git. `.env.example` files
are tracked.

## Marketplace interface

The marketplace stacks offers on phones and uses two or three columns on larger
screens. Category buttons filter the returned listings by food name; the live
drop badge refreshes the API response. **View offer** opens an accessible detail
dialog. Sold-out offers have disabled actions and appear after available food.
Loading, empty, and error/retry states use the same design.

The three seeded demo offers have locally stored, AI-generated illustrative
photos. They are labelled **DEMO OFFER** and are not photos of actual café stock.
Published photo listings display the uploaded photo; older listings without
photos show a placeholder. Source
prompts and filenames are in [the image notes](frontend/public/images/README.md).

The header uses the reference's Café Rescue branding and UCD campus location.
Navigation connects to the existing dashboard, offers, photo upload, and
subscription routes; **Guide** scrolls to the how-it-works section. Offer details
do not reserve stock. Discount percentages, pickup deadlines, camera telemetry,
and historical impact figures await the data needed to support them.

## Staff dashboard and publishing

Open `/dashboard` for the supplied staff design. The summary shows live offers,
available portions, offers listed today (Dublin time), and sold-out offers.
Counts include the clearly labelled demo listings. The dashboard refreshes every
30 seconds while visible, with a manual refresh button and retry on errors.
The photo panel shows the latest published photo, or a labelled demo image.
Recently published entries come from actual listing creation timestamps.

**Update stock** edits the quantity available on an offer. Set it to zero when
no portions remain; students see the sold-out state. The backend rejects edits
based on stale stock with HTTP 409, so refresh before retrying. Quantity changes
track current availability; they do not record payments or claim transactions.

Choose **Capture today’s leftovers**, then:

1. Take a photo on a supported phone or choose one from the photo library.
2. Check the preview and select **Upload & review**.
3. Enter a food name, quantity, euro price, and optional description. Add another
   row for each food type in the image (up to 30).
4. Select **Publish offers**. All items are saved together with the same photo
   and appear in the marketplace. Return to the dashboard to manage stock.

Staff enter the food details manually. Automatic image recognition, Raspberry Pi
telemetry, subscriptions, sales totals, and measured environmental impact are
not implemented. The reference's unsupported statistics are replaced by current
stock and publishing information.

For a phone on the same trusted Wi-Fi network, replace `<computer-ip>` below with
the computer's LAN address:

- Set `VITE_API_URL=http://<computer-ip>:8000/api` in `frontend/.env`.
- Add `http://<computer-ip>:5173` to the comma-separated `CORS_ORIGINS` value in
  `backend/.env`, retaining the localhost entries.
- Start the backend with `python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`.
- Start the frontend with `npm run dev -- --host 0.0.0.0` and open
  `http://<computer-ip>:5173` on the phone. Restart both after changing env files.

## Photo selection and upload

Install the backend dependencies after pulling this feature, then restart
Uvicorn. Upload parsing uses `python-multipart`; image validation uses Pillow.

```sh
cd lastcall/backend
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Open `/capture`, take or choose a photo, check the preview, and click
**Upload & review**. **Replace photo** and **Clear selection** work before uploading;
after uploading they start a new selection and clear the unpublished form. The page shows upload
status, errors with retry, and a **View uploaded photo** link after success.
Clearing or replacing the selection does not delete previously uploaded files.

- Accepted formats: still JPEG, PNG, and WebP images, up to 10 MiB and 50 megapixels.
- HEIC/HEIF photos must be exported as JPEG first. The dedicated camera input
  requests the rear camera using `capture="environment"`; the library input
  keeps photo selection available. The device/browser controls the native picker.
- Browser validation checks type, size, and preview decoding. The backend
  independently decodes each image, checks its size and MIME type, and rejects
  malformed files and animations.
- Images are stored in `backend/uploads/` with generated UUID filenames. Their
  metadata is saved in SQLite's `photos` table, created automatically at startup.
- A failed save returns a clear error and cleans up the newly written file if
  the database transaction fails. Uploading a photo does not create food listings.

`POST /api/photos` accepts multipart form data with one `file` field and returns
HTTP 201 with this response shape:

```json
{
  "photo": {
    "id": "c82f2bdd-d5f6-4c8f-9e33-35b5e9c2bbab",
    "filename": "food.jpg",
    "content_type": "image/jpeg",
    "size_bytes": 123456
  }
}
```

`GET /api/photos/{id}/image` returns the saved image, including after a server
restart. Errors use FastAPI's `detail` field: HTTP 400 for unreadable images,
413 for size limits, 415 for unsupported/mismatched formats, 422 for missing
files or malformed IDs, and 404 for missing photos. Storage failures return 500.

To try an upload directly, replace the example path with a real image:

```sh
curl --fail-with-body -F 'file=@/path/to/food.jpg' http://localhost:8000/api/photos
```

## API and pages

`GET /api/health` returns:

```json
{"status": "ok", "service": "lastcall-api"}
```

`GET /api/listings` returns `{ "listings": [...], "total": 3 }` for the seeded
database and `{ "listings": [], "total": 0 }` when there are no rows. Each listing
contains `id`, `name`, `description`, `quantity_available`, `price_cents`,
`currency`, `photo_id` (nullable), and `created_at`. The response is validated by Pydantic; matching
TypeScript interfaces are in `frontend/src/types/api.ts`.

`POST /api/listings` publishes a reviewed batch and returns HTTP 201 with
`{ "listings": [...], "total": N }`. Request example:

```json
{
  "photo_id": "c82f2bdd-d5f6-4c8f-9e33-35b5e9c2bbab",
  "items": [{
    "name": "Vegetable focaccia",
    "description": "Roasted vegetables",
    "quantity_available": 3,
    "price_cents": 290,
    "currency": "eur"
  }]
}
```

The photo must already exist. Quantities are whole numbers from 1 to 10,000;
prices are integer cents from 0 to 1,000,000. Invalid input returns HTTP 422;
missing photos return 404. A failed database commit rolls back the entire batch.

`PATCH /api/listings/{id}` accepts
`{ "quantity_available": 0, "expected_quantity": 3 }` and returns
`{ "listing": { ... } }`. The expected quantity is the stock observed before
editing. Valid quantities are integers from 0 to 10,000. Stale edits return 409;
missing listings return 404. Both mutation endpoints use Pydantic validation.

| Route | Current behavior |
| --- | --- |
| `/` | API-backed photo cards, food filters, offer details, refresh, and loading/empty/error states |
| `/dashboard` | Current stock summaries, latest photo, stock editing, and recent listings |
| `/capture` | Camera/library selection, preview, upload, manual batch review and publishing |
| `/subscription` | Café subscription placeholder |

Tailwind uses the [official Vite plugin setup](https://tailwindcss.com/docs/installation/using-vite)
with `@tailwindcss/vite` and `@import "tailwindcss"`.
Routing uses [React Router's declarative setup](https://reactrouter.com/7.18.4/start/declarative/installation).

## Directory structure

```text
lastcall/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── tests/
│   │   ├── test_listings.py
│   │   └── test_photos.py
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       ├── database.py
│       ├── models.py
│       ├── schemas.py
│       ├── routers/
│       │   ├── __init__.py
│       │   ├── listings.py
│       │   └── photos.py
│       └── services/
│           ├── __init__.py
│           └── seed.py
└── frontend/
    ├── .env.example
    ├── .nvmrc
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── tests/
    │   └── staff-workflow.mjs
    ├── public/
    │   └── images/
    │       ├── README.md
    │       ├── demo-croissant.png
    │       ├── demo-muffin.png
    │       └── demo-sandwich.png
    └── src/
        ├── App.tsx
        ├── main.tsx
        ├── styles.css
        ├── vite-env.d.ts
        ├── components/
        │   ├── Icon.tsx
        │   ├── Layout.tsx
        │   ├── ListingCard.tsx
        │   ├── OfferDialog.tsx
        │   ├── PlaceholderPage.tsx
        │   ├── PublishReview.tsx
        │   └── StockRow.tsx
        ├── pages/
        │   ├── MarketplacePage.tsx
        │   ├── DashboardPage.tsx
        │   ├── CapturePage.tsx
        │   └── SubscriptionPage.tsx
        ├── services/
        │   └── api.ts
        ├── types/
        │   └── api.ts
        └── utils/
            └── listings.ts
```

Generated local `.env` files and `backend/.venv/` are omitted above.
`backend/lastcall.db` is created by the first successful API startup.
`backend/uploads/` is created on the first successful upload and is Git-ignored.

## Verification status

For the staff dashboard and photo publishing change:

- TypeScript checking and the Vite production build passed (`npm run build`).
- Eight frontend checks passed (`npm test`), covering exact cent conversion,
  publish/stock requests, stale-edit errors, uploaded photos on marketplace
  cards, sold-out actions, and camera/review/dashboard rendering. These use
  mocked HTTP and React server rendering, not browser interaction.
- Ten existing API-client checks passed again, covering uploads and errors.
- Ten backend integration tests passed for photo upload → batch publishing →
  marketplace retrieval, image retrieval, restart persistence, atomic validation
  and rollback, stock updates, stale edits, CORS, and the older database upgrade.
  They invoke the FastAPI ASGI app directly with temporary data and no sockets.

Run the staff API tests using just the installed backend runtime dependencies:

```sh
cd lastcall/backend
source .venv/bin/activate
python -m unittest discover -s tests -p test_listings.py -v
```

For the marketplace redesign, `npm run build` passed with TypeScript checking.
Nine data/render checks also passed for demo cards and assets, cent-based price
formatting, categories, real-listing photo fallback, sold-out actions, navigation
state, and offer details. These used React server rendering, so they do not
verify browser clicks or responsive appearance. Browser visual verification
remains outstanding in this environment.

The developer confirmed that the original foundation runs. For the photo-upload
change, `npm run build` passed, including TypeScript checking and the production
Vite build. Python syntax compilation also passed. Ten API-client checks passed
with mocked HTTP responses, covering multipart uploads, error handling,
cancellation, and the existing listings request.

API tests in `backend/tests/test_photos.py` cover upload and retrieval for all
supported formats, filename handling, malformed/empty/oversized images,
unsupported formats, CORS, missing photos, and storage/database failures. Tests
use a temporary SQLite database and upload directory, preserving local data.

```sh
cd lastcall/backend
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The older, broader photo-validation suite requires `httpx`, which is still
unavailable here; installing `requirements-dev.txt` was attempted but the
package registry could not supply it. That older suite has not passed here.
The new staff integration suite above runs without it. Browser appearance,
click interactions, and physical phone-camera behavior remain unverified.

With both servers running:

```sh
curl --fail-with-body -i http://localhost:8000/api/health
curl --fail-with-body -i http://localhost:8000/api/listings
curl --fail-with-body -i -H 'Origin: http://localhost:5173' \
  http://localhost:8000/api/listings
```

On an untouched seeded database, expect HTTP 200, three demo listings, and
`access-control-allow-origin: http://localhost:5173` on the CORS request. Open
the marketplace while both terminals remain running and verify that all three
cards render with prices €1.50, €2.50, and €1.00. Check the browser Network tab
for the successful listings request. Restart the backend and confirm `total`
remains 3. Visit each route directly and through the navigation.
Stop the backend and reload the marketplace to exercise the error state;
restart it and click **Try again** to verify recovery. Browser network throttling
can make the loading state visible.

For a device smoke check, open `/dashboard`, select **Capture today’s leftovers**,
take/select a photo, upload it, add two food types, and publish. Confirm that both
offers and the uploaded photo appear on `/`, then use **Update stock** on the
dashboard to set one offer to zero. Reopen the marketplace to confirm its
sold-out state. Reload both pages to check persistence.

## Scope and next step

This prototype has one café and no authentication. OpenRouter, Stripe, a
dedicated live camera view, Raspberry Pi integration, and historical
snapshots are future work. No external integration is implemented here.

Next, connect image analysis to prefill the existing food review form. Keep staff
review and explicit publishing in place. The supplied marketplace and dashboard
designs are implemented; subscription UI and billing remain future work.
