import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from square_to_kds_order import square_to_kds_order
from square_oauth import ensure_square_access_token

import os
import json
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone


def _square_auth():
    square_connect_host = os.environ.get("SQUARE_CONNECT_HOST")
    location_id = os.environ.get("SQUARE_LOCATION_ID")
    if not square_connect_host:
        raise ValueError("请先 export SQUARE_CONNECT_HOST")
    if not location_id:
        raise ValueError("请先 export SQUARE_LOCATION_ID")
    token = ensure_square_access_token()
    if not token:
        raise ValueError("请先连接 Square")
    return square_connect_host, token, location_id


_category_cache: dict[str, list[str]] = {}
_category_id_to_name: dict[str, str] = {}
_category_names_loaded = False
_catalog_denied = False


def _square_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Square-Version": "2025-01-23",
    }


def _read_json(req):
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()[:400]) from e


def _unauthorized(exc: BaseException) -> bool:
    text = str(exc).upper()
    return "UNAUTHORIZED" in text or "ACCESS_TOKEN_EXPIRED" in text


def _retry_auth(exc: BaseException, retry: bool):
    if retry and _unauthorized(exc):
        return ensure_square_access_token(force_refresh=True)
    raise exc


def _square_request(url, token, body, retry=True):
    req = urllib.request.Request(url, data=body, method="POST")
    for key, value in _square_headers(token).items():
        req.add_header(key, value)
    req.add_header("Content-Type", "application/json")
    try:
        return _read_json(req)
    except ValueError as exc:
        new_token = _retry_auth(exc, retry)
        return _square_request(url, new_token, body, retry=False)


def _square_get(url, token, retry=True):
    req = urllib.request.Request(url, method="GET")
    for key, value in _square_headers(token).items():
        req.add_header(key, value)
    try:
        return _read_json(req)
    except ValueError as exc:
        new_token = _retry_auth(exc, retry)
        return _square_get(url, new_token, retry=False)


def _mark_catalog_denied(exc):
    global _catalog_denied
    if "ITEMS_READ" in str(exc) or "INSUFFICIENT" in str(exc):
        _catalog_denied = True
        return True
    return False


def _remember_category_objects(objects):
    for obj in objects or []:
        name = (obj.get("category_data") or {}).get("name")
        if obj.get("id") and name:
            _category_id_to_name[obj["id"]] = name


def _ensure_category_id_names():
    global _category_names_loaded
    if _catalog_denied or _category_names_loaded:
        return
    host, token, _loc = _square_auth()
    cursor = None
    try:
        while True:
            path = f"{host}/v2/catalog/list?types=CATEGORY"
            if cursor:
                path += f"&cursor={urllib.parse.quote(cursor)}"
            data = _square_get(path, token)
            _remember_category_objects(data.get("objects") or [])
            cursor = data.get("cursor")
            if not cursor:
                break
    except ValueError as exc:
        if _mark_catalog_denied(exc):
            return
        raise
    _category_names_loaded = True


def _fill_category_id_names(category_ids):
    wanted = [cid for cid in dict.fromkeys(category_ids) if cid and cid not in _category_id_to_name]
    if not wanted or _catalog_denied:
        return
    host, token, _loc = _square_auth()
    try:
        data = _square_request(
            f"{host}/v2/catalog/batch-retrieve",
            token,
            json.dumps({"object_ids": wanted}).encode(),
        )
    except ValueError as exc:
        if _mark_catalog_denied(exc):
            return
        raise
    _remember_category_objects(data.get("objects") or [])


def _catalog_ids_for_item(item):
    data = item.get("item_data") or {}
    ids = []
    if data.get("category_id"):
        ids.append(data["category_id"])
    for raw in data.get("categories") or []:
        ids.append(raw.get("id") if isinstance(raw, dict) else raw)
    reporting = data.get("reporting_category")
    if isinstance(reporting, dict) and reporting.get("id"):
        ids.append(reporting["id"])
    return [cid for cid in ids if cid]


def _catalog_names_for_item(item, related, name_by_id=None):
    lookup = _category_id_to_name if name_by_id is None else name_by_id
    names = []
    seen = set()
    for cid in _catalog_ids_for_item(item):
        name = ((related.get(cid) or {}).get("category_data") or {}).get("name") or lookup.get(cid)
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


def fetch_category_names_by_object_id(object_ids):
    wanted = [oid for oid in dict.fromkeys(object_ids) if oid]
    missing = [oid for oid in wanted if oid not in _category_cache]
    if not missing or _catalog_denied:
        return {oid: _category_cache.get(oid, []) for oid in wanted}
    try:
        _ensure_category_id_names()
        if _catalog_denied:
            return {}
        host, token, _loc = _square_auth()
        data = _square_request(
            f"{host}/v2/catalog/batch-retrieve",
            token,
            json.dumps({
                "object_ids": missing,
                "include_related_objects": True,
            }).encode(),
        )
    except ValueError as exc:
        if _mark_catalog_denied(exc):
            return {}
        raise
    related = {obj["id"]: obj for obj in (data.get("related_objects") or [])}
    objects = {obj["id"]: obj for obj in (data.get("objects") or [])}
    all_objs = {**related, **objects}
    items_by_oid = {}
    need_cat = []
    for oid in missing:
        obj = objects.get(oid) or {}
        item = obj
        if obj.get("type") == "ITEM_VARIATION":
            item_id = (obj.get("item_variation_data") or {}).get("item_id")
            item = all_objs.get(item_id) or {}
        items_by_oid[oid] = item
        need_cat.extend(_catalog_ids_for_item(item))
    _fill_category_id_names(need_cat)
    for oid in missing:
        _category_cache[oid] = _catalog_names_for_item(items_by_oid[oid], all_objs)
    return {oid: _category_cache.get(oid, []) for oid in wanted}


def _line_catalog_ids(orders):
    ids = []
    for order in orders:
        for item in order.get("line_items") or []:
            oid = item.get("catalog_object_id")
            if oid:
                ids.append(oid)
    return ids


def _convert_square_order(square_order, require_items=True, category_names_by_object_id=None):
    state = str(square_order.get("state") or "").upper()
    if state == "DRAFT":
        return None
    try:
        converted = square_to_kds_order(square_order, category_names_by_object_id)
    except ValueError:
        return None
    if require_items and not converted.get("items"):
        return None
    return converted


def fetch_square_kds_orders():
    square_connect_host, token, location_id = _square_auth()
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
    data = _square_request(url, token, body)
    orders = data.get("orders") or []
    cats = fetch_category_names_by_object_id(_line_catalog_ids(orders))
    result = []
    for square_order in orders:
        converted = _convert_square_order(square_order, category_names_by_object_id=cats)
        if converted:
            result.append(converted)
    return result


def fetch_square_orders_by_ids(order_ids):
    ids = [oid for oid in order_ids if oid]
    if not ids:
        return []
    square_connect_host, token, location_id = _square_auth()
    url = f"{square_connect_host}/v2/orders/batch-retrieve"
    result = []
    for start in range(0, len(ids), 100):
        chunk = ids[start:start + 100]
        data = _square_request(url, token, json.dumps({
            "location_id": location_id,
            "order_ids": chunk,
        }).encode())
        orders = data.get("orders") or []
        cats = fetch_category_names_by_object_id(_line_catalog_ids(orders))
        for square_order in orders:
            converted = _convert_square_order(square_order, require_items=False, category_names_by_object_id=cats)
            if converted:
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
