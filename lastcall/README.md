# LastCall

Single-café surplus food prototype for HackUCD 2026. This foundation provides a
FastAPI/SQLite API and a React marketplace that requests demo listings from it.
The staff dashboard shows current offers and stock. Staff can take or select a
food photo, review AI suggestions for every visible food type, and publish them
to the marketplace. Manual entry remains available if classification fails.
Students can buy a selected quantity through Stripe test-mode Checkout, then
show their collection code at the café. Consumer and employee views have separate
navigation; the unused subscription placeholder has been removed.

The LastCall interface uses spacious layouts, system typography, neutral surfaces,
blue primary actions, and restrained green sustainability accents. Shared styles
cover the marketplace, checkout, orders, dashboard, photo review, and Pi inbox.
Prices, quantities, and availability come from the listings API.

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
Startup also adds `listings.photo_id`, `listings.category`, and `listings.cafe_id`
to older databases, preserving existing rows. It creates classification-cache,
publication, order, browser-session, and rate-limit tables. No database reset is needed.
Pi uploads add a `pi_uploads` receipt table automatically on startup, reusing the
existing `photos`, classification-cache and publication tables.
Price research adds a `photo_price_research` cache table on startup.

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
all secret keys belong exclusively in the backend environment.

Local environment files, virtual environments, dependencies, build output, and
SQLite databases and uploaded photos are ignored by Git. `.env.example` files
are tracked.

## Marketplace interface

The marketplace stacks offers on phones and uses two or three columns on larger
screens. Category buttons filter the returned listings by food name; the live
drop badge refreshes the API response. **Buy & Collect** opens an accessible
detail dialog with quantity selection, pickup location, and a total before Checkout.
The marketplace also refreshes every 10 seconds while visible and on window focus. Sold-out offers have disabled actions and appear after available food.
Loading, empty, and error/retry states use the same design.

The three seeded demo offers have locally stored, AI-generated illustrative
photos. They are labelled **DEMO OFFER** and are not photos of actual café stock.
Published photo listings display the uploaded photo; older listings without
photos show a placeholder. Source
prompts and filenames are in [the image notes](frontend/public/images/README.md).

The header uses LastCall branding and the UCD campus location. Navigation appears
in the header on desktop and in a fixed bottom bar on phones.
The consumer app starts at `/` and shows only **Offers**, **My Orders**, and
**Guide**. Its header profile opens My Orders; it has no staff navigation links.
The employee app starts at `/staff` and shows only **Dashboard**, **Scan**, and
**Collections**. Its logo, profile, and publishing links stay in the employee
app. All employee pages use the existing staff access-code check. Give staff the
`/staff` URL directly or bookmark it; there is no role switch in the consumer menu.
The subscription page and Pro navigation item have been removed. Old
`/dashboard` and `/capture` bookmarks redirect to their new employee routes;
`/subscription` redirects to the staff dashboard.
Opening offer details does not reserve stock; starting Checkout does. Discount percentages, pickup deadlines, camera telemetry,
and historical impact figures await the data needed to support them.

## Staff dashboard and publishing

Set `CAFE_STAFF_ACCESS_CODE` in `backend/.env` to a private code of at least 12
characters. Open `/staff` and enter that code for the supplied staff design.
Staff access lasts eight hours and includes `/staff/capture`, `/staff/capture/pi` and `/staff/collections`. Browser upload, classification,
publishing, stock edits, and collection APIs require this staff session. The summary shows live offers,
available portions, offers listed today (Dublin time), and sold-out offers.
Counts include the clearly labelled demo listings. The dashboard refreshes every
30 seconds while visible, with a manual refresh button and retry on errors.
The photo panel shows the latest published photo, or a labelled demo image.
Recently published entries come from actual listing creation timestamps.

**Update stock** edits the quantity available on an offer. Set it to zero when
no portions remain; students see the sold-out state. The backend rejects edits
based on stale stock with HTTP 409, so refresh before retrying. Quantity changes
track stock available to buy, excluding pending reservations and paid orders.
Do not include reserved units when setting this number. Released reservations
are added back automatically. The collection section refreshes every 10 seconds.

Choose **Capture today’s leftovers**, then:

1. Take a photo on a supported phone or choose one from the photo library.
2. Check the preview and select **Upload & review**.
3. Wait for AI suggestions, then check every food name, category, quantity and
   description. Dublin menu research fills supported per-item prices automatically;
   review those prices and adjust them for surplus sales. Enter missing prices manually. Remove incorrect
   detections and add any missed food types (up to 100 rows). Unknown quantities
   remain blank until staff enter the actual count.
4. Select **Publish offers**. All items are saved together with the same photo
   and appear in the marketplace. Return to the dashboard to manage stock.

Staff can switch to manual entry while AI is working, or use it after an error.
Nothing is published automatically. Raspberry Pi telemetry, sales totals,
and measured environmental impact remain future work.

## Raspberry Pi uploads and batch processing

Choose **Receive from Raspberry Pi** on the staff dashboard or capture page.
The inbox at `/staff/capture/pi` refreshes every 10 seconds and shows uploaded
photos waiting for review. Consumer navigation has no Pi controls.

1. Generate a private device token on the backend machine:

   ```sh
   python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
   ```

2. Set `PI_UPLOAD_TOKEN=<generated-token>` in `backend/.env` and restart Uvicorn.
   Keep this token on the backend and Pi only; never in a `VITE_` variable.
   Tokens shorter than 24 characters disable device uploads. The token permits
   uploads only; reviewing, classifying and publishing require the staff session.
3. Start the backend on the LAN with
   `python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`.
   Put the Pi on the same trusted network and use the computer's LAN IP in the
   API URL. Use HTTPS when serving beyond a trusted local demo network.
4. Copy `scripts/upload_pi.py` to the Pi (or use the repository there). In its
   terminal, set the same token and upload one or several saved camera images:

   ```sh
   export PI_UPLOAD_TOKEN='paste-the-same-private-token-here'
   export LASTCALL_API_URL='http://<computer-ip>:8000/api'
   python3 scripts/upload_pi.py /path/to/food.jpg
   # Multiple images, processed independently; no extra Python packages needed:
   python3 scripts/upload_pi.py /path/to/captures/*.jpg
   ```

   Run this after the Pi camera has saved its image. The script does not install
   camera drivers or take the photograph itself. Re-running it with the same
   paths and contents safely reuses each upload ID, including after a timeout.
5. Open **Pi uploads** in the employee app and select **Process queued photos**.
   Keep the page open. Each photo uses the existing multi-item OpenRouter service
   in its own request, sequentially, with progress and independent errors. Stop
   after the current photo if needed. Uploads received during a batch appear on
   the next refresh and can be processed in the next batch.
6. Choose **Review & publish** on each completed photo. Dublin price research
   starts automatically for its classified items. Review prices, correct
   quantities and detections, then publish that photo's items together. Empty
   results can be entered manually or dismissed. Failed photos can be retried
   with the batch button or opened with **Add food manually**, which skips AI.

Completed classifications are cached in SQLite and reused when opening review
or returning after a page reload. An interrupted in-flight server claim becomes
retryable after five minutes. Leaving the page stops starting further photos;
the current server request can finish and cache its result. There is no worker
or automatic publication. The inbox shows the oldest 100 outstanding photos;
publishing or dismissing them reveals any additional images. Dismissal hides the
receipt without deleting the saved image. **Do not publish repeated views of the
same physical stock**: each photo is reviewed separately and counts are not
combined or deduplicated across captures.

The Pi endpoint is `POST /api/pi/photos`, with these fields:

- Header: `Authorization: Bearer <PI_UPLOAD_TOKEN>`.
- Multipart `file`: JPEG, PNG or WebP, at most 10 MiB and 50 megapixels.
- Multipart `upload_id`: a UUID identifying this capture. Reuse it on retries;
  generate a new one for a different capture.

Example for an existing camera uploader:

```sh
UPLOAD_ID=$(python3 -c 'import uuid; print(uuid.uuid4())')
curl --fail-with-body \
  -H "Authorization: Bearer $PI_UPLOAD_TOKEN" \
  -F "upload_id=$UPLOAD_ID" -F 'file=@/path/to/food.jpg' \
  "$LASTCALL_API_URL/pi/photos"
```

HTTP 201 returns `{ "photo": { ... }, "duplicate": false }`. Retrying the same
ID and contents returns HTTP 200, the original photo, and `duplicate: true`.
Different contents with the same ID return 409. Concurrent duplicate uploads
produce one photo and one receipt, with file cleanup if the transaction fails.
The upload never calls OpenRouter or creates listings.

Staff endpoints are `GET /api/pi/photos` (inbox and device-configuration status)
and `POST /api/pi/photos/{photo_id}/dismiss`. Batch processing reuses
`POST /api/photos/{photo_id}/classify`; publishing reuses `POST /api/listings`.
No device token is sent to the frontend. Existing browser capture is unchanged.

For a phone on the same trusted Wi-Fi network, replace `<computer-ip>` below with
the computer's LAN address:

- Set `VITE_API_URL=http://<computer-ip>:8000/api` in `frontend/.env`.
- Set `FRONTEND_URL=http://<computer-ip>:5173` so Stripe returns to the phone-accessible site.
- Add `http://<computer-ip>:5173` to the comma-separated `CORS_ORIGINS` value in
  `backend/.env`, retaining the localhost entries.
- Start the backend with `python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`.
- Start the frontend with `npm run dev -- --host 0.0.0.0` and open
  `http://<computer-ip>:5173` on the phone. Restart both after changing env files.

## OpenRouter classification

Set these in **backend/.env**, then restart Uvicorn:

```dotenv
OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_MODEL=openai/gpt-4.1-mini
```

The configured model must support image input and JSON Schema structured output.
The default [GPT-4.1 Mini](https://openrouter.ai/openai/gpt-4.1-mini) supports
vision. Requests use OpenRouter's [base64 image input](https://openrouter.ai/docs/guides/overview/multimodal/image-understanding)
and [structured-output format](https://openrouter.ai/docs/guides/features/structured-outputs),
with strict schemas and `provider.require_parameters` enabled. No SDK or new
runtime dependency is required; the backend uses Python's HTTPS client.

Never put the key in frontend files or `VITE_` variables. No key is configured
in the repository. Without a key, classification reports that it is unavailable
and the existing manual publishing flow remains usable.

After an existing upload, the review form calls
`POST /api/photos/{photo_id}/classify` with no file body. The backend reads the
stored image, revalidates the upload's type/size/pixel limits, and sends one
base64 image to OpenRouter. Phone and Pi uploads use the same photo ID
pipeline. The model is instructed to inspect the full image, group identical
products, preserve distinct products, avoid guessed ingredients and safety
claims, and return `null` for quantities it cannot reliably count.

The validated response is:

```json
{
  "items": [{
    "name": "Croissant",
    "quantity_estimate": 5,
    "description": "Visible pastries",
    "category": "Pastries"
  }]
}
```

No food returns `{ "items": [] }`. All four fields are required on each detected
product; unknown quantities are explicit `null`. Incomplete, malformed, extra-field,
out-of-range, or truncated responses are rejected in full. Prices are researched
separately, remain editable, and require staff confirmation. The backend never
creates listings from either AI response.

Successful results, including empty results, are cached in SQLite per photo and
survive restarts. Reopening or repeating classification reuses that result;
changing the configured model affects new photos. In-flight requests are shared
in the frontend, and a database claim prevents concurrent backend requests for
the same photo from making multiple calls. An abandoned claim expires after
five minutes. A request still being processed returns HTTP 409 with a retry
message. Staff can continue manually immediately.

Requests use a 45-second network timeout and a 1 MiB response limit. There are no
automatic model retries or fallback calls. Provider/network/validation failures
return a clear HTTP 502/503/504 error with manual entry available; raw provider
responses and credentials are not returned to the browser. Explicitly retrying
after a lost provider response may incur another charge. Successful cached
results never trigger a new model call.

For an optional live check after configuration, use the normal upload/review UI
with a real food photo. For API clients, authenticate as staff first and reuse
the session cookie for the existing uploaded photo ID:

```sh
curl --fail-with-body -b /tmp/lastcall-staff.cookies -X POST http://localhost:8000/api/photos/PHOTO_UUID/classify
```

This makes a paid request only when no cached result exists. Check the predictions
against the actual photo before publishing; automated mocks verify the workflow,
not a model's visual accuracy.

## Automatic Dublin menu prices

After classification completes in the review form, the app calls
`POST /api/photos/{photo_id}/prices`. The same flow runs when opening a classified
Pi image with **Review & publish**. It sends the saved product names, descriptions
and categories to OpenRouter; the image is neither uploaded nor classified again.
The request uses the existing `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`.
Optionally set `OPENROUTER_PRICING_MODEL` to override the model for price research;
it must support tool calling and structured JSON output. No new API key or Python
dependency is required. Restart the backend after pulling these changes.

Research uses OpenRouter's [web-search server tool](https://openrouter.ai/docs/guides/features/server-tools/web-search)
with the Exa engine, structured output and bounded searches. OpenRouter bills
web search in addition to model tokens. Each research request allows up to four
search calls and twenty total results, a 60-second network timeout and a 1 MiB
response limit. This API is currently marked beta in OpenRouter's documentation;
model/provider support and account search settings must permit it.

For each product, the model seeks current official Dublin café menus with
comparable individual products. It is instructed to exclude bundles, per-weight
prices, delivery markups, wholesale, supermarkets and promotional discounts.
Returned observations must have a retrieved URL citation whose excerpt contains
Dublin, the quoted product and its explicit euro price. Unsupported or invented
URLs, quotes or prices do not qualify. Prices remain blank without sufficient
evidence, even if the model supplies an uncited number.

The backend deduplicates café names and website hosts, requires at least **two
distinct café sources**, and calculates the arithmetic sample mean in integer
cents, rounding half up. It does not trust a model-generated average. The result
is labelled **Dublin sample average**, with the research time, source links,
observed prices and short evidence quotes. This is a small AI-matched sample,
not a city-wide market statistic or a guarantee that menus are up to date.
Staff should check the product/portion and sources before confirming.

The average auto-fills the editable **Price per item (€)** field. **No automatic
surplus discount is applied**; staff can lower it before publishing. A late
research response cannot overwrite a typed or deliberately cleared price. Changes
to a product's name, category or description invalidate its original suggestion;
quantity edits retain the per-unit price. Removing or adding rows cannot shift
another item's suggestion into the wrong row. Manually added products require
manual prices. Prices freeze when staff submit the publication.

Successful results, including insufficient-evidence results, are cached per photo
for 24 hours. Concurrent requests share one provider call; abandoned claims expire
after five minutes. A new review after cache expiry researches again. Errors and
timeouts preserve food detections and manual pricing, with **Retry price research**
available. Retries after a lost provider response may incur another charge.
No food and explicitly manual entry skip research entirely. Nothing is published
until staff confirm the complete form.

## Photo selection and upload

Install the backend dependencies after pulling this feature, then restart
Uvicorn. Upload parsing uses `python-multipart`; image validation uses Pillow.

```sh
cd lastcall/backend
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Open `/staff/capture`, take or choose a photo, check the preview, and click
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

To try an upload directly, first obtain a staff session cookie from `/api/session`
and `/api/staff/login`, then replace the example path with a real image:

```sh
curl --fail-with-body -b /tmp/lastcall-staff.cookies -F 'file=@/path/to/food.jpg' http://localhost:8000/api/photos
```

## API and pages

`GET /api/health` returns:

```json
{"status": "ok", "service": "lastcall-api"}
```

`GET /api/listings` returns `{ "listings": [...], "total": 3 }` for the seeded
database and `{ "listings": [], "total": 0 }` when there are no rows. Each listing
contains `id`, `name`, `description`, `category`, `quantity_available`, `price_cents`,
`currency`, `photo_id` (nullable), `cafe_id`, `cafe_name`, `collection_location`, and `created_at`. The response is validated by Pydantic; matching
TypeScript interfaces are in `frontend/src/types/api.ts`.

`POST /api/listings` publishes a reviewed batch and returns HTTP 201 with
`{ "listings": [...], "total": N }`. Request example:

```json
{
  "photo_id": "c82f2bdd-d5f6-4c8f-9e33-35b5e9c2bbab",
  "items": [{
    "name": "Vegetable focaccia",
    "description": "Roasted vegetables",
    "category": "Sandwiches",
    "quantity_available": 3,
    "price_cents": 290,
    "currency": "eur"
  }]
}
```

The photo must already exist. Quantities are whole numbers from 1 to 10,000;
prices are integer cents from 0 to 1,000,000. Invalid input returns HTTP 422;
missing photos return 404. A failed database commit rolls back the entire batch.

This existing endpoint already supports bulk creation, so no separate `/bulk`
endpoint is needed. Each reviewed product becomes its own listing with the
original photo ID. Categories are persisted and feed marketplace filters.
The app remains single-café. Staff mutation endpoints now require the café
access-code session; student order ownership uses a private browser session.

One photo represents one confirmed batch. Its photo ID is the idempotency key:
repeating the same confirmation returns the original HTTP 201 response and IDs,
including after a restart or concurrent submission. Replays never reset stock.
A changed confirmation for an already-published photo returns 409 and directs
staff to the dashboard. The publication record and all listings are committed
together; failures leave neither partial listings nor a consumed confirmation.

`PATCH /api/listings/{id}` accepts
`{ "quantity_available": 0, "expected_quantity": 3 }` and returns
`{ "listing": { ... } }`. The expected quantity is the stock observed before
editing. Valid quantities are integers from 0 to 10,000. Stale edits return 409;
missing listings return 404. Both mutation endpoints use Pydantic validation.

| Route | Current behavior |
| --- | --- |
| `/` | API-backed photo cards, food filters, offer details, refresh, and loading/empty/error states |
| `/staff` | Employee navigation, staff access, stock, photos, publishing, and collections |
| `/staff/collections` | Paid café orders, collection-code verification, and completed collections |
| `/orders` | Private browser-owned order history |
| `/orders/:id` | Payment status, collection code, retry and cancellation |
| `/staff/capture` | Existing camera/library upload, AI suggestions, editable multi-item review, manual fallback and batch publishing |
| `/staff/capture/pi` | Pi inbox, batch AI processing, per-photo review/publish and dismissal |

Tailwind uses the [official Vite plugin setup](https://tailwindcss.com/docs/installation/using-vite)
with `@tailwindcss/vite` and `@import "tailwindcss"`.
Routing uses [React Router's declarative setup](https://reactrouter.com/7.18.4/start/declarative/installation).

## Directory structure

```text
lastcall/
├── .gitignore
├── README.md
├── scripts/
│   └── upload_pi.py
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── tests/
│   │   ├── support.py
│   │   ├── test_classification.py
│   │   ├── test_payments.py
│   │   ├── test_pi.py
│   │   ├── test_pricing.py
│   │   ├── test_listings.py
│   │   └── test_photos.py
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       ├── database.py
│       ├── models.py
│       ├── schemas.py
│       ├── config.py
│       ├── payment_schemas.py
│       ├── pricing_schemas.py
│       ├── routers/
│       │   ├── __init__.py
│       │   ├── classification.py
│       │   ├── listings.py
│       │   ├── orders.py
│       │   ├── sessions.py
│       │   ├── pi.py
│       │   ├── pricing.py
│       │   └── photos.py
│       └── services/
│           ├── __init__.py
│           ├── classification.py
│           ├── images.py
│           ├── photo_storage.py
│           ├── pricing.py
│           ├── access.py
│           ├── orders.py
│           ├── stripe_payments.py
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
        │   ├── OrderCard.tsx
        │   ├── StaffGate.tsx
        │   ├── StaffOrders.tsx
        │   ├── PublishReview.tsx
        │   └── StockRow.tsx
        ├── pages/
        │   ├── MarketplacePage.tsx
        │   ├── DashboardPage.tsx
        │   ├── CapturePage.tsx
        │   ├── PiUploadsPage.tsx
        │   ├── OrderPage.tsx
        │   ├── OrdersPage.tsx
        │   └── CollectionsPage.tsx
        ├── services/
        │   ├── piBatch.ts
        │   └── api.ts
        ├── types/
        │   └── api.ts
        └── utils/
            ├── checkout.ts
            └── listings.ts
```

Generated local `.env` files and `backend/.venv/` are omitted above.
`backend/lastcall.db` is created by the first successful API startup.
`backend/uploads/` is created on the first successful upload and is Git-ignored.

## Stripe click-and-collect setup

Hosted Checkout uses the official Stripe Python SDK; no payment form or Stripe
secret is sent to React. All purchases are **test-mode only**, in EUR, with card
payments and collection at the café. No café subscription flow is exposed in this MVP.

1. Install the updated backend dependencies: `python -m pip install -r requirements.txt`.
2. Add these values to **backend/.env** (never `.env.example` or frontend files):

   ```dotenv
   STRIPE_SECRET_KEY=sk_test_your_test_key
   STRIPE_PUBLISHABLE_KEY=pk_test_your_test_key
   STRIPE_WEBHOOK_SECRET=whsec_from_stripe_listen
   CAFE_STAFF_ACCESS_CODE=choose-a-private-code-at-least-12-characters
   FRONTEND_URL=http://localhost:5173
   CAFE_NAME=Campus Café
   CAFE_COLLECTION_LOCATION=UCD Belfield · Campus Hub counter
   COOKIE_SECURE=false
   ```

   The publishable key is documented for future use; hosted redirects do not
   require it in the browser. The backend rejects missing or live secret keys.
3. In another terminal, authenticate the [Stripe CLI](https://docs.stripe.com/stripe-cli)
   to your test account and keep this listener running:

   ```sh
   stripe login
   stripe listen --events checkout.session.completed,checkout.session.expired,checkout.session.async_payment_succeeded,checkout.session.async_payment_failed --forward-to http://localhost:8000/api/stripe/webhook
   ```

   Copy its `whsec_...` signing secret into `backend/.env` and restart Uvicorn.
   The CLI's secret differs from a Dashboard webhook endpoint's secret.
4. Start both app servers using the commands above. Use **localhost for both**
   frontend and API; mixing localhost with 127.0.0.1 prevents the session cookie
   from working as intended. For LAN demos, use the same LAN hostname/IP for both
   and update `FRONTEND_URL`, `VITE_API_URL`, and `CORS_ORIGINS` together.
5. Open the marketplace, choose **Buy & Collect**, select a quantity and check
   the total. Pay using `4242 4242 4242 4242`, any future expiry date and any
   three-digit CVC. These are Stripe's [documented test-payment details](https://docs.stripe.com/checkout/fulfillment).
6. On return, wait for **Ready for collection** and a code. Open `/staff`
   in a staff browser, enter the café code, find the paid order, enter the
   student's collection code, and choose **Verify & mark collected**. The
   student's order page updates within three seconds.

A real hosted Checkout payment and external webhook delivery must still be
exercised with the steps above.

### Ownership and reservation behavior

The prototype has no student accounts. A random, HttpOnly, SameSite=Lax cookie
identifies one browser; only a SHA-256 hash of that token is stored in SQLite.
Orders cannot be fetched or cancelled by another browser. Clearing cookies or
switching devices loses access to that browser's orders. Student sessions last
30 days. Staff use a separate, backend-configured shared café access code and
an eight-hour elevation of that session. Set `COOKIE_SECURE=true` when using HTTPS.
This is a single-café hackathon access model, not a multi-tenant account system.

`POST /api/checkout/create-session` accepts only `listing_id`, integer `quantity`,
and a UUID `request_id`. React retains that request ID across failed retries.
The unique `(student_id, request_id)` constraint and SQLite `BEGIN IMMEDIATE`
transaction prevent duplicate reservations and competing purchases of the last
unit. Prices come from the listing database; totals must be at least €0.50.
The available count is reduced on reservation. A verified payment transitions
that reservation to a sale without subtracting it again.

Stripe sessions expire after approximately 31 minutes (Stripe's minimum is
30 minutes). A small in-process maintenance task checks overdue reservations
every minute, including after restart; no worker or queue is required. It asks
Stripe for the actual session state before releasing inventory. Cancelling from
My Orders explicitly expires the Stripe session first. An unpaid expiration or
verified payment-failure event releases stock once. A complete, paid session
waiting for its webhook keeps its reservation and shows **Confirming payment…**.

Creation requests use a stable Stripe idempotency key and stored request params.
If Stripe may have created a session before a timeout or database failure, retry
from My Orders. Recovery finds the original session before releasing anything.
Confirmed creation failures become `payment_failed`; ambiguous failures retain
stock until reconciliation can establish whether a payment session exists.
During a Stripe outage, stock stays reserved and cleanup retries rather than
risking overselling. A newly starting, unbound checkout may require 90 seconds
before it can be cancelled safely.

Only a signature-verified test-mode webhook can create the random 10-character
collection code and mark payment confirmed. Session ID, internal reference,
café, amount, currency, mode, status and payment status are checked. Repeated
webhooks preserve the same order, code and inventory. Collection requires café
staff access, the correct code and a paid, uncollected order. Code attempts are
limited to five per order per five minutes, with a café-wide limit as well.

| Endpoint | Access / purpose |
| --- | --- |
| `POST /api/session` | Create/reuse private browser session |
| `POST /api/staff/login` | Elevate with `{ "access_code": "..." }` |
| `POST /api/staff/logout` | Remove staff access; preserve own orders |
| `POST /api/checkout/create-session` | Reserve stock, create/reuse hosted Checkout |
| `GET /api/orders` | This browser's orders only |
| `GET /api/orders/{id}` | Current order status; code only after payment |
| `POST /api/orders/{id}/retry` | Recover/reuse a pending Checkout |
| `POST /api/orders/{id}/cancel` | Expire unpaid Checkout and release stock |
| `GET /api/staff/orders` | Café's paid and collected orders |
| `POST /api/orders/{id}/collect` | Verify `{ "collection_code": "..." }` |
| `POST /api/stripe/webhook` | Raw-body Stripe signature verification |

## Verification status

Run the dependency-light integration tests:

```sh
cd lastcall/backend
source .venv/bin/activate
PYTHONPATH=tests python -m unittest test_listings test_classification test_payments test_pi test_pricing -v
```

Run the full suite after installing dev requirements:

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Frontend checks:

```sh
cd lastcall/frontend
npm test
npm run build
```

During implementation:

- The existing 30 backend listing/classification tests passed using temporary
  SQLite databases and mocked OpenRouter responses.
- 19 payment/access tests passed with mocked Stripe responses. They cover
  purchase through collection, pending-before-webhook, cancellation, expiry,
  last-unit concurrency, duplicate checkout/webhooks/collection, price tampering,
  wrong/rate-limited codes, ownership/café isolation, CSRF, database rollback,
  timeout recovery, lost creation responses, and provider outages.
- After Stripe 14.4.1 was installed, the two official-SDK tests passed for real
  signature verification/tampering and SDK request encoding/idempotency. These
  exposed and verified a fix for the checkout crash: `RequestsClient(timeout=15)`
  replaces `UrllibClient`, which does not accept a timeout argument.
- A further checkout-route regression test passes with the real SDK and signed
  webhook payloads, mocking only outbound Stripe HTTP. It verifies the checkout
  URL, CORS headers, stock reservation, payment confirmation and duplicate-event
  handling. These 52 existing tests pass without skips.
  The older `test_photos.py` suite still needs unavailable `httpx` and was not run.
- 10 Pi tests pass with real multipart request parsing and temporary SQLite:
  device/staff isolation, invalid images, sequential and concurrent retries,
  atomic rollback/file cleanup, cached multi-item results, mixed batch failures,
  manual fallback, publication to the marketplace, dismissal, stale claims and
  the sender script's request contract.
- 13 pricing tests cover search request configuration, grounded source evidence,
  exact cent averages, multiple products, missing/duplicate sources, unsupported
  quotes/URLs/currencies/locations, invalid JSON, timeouts, manual fallback,
  concurrency, 24-hour expiry, stale claims, access checks and database errors.
  All 75 tests in the command above pass with OpenRouter mocked.
- 26 frontend mocked-HTTP/React-render checks and the TypeScript/Vite production
  build passed. These are not browser interaction tests.
  Pi checks include sequential processing, continued processing after an error,
  stopping between images, deduplication, manual review and staff entry links.
  Pricing checks cover auto-fill, source display, missing evidence, protected
  staff edits, removed/added rows, cent payloads and coalesced/retryable requests.
- FastAPI completed application startup against a disposable SQLite database.
  The environment blocked binding both the Uvicorn and Vite development ports
  (`EPERM`), so simultaneous browser/server verification was not possible here.
- No real Stripe payment, external webhook delivery, live OpenRouter
  classification/price research, or physical camera interaction is claimed as verified.

The next step is to configure Stripe test credentials and the staff code, run
both servers plus the Stripe CLI listener, then perform the full test-card
purchase and collection demo above. Keep explicit staff review before publishing.
Configure the Pi token and run the sender with real camera images to exercise
physical Pi upload and live OpenRouter classification. Historical snapshots
and Pi camera telemetry remain future work.

Navigation separation was checked with React server rendering on four consumer
routes and four gated employee routes, including menu isolation, active order
and guide links, and staff-page link destinations. The 19 existing frontend
checks and the TypeScript/Vite build also passed. Browser interaction remains
unverified in this environment.
