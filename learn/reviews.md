# English reviews

After each map node, write here in your own words. We correct grammar and the judgment — not a rewrite by Tab or Chat.

One section per node. Under each prompt, keep **only the current answer**. Old drafts belong in git history, not on this page.

---

## Bind dish (上 A) — page → apply

**In the pass line, what does this step do? (not Square sync)**

This step binds a waiting dish onto the slot. It does not sync Square orders.

**Which slot status can bind? Which must be blocked?**

When the slot is EMPTY, the dish can be bound.
If the slot is READY or WAITING, binding must be blocked.

**What three layers does the request go through?**

1. `ops.html` posts to `/api/slots/A/bind`
2. `app.py`: `api_bind` → `mutate("BindDish", ...)`
3. `dispatch` calls `apply`, then saves the world

**On pickup, why** `order_id` **+** `index`**, not the dish name?**

`order_id` finds the current order. `index` identifies which plate in that order.
The same order can have two lines with the same name because dine-in binds one plate per slot, so qty 2 becomes index 0 and index 1.

---


## Occupancy (N stable frames)

*(later)*

---



## Square JSON → KDS order

*(later)*

## When can pickup happen? When must it stay queued?
The dish is on_slot so we can pick up.
If the dish is still queued and the waiter will pick up, the next status stays queued.

## Who taps serve? Who taps pickup?
The chef taps serve.  The waiter taps pickup after the dish is ready.