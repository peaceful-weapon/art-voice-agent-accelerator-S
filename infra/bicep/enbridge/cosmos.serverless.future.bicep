// =============================================================================
// Enbridge Voice POC — Cosmos NoSQL Serverless (PHASE-2 TARGET, NOT WIRED)
// =============================================================================
//
// THIS FILE IS NOT REFERENCED BY THE POC DEPLOYMENT.  It exists as the
// documented Phase-2 migration target per plan f26189e7 §5.0:
//
//   "POC ships on Cosmos for MongoDB (reuse ART's existing
//    CosmosDBMongoCoreManager); serverless NoSQL is the documented
//    Phase-2 migration target."
//
// Why serverless eventually:
//   - No always-on RU floor; better fit for spiky / per-call workloads.
//   - True per-second consumption billing (vs. vCore's hourly node SKU).
//   - First-class TTL via container-level setting (no manual index).
//   - First-class hierarchical partition keys for tenant isolation.
//
// What the swap looks like (cheap because of repo abstraction):
//   1. Replace `CosmosDBMongoCoreManager` calls in
//      apps/artagent/backend/src/services/enbridge/repositories/_client.py
//      with the NoSQL `azure-cosmos` SDK.
//   2. Drop ensure_collections_and_indexes() — TTL + indexes are
//      provisioned declaratively here.
//   3. Update env vars: AZURE_COSMOS_ACCOUNT_ENDPOINT instead of
//      AZURE_COSMOS_CONNECTION_STRING.
// =============================================================================

@description('Resource name prefix (e.g. enbridge-voice-poc-prod)')
param namePrefix string

@description('Azure region')
param location string = resourceGroup().location

@description('Database name')
param databaseName string = 'enbridge_voice'

// -----------------------------------------------------------------------------
// Account (serverless capability)
// -----------------------------------------------------------------------------

resource account 'Microsoft.DocumentDB/databaseAccounts@2024-08-15' = {
  name: '${namePrefix}-cosmos'
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    capabilities: [
      {
        name: 'EnableServerless'
      }
    ]
    consistencyPolicy: {
      defaultConsistencyLevel: 'Session'
    }
    locations: [
      {
        locationName: location
        failoverPriority: 0
      }
    ]
    publicNetworkAccess: 'Enabled'
  }
}

// -----------------------------------------------------------------------------
// Database
// -----------------------------------------------------------------------------

resource db 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2024-08-15' = {
  parent: account
  name: databaseName
  properties: {
    resource: {
      id: databaseName
    }
  }
}

// -----------------------------------------------------------------------------
// Containers — declared with TTL + indexes declaratively (vs. vCore's
// app-managed indexes).  Partition keys mirror the POC repo lookups.
// -----------------------------------------------------------------------------

resource conversations 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-08-15' = {
  parent: db
  name: 'conversations'
  properties: {
    resource: {
      id: 'conversations'
      partitionKey: {
        paths: [
          '/conversation_id'
        ]
        kind: 'Hash'
      }
      defaultTtl: 2592000  // 30 days
      indexingPolicy: {
        indexingMode: 'consistent'
        includedPaths: [
          {
            path: '/*'
          }
        ]
        excludedPaths: [
          {
            path: '/_etag/?'
          }
        ]
      }
    }
  }
}

resource staging 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-08-15' = {
  parent: db
  name: 'staging_documents'
  properties: {
    resource: {
      id: 'staging_documents'
      partitionKey: {
        paths: [
          '/bp_id'
        ]
        kind: 'Hash'
      }
      uniqueKeyPolicy: {
        uniqueKeys: [
          {
            paths: [
              '/step_id'
            ]
          }
        ]
      }
    }
  }
}

resource auditEvents 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-08-15' = {
  parent: db
  name: 'audit_events'
  properties: {
    resource: {
      id: 'audit_events'
      partitionKey: {
        paths: [
          '/conversation_id'
        ]
        kind: 'Hash'
      }
      defaultTtl: 7776000  // 90 days
      uniqueKeyPolicy: {
        uniqueKeys: [
          {
            paths: [
              '/conversation_id'
              '/seq'
            ]
          }
        ]
      }
    }
  }
}

output accountEndpoint string = account.properties.documentEndpoint
output databaseName string = databaseName
