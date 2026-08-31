from __future__ import annotations
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse,RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from learn.square_oauth import exchange_square_code,list_square_locations

from kds.models import SlotKind,Channel
from kds.service import KitchenPass
from kds.store import Store
from learn.fetch_square import fetch_square_kds_orders
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / "data" / "local"
app = FastAPI(title="Kitchen Pass V1")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=str(ROOT / "templates"))
kpass = KitchenPass(Store(DATA_DIR / "kds.sqlite"))
subscribers: set[WebSocket] = set()


async def broadcast() -> None:
    snap = kpass.snapshot()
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


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return templates.TemplateResponse(request, "ops.html", {"title": "操作"})


@app.get("/ops", response_class=HTMLResponse)
async def ops(request: Request):
    return templates.TemplateResponse(request, "ops.html", {"title": "操作"})


@app.get("/pass", response_class=HTMLResponse)
async def pass_screen(request: Request):
    return templates.TemplateResponse(request, "pass.html", {"title": "出餐屏"})


@app.get("/api/state")
async def api_state():
    return kpass.snapshot()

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
            f"{square_connect_host}/oauth2/authorize?client_id={client_id}&scope=ORDERS_READ+MERCHANT_PROFILE_READ&redirect_uri={redirect}"
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc



@app.post("/api/orders/sync")
async def api_sync_orders():
    try:
        incoming = fetch_square_kds_orders()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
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
    await broadcast() # 同步后广播一次作用是更新前端状态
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
async def api_markitemdone(order_id: str, item_index: int):
    snap = mutate("MarkItemDone", {"order_id": order_id,"item_index":item_index})
    await broadcast()
    return snap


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
        await ws.send_json({"type": "state", "payload": kpass.snapshot()})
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
