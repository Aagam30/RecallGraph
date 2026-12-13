"""Render the RecallGraph incident dashboard in Fabric or as standalone HTML."""

from collections import Counter, defaultdict
from html import escape
import json
import re

from recallgraph import extract_demo_lots


STYLE = """
:root{color-scheme:light;font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
*{box-sizing:border-box}
body{margin:0;background:#f2f5f3;color:#16251e;font-size:14px;line-height:1.5}
.board{--ink:#16251e;--muted:#52645a;--line:#d5dfd9;--surface:#fff;--green:#18513c;
--red:#a72b35;--amber:#825506;color:var(--ink);max-width:1280px;padding:0 32px 32px;margin:auto}
.masthead,.toolbar,.panel-heading,.source-line,.legend,.split-key,.order-row{display:flex;align-items:center}
.masthead{justify-content:space-between;gap:16px;min-height:62px;border-bottom:1px solid var(--line)}
.brand{font-size:22px;letter-spacing:-.06em;font-weight:800}.brand span{color:var(--green)}
.scope,.notice-id,.signal{font:600 12px/1.4 ui-monospace,Consolas,monospace}
.scope{color:var(--muted);text-align:right}
.hero{display:grid;grid-template-columns:1.15fr .85fr;gap:24px;align-items:center;margin:20px 0;padding:24px 28px;
border-radius:14px;background:#11382b;color:#fff}
.board h1,.board h2,.board h3,.board p{margin:0}
.board h1{font-size:clamp(25px,4vw,42px);line-height:1.05;letter-spacing:-.045em}
.board h2{font-size:20px;line-height:1.2;letter-spacing:-.02em}.board h3{font-size:16px;line-height:1.3}
.hero p{color:#d8e6de;margin-top:9px}.notice-id{color:#d0f4e0;margin-bottom:8px;display:block}
.hero-detail{padding-left:20px;border-left:1px solid #4c6b5d}.source-line{gap:8px;flex-wrap:wrap;margin-top:10px}
.signal{padding:5px 8px;border-radius:5px;background:#244c3e;color:#effaf3}
.hero details{margin-top:10px;color:#e1f1e8}.hero summary{cursor:pointer}.hero details p{font-size:13px}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:16px}
.metric,.panel{background:var(--surface);border:1px solid var(--line);border-radius:12px}
.metric{padding:15px 16px}.metric span{color:var(--muted);display:block;font-size:13px}
.metric strong{font-size:33px;font-weight:760;letter-spacing:-.045em;line-height:1.22;font-variant-numeric:tabular-nums}
.metric.attention strong{color:var(--red)}.metric.review strong{color:var(--amber)}
.overview,.evidence{display:grid;grid-template-columns:minmax(0,1.22fr) minmax(0,1fr);gap:14px;align-items:start}
.panel-heading{justify-content:space-between;gap:12px;padding:15px 17px;border-bottom:1px solid var(--line)}
.panel-heading span,.warehouse-label,.split-key,.caption,.empty{font-size:13px;color:var(--muted)}
.overview .panel{align-self:stretch}.warehouse-list,.split-body,.inspector{padding:16px 17px}
.warehouse-item+.warehouse-item{margin-top:11px}.warehouse-label{display:flex;justify-content:space-between;gap:12px;margin-bottom:3px}
.warehouse-label b{color:var(--ink);font-variant-numeric:tabular-nums}
.warehouse-track,.split-track{background:#e6eee9;border-radius:5px;overflow:hidden}
.warehouse-track{height:8px}.warehouse-track i{display:block;height:100%;background:#267458}
.caption{margin-top:10px}.split-track{height:14px;display:flex;margin:12px 0}
.split-track span{display:block;height:100%}.affected{background:#a72b35}.other{background:#267458}.pending{background:#b87927}
.split-key{gap:12px;flex-wrap:wrap}.split-key b{color:var(--ink)}.dot{width:9px;height:9px;border-radius:2px;display:inline-block;margin-right:4px}
.toolbar{justify-content:space-between;gap:12px;margin:25px 0 11px;flex-wrap:wrap}
.filters{display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.toggle{display:flex;gap:3px;padding:3px;border:1px solid var(--line);background:#fff;border-radius:8px}
button,input{font:inherit;color:inherit}button{cursor:pointer}
.toggle button{padding:6px 9px;border:0;border-radius:5px;background:transparent;font-size:13px;color:var(--muted)}
.toggle button[aria-pressed="true"]{background:#d9eee3;color:#16432f;font-weight:700}
input{max-width:100%;min-width:180px;background:#fff;border:1px solid #b8c9bf;border-radius:7px;padding:7px 9px}
input:focus-visible,button:focus-visible{outline:2px solid #246b4f;outline-offset:2px}
.table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;text-align:left}
th,td{padding:8px 13px;border-bottom:1px solid #e5ece8;white-space:nowrap}
th{font-size:11px;text-transform:uppercase;letter-spacing:.055em;color:var(--muted)}
tbody tr:last-child td{border-bottom:0}tr.selected{background:#edf6f1}
.order-button{border:0;background:transparent;color:#18513c;text-align:left;padding:3px 0;font-weight:750}
.pill{display:inline-block;border-radius:5px;padding:3px 6px;font-size:11px;font-weight:700;background:#e9eeeb;color:#37473e}
.pill.ACTION_NEEDED{background:#fce6e7;color:#91212a}.pill.NO_KNOWN_RECALL{background:#e1f1e8;color:#155a3b}
.pill.VERIFY_MANUALLY{background:#fff0cf;color:#744906}
.inspector h3{font-size:19px}.inspector .pill{margin-top:5px}
.inspector dl{display:grid;grid-template-columns:88px minmax(0,1fr);gap:5px 10px;margin:13px 0}
.inspector dt{color:var(--muted)}.inspector dd{margin:0;overflow-wrap:anywhere}
.trail{background:#edf5f0;border-left:3px solid #398262;padding:9px 11px;overflow-wrap:anywhere}
.review-note{background:#fff4d9;padding:8px 10px;margin-top:9px!important}
.changes{padding:0 17px 14px;color:var(--muted);font-size:13px}.changes ul{margin:6px 0 0;padding-left:18px}
.changes summary{cursor:pointer}
.pager{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 13px;
border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
.pager[hidden]{display:none}.pager button{padding:3px 8px;border:1px solid var(--line);border-radius:5px;background:#fff}
.pager button:disabled{cursor:default;opacity:.45}
.legend{gap:9px;flex-wrap:wrap;margin:0 0 10px}.legend span{font-size:12px;color:var(--muted)}
footer{margin-top:20px;border-top:1px solid var(--line);padding-top:12px;color:var(--muted);font-size:12px}
.empty{padding:12px 15px}
@media(max-width:760px){.board{padding:0 14px 20px}.hero,.overview,.evidence{grid-template-columns:1fr}
.hero{padding:19px}.hero-detail{border-left:0;border-top:1px solid #4c6b5d;padding:14px 0 0}
.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.toolbar{align-items:flex-start;flex-direction:column}}
@media(max-width:390px){.filters input{width:100%}.scope{max-width:130px}.metric{padding:10px}.metric strong{font-size:27px}}
"""

SCRIPT = r"""
const data = JSON.parse(document.getElementById('rg-data').textContent);
const statuses = {
  ACTION_NEEDED: 'Action needed',
  NO_KNOWN_RECALL: 'No known recall',
  VERIFY_MANUALLY: 'Manual review'
};
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[character]));
const safe = value => escapeText(value);
const orderBody = document.getElementById('rg-orders');
const orderDetail = document.getElementById('rg-detail');
const search = document.getElementById('rg-search');
const pager = document.getElementById('rg-pages');
const pageStatus = document.getElementById('rg-page-status');
const previousPage = document.getElementById('rg-previous');
const nextPage = document.getElementById('rg-next');
const pageSize = 25;
let page = 0;
let scenario = 'after';
let selected = data.after.find(order => order.status === 'ACTION_NEEDED')?.order_id;

function badge(status) {
  const name = Object.hasOwn(statuses, status) ? statuses[status] : 'Review required';
  const color = Object.hasOwn(statuses, status) ? status : '';
  return '<span class="pill ' + color + '">' + safe(name) + '</span>';
}

function render() {
  const orders = data[scenario];
  const term = search.value.trim().toLowerCase();
  const matching = orders.filter(order => [order.order_id, order.lot_code, order.store_id]
    .some(value => String(value ?? '').toLowerCase().includes(term)));
  const start = page * pageSize;
  const visible = matching.slice(start, start + pageSize);
  pager.hidden = orders.length <= pageSize;
  previousPage.disabled = page === 0;
  nextPage.disabled = start + visible.length >= matching.length;
  pageStatus.textContent = matching.length
    ? `${(start + 1).toLocaleString()}–${(start + visible.length).toLocaleString()} of ${matching.length.toLocaleString()}`
    : '0 matches';
  if (!visible.some(order => order.order_id === selected)) selected = visible[0]?.order_id;
  orderBody.innerHTML = visible.map(order =>
    '<tr class="' + (selected === order.order_id ? 'selected' : '') + '"><td>' +
      '<button class="order-button" data-order="' + safe(order.order_id) + '" aria-pressed="' +
      String(selected === order.order_id) + '">' + safe(order.order_id) + '</button></td>' +
      '<td>' + safe(order.lot_code) + '</td><td>' + safe(order.store_id) + '</td><td>' +
      badge(order.status) + '</td></tr>').join('') ||
    '<tr><td colspan="4" class="empty">No matching orders.</td></tr>';
  const current = visible.find(order => order.order_id === selected);
  if (current) {
    const obs = current.review_reason || current.review_note;
    orderDetail.innerHTML = '<h3>' + safe(current.order_id) + '</h3>' + badge(current.status) +
      '<dl><dt>Lot</dt><dd>' + safe(current.lot_code) + '</dd><dt>Store</dt><dd>' +
      safe(current.store_id) + '</dd><dt>Units</dt><dd>' + safe(current.units) +
      '</dd><dt>Shipments</dt><dd>' + safe([current.upstream_shipment_id, current.store_shipment_id]
        .filter(Boolean).join(' → ') || 'Evidence missing') + '</dd></dl>' +
      '<div class="trail">' + safe(current.evidence_trail) + '</div>' +
      (obs ? '<p class="review-note">' + safe(obs) + '</p>' : '');
  } else {
    orderDetail.innerHTML = '<p class="empty">No order to inspect.</p>';
  }
  document.querySelectorAll('[data-scenario]').forEach(button =>
    button.setAttribute('aria-pressed', String(button.dataset.scenario === scenario)));
  document.getElementById('rg-scenario-counts').innerHTML = Object.keys(statuses).map(status =>
    '<span>' + (data.counts[scenario][status] || 0).toLocaleString() + ' ' +
      safe(statuses[status].toLowerCase()) + '</span>').join('');
}
document.querySelectorAll('[data-scenario]').forEach(button => button.addEventListener('click', () => {
  scenario = button.dataset.scenario;
  page = 0;
  render();
}));
orderBody.addEventListener('click', event => {
  const button = event.target.closest('[data-order]');
  if (!button) return;
  selected = button.dataset.order;
  render();
  const next = Array.from(orderBody.querySelectorAll('[data-order]'))
    .find(candidate => candidate.dataset.order === selected);
  next?.focus();
});
previousPage.addEventListener('click', () => { page -= 1; render(); });
nextPage.addEventListener('click', () => { page += 1; render(); });
search.addEventListener('input', () => { page = 0; render(); });
render();
"""


def _metric(label, value, css=""):
    formatted = "—" if value is None else f"{value:,}"
    return f'<div class="metric {css}"><span>{escape(label)}</span><strong>{formatted}</strong></div>'


def _warehouse_bars(rows):
    impacted = defaultdict(int)
    for row in rows:
        if row.get("stock_status") == "RECALLED_LOT":
            impacted[row["warehouse_id"]] += row.get("affected_on_hand_units") or 0
    if not impacted:
        return '<p class="empty">No verified recalled inventory rows.</p>'
    maximum = max(impacted.values()) or 1
    items = []
    for name, units in sorted(impacted.items(), key=lambda item: (-item[1], item[0])):
        label = escape(name.removeprefix("WH-").replace("-", " ").title())
        items.append(
            f'<div class="warehouse-item"><div class="warehouse-label"><span>{label}</span>'
            f'<b>{units:,} units</b></div><div class="warehouse-track" aria-hidden="true">'
            f'<i style="width:{100 * units / maximum:.1f}%"></i></div></div>'
        )
    return "".join(items)


def _split_chart(split):
    if not split or not split["total_units"]:
        return '<p class="empty">Split allocation data is unavailable.</p>'
    categories = (
        ("affected", "Affected", split["affected_units"]),
        ("other", "No known recall", split["no_known_recall_units"]),
        ("pending", "Review", split["manual_review_units"]),
    )
    total = split["total_units"]
    bars = "".join(f'<span class="{css}" style="width:{100 * units / total:.2f}%"></span>'
                   for css, _, units in categories if units)
    legend = "".join(f'<span><i aria-hidden="true" class="dot {css}"></i>{label} <b>{units:,}</b></span>'
                     for css, label, units in categories)
    return (f'<p><b>{escape(split["order_id"])}</b> · {total:,} units</p>'
            f'<div class="split-track" aria-hidden="true">{bars}</div><div class="split-key">{legend}</div>')


def render_dashboard(demo: dict, *, impact: dict | None = None, passport_limit: int | None = None) -> str:
    impact = impact or {}
    notice = demo["notice"]
    title = re.split(r"\bSKU\b", notice.get("product_description") or "", maxsplit=1, flags=re.I)[0]
    title = re.sub(r"^\s*Name\s*:\s*", "", title, flags=re.I).strip()
    lots = ", ".join(extract_demo_lots(notice.get("code_info") or "")) or "Review lot scope"
    reason = escape(notice.get("reason_for_recall") or "")
    source = escape(demo["notice_source"])
    warehouse = impact.get("warehouse_summary", {})
    review_count = sum(row["status"] == "VERIFY_MANUALLY" for row in demo["after"])
    adf_count = impact.get("adf_notice_count")
    replay = impact.get("replay_updates")
    signals = "".join(
        f'<span class="signal">{escape(label)}</span>'
        for label in (
            f"{adf_count:,} historical notices landed" if adf_count is not None else None,
            f"{replay:,} extra updates on replay" if replay is not None else None,
        ) if label
    )
    metrics = "".join((
        _metric("Affected warehouse units", warehouse.get("verified_affected_warehouse_units"), "attention"),
        _metric("Affected customer units", warehouse.get("verified_affected_customer_units"), "attention"),
        _metric("Affected customer orders", warehouse.get("affected_customer_orders")),
        _metric("Batch Passports to review", review_count, "review"),
    ))
    changes = "".join(
        f'<li><b>{escape(row["order_id"])}</b> '
        f'{escape(row["status_before"].replace("_", " ").lower())} → '
        f'{escape(row["status_after"].replace("_", " ").lower())}</li>' for row in demo["changes"]
    )
    scope = f'{len(demo["after"]):,} Batch Passports · Synthetic retailer data'
    fields = ("order_id", "lot_code", "store_id", "units", "status", "upstream_shipment_id",
              "store_shipment_id", "evidence_trail", "review_reason")
    scenarios = {
        scenario: [{key: order.get(key) for key in fields} for order in demo[scenario][:passport_limit]]
        for scenario in ("before", "after")
    }
    counts = {scenario: Counter(row["status"] for row in demo[scenario]) for scenario in scenarios}
    payload = json.dumps({**scenarios, "counts": counts}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c")
    warehouse_bars = _warehouse_bars(impact.get("warehouse_stock", []))
    split_chart = _split_chart(impact.get("split_summary"))
    corrections = (f'<details><summary>{len(demo["changes"]):,} changed decisions</summary><ul>{changes}</ul></details>'
                   if changes else '<p>No order status changes.</p>')
    preview = (f'<span>Previewing {passport_limit:,} Batch Passports. Open the Lakehouse HTML for the full list.</span>'
               if passport_limit is not None and len(demo["after"]) > passport_limit else "")
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RecallGraph | Recall impact</title><style>{STYLE}</style></head>
<body><main class="board">
<header class="masthead"><div class="brand">Recall<span>Graph</span></div><div class="scope">{scope}</div></header>
<section class="hero" aria-labelledby="rg-heading">
<div><span class="notice-id">{escape(notice["recall_number"])} · Historical FDA notice</span>
<h1 id="rg-heading">Recall impact</h1><p>{escape(title)} · Lot {escape(lots)}</p></div>
<div class="hero-detail"><strong>Notice source</strong><p>{source}</p>
{f'<div class="source-line">{signals}</div>' if signals else ''}
{f'<details><summary>Recall reason</summary><p>{reason}</p></details>' if reason else ''}</div>
</section>
<section class="metrics" aria-label="Current impact">{metrics}</section>
<section class="overview" aria-label="Warehouse stock and split order">
<article class="panel"><div class="panel-heading"><h2>Warehouse stock</h2><span>Affected units on hand</span></div>
<div class="warehouse-list">{warehouse_bars}</div></article>
<article class="panel"><div class="panel-heading"><h2>Split order</h2><span>Customer unit allocation</span></div>
<div class="split-body">{split_chart}</div></article>
</section>
<section aria-labelledby="rg-passport">
<div class="toolbar"><h2 id="rg-passport">Batch Passport</h2><div class="filters">
<div class="toggle" role="group" aria-label="Correction scenario">
<button type="button" data-scenario="before" aria-pressed="false">Before correction</button>
<button type="button" data-scenario="after" aria-pressed="true">After correction</button>
</div><input id="rg-search" type="search" aria-label="Search orders by order, lot or store" placeholder="Search order, lot or store">
</div></div>
<div id="rg-scenario-counts" class="legend" aria-live="polite"></div>{preview}
<div class="evidence"><div class="panel"><div class="table-scroll">
<table aria-label="Order decisions"><thead><tr><th scope="col">Order</th><th scope="col">Lot</th>
<th scope="col">Store</th><th scope="col">Decision</th></tr></thead><tbody id="rg-orders"></tbody></table>
</div><div class="pager" id="rg-pages" hidden>
<button id="rg-previous" type="button">Previous</button><span id="rg-page-status" aria-live="polite"></span>
<button id="rg-next" type="button">Next</button></div></div>
<article class="panel"><div class="panel-heading"><h2>Shipment evidence</h2></div>
<div id="rg-detail" class="inspector" aria-live="polite"></div>
<div class="changes"><strong>Changes since the original orders</strong>{corrections}</div></article></div>
</section>
<footer>Warehouse stock and customer orders are separate quantities. Order decisions apply to the notice shown above.</footer>
</main><script id="rg-data" type="application/json">{payload}</script><script>{SCRIPT}</script></body></html>
'''
