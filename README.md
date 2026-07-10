# URL Shortener with Click Analytics

A Flask web app that shortens long URLs, tracks every click, and shows
analytics (clicks over time) for each link — with custom aliases and
auto-generated QR codes.

## Features

- Shorten any valid `http://` or `https://` URL into a random 6-character short code
- **Custom aliases** — optionally pick your own short code, checked for availability live as you type
- **QR codes** — every short link gets an auto-generated QR code, plus a standalone QR generator for any text or link
- **Live preview** — see a real, working QR code generate as you type, before you even submit
- Smart domain detection — recognizes YouTube, GitHub, LinkedIn, and other common links as you paste them
- Keyboard-first navigation — press `/` to focus the input, `Cmd/Ctrl+K` for a quick command palette
- Copy-to-clipboard button for the generated short link, with a loading state on submit
- Visiting a short link redirects to the original URL and logs the click
- Dashboard listing every shortened URL with total clicks and creation date
- Per-link analytics page with a Chart.js bar chart of clicks per day, plus a
  list of the 10 most recent click timestamps
- Custom 404 and 500 error pages, keyboard focus states throughout, Open Graph
  meta tags for clean link previews when shared
- No login/accounts — single-user, anonymous access

## Tech Stack

- Python 3 + Flask
- SQLite (via Python's built-in `sqlite3` module)
- Jinja2 templates (server-rendered, no frontend framework) + vanilla JS
- Chart.js (loaded via CDN) for the analytics chart
- `qrcode` + Pillow for QR code generation
- `pytest` for automated testing (52 tests)
- `gunicorn` as the production WSGI server (see Deployment notes below)

## Project Structure

```
url_shortener/
├── app.py                  # Flask app, routes, database logic
├── requirements.txt
├── Procfile                 # production start command (for hosting platforms)
├── .gitignore
├── tests/
│   └── test_app.py          # pytest suite, 25 tests covering all routes
├── templates/
│   ├── base.html            # shared layout + navbar
│   ├── index.html           # homepage / shorten form
│   ├── dashboard.html       # list of all shortened URLs
│   ├── url_detail.html      # analytics page for one URL
│   └── 404.html
└── static/
    └── style.css
```

`database.db` is created automatically on first run and is not committed to
the repo (see `.gitignore`).

## Setup & Run

1. **Create a virtual environment (recommended)**
   ```bash
   python -m venv venv
   venv\Scripts\activate        # Windows
   source venv/bin/activate     # macOS/Linux
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the app**
   ```bash
   python app.py
   ```
   The database file is created automatically on first run — no manual setup
   needed. By default this runs Flask's development server with debug mode
   **off**. To enable debug mode while developing locally, set an environment
   variable first:
   ```bash
   set FLASK_DEBUG=1          # Windows
   export FLASK_DEBUG=1       # macOS/Linux
   python app.py
   ```

4. **Open in your browser**
   ```
   http://127.0.0.1:5000
   ```

## Running the tests

```bash
pytest
```

25 tests cover URL validation, custom alias rules (collisions, invalid
characters, reserved words), redirect behavior, click tracking, dashboard and
analytics rendering, QR code generation, and 404 handling. Each test run uses
an isolated temporary database, so tests never touch your real `database.db`.

## Usage

- Go to the homepage, paste a long URL (optionally with a custom alias), click
  **Shorten**. Copy the short link or grab its QR code.
- Visit `/dashboard` to see every link you've created and its click count.
- Click any row in the dashboard to see that link's detailed analytics,
  including a daily click chart and its QR code.
- Visiting a short link (e.g. `http://127.0.0.1:5000/aB3xY9`) redirects to the
  original URL and records the click.

## Deployment notes

This project is built to be deployment-ready but is currently run locally
only. The pieces needed to host it publicly (free tier, no cost) are already
in place:

- `Procfile` and `gunicorn` are included so a platform like Render or Railway
  can run the app with a production WSGI server instead of Flask's dev server
- Debug mode is off by default and only enabled via an explicit environment
  variable — Flask's debugger allows arbitrary code execution from the
  browser and should never be on for anything publicly reachable

**One tradeoff worth knowing**: this app uses SQLite, which stores data as a
single file on disk. Most free hosting platforms reset their filesystem on
every redeploy, which would wipe the database. For a persistent public
deployment, the database would need to move to a hosted service like
Supabase or Neon (both have free tiers) instead of local SQLite. That's a
deliberate scope decision for this version, not an oversight.

## Notes

- This app is intended for local/single-user use — there's no authentication,
  so anyone with access to the server can see the dashboard.
- The database resets if you delete `database.db`; it will be recreated
  automatically on the next run.
