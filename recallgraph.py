"""RecallGraph demo logic. All retailer data in this module is synthetic."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


RECALL_NUMBER = "F-0979-2018"
API_BASE = "https://api.fda.gov/food/enforcement.json"

# Verified against the openFDA Food Enforcement API. Kept so the Fabric demo
# remains reproducible when the public API is temporarily unavailable.
SNAPSHOT_NOTICE = {
    "recall_number": RECALL_NUMBER,
    "product_description": (
        "Name: Trader Joe s Chocolate Chip Cookies SKU 68075  Net Weight: "
        "12 oz. (340g)  Number of units per package: 16 cookies  "
        "Package type: Kraft paper bag"
    ),
    "code_info": "Lot number: 2060; Sell by 031218 thru 031818",
    "reason_for_recall": (
        "Food & Beverage Inc., dba Chris's Cookies has initiated a recall of Trader Joe s Peanut Butter "
        "Sutter s Formula Cookies  (Trader Joes SKU 93307) that was packed in a Trader Joes branded "
        "Chocolate Chip Cookie bag, and sent out as Chocolate Chip Cookies.      Please note the "
        "Chocolate Chip Cookie bag has a statement on the back that says:  MAY CONTAIN TRACES OF "
        "PEANUTS AND TREE NUTS , but since the wrong product packed is based almost completely in "
        "peanut this could represent a bigger risk for those who have peanuts allergies. Thus, "
        "prompting the firm to error on the side of public safety and initiate a recall."
    ),
    "report_date": "20180328",
    "status": "Terminated",
    "recalling_firm": "Food and Beverage Inc.",
    "classification": "Class II",
}


def fetch_notice(timeout: int = 20) -> tuple[dict, str]:
    """Fetch a real historical notice; use bundled source snapshot if offline."""
    query = urlencode({"search": f'recall_number.exact:"{RECALL_NUMBER}"', "limit": 1})
    request = Request(f"{API_BASE}?{query}", headers={"User-Agent": "RecallGraph-demo/1.0"})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
        notice = payload["results"][0]
        if notice.get("recall_number") != RECALL_NUMBER:
            raise ValueError("The API returned a different recall")
        return notice, "openFDA API"
    except (OSError, KeyError, IndexError, ValueError, json.JSONDecodeError):
        return SNAPSHOT_NOTICE.copy(), "bundled openFDA snapshot"


def read_landed_notices(path) -> list[dict]:
    """Read openFDA's JSON envelope or the equivalent array of records."""
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    entries = payload if isinstance(payload, list) else [payload]
    records = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"{path.name}: expected FDA notice objects")
        enclosed = entry.get("results", [entry])
        if not isinstance(enclosed, list):
            raise ValueError(f"{path.name}: expected a results list")
        records.extend(enclosed)

    recall_numbers = set()
    for record in records:
        required_fields = ("recall_number", "product_description", "code_info")
        if not isinstance(record, dict) or not all(isinstance(record.get(key), str) for key in required_fields):
            raise ValueError(f"{path.name}: a notice is missing required text fields")
        recall_number = record["recall_number"]
        if not recall_number.strip() or recall_number in recall_numbers:
            raise ValueError(f"{path.name}: every recall number must be distinct and nonempty")
        recall_numbers.add(recall_number)
    if not records:
        raise ValueError(f"{path.name}: the response contains no notices")
    return records


def load_adf_landing(directory) -> tuple[dict, list[dict]] | None:
    primary = directory / f"notice_{RECALL_NUMBER}.json"
    history = directory / "historical_notices.json"
    if not primary.exists() and not history.exists():
        return None
    if not primary.is_file() or not history.is_file():
        raise ValueError("ADF landing is incomplete. Both notice files must exist before tracing orders.")
    records = read_landed_notices(primary)
    if len(records) != 1 or records[0]["recall_number"] != RECALL_NUMBER:
        raise ValueError(f"{primary.name}: expected only notice {RECALL_NUMBER}")
    return records[0], read_landed_notices(history)


def normalize_name(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def normalize_lot(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"[^A-Z0-9]", "", value.upper()) or None


def extract_demo_lots(code_info: str) -> list[str]:
    """Extract explicit lot identifiers, never dates or UPCs, for the demo notice."""
    matches = re.findall(
        r"\blot\s*(?:number|code|no\.?|#)?\s*[:#]?\s*([A-Z0-9-]{3,})\b",
        code_info,
        flags=re.IGNORECASE,
    )
    return list(dict.fromkeys(filter(None, (normalize_lot(x) for x in matches))))


def product_match_score(description: str, product_name: str) -> float:
    """Use the product name part of the notice, excluding packaging details."""
    name = re.split(r"\bSKU\b", description, maxsplit=1, flags=re.IGNORECASE)[0]
    name = re.sub(r"^\s*Name\s*:\s*", "", name, flags=re.IGNORECASE)
    return round(SequenceMatcher(None, normalize_name(name), normalize_name(product_name)).ratio(), 3)


def demo_data() -> dict[str, list[dict]]:
    """Small retailer network with safe, recalled and incomplete order trails."""
    return {
        "products": [
            {"product_id": "P-COOKIE", "product_name": "Trader Joe's Chocolate Chip Cookies"},
            {"product_id": "P-OTHER", "product_name": "Granola Bar"},
        ],
        "shipments": [
            {"shipment_id": "S-001", "from_node": "FACTORY", "to_node": "WH-JAIPUR", "product_id": "P-COOKIE", "lot_code": "2060", "units": 120},
            {"shipment_id": "S-002", "from_node": "WH-JAIPUR", "to_node": "STORE-J1", "product_id": "P-COOKIE", "lot_code": "2060", "units": 45, "upstream_shipment_id": "S-001"},
            {"shipment_id": "S-003", "from_node": "FACTORY", "to_node": "WH-DELHI", "product_id": "P-COOKIE", "lot_code": "2060", "units": 90},
            {"shipment_id": "S-004", "from_node": "WH-DELHI", "to_node": "STORE-D1", "product_id": "P-COOKIE", "lot_code": "2060", "units": 35, "upstream_shipment_id": "S-003"},
            {"shipment_id": "S-005", "from_node": "FACTORY", "to_node": "WH-MUMBAI", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 100},
            {"shipment_id": "S-006", "from_node": "WH-MUMBAI", "to_node": "STORE-M1", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 40, "upstream_shipment_id": "S-005"},
            {"shipment_id": "S-007", "from_node": "FACTORY", "to_node": "WH-JAIPUR", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 70},
            {"shipment_id": "S-008", "from_node": "WH-JAIPUR", "to_node": "STORE-J1", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 25, "upstream_shipment_id": "S-007"},
            {"shipment_id": "S-009", "from_node": "FACTORY", "to_node": "WH-DELHI", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 70},
            {"shipment_id": "S-010", "from_node": "WH-DELHI", "to_node": "STORE-D1", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 25, "upstream_shipment_id": "S-009"},
        ],
        "orders": [
            {"order_id": "O-1001", "store_id": "STORE-J1", "product_id": "P-COOKIE", "lot_code": "2060", "units": 2, "store_shipment_id": "S-002"},
            {"order_id": "O-1002", "store_id": "STORE-D1", "product_id": "P-COOKIE", "lot_code": "2060", "units": 1, "store_shipment_id": "S-004"},
            {"order_id": "O-1003", "store_id": "STORE-M1", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 3, "store_shipment_id": "S-006"},
            {"order_id": "O-1004", "store_id": "STORE-J1", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 1, "store_shipment_id": "S-008"},
            {"order_id": "O-1005", "store_id": "STORE-J1", "product_id": "P-COOKIE", "lot_code": "SAFE-81", "units": 1, "store_shipment_id": "S-008"},
            {"order_id": "O-1006", "store_id": "STORE-D1", "product_id": "P-COOKIE", "lot_code": "2060", "units": 2, "store_shipment_id": "S-004"},
            {"order_id": "O-1007", "store_id": "STORE-J1", "product_id": "P-COOKIE", "lot_code": None, "units": 1},
            {"order_id": "O-1008", "store_id": "STORE-M1", "product_id": "P-COOKIE", "lot_code": "MISSING-9", "units": 1},
        ],
        "corrections": [
            {"correction_id": "C-001", "order_id": "O-1005", "corrected_lot": "2060", "corrected_store_shipment_id": "S-002", "reason": "Late warehouse scan linked the recalled lot"},
            {"correction_id": "C-002", "order_id": "O-1006", "corrected_lot": "SAFE-81", "corrected_store_shipment_id": "S-010", "reason": "Barcode audit corrected the lot assignment"},
        ],
    }


def expanded_retail_data() -> dict[str, list[dict]]:
    """Extend the original feed with 1,000 traceable routes and 10,000 orders."""
    data = demo_data()
    cities = ("JAIPUR", "DELHI", "MUMBAI", "PUNE", "AHMEDABAD", "SURAT", "LUCKNOW", "INDORE")
    for route in range(1_000):
        city = cities[route % len(cities)]
        warehouse = f"WH-{city}"
        store = f"STORE-{city}-{1 + (route // len(cities)) % 2}"
        lot = "2060" if route % 5 == 0 else f"RG-SAFE-{1 + route % 23:02d}"
        receipt = f"X-S-{route + 1:04d}-01"
        dispatch = f"X-S-{route + 1:04d}-02"
        dispatched_units = 36 + route % 21
        data["shipments"].extend((
            {"shipment_id": receipt, "from_node": "FACTORY", "to_node": warehouse,
             "product_id": "P-COOKIE", "lot_code": lot, "units": dispatched_units + 15 + route % 27},
            {"shipment_id": dispatch, "from_node": warehouse, "to_node": store,
             "product_id": "P-COOKIE", "lot_code": lot, "units": dispatched_units,
             "upstream_shipment_id": receipt},
        ))

        for slot in range(10):
            order_id = f"X-O-{route * 10 + slot + 1:05d}"
            missed_lot_scan = slot == 0 and route % 4 == 0
            missed_receipt_scan = slot == 1 and route % 4 == 1
            data["orders"].append({
                "order_id": order_id, "store_id": store, "product_id": "P-COOKIE",
                "lot_code": None if missed_lot_scan else lot,
                "store_shipment_id": None if missed_receipt_scan else dispatch,
                "units": 1 + (route + slot) % 3,
            })
            if (missed_lot_scan and route % 20 == 0) or (missed_receipt_scan and route % 20 == 1):
                data["corrections"].append({
                    "correction_id": f"X-C-{order_id.removeprefix('X-O-')}", "order_id": order_id,
                    "corrected_lot": lot, "corrected_store_shipment_id": dispatch,
                    "reason": "Late lot scan recovered" if missed_lot_scan else "Late store receipt scan recovered",
                })
    return data


def trace_orders(
    notice: dict, data: dict, apply_corrections: bool = False, *,
    recalled_lots: set[str] | None = None, matched_product_id: str | None = None,
    notice_review_reason: str = "",
) -> list[dict]:
    """Produce explainable order statuses from exact lots and shipment paths."""
    if recalled_lots is None:
        recalled_lots = set(extract_demo_lots(notice.get("code_info", "")))
    product_scores = {row["product_id"]: product_match_score(notice["product_description"], row["product_name"])
                      for row in data["products"]}
    shipments_by_id = defaultdict(list)
    shipments_by_destination = defaultdict(list)
    for row in data["shipments"]:
        shipments_by_id[row["shipment_id"]].append(row)
        shipments_by_destination[row["to_node"]].append(row)
    corrections = {c["order_id"]: c for c in data["corrections"]} if apply_corrections else {}
    results = []
    for order in data["orders"]:
        correction = corrections.get(order["order_id"])
        lot = normalize_lot(correction["corrected_lot"] if correction else order["lot_code"])
        store_shipment_id = (
            correction.get("corrected_store_shipment_id") if correction else order.get("store_shipment_id")
        )
        has_allocation = "corrected_store_shipment_id" in correction if correction else "store_shipment_id" in order
        score = product_scores[order["product_id"]]
        store_candidates = (shipments_by_id.get(store_shipment_id, ()) if has_allocation
                            else shipments_by_destination.get(order["store_id"], ()))
        store_paths = [
            s for s in store_candidates
            if s["to_node"] == order["store_id"] and s["product_id"] == order["product_id"]
            and normalize_lot(s["lot_code"]) == lot
            and s["units"] >= order["units"]
        ]
        paths = [
            (upstream, store)
            for store in store_paths
            for upstream in (shipments_by_id.get(store["upstream_shipment_id"], ())
                             if store.get("upstream_shipment_id")
                             else shipments_by_destination.get(store["from_node"], ()))
            if upstream["from_node"] == "FACTORY" and upstream["to_node"] == store["from_node"]
            and upstream["product_id"] == order["product_id"]
            and normalize_lot(upstream["lot_code"]) == lot
            and upstream["units"] >= order["units"]
        ]
        path = paths[0] if len(paths) == 1 else None
        review_reason = ""
        if not lot:
            review_reason = "Lot missing. Check the order or barcode scan."
        elif not paths:
            review_reason = "Shipment trail incomplete. Check the warehouse dispatch and store receipt."
        elif len(paths) > 1:
            review_reason = "Multiple shipment paths match. Check the order allocation."
        elif notice_review_reason:
            review_reason = notice_review_reason
        elif not recalled_lots:
            review_reason = "No explicit lot scope verified on the source notice."
        elif matched_product_id is None and score < 0.8:
            review_reason = "Product match needs review against the source notice."

        if review_reason:
            status = "VERIFY_MANUALLY"
        elif lot in recalled_lots and (matched_product_id is None or order["product_id"] == matched_product_id):
            status = "ACTION_NEEDED"
        else:
            status = "NO_KNOWN_RECALL"
        evidence = (
            f"{notice['recall_number']} → lot {lot} → {path[0]['shipment_id']} "
            f"({path[0]['from_node']} → {path[0]['to_node']}) → "
            f"{path[1]['shipment_id']} ({path[1]['from_node']} → {path[1]['to_node']}) → {order['order_id']}"
            if path else review_reason
        )
        results.append({
            "order_id": order["order_id"],
            "store_id": order["store_id"],
            "product_id": order["product_id"],
            "lot_code": lot or "UNKNOWN",
            "units": order["units"],
            "status": status,
            "product_match_score": score,
            "recall_number": notice["recall_number"],
            "upstream_shipment_id": path[0]["shipment_id"] if path else None,
            "store_shipment_id": path[1]["shipment_id"] if path else None,
            "evidence_trail": evidence,
            "review_reason": review_reason,
            "scenario": "after_correction" if apply_corrections else "before_correction",
        })
    return sorted(results, key=lambda x: x["order_id"])


def compare_scenarios(before: list[dict], after: list[dict]) -> list[dict]:
    old = {row["order_id"]: row for row in before}
    return [
        {"order_id": row["order_id"], "status_before": old[row["order_id"]]["status"],
         "status_after": row["status"], "lot_before": old[row["order_id"]]["lot_code"],
         "lot_after": row["lot_code"], "reason": "Late source correction changed the verified lot"}
        for row in after if row["status"] != old[row["order_id"]]["status"]
    ]


def build_demo(fetch: bool = True, *, landed_notice: dict | None = None, expanded: bool = False) -> dict:
    if landed_notice is not None:
        notice, source = landed_notice, "Azure Data Factory landing"
    else:
        notice, source = fetch_notice() if fetch else (SNAPSHOT_NOTICE.copy(), "bundled openFDA snapshot")
    data = expanded_retail_data() if expanded else demo_data()
    before = trace_orders(notice, data)
    after = trace_orders(notice, data, apply_corrections=True)
    return {
        "notice": notice, "notice_source": source,
        "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        "data": data, "before": before, "after": after,
        "changes": compare_scenarios(before, after),
    }
