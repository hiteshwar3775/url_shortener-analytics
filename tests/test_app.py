"""
Test suite for the URL Shortener app.

Run with:
    pytest
from the project root (make sure dependencies from requirements.txt are installed).

Each test gets a fresh, isolated temporary database via the `client` fixture,
so tests never interfere with each other or with your real database.db.
"""

import sqlite3
import pytest
import app as app_module


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Provides a Flask test client backed by a fresh temporary SQLite database."""
    test_db = tmp_path / "test_database.db"
    monkeypatch.setattr(app_module, "DATABASE", test_db)

    db = sqlite3.connect(test_db)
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

    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


def get_short_code(client, response_data):
    """Helper: pull the short code out of a successful shorten response."""
    text = response_data.decode()
    start = text.find('id="shortUrlInput" value="') + len('id="shortUrlInput" value="')
    end = text.find('"', start)
    short_url = text[start:end]
    return short_url.rstrip("/").split("/")[-1]


# ---------- Homepage & shortening ----------

class TestHomepage:
    def test_homepage_loads(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert b"Make it short" in response.data

    def test_shorten_valid_url(self, client):
        response = client.post("/", data={"url": "https://www.example.com/page"})
        assert response.status_code == 200
        assert b"collapse-result" in response.data

    def test_reject_invalid_url(self, client):
        response = client.post("/", data={"url": "not-a-url"})
        assert b"valid URL" in response.data

    def test_reject_empty_url(self, client):
        response = client.post("/", data={"url": ""})
        assert b"valid URL" in response.data


# ---------- Custom aliases ----------

class TestCustomAlias:
    def test_valid_custom_alias_accepted(self, client):
        response = client.post(
            "/", data={"url": "https://mysite.com/page", "alias": "my-alias"}
        )
        assert b"my-alias" in response.data

    def test_custom_alias_redirects_correctly(self, client):
        client.post("/", data={"url": "https://mysite.com/page", "alias": "my-alias"})
        response = client.get("/my-alias", follow_redirects=False)
        assert response.status_code == 302
        assert response.location == "https://mysite.com/page"

    def test_duplicate_alias_rejected(self, client):
        client.post("/", data={"url": "https://a.com", "alias": "taken"})
        response = client.post("/", data={"url": "https://b.com", "alias": "taken"})
        assert b"already taken" in response.data

    def test_invalid_alias_characters_rejected(self, client):
        response = client.post(
            "/", data={"url": "https://a.com", "alias": "bad alias!!"}
        )
        assert b"letters, numbers" in response.data

    def test_alias_too_short_rejected(self, client):
        response = client.post("/", data={"url": "https://a.com", "alias": "ab"})
        assert b"3-30 characters" in response.data

    def test_reserved_word_as_alias_rejected(self, client):
        response = client.post(
            "/", data={"url": "https://a.com", "alias": "dashboard"}
        )
        assert response.status_code == 200
        assert (b"letters, numbers" in response.data
                or b"already taken" in response.data)

    def test_blank_alias_falls_back_to_random_code(self, client):
        response = client.post(
            "/", data={"url": "https://a.com/page", "alias": ""}
        )
        assert b"collapse-result" in response.data


# ---------- Redirect & click tracking ----------

class TestRedirectAndClicks:
    def test_redirect_to_original_url(self, client):
        response = client.post("/", data={"url": "https://redirect-test.com"})
        code = get_short_code(client, response.data)

        response = client.get(f"/{code}", follow_redirects=False)
        assert response.status_code == 302
        assert response.location == "https://redirect-test.com"

    def test_unknown_short_code_returns_404(self, client):
        response = client.get("/doesnotexist999")
        assert response.status_code == 404

    def test_click_count_increments(self, client):
        response = client.post("/", data={"url": "https://click-test.com"})
        code = get_short_code(client, response.data)

        client.get(f"/{code}")
        client.get(f"/{code}")
        client.get(f"/{code}")

        response = client.get("/dashboard")
        assert response.status_code == 200

        db = sqlite3.connect(app_module.DATABASE)
        row = db.execute(
            "SELECT click_count FROM urls WHERE short_code = ?", (code,)
        ).fetchone()
        db.close()
        assert row[0] == 3

    def test_each_click_logged_individually(self, client):
        response = client.post("/", data={"url": "https://log-test.com"})
        code = get_short_code(client, response.data)

        client.get(f"/{code}")
        client.get(f"/{code}")

        db = sqlite3.connect(app_module.DATABASE)
        count = db.execute("SELECT COUNT(*) FROM clicks").fetchone()[0]
        db.close()
        assert count == 2


# ---------- Dashboard & analytics ----------

class TestDashboardAndAnalytics:
    def test_dashboard_lists_shortened_urls(self, client):
        client.post("/", data={"url": "https://dashboard-test.com/page"})
        response = client.get("/dashboard")
        assert response.status_code == 200
        assert b"dashboard-test.com" in response.data

    def test_dashboard_empty_state(self, client):
        response = client.get("/dashboard")
        assert response.status_code == 200
        assert b"Nothing here yet" in response.data

    def test_detail_page_renders_for_valid_code(self, client):
        response = client.post("/", data={"url": "https://detail-test.com"})
        code = get_short_code(client, response.data)

        response = client.get(f"/dashboard/{code}")
        assert response.status_code == 200

    def test_detail_page_404s_for_invalid_code(self, client):
        response = client.get("/dashboard/doesnotexist999")
        assert response.status_code == 404

    def test_detail_page_shows_empty_state_with_no_clicks(self, client):
        response = client.post("/", data={"url": "https://no-clicks-test.com"})
        code = get_short_code(client, response.data)

        response = client.get(f"/dashboard/{code}")
        assert b"No clicks yet" in response.data

    def test_detail_page_shows_chart_after_clicks(self, client):
        response = client.post("/", data={"url": "https://chart-test.com"})
        code = get_short_code(client, response.data)
        client.get(f"/{code}")

        response = client.get(f"/dashboard/{code}")
        assert b"clicksChart" in response.data


# ---------- QR codes ----------

class TestQRCode:
    def test_qr_code_generates_png_for_valid_code(self, client):
        response = client.post("/", data={"url": "https://qr-test.com"})
        code = get_short_code(client, response.data)

        response = client.get(f"/qr/{code}")
        assert response.status_code == 200
        assert response.content_type == "image/png"
        assert len(response.data) > 100

    def test_qr_code_404s_for_invalid_code(self, client):
        response = client.get("/qr/doesnotexist999")
        assert response.status_code == 404


# ---------- 404 handling ----------

class TestNotFound:
    def test_custom_404_page_renders(self, client):
        response = client.get("/some-nonexistent-route-abc")
        assert response.status_code == 404
        assert b"404" in response.data

    def test_reserved_words_dont_leak_as_short_codes(self, client):
        # "static" and "qr" are reserved and should never resolve as a short code
        response = client.get("/static")
        assert response.status_code == 404


# ---------- Standalone QR generator ----------

class TestStandaloneQRTool:
    def test_qr_tool_page_loads(self, client):
        response = client.get("/qr-tool")
        assert response.status_code == 200
        assert b"Generate a QR code" in response.data

    def test_qr_tool_generates_for_any_text(self, client):
        response = client.post("/qr-tool", data={"data": "just some plain text, not a URL"})
        assert response.status_code == 200
        assert b"qr-result" in response.data

    def test_qr_tool_rejects_empty_input(self, client):
        response = client.post("/qr-tool", data={"data": ""})
        assert b"Please enter" in response.data

    def test_qr_tool_rejects_overly_long_input(self, client):
        response = client.post("/qr-tool", data={"data": "x" * 2000})
        assert b"too long" in response.data

    def test_qr_tool_image_route_returns_png(self, client):
        response = client.get("/qr-tool/image?data=https://example.com")
        assert response.status_code == 200
        assert response.content_type == "image/png"

    def test_qr_tool_image_404s_without_data(self, client):
        response = client.get("/qr-tool/image")
        assert response.status_code == 404


# ---------- About & Help pages ----------

class TestStaticPages:
    def test_about_page_loads(self, client):
        response = client.get("/about")
        assert response.status_code == 200
        assert b"About Snap" in response.data

    def test_help_page_loads(self, client):
        response = client.get("/help")
        assert response.status_code == 200
        assert b"Help" in response.data


# ---------- Homepage cleanup ----------

class TestHomepageCleanup:
    def test_stats_strip_removed(self, client):
        # The live-usage stats strip was removed — it should never appear.
        response = client.get("/")
        assert b"stats-strip" not in response.data

    def test_demo_loop_removed(self, client):
        # The auto-playing demo loop was removed per a later design decision.
        response = client.get("/")
        assert b"demo-loop" not in response.data

    def test_homepage_still_has_core_form(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert b"urlInput" in response.data
        assert b"aliasInput" in response.data


# ---------- Logo / branding ----------

class TestLogo:
    def test_chain_link_logo_present(self, client):
        response = client.get("/")
        assert b"logo-wrap" in response.data
        assert b"chain-link" in response.data

    def test_old_scissors_icon_fully_removed(self, client):
        response = client.get("/")
        assert b"scissors" not in response.data


# ---------- Live alias availability check ----------

class TestAliasCheckEndpoint:
    def test_empty_alias_returns_empty_status(self, client):
        response = client.get("/alias-check?alias=")
        assert response.status_code == 200
        assert response.get_json()["status"] == "empty"

    def test_missing_alias_param_returns_empty_status(self, client):
        response = client.get("/alias-check")
        assert response.get_json()["status"] == "empty"

    def test_too_short_alias_is_invalid(self, client):
        response = client.get("/alias-check?alias=ab")
        assert response.get_json()["status"] == "invalid"

    def test_bad_characters_alias_is_invalid(self, client):
        response = client.get("/alias-check?alias=bad alias!!")
        assert response.get_json()["status"] == "invalid"

    def test_reserved_word_is_invalid(self, client):
        response = client.get("/alias-check?alias=dashboard")
        assert response.get_json()["status"] == "invalid"

    def test_available_alias_reports_available(self, client):
        response = client.get("/alias-check?alias=totally-fresh-alias")
        assert response.get_json()["status"] == "available"

    def test_taken_alias_reports_taken(self, client):
        client.post("/", data={"url": "https://a.com", "alias": "already-used"})
        response = client.get("/alias-check?alias=already-used")
        assert response.get_json()["status"] == "taken"

    def test_alias_check_does_not_create_a_link(self, client):
        # Checking availability should never actually create a database row
        client.get("/alias-check?alias=should-not-exist")
        response = client.get("/should-not-exist")
        assert response.status_code == 404


# ---------- Polish: favicon, error pages, meta tags ----------

class TestPolish:
    def test_favicon_is_served(self, client):
        response = client.get("/static/favicon.svg")
        assert response.status_code == 200
        assert "svg" in response.content_type

    def test_favicon_linked_in_head(self, client):
        response = client.get("/")
        assert b"favicon.svg" in response.data

    def test_custom_500_handler_renders_correctly(self):
        # Call the handler directly, since Flask's TESTING mode normally
        # re-raises exceptions rather than invoking error handlers.
        with app_module.app.app_context():
            with app_module.app.test_request_context("/"):
                html, status = app_module.server_error(Exception("simulated failure"))
                assert status == 500
                assert "500" in html
                assert "homepage" in html.lower()

    def test_open_graph_tags_present(self, client):
        response = client.get("/")
        assert b'property="og:title"' in response.data
        assert b'property="og:description"' in response.data
        assert b'property="og:url"' in response.data

    def test_keyboard_focus_styles_defined(self, client):
        css_response = client.get("/static/style.css")
        assert b"focus-visible" in css_response.data

    def test_shorten_button_has_loading_state_markup(self, client):
        response = client.get("/")
        assert b"btn-spinner" in response.data
        assert b"btn-label" in response.data

    def test_live_preview_has_alias_mirroring_elements(self, client):
        # previewArrow and previewCode must exist for the JS to instantly
        # mirror the typed alias into the live preview panel
        response = client.get("/")
        assert b'id="previewArrow"' in response.data
        assert b'id="previewCode"' in response.data
