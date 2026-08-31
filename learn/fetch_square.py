import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from square_to_kds_order import square_to_kds_order

import os
import json
import urllib.request
import urllib.error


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

    url = f"{square_connect_host}/v2/orders/search"
    body = json.dumps({"location_ids":[location_id]}).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Square-Version","2025-01-23")
    with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
    orders = data.get("orders") or []
    result = []
    for square_order in orders:
        result.append(square_to_kds_order(square_order))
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

    
