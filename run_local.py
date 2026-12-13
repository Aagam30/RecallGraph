"""Preview the same logic without a Fabric account."""

from pathlib import Path
import csv
import json
from recallgraph import build_demo
from dashboard import render_dashboard


demo = build_demo()
out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

for name in ("before", "after", "changes"):
    rows = demo[name]
    with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

(out / "notice.json").write_text(json.dumps(demo["notice"], indent=2), encoding="utf-8")
(out / "dashboard.html").write_text(render_dashboard(demo), encoding="utf-8")
print("Recall source:", demo["notice_source"])
for row in demo["after"]:
    print(f"{row['order_id']}: {row['status']} | {row['evidence_trail'].replace('→', '->')}")
print("Changed orders:", [r["order_id"] for r in demo["changes"]])
