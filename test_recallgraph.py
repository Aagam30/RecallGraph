import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from recallgraph import (
    SNAPSHOT_NOTICE, build_demo, demo_data, expanded_retail_data, extract_demo_lots, load_adf_landing,
    product_match_score, trace_orders,
)
from recallgraph_notices import evaluate_notice_cases, evaluate_product_match_model, parse_notice_lots
from recallgraph_refresh import demo_order_events, project_changed_orders, read_inbox_events, reconcile_events
from run_local import local_impact


class RecallGraphTests(unittest.TestCase):
    def test_extracts_lot_without_dates(self):
        self.assertEqual(extract_demo_lots(SNAPSHOT_NOTICE["code_info"]), ["2060"])

    def test_product_name_match(self):
        self.assertGreater(product_match_score(
            SNAPSHOT_NOTICE["product_description"],
            "Trader Joe's Chocolate Chip Cookies"), 0.8)

    def test_statuses_require_evidence(self):
        rows = {r["order_id"]: r for r in trace_orders(SNAPSHOT_NOTICE, demo_data())}
        self.assertEqual(rows["O-1001"]["status"], "ACTION_NEEDED")
        self.assertIn("S-001", rows["O-1001"]["evidence_trail"])
        self.assertEqual(rows["O-1003"]["status"], "NO_KNOWN_RECALL")
        self.assertEqual(rows["O-1007"]["status"], "VERIFY_MANUALLY")
        self.assertEqual(rows["O-1008"]["status"], "VERIFY_MANUALLY")

    def test_late_correction_changes_both_directions(self):
        demo = build_demo(fetch=False)
        changes = {r["order_id"]: r for r in demo["changes"]}
        self.assertEqual(changes["O-1005"]["status_after"], "ACTION_NEEDED")
        self.assertEqual(changes["O-1006"]["status_after"], "NO_KNOWN_RECALL")
        self.assertEqual(len(changes), 2)

    def test_repeated_processing_is_deterministic(self):
        self.assertEqual(
            trace_orders(SNAPSHOT_NOTICE, demo_data()),
            trace_orders(SNAPSHOT_NOTICE, demo_data()),
        )

    def test_ambiguous_legacy_path_needs_review_without_explicit_link(self):
        data = demo_data()
        order = data["orders"][0]
        dispatch = next(row for row in data["shipments"] if row["shipment_id"] == order["store_shipment_id"])
        data["shipments"].append({**dispatch, "shipment_id": "S-OTHER"})
        self.assertEqual(trace_orders(SNAPSHOT_NOTICE, data)[0]["status"], "ACTION_NEEDED")
        del order["store_shipment_id"]
        result = trace_orders(SNAPSHOT_NOTICE, data)[0]
        self.assertEqual(result["status"], "VERIFY_MANUALLY")
        self.assertIn("Multiple shipment paths", result["review_reason"])

    def test_multiple_notice_parser_and_trace_against_labels(self):
        notices, orders, _ = evaluate_notice_cases()
        self.assertEqual(len(notices), 6)
        self.assertTrue(all(row["parser_correct"] for row in notices))
        self.assertTrue(all(row["trace_correct"] for row in orders))
        self.assertTrue(all(row["status"] == "VERIFY_MANUALLY" for row in orders
                            if row["recall_number"] == "F-0938-2018"))
        self.assertEqual(parse_notice_lots("Lot Numbers: A123 / B456")[0], [])
        self.assertTrue(parse_notice_lots("Lot Numbers: A123 / B456")[1])

    def test_model_scores_one_pick_per_held_out_notice(self):
        _, _, candidates = evaluate_notice_cases()
        predictions, metrics = evaluate_product_match_model(candidates)
        self.assertEqual(len(predictions), len(candidates))
        self.assertEqual(len(metrics), 2)
        for notice in {row["recall_number"] for row in predictions}:
            rows = [row for row in predictions if row["recall_number"] == notice]
            self.assertEqual(sum(row["model_pick"] for row in rows), 1)
            self.assertEqual(sum(row["baseline_pick"] for row in rows), 1)

    def test_incremental_replay_and_recovery_after_bronze_commit(self):
        data = demo_data()
        initial, late = demo_order_events(data)
        original = project_changed_orders(SNAPSHOT_NOTICE, data, initial, {})
        state = {row["order_id"]: (row["event_version"], row["reference_signature"]) for row in original}
        self.assertEqual(len(original), 8)
        ledger = initial + reconcile_events(initial, late)
        self.assertEqual(reconcile_events(ledger, late), [])
        corrected = project_changed_orders(SNAPSHOT_NOTICE, data, ledger, state)
        self.assertEqual({row["order_id"]: row["status"] for row in corrected},
                         {"O-1005": "ACTION_NEEDED", "O-1006": "NO_KNOWN_RECALL"})
        state.update({row["order_id"]: (row["event_version"], row["reference_signature"]) for row in corrected})
        self.assertEqual(project_changed_orders(SNAPSHOT_NOTICE, data, ledger, state), [])
        with self.assertRaisesRegex(ValueError, "different data"):
            reconcile_events(ledger, [{**late[0], "lot_code": "DIFFERENT"}])
        with self.assertRaisesRegex(ValueError, "order version"):
            reconcile_events(ledger, [{**late[0], "event_id": "ANOTHER"}])

    def test_expanded_feed_impact_and_evidence(self):
        demo = build_demo(fetch=False, expanded=True)
        data = demo["data"]
        self.assertEqual(data, expanded_retail_data())
        self.assertEqual(len({row["shipment_id"] for row in data["shipments"]}), 2010)
        self.assertEqual(len({row["order_id"] for row in data["orders"]}), 10008)
        self.assertEqual(len(demo["changes"]), 102)
        seen = {row["order_id"]: row for row in demo["after"]}
        self.assertEqual(seen["X-O-00001"]["upstream_shipment_id"], "X-S-0001-01")
        self.assertEqual(seen["X-O-00001"]["status"], "ACTION_NEEDED")
        self.assertEqual(seen["X-O-00012"]["status"], "NO_KNOWN_RECALL")
        self.assertEqual(seen["X-O-00041"]["status"], "VERIFY_MANUALLY")
        self.assertEqual(Counter(row["status"] for row in seen.values())["VERIFY_MANUALLY"], 402)
        allocated = Counter()
        for row in seen.values():
            if row["store_shipment_id"]:
                allocated[row["store_shipment_id"]] += row["units"]
        self.assertTrue(all(allocated[row["shipment_id"]] <= row["units"] for row in data["shipments"]))
        impact = local_impact(demo)
        summary = impact["warehouse_summary"]
        self.assertEqual(summary["verified_affected_warehouse_units"], 5727)
        self.assertEqual(summary["verified_affected_customer_units"], 3905)
        self.assertEqual(summary["affected_customer_orders"], 1954)
        self.assertEqual(impact["split_summary"]["affected_units"], 1)

    def test_expanded_feed_upgrades_demo_ledger_and_replays_cleanly(self):
        base = demo_data()
        initial, late = demo_order_events(base)
        ledger = initial + late
        original = project_changed_orders(SNAPSHOT_NOTICE, base, ledger, {})
        state = {row["order_id"]: (row["event_version"], row["reference_signature"]) for row in original}

        expanded = expanded_retail_data()
        initial, late = demo_order_events(expanded)
        new_orders = reconcile_events(ledger, initial)
        self.assertEqual(len(new_orders), 10000)
        ledger += new_orders
        refreshed = project_changed_orders(SNAPSHOT_NOTICE, expanded, ledger, state)
        self.assertEqual(len(refreshed), 10008)
        self.assertEqual({row["order_id"]: row["status"] for row in refreshed if row["order_id"].startswith("O-")},
                         {row["order_id"]: row["status"] for row in original})
        state.update({row["order_id"]: (row["event_version"], row["reference_signature"]) for row in refreshed})
        ledger += reconcile_events(ledger, late)
        corrected = project_changed_orders(SNAPSHOT_NOTICE, expanded, ledger, state)
        self.assertEqual(len(corrected), 100)
        state.update({row["order_id"]: (row["event_version"], row["reference_signature"]) for row in corrected})
        self.assertEqual(reconcile_events(ledger, initial + late), [])
        self.assertEqual(project_changed_orders(SNAPSHOT_NOTICE, expanded, ledger, state), [])

    def test_inbox_correction_without_shipment_requires_review(self):
        with TemporaryDirectory() as directory:
            inbox = Path(directory)
            (inbox / "late.json").write_text(
                '[{"event_id":"FIX-1","order_id":"O-1005","version":3,"lot_code":"2060",'
                '"store_shipment_id":null,"reason":"Shipment link withdrawn"}]', encoding="utf-8",)
            data = demo_data()
            initial, late = demo_order_events(data)
            incoming = read_inbox_events(inbox, {"O-1005"})
            projects = project_changed_orders(SNAPSHOT_NOTICE, data, initial + late + incoming, {})
        corrected = next(row for row in projects if row["order_id"] == "O-1005")
        self.assertEqual(corrected["event_version"], 3)
        self.assertEqual(corrected["status"], "VERIFY_MANUALLY")
        self.assertIn("Shipment trail incomplete", corrected["review_reason"])

    def test_adf_landing_uses_json_copy_without_refetching(self):
        with TemporaryDirectory() as directory:
            landing = Path(directory)
            self.assertIsNone(load_adf_landing(landing))
            primary = landing / "notice_F-0979-2018.json"
            primary.write_text(json.dumps({"results": [SNAPSHOT_NOTICE]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "landing is incomplete"):
                load_adf_landing(landing)

            history = landing / "historical_notices.json"
            historical_record = {**SNAPSHOT_NOTICE, "recall_number": "F-TEST"}
            history.write_text(json.dumps([{"results": [historical_record]}]), encoding="utf-8")
            notice, records = load_adf_landing(landing)
            self.assertEqual(records, [historical_record])
            demo = build_demo(fetch=False, landed_notice=notice)
            self.assertEqual(demo["notice_source"], "Azure Data Factory landing")
            self.assertEqual(len(demo["changes"]), 2)

            primary.write_text(json.dumps([historical_record]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected only notice"):
                load_adf_landing(landing)


if __name__ == "__main__":
    unittest.main()
