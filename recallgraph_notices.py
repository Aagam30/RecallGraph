"""Evaluate lot extraction and product matching on labeled openFDA samples."""

import re
from urllib.parse import urlencode


# Standalone imports are omitted when this module is bundled in the Fabric notebook.
from recallgraph import API_BASE, extract_demo_lots, normalize_lot, normalize_name, product_match_score, trace_orders


# code_info is transcribed from the openFDA food enforcement record for each ID.
# Expected lots are hand-labeled. Product names and order evidence below are a
# synthetic retailer catalog and scenario set built from the source descriptions.
NOTICE_CASES = (
    ("F-0979-2018", "20180328", "Trader Joe's Chocolate Chip Cookies",
     "Lot number: 2060; Sell by 031218 thru 031818", ("2060",), False,
     "Trader Joes choc chip cookies", ("Trader Joe's Double Chocolate Cookies", "Chocolate Chip Granola Cookies")),
    ("F-0977-2018", "20180404", "IDLife Kids Bar Chocolate and Mixed Berry",
     "Lot Numbers: A3617-1, 03047-1", ("A3617-1", "03047-1"), False,
     "IDLife Kids Chocolate Mixed Berry Snack Bar", ("IDLife Snack Bar Chocolate and Almond", "Kids Mixed Berry Fruit Bar")),
    ("F-0922-2018", "20180321", "Seviroli brand Cannoli Shells",
     "Lot #10008 and 18043", ("10008", "18043"), False,
     "Seviroli Plain Cannoli Shells", ("Seviroli Chocolate Cannoli Shells", "Plain Waffle Shells")),
    ("F-0994-2018", "20180411", "Frank & Tony's New York Style Red Onion Sauce",
     "Lot/Unit Numbers: 17052A", ("17052A",), False,
     "Frank and Tonys NY Style Red Onion Sauce", ("Frank & Tony's New York Style Tomato Sauce", "New York Style Onion Dressing")),
    ("F-0936-2018", "20180328", "Adams Reserve Fajita Grilling Rub",
     "UPC 0-41313-04544-9; All date codes and all lot numbers", (), True,
     "Adams Reserve Fajita Grill Rub", ("Adams Reserve Steak Grilling Rub", "Fajita Cooking Sauce")),
    ("F-0938-2018", "20180328", "Tank Truck #2 Sugar Syrup (403764)",
     "Specific bulk deliveries of lot 18092 or 18093   not all product of these lots is affected",
     ("18092", "18093"), True, "Sugar Syrup Tank Truck 2 403764",
     ("Tank Truck #1 Sugar Syrup (403763)", "Bulk Invert Syrup")),
)

LOT_HEADING = re.compile(r"\blot\b(?:/unit)?(?:\s+(?:numbers?\b|codes?\b|no\.?))?\s*[:#]?\s*", re.I)
LOT_SEPARATOR = re.compile(r"\s*(?:,|\band\b|\bor\b)\s*", re.I)
LOT_ID = re.compile(r"(?=[A-Z0-9-]*[0-9])[A-Z0-9]+(?:-[A-Z0-9]+)*", re.I)
SCOPE_QUALIFIER = re.compile(r"\b(?:not all|specific bulk deliveries|all date codes|all lot numbers|all lots)\b", re.I)
FIELD_BOUNDARY = re.compile(r";|\b(?:sell by|best (?:if used )?by|use by|not all product)\b", re.I)


def parse_notice_lots(code_info: str) -> tuple[list[str], str]:
    """Extract explicitly listed identifiers and flag scope that needs review."""
    lots = []
    unresolved = bool(SCOPE_QUALIFIER.search(code_info))
    for section in FIELD_BOUNDARY.split(code_info):
        marker = LOT_HEADING.search(section)
        if marker is None:
            continue
        identifiers = LOT_SEPARATOR.split(section[marker.end():].strip().rstrip("."))
        if not all(LOT_ID.fullmatch(value) for value in identifiers):
            unresolved = True
            continue
        lots.extend(normalize_lot(value) for value in identifiers)
    reason = "Recall scope needs manual verification against the source notice." if unresolved or not lots else ""
    return sorted(set(lots)), reason


def synthetic_notice_scenario(recall_number, product_name, alternatives, labeled_lots, needs_review):
    """Build exact shipment links plus a missing-link and same-lot control."""
    product_id = f"{recall_number}-PRODUCT"
    other_product_id = f"{recall_number}-OTHER"
    scenario = {
        "products": [
            {"product_id": product_id, "product_name": product_name},
            {"product_id": other_product_id, "product_name": alternatives[0]},
        ],
        "shipments": [],
        "orders": [],
    }
    expected_statuses = {}
    sample_orders = [(product_id, lot, "ACTION_NEEDED") for lot in labeled_lots]
    sample_orders.extend([
        (product_id, "DEMO999999", "NO_KNOWN_RECALL"),
        (other_product_id, next(iter(labeled_lots), "DEMO999999"), "NO_KNOWN_RECALL"),
        (product_id, "UNLINKED999999", "VERIFY_MANUALLY"),
    ])
    for index, (item, lot, status) in enumerate(sample_orders, 1):
        order_id = f"{recall_number}-O{index:02d}"
        upstream_id = f"{order_id}-IN"
        dispatch_id = f"{order_id}-OUT"
        if status != "VERIFY_MANUALLY":
            shipment = {"product_id": item, "lot_code": lot, "units": 1}
            scenario["shipments"].extend([
                {**shipment, "shipment_id": upstream_id, "from_node": "FACTORY", "to_node": "WH-DEMO"},
                {**shipment, "shipment_id": dispatch_id, "from_node": "WH-DEMO", "to_node": "STORE-DEMO",
                 "upstream_shipment_id": upstream_id},
            ])
        scenario["orders"].append({
            "order_id": order_id, "product_id": item, "lot_code": lot, "units": 1,
            "store_id": "STORE-DEMO", "store_shipment_id": dispatch_id,
        })
        expected_statuses[order_id] = "VERIFY_MANUALLY" if needs_review else status
    return scenario, product_id, expected_statuses


def evaluate_notice_cases():
    notice_rows, order_rows, candidates = [], [], []
    for recall_number, report_date, description, code_info, labels, hold, product, alternatives in NOTICE_CASES:
        source_url = API_BASE + "?" + urlencode({"search": f'recall_number.exact:"{recall_number}"', "limit": 1})
        labeled_lots = sorted(normalize_lot(value) for value in labels)
        lots, review_reason = parse_notice_lots(code_info)
        baseline = sorted(extract_demo_lots(code_info))
        notice_rows.append({
            "recall_number": recall_number, "report_date": report_date, "product_description": description,
            "code_info": code_info, "source_url": source_url, "expected_lots": ", ".join(labeled_lots),
            "baseline_lots": ", ".join(baseline), "extracted_lots": ", ".join(lots),
            "expected_disposition": "VERIFY_MANUALLY" if hold else "LOTS_EXTRACTED",
            "extracted_disposition": "VERIFY_MANUALLY" if review_reason else "LOTS_EXTRACTED",
            "baseline_correct": baseline == labeled_lots and (not baseline) == hold,
            "parser_correct": lots == labeled_lots and bool(review_reason) == hold,
        })
        data, match_id, expected = synthetic_notice_scenario(recall_number, product, alternatives, labeled_lots, hold)
        trace = trace_orders(
            {"recall_number": recall_number, "product_description": description}, data,
            recalled_lots=set(lots), matched_product_id=match_id, notice_review_reason=review_reason,
        )
        order_rows.extend({**row, "expected_status": expected[row["order_id"]],
                           "trace_correct": row["status"] == expected[row["order_id"]]} for row in trace)
        candidates.extend({
            "recall_number": recall_number, "notice_name": description, "candidate_name": candidate,
            "expected_match": candidate == product,
            "baseline_score": product_match_score(description, candidate),
        } for candidate in (product, *alternatives))
    return notice_rows, order_rows, candidates


def evaluate_product_match_model(candidates):
    """Hold out each entire notice, fit on others, and rank candidate products."""
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import precision_recall_fscore_support
    from sklearn.model_selection import LeaveOneGroupOut

    labels = np.array([row["expected_match"] for row in candidates])
    groups = [row["recall_number"] for row in candidates]
    scored = []
    for training, testing in LeaveOneGroupOut().split(candidates, labels, groups):
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        vectorizer.fit([normalize_name(candidates[index][key]) for index in training
                        for key in ("notice_name", "candidate_name")])

        def features(indices):
            descriptions = [normalize_name(candidates[index]["notice_name"]) for index in indices]
            names = [normalize_name(candidates[index]["candidate_name"]) for index in indices]
            char_overlap = np.asarray(vectorizer.transform(descriptions).multiply(vectorizer.transform(names)).sum(axis=1)).ravel()
            token_overlap = [len(set(text.split()) & set(name.split())) / len(set(text.split()) | set(name.split()))
                             for text, name in zip(descriptions, names)]
            similarities = [candidates[index]["baseline_score"] for index in indices]
            return np.column_stack([char_overlap, token_overlap, similarities])

        model = LogisticRegression(class_weight="balanced", random_state=0)
        model.fit(features(training), labels[training])
        probabilities = model.predict_proba(features(testing))[:, 1]
        rows = [{**candidates[index], "model_score": float(score)} for index, score in zip(testing, probabilities)]
        baseline_pick = max(rows, key=lambda row: (row["baseline_score"], row["candidate_name"]))
        model_pick = max(rows, key=lambda row: (row["model_score"], row["candidate_name"]))
        scored.extend({**row, "baseline_pick": row is baseline_pick, "model_pick": row is model_pick} for row in rows)

    expected = [row["expected_match"] for row in scored]
    metrics = []
    for name, field in (("SequenceMatcher", "baseline_pick"), ("TF-IDF + logistic regression", "model_pick")):
        predicted = [row[field] for row in scored]
        precision, recall, f1, _ = precision_recall_fscore_support(expected, predicted, average="binary", zero_division=0)
        metrics.append({"method": name, "notices": len(set(groups)), "candidate_pairs": len(scored),
                        "correct_top_picks": sum(truth and prediction for truth, prediction in zip(expected, predicted)),
                        "precision": float(precision), "recall": float(recall), "f1": float(f1)})
    return scored, metrics
