"""Incremental order projections from immutable demo events."""

from hashlib import sha256
import json


# Standalone imports are omitted when this module is bundled in the Fabric notebook.
from recallgraph import normalize_lot, trace_orders


EVENT_SCHEMA = "event_id string, order_id string, version long, lot_code string, store_shipment_id string, reason string"
TRACE_SCHEMA = (
    "order_id string, store_id string, product_id string, lot_code string, units long, status string, "
    "product_match_score double, recall_number string, upstream_shipment_id string, store_shipment_id string, "
    "evidence_trail string, review_reason string, scenario string"
)
CURRENT_ORDER_SCHEMA = (
    TRACE_SCHEMA + ", event_id string, event_version long, reference_signature string, "
    "correction_id string, correction_reason string"
)
EVENT_TABLE = "rg_final_bronze_order_events"
CURRENT_ORDERS_TABLE = "rg_final_gold_current_orders"


def demo_order_events(data):
    initial = [{"event_id": f"BASE-{order['order_id']}", "order_id": order["order_id"], "version": 1,
                "lot_code": normalize_lot(order["lot_code"]), "store_shipment_id": order.get("store_shipment_id"),
                "reason": "Initial order allocation"} for order in data["orders"]]
    late = [{"event_id": correction["correction_id"], "order_id": correction["order_id"], "version": 2,
             "lot_code": normalize_lot(correction["corrected_lot"]),
             "store_shipment_id": correction["corrected_store_shipment_id"],
             "reason": correction["reason"]} for correction in data["corrections"]]
    return initial, late


def read_inbox_events(inbox, known_orders):
    events = []
    for path in sorted(inbox.glob("*.json")):
        batch = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(batch, list):
            raise ValueError(f"{path.name}: expected a JSON list of correction events")
        for row in batch:
            if not isinstance(row, dict):
                raise ValueError(f"{path.name}: each correction must be a JSON object")
            event_id, order_id = row.get("event_id"), row.get("order_id")
            version, reason = row.get("version"), row.get("reason")
            if not isinstance(event_id, str) or not event_id.strip() or not isinstance(order_id, str) or order_id not in known_orders:
                raise ValueError(f"{path.name}: every event needs an ID and a known demo order")
            if type(version) is not int or not 3 <= version <= 2**63 - 1 or not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"{path.name}: use version 3 or higher and supply a correction reason")
            for field in ("lot_code", "store_shipment_id"):
                if field not in row or (row[field] is not None and not isinstance(row[field], str)):
                    raise ValueError(f"{path.name}: {field} must be text or null")
            events.append({
                "event_id": event_id.strip(), "order_id": order_id, "version": version,
                "lot_code": normalize_lot(row["lot_code"]), "store_shipment_id": row["store_shipment_id"],
                "reason": reason.strip(),
            })
    return events


def reconcile_events(existing, incoming):
    """Ignore exact replays and reject conflicting IDs or order versions."""
    by_id = {}
    by_version = {}
    new_events = {}
    for events, additions in ((existing, False), (incoming, True)):
        for event in events:
            event_id = event["event_id"]
            version_key = (event["order_id"], event["version"])
            if event_id in by_id:
                if by_id[event_id] != event:
                    raise ValueError(f"Event ID {event_id} was reused with different data")
                continue
            if version_key in by_version:
                raise ValueError(f"Multiple events use order version {version_key}")
            by_id[event_id] = event
            by_version[version_key] = event_id
            if additions:
                new_events[event_id] = event
    return list(new_events.values())


def trace_signature(notice, data):
    reference = {
        "rules_version": 1,
        "notice": {key: notice.get(key, "") for key in ("recall_number", "product_description", "code_info")},
        "products": sorted(data["products"], key=lambda row: row["product_id"]),
        "shipments": sorted(data["shipments"], key=lambda row: row["shipment_id"]),
        "orders": sorted(data["orders"], key=lambda row: row["order_id"]),
    }
    return sha256(json.dumps(reference, sort_keys=True).encode("utf-8")).hexdigest()


def project_changed_orders(notice, data, events, existing_state):
    """Calculate only orders absent from Gold or behind the applicable references."""
    latest = {}
    for event in events:
        key = event["order_id"]
        if key not in latest or event["version"] > latest[key]["version"]:
            latest[key] = event

    signature = trace_signature(notice, data)
    pending = {}
    for key, event in latest.items():
        version, previous_signature = existing_state.get(key, (0, ""))
        if event["version"] > version or (event["version"] == version and previous_signature != signature):
            pending[key] = event
    updated_orders = [
        {**order, "lot_code": pending[order["order_id"]]["lot_code"],
         "store_shipment_id": pending[order["order_id"]]["store_shipment_id"]}
        for order in data["orders"] if order["order_id"] in pending
    ]
    projections = trace_orders(notice, {**data, "orders": updated_orders})
    for row in projections:
        event = pending[row["order_id"]]
        row.update({
            "scenario": "current", "event_id": event["event_id"], "event_version": event["version"],
            "reference_signature": signature,
            "correction_id": event["event_id"] if event["version"] > 1 else "",
            "correction_reason": event["reason"] if event["version"] > 1 else "",
        })
    return projections


def apply_order_batch(spark, notice, data, incoming, batch_name):
    from delta.tables import DeltaTable

    if not spark.catalog.tableExists(EVENT_TABLE):
        spark.createDataFrame([], EVENT_SCHEMA).write.format("delta").mode("ignore").saveAsTable(EVENT_TABLE)
    existing_events = [row.asDict() for row in spark.table(EVENT_TABLE).collect()]
    additions = reconcile_events(existing_events, incoming)
    if additions:
        events = spark.createDataFrame(additions, EVENT_SCHEMA)
        (DeltaTable.forName(spark, EVENT_TABLE).alias("target")
         .merge(events.alias("source"), "target.event_id = source.event_id OR "
                "(target.order_id = source.order_id AND target.version = source.version)")
         .whenNotMatchedInsertAll().execute())

    # Gold can catch up even if a previous run stopped after its Bronze commit.
    state = {}
    if spark.catalog.tableExists(CURRENT_ORDERS_TABLE):
        state = {row.order_id: (row.event_version, row.reference_signature)
                 for row in spark.table(CURRENT_ORDERS_TABLE).select("order_id", "event_version", "reference_signature").collect()}
    ledger = [row.asDict() for row in spark.table(EVENT_TABLE).collect()] if additions else existing_events
    if reconcile_events(ledger, incoming):
        raise RuntimeError("The order-event batch did not fully commit. Retry the notebook run.")
    projections = project_changed_orders(notice, data, ledger, state)
    if projections:
        source = spark.createDataFrame(projections, CURRENT_ORDER_SCHEMA)
        if not spark.catalog.tableExists(CURRENT_ORDERS_TABLE):
            source.limit(0).write.format("delta").mode("ignore").saveAsTable(CURRENT_ORDERS_TABLE)
        (DeltaTable.forName(spark, CURRENT_ORDERS_TABLE).alias("target")
         .merge(source.alias("source"), "target.order_id = source.order_id AND target.recall_number = source.recall_number")
         .whenMatchedUpdateAll(condition="source.event_version > target.event_version OR "
                               "(source.event_version = target.event_version AND source.reference_signature <> target.reference_signature)")
         .whenNotMatchedInsertAll().execute())
    return {"batch": batch_name, "received_events": len(incoming), "new_events": len(additions),
            "orders_refreshed": len(projections)}
