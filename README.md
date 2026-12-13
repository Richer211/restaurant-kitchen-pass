# Restaurant Kitchen Pass

A kitchen display for the pass (the counter where finished dishes wait for waiters). Square orders arrive on their own, the kitchen sends dishes to the pass, and waiters confirm each pickup on an iPad. Trialled in a real restaurant.

## Why

In the trial restaurant the owner cooks and crosses off paper tickets by hand, and waiters only know which table a dish is for when he calls it out. The counter holds two or three plates. The goal is to take the hand-crossing and the shouting out of that loop without replacing Square.

## How it works

```
Square POS order
  -> synced every 5 s (Orders API, merchant OAuth)
  -> waiting list on /ops, grouped by table or ticket
  -> kitchen taps "serve" when a dish goes on the pass
  -> /pass shows table + dish, bell rings
  -> waiter taps "picked up"
  -> dish done; the order leaves the board when all dishes are done or Square marks it paid
```

| Page | Who | What |
|------|-----|------|
| `/ops` | Owner / kitchen | Waiting dishes from Square, serve to pass, take back, sync status |
| `/pass` | Waiters (iPad) | Dishes on the pass with table or ticket name, "picked up" button |

Both pages update over a WebSocket. State lives in SQLite and survives restarts.

## Highlights

- **Square ingest.** Merchant OAuth (`ORDERS_READ`, `ITEMS_READ`, `MERCHANT_PROFILE_READ`) with token refresh. Orders are pulled by Square id: new orders are added, edits merge into the same ticket, cancelled lines drop out, and paid tickets close automatically so finished orders leave the board.
- **Kitchen filter.** Drinks, beer, wine, desserts and packaging are skipped by Square catalog category (falling back to the dish name), so the kitchen only sees what it cooks. Square line notes are kept.
- **Pass cart.** Dishes from different tables can share the pass. Quantities are grouped (five skewers serve as one line), and a dish can be taken back if it was served by mistake.
- **One state machine.** Every action (serve, return, pickup, cancel, Square merge) goes through a single `dispatch`, which is what the tests exercise.
- **Field trial.** Ran in the restaurant with live Square orders: ticket, kitchen, pass, waiter pickup.

## Two layouts

The repo started as a lab version and was then adapted to the trial restaurant. Both share the same state machine, store and API.

| | Lab V1 | Trial restaurant (current) |
|---|---|---|
| Orders | Typed in on `/ops` | Synced from Square |
| Pass | Slots A/B/C for dine-in dishes, D for whole delivery orders | Shared pass cart, any table |
| Pickup | Marked on `/ops` | Waiters tap on `/pass` |
| Vision | Slot occupancy from a calibrated camera (optional) | Off |

Planning notes and the on-site log are in [`project plan and review/`](project%20plan%20and%20review/) (Chinese).

## Running

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python -m kds.app
```

- Kitchen: http://127.0.0.1:8765/ops
- Pass screen: http://127.0.0.1:8765/pass (on an iPad, use the computer's LAN IP)

### Square

Export these before starting. Use the sandbox host for testing.

| Variable | Meaning |
|----------|---------|
| `SQUARE_APPLICATION_ID`, `SQUARE_APPLICATION_SECRET` | Square developer application |
| `SQUARE_CONNECT_HOST` | `https://connect.squareupsandbox.com` or `https://connect.squareup.com` |
| `SQUARE_REDIRECT_URI` | Must match the app's OAuth redirect, ending in `/api/square/oauth/callback` |
| `SQUARE_LOCATION_ID` | Location to sync; required before orders can be pulled |

Open `/api/square/oauth/start` once and approve. The callback returns to `/ops` with the merchant's first location id in the URL; export it as `SQUARE_LOCATION_ID` and restart. Tokens are saved to `data/local/square_oauth.json` (gitignored) and refreshed before they expire. Without Square, orders can still be entered on `/ops`.

### Vision (optional, lab layout)

```bash
PYTHONPATH=. python -m vision.calibrate   # draw A–D boxes on an empty frame
PYTHONPATH=. python -m vision.replay      # replay a video and post slot occupancy
```

Occupancy only reports occupied / empty per slot. The state machine stays the source of truth and treats occupancy as a hint.

### Tests

```bash
PYTHONPATH=. pytest -q
```

58 tests cover the state machine, Square merge and paid-ticket close, kitchen skip, pass cart, occupancy debounce and token refresh.

## Layout

| Path | Description |
|------|-------------|
| `kds/` | FastAPI app, state machine, service, SQLite store, `/ops` and `/pass` pages |
| `learn/` | Square OAuth, order fetch and conversion, kitchen skip rules, plus small practice drills |
| `vision/` | Camera capture, ROI calibration, occupancy replay |
| `tests/` | pytest suite |
| `project plan and review/` | PRD, architecture notes, store trial log |

Large videos stay in `data/raw/` and the SQLite database in `data/local/kds.sqlite`; both are gitignored.
