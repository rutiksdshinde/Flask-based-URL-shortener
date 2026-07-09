# LinkIntel URL Shortener (Link Intelligence Layer)

A feature-rich Flask URL shortener that goes beyond basic redirects by adding:

- **Conditional redirects** using rules (device, geo/country, time of day, referrer)
- **Real-time click analytics** (device/browser + country + referrer + timeline)
- **Anomaly detection** for suspicious traffic patterns
- **Link controls**: expiry (date/time or hours), click limit, active/inactive
- **Password protection** for sensitive links
- **QR code generation** for every created short link
- **Admin UI**: manage links, edit settings, add/remove rules, view analytics




## Links
- **Portfolio:** https://prismatic-alpaca-376b6f.netlify.app
- **LinkedIn:** https://www.linkedin.com/in/rutik-shinde-09a438237
- **GitHub:** https://github.com/rutiksdshinde




## Features / Routes

- `GET /` — Home page
- `GET/POST /create` — Create a new shortened link
- `/<short_code>` — Redirect handler + click tracking
- `GET /links` — List all links
- `GET /link/<link_id>` — Link detail + analytics
- `GET /link/<link_id>/edit` — Edit link settings
- `POST /link/<link_id>/delete` — Delete a link
- `GET/POST /link/<link_id>/rules` — Manage conditional redirect rules
- `GET /analytics` — Analytics dashboard (summary + recent clicks)

## API (optional)

All API endpoints require an API key if `API_KEY` is configured.

- `POST /api/shorten` — Create a short link
- `GET /api/link/<short_code>` — Fetch link info
- `GET /api/link/<short_code>/stats` — Fetch summary stats
- `POST /api/link/<short_code>/rules` — Add a redirect rule
- `GET /api/stats` — Overall analytics summary

## Setup

### 1) Install dependencies
From this folder:

```bash
python -m pip install -r requirements.txt
```

### 2) Run the server
```bash
python app.py
```

By default, it starts on:
- `http://127.0.0.1:5000`
- (also exposed on your LAN IP)

## Notes

- This project uses a local SQLite database by default (`sqlite:///url_shortener.db`).
- QR codes are generated under `static/qr/`.

## Project Structure

- `app.py` — Flask app + routes
- `models/` — SQLAlchemy models (`link`, `click`, `redirect_rule`)
- `services/` — business logic:
  - `shortener.py` — create/update/delete links
  - `redirect_engine.py` — process redirects based on rules
  - `analytics.py` — aggregation + anomaly detection
- `templates/` — HTML templates
- `static/` — CSS and generated QR images

Outputs

![alt text](1.png) ![alt text](2.png) ![alt text](3.png) ![alt text](4.png)