"""Preview the same logic without a Fabric account."""

import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3

from dashboard import render_dashboard
from recallgraph import build_demo, extract_demo_lots, normalize_lot
from recallgraph_refresh import demo_order_events, project_changed_orders
from reporting import SPLIT_ALLOCATIONS_SQL, SPLIT_IMPACT_SQL, WAREHOUSE_STOCK_SQL, WAREHOUSE_SUMMARY_SQL


def local_impact(demo):
    notice, data = demo["notice"], demo["data"]
    initial, late = demo_order_events(data)
    events = initial + late
    current = project_changed_orders(notice, data, events, {})
    state = {row["order_id"]: (row["event_version"], row["reference_signature"]) for row in current}
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.row_factory = sqlite3.Row
        connection.executescript("""
            CREATE TABLE rg_final_silver_shipments (shipment_id, from_node, to_node, product_id,
                lot_code, units, upstream_shipment_id);
            CREATE TABLE rg_final_silver_recall_lots (recall_number, lot_code);
            CREATE TABLE rg_final_gold_batch_passport (order_id, recall_number, units, status);
        """)
        connection.executemany("INSERT INTO rg_final_silver_shipments VALUES (?, ?, ?, ?, ?, ?, ?)", [
            (row["shipment_id"], row["from_node"], row["to_node"], row["product_id"],
             normalize_lot(row["lot_code"]), row["units"], row.get("upstream_shipment_id"))
            for row in data["shipments"]
        ])
        connection.executemany("INSERT INTO rg_final_silver_recall_lots VALUES (?, ?)", [
            (notice["recall_number"], lot) for lot in extract_demo_lots(notice.get("code_info", ""))
        ])
        connection.executemany("INSERT INTO rg_final_gold_batch_passport VALUES (?, ?, ?, ?)", [
            (row["order_id"], row["recall_number"], row["units"], row["status"]) for row in current
        ])
        connection.execute("CREATE TABLE rg_final_gold_split_allocations AS " + SPLIT_ALLOCATIONS_SQL)
        connection.execute("CREATE TABLE rg_final_gold_warehouse_stock AS " + WAREHOUSE_STOCK_SQL)
        return {
            "split_summary": dict(connection.execute(SPLIT_IMPACT_SQL).fetchone()),
            "warehouse_summary": dict(connection.execute(WAREHOUSE_SUMMARY_SQL).fetchone()),
            "warehouse_stock": [dict(row) for row in connection.execute("SELECT * FROM rg_final_gold_warehouse_stock")],
            "replay_updates": len(project_changed_orders(notice, data, events + late, state)),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use the bundled notice snapshot")
    parser.add_argument("--expanded", action="store_true", help="Use the larger synthetic retailer feed")
    args = parser.parse_args()
    demo = build_demo(fetch=not args.offline, expanded=args.expanded)
    out = Path(__file__).parent / "output"
    if args.expanded:
        out /= "expanded"
    out.mkdir(parents=True, exist_ok=True)

    for name in ("before", "after", "changes"):
        rows = demo[name]
        with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    (out / "notice.json").write_text(json.dumps(demo["notice"], indent=2), encoding="utf-8")
    impact = local_impact(demo)
    (out / "dashboard.html").write_text(render_dashboard(demo, impact=impact), encoding="utf-8")
    print("Recall source:", demo["notice_source"])
    if args.expanded:
        data = demo["data"]
        (out / "retail_feed.json").write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"Feed: {len(data['shipments']):,} shipment legs, {len(data['orders']):,} orders, "
              f"{len(data['corrections']):,} corrections")
        print("Impact:", impact["warehouse_summary"])
        print("Additional order updates on replay:", impact["replay_updates"])
        print("Files:", out)
        return
    for row in demo["after"]:
        print(f"{row['order_id']}: {row['status']} | {row['evidence_trail'].replace('→', '->')}")
    print("Changed orders:", [row["order_id"] for row in demo["changes"]])


if __name__ == "__main__":
    main()
