async function api(path, method = "GET", body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || res.statusText);
  return data;
}

function passItemKey(row) {
  return `${row.order_id}:${(row.indexes || [row.item_index]).join("-")}:${row.name}`;
}

function passHasNewItem(prev, next) {
  const old = new Set((prev || []).map(passItemKey));
  return (next || []).some((row) => !old.has(passItemKey(row)));
}

const PASS_BELL_SRC = "/static/pass-bell.wav?v=16";

function unlockPassBell() {
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return null;
  if (!unlockPassBell.ctx) unlockPassBell.ctx = new AC();
  const ctx = unlockPassBell.ctx;
  if (ctx.state === "suspended") ctx.resume();
  if (!unlockPassBell.loading) {
    unlockPassBell.loading = fetch(PASS_BELL_SRC)
      .then((r) => r.arrayBuffer())
      .then((buf) => ctx.decodeAudioData(buf))
      .then((decoded) => { unlockPassBell.buf = decoded; })
      .catch(() => {});
  }
  return ctx;
}

function playPassBell() {
  const nowMs = Date.now();
  if (playPassBell._at && nowMs - playPassBell._at < 800) return;
  playPassBell._at = nowMs;
  try {
    if (!playPassBell._ch) {
      playPassBell._ch = new BroadcastChannel("kds-pass-bell");
      playPassBell._ch.onmessage = () => { playPassBell._at = Date.now(); };
    }
    playPassBell._ch.postMessage("ding");
  } catch (_) {}
  const ctx = unlockPassBell();
  const strike = () => {
    if (ctx && unlockPassBell.buf) {
      const src = ctx.createBufferSource();
      const gain = ctx.createGain();
      gain.gain.value = 1.6;
      src.buffer = unlockPassBell.buf;
      src.connect(gain);
      gain.connect(ctx.destination);
      src.start();
      return;
    }
    const a = new Audio(PASS_BELL_SRC);
    a.volume = 1;
    a.play().catch(() => {});
  };
  if (unlockPassBell.buf) strike();
  else if (unlockPassBell.loading) unlockPassBell.loading.then(strike);
  else strike();
}

function connectState(onState, opts) {
  let ws;
  let prevPass = null;
  const notify = (state) => {
    if (opts && opts.bellOnServe && prevPass && passHasNewItem(prevPass, state.pass_items)) {
      playPassBell();
    }
    prevPass = state.pass_items || [];
    onState(state);
  };
  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/ws`);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "state") notify(msg.payload);
    };
    ws.onclose = () => setTimeout(open, 1000);
  };
  open();
  fetch("/api/state").then((r) => r.json()).then(notify);
  document.addEventListener("pointerdown", unlockPassBell, { once: true });
}

function parseDishLine(line) {
  if (line && typeof line === "object") {
    return { name: line.name || "", qty: line.qty };
  }
  const text = String(line || "").trim();
  const tagged = text.match(/^(.*?)\s*[×xX]\s*(\d+)\s*份?$/);
  if (tagged) return { name: tagged[1].trim(), qty: Number(tagged[2]) };
  const fen = text.match(/^(.*?)\s+(\d+)\s*份$/);
  if (fen) return { name: fen[1].trim(), qty: Number(fen[2]) };
  return { name: text, qty: null };
}

function linesHtml(lines) {
  if (!lines || !lines.length) return "";
  return `<ul class="dish-list">${lines.map((line) => {
    const { name, qty } = parseDishLine(line);
    const qtyHtml = qty != null ? `<span class="dish-qty">x ${qty}</span>` : "";
    return `<li><span class="dish-name">${name}</span>${qtyHtml}</li>`;
  }).join("")}</ul>`;
}

function slotTitle(slot) {
  const raw = (slot.display && slot.display.title) || "";
  return raw.replace(new RegExp(`^${slot.id}\\s*[·.]?\\s*`), "").trim() || raw || "空闲 Idle";
}

function slotHeading(slot) {
  return `<strong>${slot.id}</strong> · ${slotTitle(slot)}`;
}

function slotButtons(slot) {
  const id = slot.id;
  const busy = slot.status === "WAITING" || slot.status === "READY";
  let html = "";
  if (slot.status === "WAITING") html += `<button class="ready" data-act="ready" data-slot="${id}">可取 Ready</button>`;
  if (slot.kind === "dine_in_dish" && busy) html += `<button class="danger" data-act="pickup" data-slot="${id}">已取 Collected</button>`;
  if (slot.kind === "delivery_order" && busy) html += `<button class="danger" data-act="confirm" data-slot="${id}">确认外卖结束 Confirm delivery</button>`;
  if (busy) html += `<button data-act="unbind" data-slot="${id}">解绑 Unbind</button>`;
  return html;
}

function setError(el, err) {
  if (el) el.textContent = err ? String(err) : "";
}

window.KDS = { api, connectState, slotButtons, setError, linesHtml, slotHeading, slotTitle, playPassBell };
