# LinkIntel — Project Details

## Short project description

**LinkIntel** is a Flask-based URL shortener that adds a “Link Intelligence Layer” on top of basic redirecting. It lets you create shortened links with rules (device, geo/country, time, and referrer), enforce expiry/click limits and optional passwords, and then view click analytics with anomaly detection.

## What this project is

This repository contains a **Flask-based URL shortener** called **LinkIntel**. Unlike basic shorteners, it includes a **Link Intelligence Layer**:

- **Conditional redirects** (rules based on device, geo/country, time window, and referrer)
- **Click tracking + analytics dashboards** (device, browser, country, referrer, timeline)
- **Anomaly detection** (detect suspicious traffic patterns per link)
- **Security controls** (link expiry, click limits, optional password protection)
- **QR code generation** for every created short link

## How the overall system works

### 1) Link creation

Route:
- `GET/POST /create`

Flow:
1. User submits a long URL (plus optional settings like expiry, click limit, password, title/description, and alias).
2. `URLShortener.create_link(...)` generates/stores a new record in the database.
3. QR code is generated for the created short URL and saved into `static/qr/`.
4. UI renders the `link_created.html` page showing the new short link and QR.

### 2) Redirect + click processing

Route:
- `GET /<short_code>`

Flow:
1. The server loads the link by `short_code`.
2. If the link has a **password**, the user must authenticate via the `password_required.html` flow. Successful authentication is stored in session.
3. The redirect engine evaluates link rules and link constraints:
   - expiry (date/time)
   - click limit
   - active/inactive status
   - redirect rules (device/geo/time/referrer)
4. Click information is recorded (timestamp, device info, location/referrer data when available).
5. If constraints or limits fail, the user is shown an error page (e.g., expired/unavailable/limit reached).
6. Otherwise, user is redirected to the selected target URL.

### 3) Redirect rules (Conditional Redirects)

Route:
- `GET/POST /link/<link_id>/rules`

Flow:
1. Rules are stored in `RedirectRule` records (linked by `link_id`).
2. Rule creation is performed via the UI with a selected rule type:
   - `device`: mobile/desktop URL mapping
   - `geo`: country -> URL mapping
   - `time`: start/end time with active/inactive URL mapping
   - `referrer`: domain -> URL mapping
3. When a user hits `/<short_code>`, the redirect engine uses the rules in priority order to choose the redirect URL.

### 4) Analytics & dashboards

Routes:
- `GET /analytics`
- `GET /link/<link_id>`
- additional endpoints used by pages (export, etc.)

Flow:
1. Analytics queries click records for a given link.
2. It produces summary metrics and breakdowns:
   - device/browser breakdown
   - country breakdown
   - referrer breakdown
   - click timeline (last N days)
3. Anomaly detection runs over click statistics and highlights suspicious patterns.
4. Frontend renders charts/tables using the template pages (`analytics.html`, `link_detail.html`).

## Key code modules

- `app.py`
  - Flask app routes and request handling
  - delegates core logic to services

- `models/` (SQLAlchemy models)
  - `Link`, `Click`, `RedirectRule`

- `services/shortener.py`
  - create/update/delete link operations
  - stores expiry/click limit/password hash

- `services/redirect_engine.py`
  - applies rules and selects final redirect URL
  - enforces expiry/click limit logic
  - records click events

- `services/analytics.py`
  - computes aggregations
  - produces chart-ready breakdowns
  - runs anomaly detection logic

## Environment / dependencies

The project depends on common Flask tooling plus libraries used for:
- QR generation (`qrcode`, `pillow`)
- request analytics (user-agent parsing `user-agents`)
- optional geoip lookups (`geoip2`)

## How to run

1) Install dependencies:
```bash
python -m pip install -r requirements.txt
```

2) Run server:
```bash
python app.py
```

3) Open in browser:
- `http://127.0.0.1:5000`

## Current known UI assets

If you see missing assets like:
- `GET /static/css/style.css 404`

That indicates the template expects `static/css/style.css` but the file may not exist in your environment. This does **not** affect core redirect/analytics functionality.

