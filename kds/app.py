from __future__ import annotations
import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse,RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from learn.square_oauth import exchange_square_code, list_square_locations, square_token_expires_at

from kds.models import Channel, ItemStatus, SlotKind
from kds.service import KitchenPass
from kds.store import Store
from learn.fetch_square import fetch_square_kds_orders, fetch_square_orders_by_ids
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / "data" / "local"
app = FastAPI(title="Kitchen Pass V1")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=str(ROOT / "templates"))
kpass = KitchenPass(Store(DATA_DIR / "kds.sqlite"))
subscribers: set[WebSocket] = set()
SQUARE_SYNC_SEC = 5
square_sync: dict[str, Any] = {"at": "", "ok": True, "error": "", "token_expires_at": ""}


@app.middleware("http")
async def no_store_ui(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/ops", "/pass") or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


def _stamp_square_sync(ok: bool, error: str = "") -> None:
    square_sync["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    square_sync["ok"] = ok
    square_sync["error"] = error
    square_sync["token_expires_at"] = square_token_expires_at()


def public_snapshot() -> dict[str, Any]:
    snap = kpass.snapshot()
    snap["square_sync"] = dict(square_sync)
    return snap


async def broadcast() -> None:
    snap = public_snapshot()
    stale: list[WebSocket] = []
    for ws in subscribers:
        try:
            await ws.send_json({"type": "state", "payload": snap})
        except Exception:
            stale.append(ws)
    for ws in stale:
        subscribers.discard(ws)


def mutate(name: str, payload: dict[str, Any] | None = None) -> dict:
    try:
        return kpass.dispatch(name, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def item_indexes(body: dict[str, Any], fallback: int | None = None) -> list[int]:
    raw = body.get("item_indexes")
    if raw not in (None, []):
        try:
            return [int(i) for i in raw]
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="缺少 item_index") from exc
    value = fallback if fallback is not None else body.get("item_index")
    try:
        return [int(value)]
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="缺少 item_index") from exc


def mutate_items(name: str, order_id: str, indexes: list[int]) -> dict:
    last = kpass.snapshot()
    for item_index in indexes:
        last = mutate(name, {"order_id": order_id, "item_index": item_index})
    return last


def html_page(request: Request, name: str, context: dict[str, Any]) -> HTMLResponse:
    resp = templates.TemplateResponse(request, name, context)
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return html_page(request, "ops.html", {"title": "操作"})


@app.get("/ops", response_class=HTMLResponse)
async def ops(request: Request):
    return html_page(request, "ops.html", {"title": "操作"})


@app.get("/pass", response_class=HTMLResponse)
async def pass_screen(request: Request):
    return html_page(request, "pass.html", {"title": "出餐屏"})


@app.get("/api/state")
async def api_state():
    return public_snapshot()

@app.get("/api/square/oauth/callback")
async def api_square_oauth_callback(code:str | None = None,error:str | None = None):
    try:
        if error:
            raise ValueError(error)
        if not code:
            raise ValueError("No code provided")
        tokens = exchange_square_code(code) # 交换code为access_token
        locs = list_square_locations(tokens.get("access_token") or "") # 获取店铺列表
        first = locs[0] if locs else {} # 获取第一个店铺
        loc = quote(str(first.get('id') or ''),safe='') # 店铺id quote:转义特殊字符比如? & =, safe:安全字符 safe='' 表示连 / 也编码
        name = quote(str(first.get('name') or ''),safe='') # 店铺名称
        return RedirectResponse(f"/ops?loc={loc}&name={name}",status_code=303)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.get("/api/square/oauth/start")
async def api_square_oauth_start():
    try:
        client_id = os.getenv("SQUARE_APPLICATION_ID")
        square_connect_host = os.getenv("SQUARE_CONNECT_HOST")
        square_redirect_uri = os.getenv("SQUARE_REDIRECT_URI")
        if not client_id or not square_connect_host or not square_redirect_uri:
            raise ValueError("请先 export SQUARE_APPLICATION_ID, SQUARE_CONNECT_HOST, SQUARE_REDIRECT_URI")
        redirect = quote(square_redirect_uri, safe="")
        return RedirectResponse(
            f"{square_connect_host}/oauth2/authorize?client_id={client_id}&scope=ORDERS_READ+MERCHANT_PROFILE_READ+ITEMS_READ&redirect_uri={redirect}"
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc



def ingest_square_orders(incoming: list[dict[str, Any]]) -> None:
    for order in incoming:
        try:
            kpass.create_order(
                order_id=order.get("id"),
                channel=order.get("channel") or "dine_in",
                items=order.get("items") or [],
                table_no=order.get("table_no"),
                delivery_ref=order.get("delivery_ref"),
                square_state=order.get("square_state"),
            )
        except ValueError:
            continue


def active_square_ids() -> list[str]:
    return [
        order.id
        for order in kpass.world.orders.values()
        if order.is_active() and len(order.id) >= 20
    ]


async def run_square_sync() -> None:
    incoming = await asyncio.to_thread(fetch_square_kds_orders)
    stale = await asyncio.to_thread(fetch_square_orders_by_ids, active_square_ids())
    by_id = {order.get("id"): order for order in incoming if order.get("id")}
    for order in stale:
        if order.get("id"):
            by_id[order["id"]] = order
    ingest_square_orders(list(by_id.values()))
    _stamp_square_sync(True)
    await broadcast()


async def square_sync_loop() -> None:
    await asyncio.sleep(3)
    while True:
        try:
            await run_square_sync()
        except Exception as exc:
            _stamp_square_sync(False, str(exc)[:120])
            await broadcast()
        await asyncio.sleep(SQUARE_SYNC_SEC)


@app.on_event("startup")
async def start_square_sync() -> None:
    asyncio.create_task(square_sync_loop())


@app.post("/api/orders/sync")
async def api_sync_orders():
    try:
        await run_square_sync()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Orders synced successfully"}

@app.post("/api/orders")
async def api_create_order(body: dict[str, Any]):
    try:
        order = kpass.create_order(
            order_id=body.get("id"),
            channel=body.get("channel") or "dine_in",
            items=body.get("items") or [],
            table_no=body.get("table_no"),
            delivery_ref=body.get("delivery_ref"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast()
    return order


@app.post("/api/orders/{order_id}/items")
async def api_add_items(order_id: str, body: dict[str, Any]):
    try:
        order = kpass.add_dishes(order_id, body.get("items") or [])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast()
    return order


@app.post("/api/orders/{order_id}/items/remove")
async def api_remove_items(order_id: str, body: dict[str, Any]):
    try:
        order = kpass.remove_dishes(order_id, body.get("item_indexes") or [])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast()
    return order


@app.post("/api/orders/{order_id}/cancel")
async def api_cancel_order(order_id: str):
    try:
        result = kpass.cancel_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast()
    return result


@app.post("/api/slots/{slot_id}/bind")
async def api_bind(slot_id: str, body: dict[str, Any]):
    slot = kpass.world.slots.get(slot_id)
    if slot is None:
        raise HTTPException(status_code=404, detail=f"没有槽 {slot_id}")
    payload = {"slot_id": slot_id, **body}
    order = kpass.world.orders.get(body.get("order_id"))
    name = "BindDeliveryOrder" if order and order.channel is Channel.DELIVERY else "BindDish"
    snap = mutate(name, payload)
    await broadcast()
    return snap


@app.post("/api/slots/{slot_id}/unbind")
async def api_unbind(slot_id: str):
    snap = mutate("Unbind", {"slot_id": slot_id})
    await broadcast()
    return snap


@app.post("/api/slots/{slot_id}/ready")
async def api_ready(slot_id: str):
    snap = mutate("ManualReady", {"slot_id": slot_id})
    await broadcast()
    return snap


@app.post("/api/slots/{slot_id}/pickup")
async def api_pickup(slot_id: str):
    snap = mutate("ManualPickup", {"slot_id": slot_id})
    await broadcast()
    return snap

@app.post("/api/orders/{order_id}/items/{item_index}/done")
async def api_markitemdone(order_id: str, item_index: int, body: dict[str, Any] | None = None):
    snap = mutate_items("MarkItemDone", order_id, item_indexes(body or {}, item_index))
    await broadcast()
    return snap


@app.post("/api/items/serve")
async def api_serve_item(body: dict[str, Any]):
    snap = mutate_items("ServeToPass", str(body.get("order_id") or ""), item_indexes(body))
    await broadcast()
    return snap


@app.post("/api/items/return")
async def api_return_item(body: dict[str, Any]):
    snap = mutate_items("ReturnFromPass", str(body.get("order_id") or ""), item_indexes(body))
    await broadcast()
    return snap


@app.post("/api/items/pickup")
async def api_pickup_item(body: dict[str, Any]):
    snap = mutate_items("PickupItem", str(body.get("order_id") or ""), item_indexes(body))
    await broadcast()
    return snap


@app.post("/api/orders/{order_id}/serve-all")
async def api_serve_all(order_id: str):
    order = kpass.world.orders.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="找不到订单")
    queued = [item.index for item in order.items if item.status is ItemStatus.QUEUED]
    last = kpass.snapshot()
    for item_index in queued:
        last = mutate("ServeToPass", {"order_id": order_id, "item_index": item_index})
    await broadcast()
    return last


@app.post("/api/slots/{slot_id}/confirm-delivery")
async def api_confirm_delivery(slot_id: str):
    snap = mutate("ConfirmDeliveryDone", {"slot_id": slot_id})
    await broadcast()
    return snap


@app.post("/api/occupancy/enabled")
async def api_occupancy_enabled(body: dict[str, Any]):
    snap = mutate("SetVision", {"enabled": bool(body.get("enabled"))})
    await broadcast()
    return snap


@app.post("/api/occupancy/{slot_id}")
async def api_occupancy_report(slot_id: str, body: dict[str, Any]):
    try:
        snap = kpass.ingest_occupancy(slot_id, str(body.get("occupancy") or body.get("state") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await broadcast()
    return snap


@app.post("/api/vision")
async def api_vision(body: dict[str, Any]):
    snap = mutate("SetVision", body)
    await broadcast()
    return snap


@app.post("/api/demo/reset")
async def api_demo_reset():
    snap = kpass.reset()
    await broadcast()
    return snap


@app.websocket("/api/ws")
async def websocket_state(ws: WebSocket):
    await ws.accept()
    subscribers.add(ws)
    try:
        await ws.send_json({"type": "state", "payload": public_snapshot()})
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        subscribers.discard(ws)


def run() -> None:
    import uvicorn

    uvicorn.run("kds.app:app", host="0.0.0.0", port=8765, reload=False)


if __name__ == "__main__":
    run()
