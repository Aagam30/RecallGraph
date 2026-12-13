"""A standalone, interactive demo report for Fabric displayHTML and local use."""

import html
import json
import re


def render_dashboard(demo: dict) -> str:
    notice = demo["notice"]
    product_title = re.split(r"\bSKU\b", notice.get("product_description", ""), maxsplit=1, flags=re.IGNORECASE)[0]
    product_title = re.sub(r"^\s*Name\s*:\s*", "", product_title, flags=re.IGNORECASE).strip()
    recall_reason = notice.get("reason_for_recall", "")
    reason_preview = recall_reason[:155].rstrip() + ("…" if len(recall_reason) > 155 else "")
    lot_match = re.search(r"\blot\s*(?:number|code|no\.?)?\s*[:#]?\s*([A-Z0-9-]+)", notice.get("code_info", ""), re.IGNORECASE)
    display_lot = lot_match.group(1) if lot_match else "Review code info"
    payload = json.dumps({
        "before": demo["before"], "after": demo["after"],
        "changes": demo["changes"],
    }, ensure_ascii=False).replace("</", "<\\/")
    escape = html.escape
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RecallGraph | Incident command</title>
<style>
:root{{--bg:#08100f;--panel:#101c19;--line:#274039;--text:#e8f6ee;--muted:#91aaa0;--mint:#91f5c1;--red:#ff827e;--amber:#ffca70}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(circle at 86% -10%,#1d4735 0,transparent 34%),var(--bg);color:var(--text);font:15px/1.45 Arial,sans-serif}}
.wrap{{max-width:1260px;margin:auto;padding:28px}}header{{display:flex;align-items:center;justify-content:space-between;gap:20px;border-bottom:1px solid var(--line);padding-bottom:22px}}
.brand{{font-size:29px;font-weight:800;letter-spacing:-1.5px}}.brand span{{color:var(--mint)}}.eyebrow{{color:var(--mint);font:700 11px Arial;letter-spacing:2px;text-transform:uppercase}}
h1{{font-size:clamp(28px,5vw,54px);line-height:1.02;letter-spacing:-2px;margin:18px 0 10px}}p{{color:var(--muted);margin:0}}.tag{{border:1px solid var(--line);border-radius:100px;padding:8px 12px;color:var(--muted);font-size:12px}}
.top{{display:grid;grid-template-columns:1.45fr .8fr;gap:20px;padding:32px 0}}.notice{{padding:24px;border:1px solid var(--line);border-radius:18px;background:linear-gradient(130deg,#14251e,#0e1716)}}
.notice h2{{margin:9px 0 10px;font-size:22px;line-height:1.2}}.notice .meta{{margin-top:18px;display:flex;flex-wrap:wrap;gap:8px}}.meta b{{background:#20392d;color:#d3f9e1;border-radius:7px;padding:7px 10px;font-size:12px}}details{{margin-top:12px;color:var(--muted)}}summary{{cursor:pointer;color:var(--mint);font-size:12px}}details p{{margin-top:9px;font-size:13px}}
.stats{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:12px 0 22px}}.stat{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px}}
.stat strong{{display:block;font-size:35px;letter-spacing:-1.5px;margin:3px 0}}.stat small{{color:var(--muted)}}.stat.red strong{{color:var(--red)}}.stat.green strong{{color:var(--mint)}}.stat.amber strong{{color:var(--amber)}}
.toolbar{{display:flex;align-items:center;justify-content:space-between;gap:15px;margin:28px 0 15px}}.toggle{{display:flex;background:#14221d;border:1px solid var(--line);padding:4px;border-radius:10px}}button{{cursor:pointer;color:var(--muted);border:0;background:none;padding:9px 13px;border-radius:7px;font-weight:700}}button.active{{background:#2b5c44;color:#fff}}input{{background:#12211b;color:var(--text);border:1px solid var(--line);border-radius:9px;padding:11px 13px;min-width:220px}}
.grid{{display:grid;grid-template-columns:1.4fr .8fr;gap:18px}}.panel{{background:var(--panel);border:1px solid var(--line);border-radius:16px;overflow:hidden}}.panel h3{{margin:0;padding:18px 20px;border-bottom:1px solid var(--line);font-size:16px}}table{{width:100%;border-collapse:collapse;text-align:left}}th{{color:var(--muted);font-size:11px;letter-spacing:1px;text-transform:uppercase}}th,td{{padding:13px 16px;border-bottom:1px solid #1d302a}}tbody tr{{cursor:pointer}}tbody tr:hover,tbody tr.selected{{background:#1c3529}}.pill{{display:inline-block;border-radius:100px;padding:5px 8px;font-size:10px;font-weight:800;white-space:nowrap}}.pill.ACTION_NEEDED{{background:#4e292b;color:#ffb0ac}}.pill.NO_KNOWN_RECALL{{background:#1d4432;color:#b0ffd1}}.pill.VERIFY_MANUALLY{{background:#4a3d26;color:#ffe0a4}}
.details{{padding:20px}}.details dl{{display:grid;grid-template-columns:90px 1fr;gap:10px;margin:18px 0}}dt{{color:var(--muted)}}dd{{margin:0;overflow-wrap:anywhere}}.trail{{background:#0b1713;border-left:3px solid var(--mint);border-radius:6px;padding:15px;line-height:1.7;overflow-wrap:anywhere}}.change{{border-top:1px solid var(--line);padding:14px 20px;color:var(--muted)}}.change b{{color:var(--text)}}footer{{color:#6d8c7e;padding:24px 0;font-size:12px}}
@media(max-width:850px){{.top,.grid{{grid-template-columns:1fr}}.stats{{grid-template-columns:repeat(3,1fr)}}.wrap{{padding:16px}}.panel{{overflow:auto}}}}@media(max-width:520px){{.stats{{grid-template-columns:1fr}}.toolbar{{align-items:stretch;flex-direction:column}}input{{width:100%}}}}
</style></head><body><div class="wrap">
<header><div class="brand">Recall<span>Graph</span></div><div class="tag">FABRIC DATA ENGINEERING DEMO · SYNTHETIC RETAILER DATA</div></header>
<section class="top"><div><div class="eyebrow">Incident command / food recall trace</div><h1>From notice to<br>every affected order.</h1><p>Verified lot and shipment paths. Uncertain records stay in manual review.</p></div>
<div class="notice"><div class="eyebrow">Source notice · {escape(demo['notice_source'])}</div><h2>{escape(product_title)}</h2><p>{escape(reason_preview)}</p><details><summary>Read full recall reason</summary><p>{escape(recall_reason)}</p></details><div class="meta"><b>{escape(notice['recall_number'])}</b><b>Lot {escape(display_lot)}</b><b>Historical notice</b></div></div></section>
<div class="stats"><div class="stat red"><small>ACTION NEEDED</small><strong id="countRed">0</strong><small>Orders with verified recalled lot</small></div><div class="stat green"><small>NO KNOWN RECALL</small><strong id="countGreen">0</strong><small>Orders with verified different lot</small></div><div class="stat amber"><small>MANUAL REVIEW</small><strong id="countAmber">0</strong><small>Incomplete evidence</small></div></div>
<div class="toolbar"><div><div class="eyebrow">Explore the trace</div><h2 style="margin:4px 0">Order decisions</h2></div><div class="toggle"><button id="beforeBtn" onclick="setScenario('before')">Before correction</button><button id="afterBtn" onclick="setScenario('after')">After correction</button></div><input id="search" type="search" placeholder="Search order or lot" oninput="render()"></div>
<div class="grid"><div class="panel"><h3>Customer orders</h3><table><thead><tr><th>Order</th><th>Lot</th><th>Store</th><th>Decision</th></tr></thead><tbody id="rows"></tbody></table></div><div class="panel"><h3>Evidence inspector</h3><div class="details" id="detail">Select an order to inspect its trail.</div><div class="change"><b>Late correction:</b> O-1005 becomes affected; O-1006 clears after its lot is corrected.</div></div></div>
<footer>Historical public recall notice from openFDA. Retailer inventory, shipments, stores and orders are synthetic. “No known recall” is limited to this notice and the available records.</footer>
</div><script>const data={payload};let scenario='after',selected='O-1005';
function esc(v){{return String(v??'').replace(/[&<>\"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}})[c])}}
function setScenario(s){{scenario=s;render()}}
function render(){{let all=data[scenario],q=document.getElementById('search').value.toLowerCase();document.getElementById('beforeBtn').classList.toggle('active',scenario==='before');document.getElementById('afterBtn').classList.toggle('active',scenario==='after');document.getElementById('countRed').textContent=all.filter(x=>x.status==='ACTION_NEEDED').length;document.getElementById('countGreen').textContent=all.filter(x=>x.status==='NO_KNOWN_RECALL').length;document.getElementById('countAmber').textContent=all.filter(x=>x.status==='VERIFY_MANUALLY').length;document.getElementById('rows').innerHTML=all.filter(x=>x.order_id.toLowerCase().includes(q)||x.lot_code.toLowerCase().includes(q)).map(x=>`<tr class="${{x.order_id===selected?'selected':''}}" onclick="selectOrder('${{x.order_id}}')"><td><b>${{esc(x.order_id)}}</b></td><td>${{esc(x.lot_code)}}</td><td>${{esc(x.store_id)}}</td><td><span class="pill ${{x.status}}">${{esc(x.status.replaceAll('_',' '))}}</span></td></tr>`).join('');let x=all.find(x=>x.order_id===selected)||all[0];if(x){{document.getElementById('detail').innerHTML=`<div class="eyebrow">${{esc(x.order_id)}}</div><h2>${{esc(x.status.replaceAll('_',' '))}}</h2><dl><dt>Lot</dt><dd>${{esc(x.lot_code)}}</dd><dt>Store</dt><dd>${{esc(x.store_id)}}</dd><dt>Units</dt><dd>${{x.units}}</dd><dt>Match</dt><dd>${{Math.round(x.product_match_score*100)}}% product-name similarity</dd></dl><div class="trail">${{esc(x.evidence_trail)}}</div>`}}}}
function selectOrder(id){{selected=id;render()}}render();</script></body></html>'''
