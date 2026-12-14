# RecallGraph

**From a recall notice to the affected lots, stock and customer orders.**

RecallGraph is a Microsoft Fabric data engineering demo that traces public food recalls through synthetic retailer records. The Batch Passport shows the evidence for each order and flags gaps for manual review. A split-order case distinguishes affected units within an order and the warehouse stock view tracks units still on hand.

## Demo results

| Check | Original demo run in Fabric | Expanded feed run in Fabric |
| --- | ---: | ---: |
| Order records plus one split order | 8 | 10,008 |
| Shipment legs | 10 | 2,010 |
| Warehouses | 3 | 8 |
| Affected warehouse units | 130 | 5,727 |
| Affected customer units across orders | 5 across 4 | 3,905 across 1,954 |
| Batch Passports for manual review | 2 | 402 |
| Affected units in the split order | 1 of 4 | 1 of 4 |
| Additional order updates on replay | 0 | 0 |

Azure Data Factory ingests the openFDA notices into OneLake. A single PySpark notebook builds the Lakehouse tables, applies correction events, evaluates the sample cases, and renders the dashboard. Fabric Data Factory orchestrates the two activities.

The expanded Fabric run matched the local impact counts. Its dashboard reported Azure Data Factory as the source, 50 historical notices landed, and zero additional updates on replay.

## What the demo shows

1. Fetches the real, historical [openFDA food enforcement record F-0979-2018](https://api.fda.gov/food/enforcement.json?search=recall_number%3A%22F-0979-2018%22&limit=1). A bundled snapshot keeps the demo runnable when the API is unavailable.
2. Generates clearly labelled **synthetic** product, warehouse, shipment, order, and correction data. There are no real customer records.
3. Stores raw data in OneLake and processed tables in a Fabric Lakehouse.
4. Extracts the recalled lot and verifies the exact product, lot, and two-shipment path for each order.
5. Classifies orders as `ACTION_NEEDED`, `NO_KNOWN_RECALL`, or `VERIFY_MANUALLY`.
6. Replays warehouse corrections through a Delta event ledger. Order `O-1005` becomes affected and `O-1006` clears for the demo notice.
7. Evaluates lot extraction and downstream decisions on six hand-labeled historical FDA records. The product-matching experiment compares character TF-IDF plus logistic regression against the original name-similarity baseline, holding out one notice per fold.

**No known recall** means only that the order is not tied to this particular notice in the available demo records. It is not a general food-safety guarantee.

## Run in Microsoft Fabric trial

You do **not** need to write code.

1. In a workspace assigned to Fabric trial capacity, use the existing `RecallGraphLakehouse` or create it. [Microsoft trial guide](https://learn.microsoft.com/en-us/fabric/fundamentals/fabric-trial)
2. From the workspace toolbar, import [`RecallGraph_Fabric_Complete.ipynb`](RecallGraph_Fabric_Complete.ipynb) from this folder. [Microsoft notebook guide](https://learn.microsoft.com/en-us/fabric/data-engineering/how-to-use-notebook)
3. Add `RecallGraphLakehouse`, pin it as the default, and select **Run all**. [Connect a Lakehouse](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-notebook-explore)

The current notebook uses the expanded feed and keeps the original orders and their correction IDs. It adds 1,000 factory-to-warehouse-to-store routes, 10,000 order records, and 100 late scan corrections.

The notebook bundles all code and sample data. Tables use the `rg_final_` prefix. Source snapshots and the dashboard HTML are under `Files/recallgraph_final/`.

### Azure Data Factory ingestion

The [Azure Data Factory template](adf/README.md) lands the primary notice and a 50-record historical sample in OneLake. In the Fabric pipeline, set the Invoke activity to wait for ADF to finish and connect its **On success** path to the notebook. Set the notebook's `REQUIRE_ADF_LANDING` base parameter to Boolean `true` so a missing landing fails the run.

To upgrade an existing Fabric pipeline, select the updated notebook in the existing Notebook activity and retain its Lakehouse and ADF base parameters. After the run, verify both activities succeed, the dashboard reports **Azure Data Factory landing**, the Bronze batch has 50 distinct recall numbers, and the results match the expanded column above.

### Dashboard

See the [verified Fabric dashboard screenshot](docs/recallgraph-dashboard.png) and the [portfolio case study](https://aagamportfolio.vercel.app/#recallgraph).

[![RecallGraph dashboard showing 10,008 Batch Passports and the verified recall impact](docs/recallgraph-dashboard.png)](docs/recallgraph-dashboard.png)

Open the final notebook output for a 25-order preview or download `Files/recallgraph_final/dashboard.html` to search every Batch Passport. The dashboard shows stock at affected warehouses, customer impact, split allocations, and each Batch Passport's shipment trail. Use the scenario toggle to inspect the decisions before and after corrections.

### Incremental refresh

On a fresh Lakehouse, the expanded feed refreshes 10,008 initial orders, 102 after late corrections, then 0 on replay. An existing demo ledger already contains the two original corrections. The event ledger merges by immutable event ID. The current-order table refreshes from the highest version of each order and catches up on retry if the ledger committed before the projection.

To test a later correction, upload a JSON file containing a list like the one below to `Files/recallgraph_final/inbox/`. Use a unique `event_id`, an existing demo order, and a new `version` of 3 or more. A null lot or shipment link requires review. The next run picks up the file and future runs can safely replay it.

```json
[
  {
    "event_id": "C-003",
    "order_id": "O-1005",
    "version": 3,
    "lot_code": "SAFE-81",
    "store_shipment_id": "S-008",
    "reason": "Verified late store receipt"
  }
]
```

For automatic runs, use the imported notebook as a Fabric Notebook activity and schedule its pipeline once the manual run is verified. [Notebook activity](https://learn.microsoft.com/en-us/fabric/data-factory/notebook-activity)

## Architecture

```mermaid
flowchart LR
    A[openFDA Food Enforcement API] --> I[Azure Data Factory copy]
    I --> L[OneLake JSON landing]
    L --> B[Fabric PySpark notebook]
    P[Fabric orchestration pipeline] -.-> I
    P -.-> B
    S[Synthetic retailer records] --> B
    B --> C[Bronze: raw notice and feeds]
    C --> D[Silver: normalized lots and shipments]
    D --> E[Exact lot + shipment trace]
    E --> F[Gold: order status, changes, metrics]
    F --> G[Interactive Fabric notebook dashboard]
```

### Lakehouse tables

| Layer | Tables | Purpose |
| --- | --- | --- |
| Bronze | `rg_final_bronze_notice`, `rg_final_bronze_order_events` | Source record and immutable events |
| Silver | `rg_final_silver_recall_lots`, `rg_final_silver_shipments`, `rg_final_silver_orders` | Normalized identifiers and shipment evidence |
| Gold | `rg_final_gold_batch_passport`, `rg_final_gold_split_allocations`, `rg_final_gold_warehouse_summary` | Order and inventory reporting |
| Gold | `rg_final_gold_notice_evaluation`, `rg_final_gold_notice_impact`, `rg_final_gold_product_match_metrics`, `rg_final_gold_refresh_log` | Validation, model comparison and refresh checks |

The graph is the verified path through shipment and order records. The Gold tables can serve as the data source for a Power BI semantic model. [Create a report from Lakehouse tables](https://learn.microsoft.com/en-us/fabric/data-engineering/tutorial-lakehouse-build-report)

## AI and trial capacity

The notebook uses scikit-learn in the Fabric runtime. The held-out evaluation reports precision, recall, F1 and correct top picks. On these six handpicked notices the baseline ranks 5 of 6 known products first and the learned model ranks 3 of 6 first. The labeled set illustrates evaluation at portfolio scale. The trace uses known synthetic product mappings and verifies lot and shipment lineage independently of the model scores. [Microsoft scikit-learn guide](https://learn.microsoft.com/en-us/fabric/data-science/train-models-scikit-learn)

## Local preview

From this folder, run:

```powershell
python -m unittest -v
python run_local.py --offline --expanded
```

Open `output/expanded/dashboard.html` in a browser. The same command exports `retail_feed.json` with the synthetic products, shipment legs, orders, and corrections that the notebook generates. Run `python run_local.py --offline` to regenerate the original demo at `output/dashboard.html`. The unit tests for the model comparison use scikit-learn. Run `python build_notebook.py` to refresh the bundled Fabric notebook after editing the sources.

## What this project demonstrates

- REST API ingestion with a reproducible fallback
- Bronze/Silver/Gold Lakehouse design
- Data modelling across products, lots, shipments, and orders
- Entity resolution and lot normalization
- Data quality and explicit manual-review states
- Evidence lineage from notice to order
- Late-arriving corrections and before/after comparison
- Idempotent reruns and automated checks
- Business-facing incident dashboard

## Scope and limitations

The primary incident is one historical recall and the benchmark adds five historical cases. All warehouse, inventory and order records are synthetic. The inventory view assumes completed shipments and zero opening stock, then calculates receipts minus dispatches. The correction inbox covers lot and shipment-reference changes to existing demo orders.
