from datetime import datetime, timezone

from learn.square_oauth import save_square_tokens, token_needs_refresh


def _now():
    return datetime(2026, 9, 1, 16, 0, tzinfo=timezone.utc)


def test_refresh_when_expiry_within_seven_days():
    saved = {
        "refresh_token": "r",
        "expires_at": "2026-09-05T12:00:00Z",
    }
    assert token_needs_refresh(saved, now=_now()) is True


def test_no_refresh_when_expiry_far_away():
    saved = {
        "refresh_token": "r",
        "expires_at": "2026-10-01T15:41:15Z",
    }
    assert token_needs_refresh(saved, now=_now()) is False


def test_refresh_when_already_expired():
    saved = {
        "refresh_token": "r",
        "expires_at": "2026-08-01T00:00:00Z",
    }
    assert token_needs_refresh(saved, now=_now()) is True


def test_no_refresh_without_refresh_token():
    saved = {"access_token": "a", "expires_at": "2026-09-02T00:00:00Z"}
    assert token_needs_refresh(saved, now=_now()) is False


def test_refresh_when_expiry_missing():
    saved = {"refresh_token": "r", "access_token": "a"}
    assert token_needs_refresh(saved, now=_now()) is True


def test_save_tokens_keeps_old_refresh(monkeypatch, tmp_path):
    path = tmp_path / "square_oauth.json"
    monkeypatch.setattr("learn.square_oauth.square_token_path", lambda: path)
    path.write_text('{"refresh_token":"old","access_token":"a"}', encoding="utf-8")
    saved = save_square_tokens({"access_token": "b", "expires_at": "2026-10-01T00:00:00Z"})
    assert saved["refresh_token"] == "old"
    assert saved["access_token"] == "b"
