"""Create the self-contained Fabric notebook from the tested core module."""

import json
from pathlib import Path
import re


ROOT = Path(__file__).parent


def code_cell(source: str) -> dict:
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": source.splitlines(keepends=True)}


def markdown_cell(source: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": source.splitlines(keepends=True)}


def bundled_source(filename: str) -> str:
    source = (ROOT / filename).read_text(encoding="utf-8")
    return re.sub(r"^from recallgraph import [^\n]*\n", "", source, flags=re.MULTILINE)


pipeline_parameters = code_cell('''REQUIRE_ADF_LANDING = False
USE_LIVE_API = True
''')
pipeline_parameters["metadata"]["tags"] = ["parameters"]

run_fabric = '''from pathlib import Path
from pyspark.sql import SparkSession

spark = SparkSession.builder.getOrCreate()
lakehouse_files = Path("/lakehouse/default/Files")
if not lakehouse_files.exists():
    raise RuntimeError("Attach a Lakehouse as the notebook's default Lakehouse, then Run all.")

project_dir = lakehouse_files / "recallgraph_final"
adf_landing = load_adf_landing(project_dir / "adf")
if REQUIRE_ADF_LANDING and adf_landing is None:
    raise RuntimeError("The ADF landing is missing. Check that both JSON files landed before running this notebook.")
demo = build_demo(fetch=USE_LIVE_API, landed_notice=adf_landing[0] if adf_landing else None, expanded=True)
notice = demo["notice"]
print("Recall:", notice["recall_number"], "| Source:", demo["notice_source"])
print("Recalled lots:", extract_demo_lots(notice.get("code_info", "")))

# Bronze: retain the original notice JSON and synthetic operational feeds.
raw_dir = project_dir / "raw"
raw_dir.mkdir(parents=True, exist_ok=True)
(raw_dir / "notice_F-0979-2018.json").write_text(
    json.dumps({"source": demo["notice_source"], "ingested_at_utc": demo["ingested_at_utc"],
                "notice": notice}, indent=2, ensure_ascii=False), encoding="utf-8")

def save_table(name, rows, schema=None):
    (spark.createDataFrame(rows, schema=schema).write.format("delta").mode("overwrite")
     .option("overwriteSchema", "true").saveAsTable(name))
    print("Saved", name, "rows:", len(rows))

if adf_landing:
    save_table("rg_final_bronze_adf_notices", [{
        "recall_number": row["recall_number"],
        "report_date": row.get("report_date") or "",
        "notice_json": json.dumps(row, ensure_ascii=False),
    } for row in adf_landing[1]])

save_table("rg_final_bronze_notice", [{
    "recall_number": notice["recall_number"],
    "product_description": notice.get("product_description", ""),
    "code_info": notice.get("code_info", ""),
    "reason_for_recall": notice.get("reason_for_recall", ""),
    "report_date": notice.get("report_date", ""),
    "source": demo["notice_source"],
    "ingested_at_utc": demo["ingested_at_utc"],
}])
for feed_name, rows in demo["data"].items():
    save_table("rg_final_bronze_" + feed_name, rows)

# Silver: normalized identifiers and extracted recall lots.
save_table("rg_final_silver_recall_lots", [
    {"recall_number": notice["recall_number"], "lot_code": lot,
     "product_description": notice.get("product_description", "")}
    for lot in extract_demo_lots(notice.get("code_info", ""))
], "recall_number string, lot_code string, product_description string")
save_table("rg_final_silver_shipments", [
    {**row, "lot_code": normalize_lot(row["lot_code"])}
    for row in demo["data"]["shipments"]
])
save_table("rg_final_silver_orders", [
    {**row, "lot_code": normalize_lot(row["lot_code"])}
    for row in demo["data"]["orders"]
])

# Gold: exact decisions and human-readable evidence, before/after corrections.
save_table("rg_final_gold_order_status", demo["before"] + demo["after"], TRACE_SCHEMA)
save_table("rg_final_gold_changes", demo["changes"],
           "order_id string, status_before string, status_after string, lot_before string, lot_after string, reason string")
metrics = []
for scenario, rows in (("before_correction", demo["before"]),
                       ("after_correction", demo["after"])):
    for status in ("ACTION_NEEDED", "NO_KNOWN_RECALL", "VERIFY_MANUALLY"):
        metrics.append({"scenario": scenario, "status": status,
                        "order_count": sum(r["status"] == status for r in rows),
                        "unit_count": sum(r["units"] for r in rows if r["status"] == status)})
save_table("rg_final_gold_metrics", metrics)
'''

refresh_cell = '''inbox = project_dir / "inbox"
inbox.mkdir(parents=True, exist_ok=True)
initial, late = demo_order_events(demo["data"])
incoming = read_inbox_events(inbox, {row["order_id"] for row in initial})
reconcile_events([], initial + late + incoming)

batches = [("Initial orders", initial), ("Late warehouse corrections", late), ("Replay the same corrections", late)]
if incoming:
    batches.append(("Lakehouse inbox", incoming))
refresh_log = [
    {"step": step, **apply_order_batch(spark, notice, demo["data"], events, batch)}
    for step, (batch, events) in enumerate(batches, 1)
]
save_table("rg_final_gold_refresh_log", refresh_log)
display(spark.table("rg_final_gold_refresh_log").orderBy("step"))
'''

passport_cell = '''passport = spark.sql("""
    SELECT current_order.order_id, current_order.recall_number, current_order.lot_code, current_order.status,
           NULLIF(current_order.review_reason, '') AS review_note,
           current_order.upstream_shipment_id, current_order.store_shipment_id, current_order.evidence_trail,
           NULLIF(current_order.correction_id, '') AS correction_id,
           original_order.lot_code AS original_lot_code, original_order.status AS original_status,
           NULLIF(current_order.correction_reason, '') AS correction_reason,
           current_order.store_id, current_order.product_id, current_order.units, current_order.event_version
    FROM rg_final_gold_current_orders AS current_order
    LEFT JOIN rg_final_gold_order_status AS original_order
        ON original_order.order_id = current_order.order_id
        AND original_order.recall_number = current_order.recall_number
        AND original_order.scenario = 'before_correction'
""")
passport.write.format("delta").mode("overwrite").saveAsTable("rg_final_gold_batch_passport")
display(spark.table("rg_final_gold_batch_passport").orderBy("order_id").limit(25))
'''

split_cell = '''allocations = spark.sql(SPLIT_ALLOCATIONS_SQL)
allocations.write.format("delta").mode("overwrite").saveAsTable("rg_final_gold_split_allocations")
order_impact = spark.sql(SPLIT_IMPACT_SQL)
display(order_impact)
display(spark.table("rg_final_gold_split_allocations").orderBy("allocation_id"))
'''

warehouse_cell = '''warehouse_stock = spark.sql(WAREHOUSE_STOCK_SQL)
warehouse_stock.write.format("delta").mode("overwrite").saveAsTable("rg_final_gold_warehouse_stock")
warehouse_summary = spark.sql(WAREHOUSE_SUMMARY_SQL)
warehouse_summary.write.format("delta").mode("overwrite").saveAsTable("rg_final_gold_warehouse_summary")
display(spark.table("rg_final_gold_warehouse_summary"))
display(spark.table("rg_final_gold_warehouse_stock").orderBy("warehouse_id", "lot_code").limit(25))
'''

notice_evaluation_cell = '''notice_results, notice_traces, product_candidates = evaluate_notice_cases()
raw_samples = [{key: row[key] for key in ("recall_number", "report_date", "product_description", "code_info", "source_url")}
               for row in notice_results]
(raw_dir / "notice_samples.json").write_text(json.dumps(raw_samples, indent=2), encoding="utf-8")
save_table("rg_final_gold_notice_evaluation", notice_results)
save_table("rg_final_gold_notice_order_trace", notice_traces, TRACE_SCHEMA + ", expected_status string, trace_correct boolean")
notice_summary = spark.sql("""
    SELECT recall_number, COUNT(*) AS demo_orders,
           SUM(CASE WHEN status = 'ACTION_NEEDED' THEN units ELSE 0 END) AS affected_demo_units,
           SUM(CASE WHEN status = 'VERIFY_MANUALLY' THEN 1 ELSE 0 END) AS orders_to_review,
           SUM(CASE WHEN trace_correct THEN 1 ELSE 0 END) AS matching_expected_status
    FROM rg_final_gold_notice_order_trace GROUP BY recall_number
""")
notice_summary.write.format("delta").mode("overwrite").saveAsTable("rg_final_gold_notice_impact")
display(spark.table("rg_final_gold_notice_evaluation").select(
    "recall_number", "expected_lots", "baseline_lots", "extracted_lots", "extracted_disposition", "parser_correct"
).orderBy("recall_number"))
display(spark.table("rg_final_gold_notice_impact").orderBy("recall_number"))
'''

ml_cell = '''scored_candidates, model_metrics = evaluate_product_match_model(product_candidates)
save_table("rg_final_gold_product_match_predictions", scored_candidates)
save_table("rg_final_gold_product_match_metrics", model_metrics)
display(spark.table("rg_final_gold_product_match_metrics").orderBy("method"))
'''

preview_cell = '''current_rows = [row.asDict() for row in spark.table(CURRENT_ORDERS_TABLE).orderBy("order_id").collect()]
dashboard_data = {
    **demo, "after": current_rows, "changes": compare_scenarios(demo["before"], current_rows),
}
dashboard_impact = {
    "warehouse_summary": warehouse_summary.first().asDict(),
    "warehouse_stock": [row.asDict() for row in warehouse_stock.orderBy("warehouse_id", "lot_code").collect()],
    "split_summary": order_impact.first().asDict(),
    "adf_notice_count": len(adf_landing[1]) if adf_landing else None,
    "replay_updates": next(row["orders_refreshed"] for row in refresh_log if row["batch"] == "Replay the same corrections"),
}
(project_dir / "dashboard.html").write_text(render_dashboard(dashboard_data, impact=dashboard_impact), encoding="utf-8")
displayHTML(render_dashboard(dashboard_data, impact=dashboard_impact, passport_limit=25))
'''

notebook = {
    "cells": [
        markdown_cell("# RecallGraph | Fabric trial demo\n\nSet `RecallGraphLakehouse` as the default Lakehouse and select **Run all**. The notebook writes tables named `rg_final_*` and files under `Files/recallgraph_final`. Retailer records are synthetic.\n\n## Ingest and trace the recall\n"),
        pipeline_parameters,
        code_cell(bundled_source("recallgraph.py")),
        code_cell(bundled_source("recallgraph_refresh.py")),
        code_cell(run_fabric),
        markdown_cell("## Incremental refresh\n\nOn a fresh Lakehouse, the initial batch refreshes 10,008 orders, the late batch refreshes 102, and the replay refreshes zero. Subsequent runs keep the latest event per order.\n"),
        code_cell(refresh_cell),
        markdown_cell("## Batch Passport\n"),
        code_cell(passport_cell),
        markdown_cell("## Split-order impact\n"),
        code_cell(bundled_source("reporting.py")),
        code_cell(split_cell),
        markdown_cell("## Warehouse stock\n"),
        code_cell(warehouse_cell),
        markdown_cell("## Multiple FDA notices\n\nSix historical FDA records are paired with hand-labeled lot scope and synthetic shipment and order scenarios. Broad or partial scopes are routed to manual review.\n"),
        code_cell(bundled_source("recallgraph_notices.py")),
        code_cell(notice_evaluation_cell),
        markdown_cell("## Product-matching experiment\n\nA small scikit-learn model ranks candidate catalog names from a held-out notice. Its scores are evaluated against a name-similarity baseline and surfaced for review. Order decisions use confirmed product identifiers, lot scope, and shipment evidence. The six handpicked notices illustrate the experiment.\n"),
        code_cell(ml_cell),
        markdown_cell("## Incident dashboard\n\nThis cell previews 25 Batch Passports. Download `Files/recallgraph_final/dashboard.html` from the Lakehouse to search all orders.\n"),
        code_cell(bundled_source("dashboard.py")),
        code_cell(preview_cell),
    ],
    "metadata": {"kernelspec": {"display_name": "Synapse PySpark", "language": "python", "name": "synapse_pyspark"},
                 "language_info": {"name": "python"}},
    "nbformat": 4,
    "nbformat_minor": 4,
}

target = ROOT / "RecallGraph_Fabric_Complete.ipynb"
target.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(target)
