from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from kds.models import SlotKind,Channel
from kds.service import KitchenPass
from kds.store import Store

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


@app.post("/api/orders")
async def api_create_order(body: dict[str, Any]):
    try:
        order = kpass.create_order(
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
