-- Run these in the RecallGraph Lakehouse SQL analytics endpoint after Run all.
-- Each order row contains the source notice and shipment IDs used as evidence.

SELECT order_id, lot_code, status, evidence_trail
FROM rg_gold_order_status
WHERE scenario = 'after_correction'
ORDER BY order_id;

SELECT order_id, status_before, status_after, lot_before, lot_after
FROM rg_gold_changes
ORDER BY order_id;

SELECT scenario, status, order_count, unit_count
FROM rg_gold_metrics
ORDER BY scenario, status;

-- Tables created by RecallGraph_Fabric_Complete.ipynb.
SELECT order_id, lot_code, status, review_note, evidence_trail, event_version
FROM rg_final_gold_batch_passport
ORDER BY order_id;

SELECT recall_number, verified_affected_warehouse_units, verified_affected_customer_units,
       affected_customer_orders, warehouse_lots_to_review
FROM rg_final_gold_warehouse_summary;

SELECT step, batch, received_events, new_events, orders_refreshed
FROM rg_final_gold_refresh_log
ORDER BY step;

SELECT recall_number, expected_lots, baseline_lots, extracted_lots, extracted_disposition, parser_correct
FROM rg_final_gold_notice_evaluation
ORDER BY recall_number;
