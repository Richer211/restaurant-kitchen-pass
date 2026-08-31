import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from square_to_kds_order import square_to_kds_order

import os
import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone


def fetch_square_kds_orders():
    path = Path(__file__).resolve().parent.parent / "data" / "local" / "square_oauth.json"
    token = None
    square_connect_host = os.environ.get("SQUARE_CONNECT_HOST")
    if not square_connect_host:
        raise ValueError("请先 export SQUARE_CONNECT_HOST")
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        token = saved.get("access_token")
    if not token:
        token = os.environ.get("SQUARE_ACCESS_TOKEN")
    location_id = os.environ.get("SQUARE_LOCATION_ID")
    if not token or not location_id:
        raise ValueError("请先 export SQUARE_ACCESS_TOKEN 和 SQUARE_LOCATION_ID")

    start_at = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = f"{square_connect_host}/v2/orders/search"
    body = json.dumps({
        "location_ids": [location_id],
        "limit": 100,
        "query": {
            "filter": {
                "date_time_filter": {"created_at": {"start_at": start_at}},
            },
            "sort": {"sort_field": "CREATED_AT", "sort_order": "DESC"},
        },
    }).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Square-Version", "2025-01-23")
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()[:400]) from e
    orders = data.get("orders") or []
    result = []
    for square_order in orders:
        state = str(square_order.get("state") or "").upper()
        if state in ("CANCELED", "DRAFT"):
            continue
        try:
            converted = square_to_kds_order(square_order)
        except ValueError:
            continue
        if not converted.get("items"):
            continue
        result.append(converted)
    return result

if __name__ == "__main__":

    for kds in fetch_square_kds_orders():
        payload = dict(kds)
        url = "http://127.0.0.1:8765/api/orders"
        data = json.dumps(payload).encode()
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req) as resp:
                data = json.loads(resp.read().decode())
                print(data)
        except urllib.error.HTTPError as e:
            print(e.read().decode())
            continue
