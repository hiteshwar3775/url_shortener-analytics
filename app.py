"""
URL Shortener with Click Analytics
A Flask application that shortens URLs, tracks clicks, and shows analytics.
"""

import sqlite3
import random
import string
import re
import io
import os
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, render_template, request, redirect, g, abort, send_file, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
import qrcode

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "database.db"
SHORT_CODE_LENGTH = 6
SHORT_CODE_CHARS = string.ascii_letters + string.digits

# Set FLASK_DEBUG=1 in your environment to enable debug mode during development.
# Never enable debug mode if this app is ever exposed beyond localhost —
# Flask's debugger allows arbitrary code execution from the browser.
DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"

# Routes that a custom alias must never be allowed to shadow
RESERVED_CODES = {"dashboard", "static", "favicon.ico", "qr", "api", "qr-tool", "about", "help", "alias-check"}

ALIAS_REGEX = re.compile(r'^[A-Za-z0-9_-]{3,30}$')

URL_REGEX = re.compile(
    r'^(https?://)'                                  # http:// or https://
    r'([A-Za-z0-9-]+\.)+[A-Za-z]{2,}'                 # domain
    r'(:\d+)?'                                        # optional port
    r'(/[^\s]*)?$'                                    # optional path
)

app = Flask(__name__)

# Render (and most hosting platforms) terminate HTTPS at a reverse proxy and
# forward requests to this app over plain HTTP internally. Without this,
# request.host_url would report "http://" even on a live https:// site,
# producing incorrect short URLs and QR codes. x_proto=1 trusts one hop of
# X-Forwarded-Proto; x_host=1 trusts one hop of X-Forwarded-Host.
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)


# ---------- Database helpers ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("""
        CREATE TABLE IF NOT EXISTS urls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_url TEXT NOT NULL,
            short_code TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            click_count INTEGER NOT NULL DEFAULT 0
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS clicks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_id INTEGER NOT NULL,
            clicked_at TEXT NOT NULL,
            FOREIGN KEY (url_id) REFERENCES urls (id)
        )
    """)
    db.commit()
    db.close()


# ---------- Utility functions ----------
def is_valid_url(url: str) -> bool:
    if not url or len(url) > 2048:
        return False
    return bool(URL_REGEX.match(url.strip()))


def is_valid_alias(alias: str) -> bool:
    if not alias:
        return False
    return bool(ALIAS_REGEX.match(alias)) and alias.lower() not in RESERVED_CODES


def generate_short_code(db) -> str:
    while True:
        code = "".join(random.choices(SHORT_CODE_CHARS, k=SHORT_CODE_LENGTH))
        existing = db.execute(
            "SELECT id FROM urls WHERE short_code = ?", (code,)
        ).fetchone()
        if not existing:
            return code


# ---------- Routes ----------
@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    short_url = None
    original_url_display = None
    submitted_alias = ""

    if request.method == "POST":
        original_url = request.form.get("url", "").strip()
        custom_alias = request.form.get("alias", "").strip()
        submitted_alias = custom_alias

        if not is_valid_url(original_url):
            error = "Please enter a valid URL starting with http:// or https://"
        elif custom_alias and not is_valid_alias(custom_alias):
            error = ("Custom alias must be 3-30 characters: letters, numbers, "
                      "hyphens, or underscores only.")
        else:
            db = get_db()

            if custom_alias:
                existing = db.execute(
                    "SELECT id FROM urls WHERE short_code = ?", (custom_alias,)
                ).fetchone()
                if existing:
                    error = f"The alias \"{custom_alias}\" is already taken. Try another."
                else:
                    short_code = custom_alias
            else:
                short_code = generate_short_code(db)

            if error is None:
                created_at = datetime.now(timezone.utc).isoformat()
                db.execute(
                    "INSERT INTO urls (original_url, short_code, created_at, click_count) "
                    "VALUES (?, ?, ?, 0)",
                    (original_url, short_code, created_at),
                )
                db.commit()

                short_url = request.host_url.rstrip("/") + "/" + short_code
                original_url_display = original_url
                submitted_alias = ""

    return render_template(
        "index.html",
        error=error,
        short_url=short_url,
        original_url=original_url_display,
        submitted_alias=submitted_alias,
    )


@app.route("/alias-check")
def alias_check():
    """Read-only endpoint for live alias availability checking as the user types.
    Does not create anything — just reports whether the given alias could be used."""
    alias = request.args.get("alias", "").strip()

    if not alias:
        return jsonify({"status": "empty"})

    if not is_valid_alias(alias):
        return jsonify({
            "status": "invalid",
            "message": "3-30 characters: letters, numbers, hyphens, underscores only",
        })

    db = get_db()
    existing = db.execute(
        "SELECT id FROM urls WHERE short_code = ?", (alias,)
    ).fetchone()

    if existing:
        return jsonify({"status": "taken", "message": f'"{alias}" is already taken'})

    return jsonify({"status": "available", "message": f'"{alias}" is available'})


@app.route("/<short_code>")
def redirect_short_code(short_code):
    # Avoid hijacking reserved routes
    if short_code.lower() in RESERVED_CODES:
        abort(404)

    db = get_db()
    row = db.execute(
        "SELECT id, original_url FROM urls WHERE short_code = ?", (short_code,)
    ).fetchone()

    if row is None:
        abort(404)

    db.execute(
        "UPDATE urls SET click_count = click_count + 1 WHERE id = ?", (row["id"],)
    )
    db.execute(
        "INSERT INTO clicks (url_id, clicked_at) VALUES (?, ?)",
        (row["id"], datetime.now(timezone.utc).isoformat()),
    )
    db.commit()

    return redirect(row["original_url"], code=302)


@app.route("/qr/<short_code>")
def qr_code(short_code):
    db = get_db()
    row = db.execute(
        "SELECT id FROM urls WHERE short_code = ?", (short_code,)
    ).fetchone()

    if row is None:
        abort(404)

    short_url = request.host_url.rstrip("/") + "/" + short_code

    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(short_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#12151c", back_color="#edebe3")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    return send_file(buffer, mimetype="image/png")


@app.route("/dashboard")
def dashboard():
    db = get_db()
    urls = db.execute(
        "SELECT id, original_url, short_code, created_at, click_count "
        "FROM urls ORDER BY created_at DESC"
    ).fetchall()

    return render_template("dashboard.html", urls=urls, host_url=request.host_url.rstrip("/"))


@app.route("/dashboard/<short_code>")
def url_detail(short_code):
    db = get_db()
    url_row = db.execute(
        "SELECT id, original_url, short_code, created_at, click_count "
        "FROM urls WHERE short_code = ?", (short_code,)
    ).fetchone()

    if url_row is None:
        abort(404)

    clicks = db.execute(
        "SELECT clicked_at FROM clicks WHERE url_id = ? ORDER BY clicked_at ASC",
        (url_row["id"],),
    ).fetchall()

    # Group clicks by day for the chart
    daily_counts = {}
    for click in clicks:
        day = click["clicked_at"][:10]  # YYYY-MM-DD
        daily_counts[day] = daily_counts.get(day, 0) + 1

    chart_labels = list(daily_counts.keys())
    chart_data = list(daily_counts.values())

    recent_clicks = list(reversed(clicks))[:10]

    return render_template(
        "url_detail.html",
        url=url_row,
        host_url=request.host_url.rstrip("/"),
        chart_labels=chart_labels,
        chart_data=chart_data,
        recent_clicks=recent_clicks,
        has_clicks=len(clicks) > 0,
    )


@app.route("/qr-tool", methods=["GET", "POST"])
def qr_tool():
    error = None
    qr_data = None

    if request.method == "POST":
        qr_data = request.form.get("data", "").strip()
        if not qr_data:
            error = "Please enter a link or some text to encode."
        elif len(qr_data) > 1500:
            error = "That's too long for a QR code to encode reliably. Try something shorter."

    return render_template("qr_tool.html", error=error, qr_data=(qr_data if not error else None))


@app.route("/qr-tool/image")
def qr_tool_image():
    data = request.args.get("data", "").strip()
    if not data or len(data) > 1500:
        abort(404)

    qr = qrcode.QRCode(box_size=8, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#12151c", back_color="#edebe3")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    return send_file(buffer, mimetype="image/png")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/help")
def help_page():
    return render_template("help.html")


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("500.html"), 500


init_db()  # Creates tables if they don't exist yet — runs on every import,
           # so this works whether started via `python app.py` or `gunicorn app:app`


if __name__ == "__main__":
    app.run(debug=DEBUG)
