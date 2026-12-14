-- Check the current Lakehouse tables after the RecallGraph pipeline succeeds.
SELECT COUNT(*) AS landed_notices, COUNT(DISTINCT recall_number) AS distinct_notices
FROM rg_final_bronze_adf_notices;

SELECT COUNT(*) AS shipment_legs
FROM rg_final_silver_shipments;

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
