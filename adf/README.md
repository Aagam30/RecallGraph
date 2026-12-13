# Azure Data Factory ingestion

The Fabric trial demo runs with a direct openFDA fetch or its bundled fallback. This optional Azure Data Factory deployment lands the same primary notice and a 50-record historical sample as JSON in OneLake. The RecallGraph notebook reads the landed primary notice and saves the sample to `rg_final_bronze_adf_notices`. The 50 records are ingestion data. The six hand-labeled notices remain the validation set.

```text
Fabric Data Factory pipeline
  Invoke Azure Data Factory → ADF Copy (openFDA REST to OneLake JSON)
  On success → RecallGraph notebook → Lakehouse tables and dashboard
```

## Deploy into an existing Azure Data Factory

1. Enable the factory's system-assigned managed identity and grant it Contributor in the Fabric workspace that contains `RecallGraphLakehouse`. Use an Azure integration runtime. [Microsoft Fabric Lakehouse connector](https://learn.microsoft.com/en-us/azure/data-factory/connector-microsoft-fabric-lakehouse#system-assigned-managed-identity-authentication)
2. Deploy [`ingest-openfda.arm.json`](ingest-openfda.arm.json) to the factory's resource group in **incremental** mode. Supply the factory name, Fabric workspace ID, and Lakehouse item ID. This creates linked services, datasets, and the `RecallGraph_IngestOpenFda` pipeline inside the existing factory.
3. Test the `RecallGraph_OneLake` linked service and run `RecallGraph_IngestOpenFda` once. In the Lakehouse, check `Files/recallgraph_final/adf/notice_F-0979-2018.json` and `Files/recallgraph_final/adf/historical_notices.json`.
4. Use the current `RecallGraph_Fabric_Complete.ipynb` code in the Fabric Notebook item. In the Fabric pipeline, add **Invoke pipeline**, select **Azure Data Factory**, and choose `RecallGraph_IngestOpenFda`. Turn on **Wait on completion** and connect **On success** to the Notebook activity. Add the `REQUIRE_ADF_LANDING` base parameter as Boolean `true`. Confirm the child ADF run and Notebook activity both succeed during the first integrated test. [Invoke an ADF pipeline from Fabric](https://learn.microsoft.com/en-us/fabric/data-factory/invoke-pipeline-activity#invoke-pipelines-from-adf-and-synapse)

For an Azure CLI deployment after signing in to the correct subscription, run from the repository root:

```powershell
az deployment group create --resource-group $resourceGroup --mode Incremental `
  --template-file adf/ingest-openfda.arm.json `
  --parameters factoryName=$factoryName lakehouseWorkspaceId=$workspaceId lakehouseId=$lakehouseId
```

In Fabric, check the notice source is `Azure Data Factory landing` and the Bronze batch has 50 distinct notice IDs. The Batch Passport and customer impact still describe the primary recall. The historical batch lands as raw records for later product and lot mapping.

This Azure-side configuration requires an Azure subscription and workspace permission for the factory identity. ADF copy and orchestration usage are metered separately from Fabric. [Azure Data Factory pricing](https://azure.microsoft.com/en-us/pricing/details/data-factory/data-pipeline/)
