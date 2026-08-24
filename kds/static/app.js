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

function connectState(onState) {
  let ws;
  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/ws`);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "state") onState(msg.payload);
    };
    ws.onclose = () => setTimeout(open, 1000);
  };
  open();
  fetch("/api/state").then((r) => r.json()).then(onState);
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
  return raw.replace(new RegExp(`^${slot.id}\\s*[·.]?\\s*`), "").trim() || raw || "空闲";
}

function slotHeading(slot) {
  return `<strong>${slot.id}</strong> · ${slotTitle(slot)}`;
}

function slotButtons(slot) {
  const id = slot.id;
  const busy = slot.status === "WAITING" || slot.status === "READY";
  let html = "";
  if (slot.status === "WAITING") html += `<button class="ready" data-act="ready" data-slot="${id}">可取</button>`;
  if (slot.kind === "dine_in_dish" && busy) html += `<button class="danger" data-act="pickup" data-slot="${id}">已取</button>`;
  if (slot.kind === "delivery_order" && busy) html += `<button class="danger" data-act="confirm" data-slot="${id}">确认外卖结束</button>`;
  if (busy) html += `<button data-act="unbind" data-slot="${id}">解绑</button>`;
  return html;
}

function setError(el, err) {
  if (el) el.textContent = err ? String(err) : "";
}

window.KDS = { api, connectState, slotButtons, setError, linesHtml, slotHeading, slotTitle };
