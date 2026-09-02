import os
import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

REFRESH_LEAD = timedelta(days=7)


def square_token_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "local" / "square_oauth.json"


def load_square_tokens() -> dict:
    path = square_token_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_square_tokens(data: dict) -> dict:
    path = square_token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = load_square_tokens()
    for key, value in data.items():
        if value is not None:
            saved[key] = value
    path.write_text(json.dumps(saved), encoding="utf-8")
    return saved


def square_token_expires_at() -> str:
    return str(load_square_tokens().get("expires_at") or "")


def token_needs_refresh(saved: dict | None = None, now: datetime | None = None, lead: timedelta | None = None) -> bool:
    saved = saved if saved is not None else load_square_tokens()
    if not saved.get("refresh_token"):
        return False
    raw = str(saved.get("expires_at") or "")
    if not raw:
        return True
    now = now or datetime.now(timezone.utc)
    lead = REFRESH_LEAD if lead is None else lead
    try:
        exp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return True
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return now + lead >= exp


def _oauth_client():
    client_id = os.environ.get("SQUARE_APPLICATION_ID")
    client_secret = os.environ.get("SQUARE_APPLICATION_SECRET")
    host = os.environ.get("SQUARE_CONNECT_HOST")
    if not client_id or not client_secret or not host:
        raise ValueError("请先 export SQUARE_APPLICATION_ID 和 SQUARE_APPLICATION_SECRET 和 SQUARE_CONNECT_HOST")
    return client_id, client_secret, host


def _post_oauth_token(host: str, body: dict) -> dict:
    req = urllib.request.Request(
        f"{host}/oauth2/token",
        data=json.dumps(body).encode(),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()) from e


def refresh_square_access_token(saved: dict | None = None) -> dict:
    saved = saved if saved is not None else load_square_tokens()
    refresh_token = saved.get("refresh_token")
    if not refresh_token:
        raise ValueError("Square 授权已失效，请重新连接 Square")
    client_id, client_secret, host = _oauth_client()
    data = _post_oauth_token(host, {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
    })
    if not data.get("access_token"):
        raise ValueError("Square 续期失败，请重新连接 Square")
    return save_square_tokens(data)


def ensure_square_access_token(*, force_refresh: bool = False) -> str:
    saved = load_square_tokens()
    if force_refresh or token_needs_refresh(saved):
        saved = refresh_square_access_token(saved)
    token = (saved.get("access_token") or os.environ.get("SQUARE_ACCESS_TOKEN") or "").strip()
    if not token:
        raise ValueError("请先连接 Square")
    return token


def exchange_square_code(code) -> dict:
    client_id, client_secret, square_connect_host = _oauth_client()
    square_redirect_uri = os.environ.get("SQUARE_REDIRECT_URI")
    if not square_redirect_uri:
        raise ValueError("请先 export SQUARE_APPLICATION_ID 和 SQUARE_APPLICATION_SECRET 和 SQUARE_CONNECT_HOST")
    data = _post_oauth_token(square_connect_host, {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": square_redirect_uri,
    })
    return save_square_tokens(data)


def list_square_locations(token) -> list:
    host = os.environ.get("SQUARE_CONNECT_HOST")
    if not host or not token:
        raise ValueError("缺少 SQUARE_CONNECT_HOST 或 token")
    req = urllib.request.Request(f"{host}/v2/locations", method="GET")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Square-Version", "2025-01-23")
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
            return data.get("locations", [])
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()) from e
