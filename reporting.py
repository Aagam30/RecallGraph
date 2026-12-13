"""Reporting queries shared by Fabric and the local dashboard preview."""

SPLIT_ALLOCATIONS_SQL = """
    WITH split_order AS (
        SELECT 'O-1009' AS order_id, 'A-01' AS allocation_id, '2060' AS lot_code,
               'S-001' AS upstream_shipment_id, 'S-002' AS store_shipment_id, 1 AS units
        UNION ALL
        SELECT 'O-1009', 'A-02', 'SAFE81', 'S-007', 'S-008', 3
    ), recall_lots AS (
        SELECT DISTINCT recall_number, lot_code
        FROM rg_final_silver_recall_lots
        WHERE recall_number = 'F-0979-2018' AND TRIM(lot_code) <> ''
    ), recall_notice AS (
        SELECT DISTINCT recall_number FROM recall_lots
    )
    SELECT
        allocation.order_id,
        'F-0979-2018' AS recall_number,
        allocation.allocation_id,
        allocation.lot_code,
        allocation.units,
        CASE
            WHEN upstream.shipment_id IS NULL OR store_leg.shipment_id IS NULL
                OR notice.recall_number IS NULL THEN 'VERIFY_MANUALLY'
            WHEN recalled.lot_code IS NOT NULL THEN 'ACTION_NEEDED'
            ELSE 'NO_KNOWN_RECALL'
        END AS allocation_status,
        allocation.upstream_shipment_id,
        allocation.store_shipment_id,
        upstream.to_node AS warehouse_id
    FROM split_order AS allocation
    LEFT JOIN rg_final_silver_shipments AS store_leg
        ON store_leg.shipment_id = allocation.store_shipment_id
        AND store_leg.product_id = 'P-COOKIE'
        AND store_leg.lot_code = allocation.lot_code
        AND store_leg.to_node = 'STORE-J1'
        AND store_leg.units >= allocation.units
    LEFT JOIN rg_final_silver_shipments AS upstream
        ON upstream.shipment_id = allocation.upstream_shipment_id
        AND upstream.shipment_id = store_leg.upstream_shipment_id
        AND upstream.product_id = store_leg.product_id
        AND upstream.lot_code = allocation.lot_code
        AND upstream.from_node = 'FACTORY'
        AND upstream.to_node = store_leg.from_node
        AND upstream.units >= allocation.units
    LEFT JOIN recall_notice AS notice ON notice.recall_number = 'F-0979-2018'
    LEFT JOIN recall_lots AS recalled
        ON recalled.recall_number = notice.recall_number
        AND recalled.lot_code = allocation.lot_code
"""

SPLIT_IMPACT_SQL = """
    SELECT order_id, recall_number, SUM(units) AS total_units,
           SUM(CASE WHEN allocation_status = 'ACTION_NEEDED' THEN units ELSE 0 END) AS affected_units,
           SUM(CASE WHEN allocation_status = 'NO_KNOWN_RECALL' THEN units ELSE 0 END) AS no_known_recall_units,
           SUM(CASE WHEN allocation_status = 'VERIFY_MANUALLY' THEN units ELSE 0 END) AS manual_review_units
    FROM rg_final_gold_split_allocations
    GROUP BY order_id, recall_number
"""

WAREHOUSE_STOCK_SQL = """
    WITH warehouse_movements AS (
        SELECT to_node AS warehouse_id, lot_code, units, 'RECEIPT' AS movement_type
        FROM rg_final_silver_shipments
        WHERE product_id = 'P-COOKIE' AND to_node LIKE 'WH-%'
        UNION ALL
        SELECT from_node, lot_code, units, 'DISPATCH'
        FROM rg_final_silver_shipments
        WHERE product_id = 'P-COOKIE' AND from_node LIKE 'WH-%'
    ), movement_totals AS (
        SELECT warehouse_id, lot_code,
               SUM(CASE WHEN movement_type = 'RECEIPT' THEN COALESCE(units, 0) ELSE 0 END) AS received_units,
               SUM(CASE WHEN movement_type = 'DISPATCH' THEN COALESCE(units, 0) ELSE 0 END) AS dispatched_units,
               SUM(CASE WHEN units IS NULL OR units <= 0 THEN 1 ELSE 0 END) AS invalid_movements
        FROM warehouse_movements
        GROUP BY warehouse_id, lot_code
    ), recall_lots AS (
        SELECT DISTINCT lot_code
        FROM rg_final_silver_recall_lots
        WHERE recall_number = 'F-0979-2018' AND TRIM(lot_code) <> ''
    ), lot_count AS (
        SELECT COUNT(*) AS recall_lot_count FROM recall_lots
    ), assessed_stock AS (
        SELECT movement_totals.*, received_units - dispatched_units AS on_hand_units,
               CASE
                   WHEN lot_count.recall_lot_count = 0 OR movement_totals.lot_code IS NULL
                       OR TRIM(movement_totals.lot_code) IN ('', 'UNKNOWN')
                       OR invalid_movements > 0 OR dispatched_units > received_units THEN 'VERIFY_MANUALLY'
                   WHEN recall_lots.lot_code IS NOT NULL THEN 'RECALLED_LOT'
                   ELSE 'NO_KNOWN_RECALL'
               END AS stock_status
        FROM movement_totals
        CROSS JOIN lot_count
        LEFT JOIN recall_lots ON recall_lots.lot_code = movement_totals.lot_code
    )
    SELECT warehouse_id, lot_code, received_units, dispatched_units, on_hand_units, stock_status,
           CASE WHEN stock_status = 'RECALLED_LOT' THEN on_hand_units
                WHEN stock_status = 'NO_KNOWN_RECALL' THEN 0 END AS affected_on_hand_units
    FROM assessed_stock
"""

WAREHOUSE_SUMMARY_SQL = """
    WITH inventory AS (
        SELECT SUM(affected_on_hand_units) AS verified_affected_warehouse_units,
               COUNT(CASE WHEN stock_status = 'VERIFY_MANUALLY' THEN 1 END) AS warehouse_lots_to_review
        FROM rg_final_gold_warehouse_stock
    ), affected_customer_allocations AS (
        SELECT order_id, units FROM rg_final_gold_batch_passport
        WHERE recall_number = 'F-0979-2018' AND status = 'ACTION_NEEDED'
        UNION ALL
        SELECT order_id, units FROM rg_final_gold_split_allocations
        WHERE recall_number = 'F-0979-2018' AND allocation_status = 'ACTION_NEEDED'
    ), customers AS (
        SELECT COALESCE(SUM(units), 0) AS verified_affected_customer_units,
               COUNT(DISTINCT order_id) AS affected_customer_orders
        FROM affected_customer_allocations
    )
    SELECT 'F-0979-2018' AS recall_number, inventory.verified_affected_warehouse_units,
           customers.verified_affected_customer_units, customers.affected_customer_orders,
           inventory.warehouse_lots_to_review
    FROM inventory CROSS JOIN customers
"""
