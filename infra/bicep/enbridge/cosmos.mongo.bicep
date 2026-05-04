// =============================================================================
// Enbridge Voice POC — Cosmos for MongoDB (Cosmos vCore)
// =============================================================================
//
// POC PERSISTENCE TARGET (Phase 1).
//
// Decision (plan f26189e7 §5.0): the POC reuses ART's existing
// CosmosDBMongoCoreManager so we don't introduce a second SDK / second auth
// path / second TTL story partway through the engagement.  Cosmos vCore has
// NO ARM resource for collections — they are created at app startup by
// `apps/artagent/backend/src/services/enbridge/repositories/_client.py`'s
// ensure_collections_and_indexes().  This file therefore only provisions
// the cluster + database; collections and indexes are app-managed.
//
// Phase-2 migration target is `cosmos.serverless.future.bicep` (NoSQL
// serverless).  See that file for the rationale and the swap surface.
// =============================================================================

@description('Resource name prefix (e.g. enbridge-voice-poc-dev)')
param namePrefix string

@description('Azure region')
param location string = resourceGroup().location

@description('vCore tier (M10 is fine for POC; M25+ for load tests)')
@allowed([
  'Free'
  'M10'
  'M20'
  'M25'
  'M30'
  'M40'
  'M50'
  'M60'
  'M80'
])
param vCoreTier string = 'M10'

@description('Cosmos for MongoDB admin username')
param adminUsername string

@description('Cosmos for MongoDB admin password (use Key Vault reference in CI)')
@secure()
param adminPassword string

@description('Database name (matches AZURE_COSMOS_ENBRIDGE_DB env var)')
param databaseName string = 'enbridge_voice_poc'

// -----------------------------------------------------------------------------
// vCore cluster
// -----------------------------------------------------------------------------

resource cluster 'Microsoft.DocumentDB/mongoClusters@2024-07-01' = {
  name: '${namePrefix}-mongo'
  location: location
  properties: {
    administrator: {
      userName: adminUsername
      password: adminPassword
    }
    serverVersion: '7.0'
    nodeGroupSpecs: [
      {
        kind: 'Shard'
        sku: vCoreTier
        diskSizeGB: 32
        nodeCount: 1
        enableHa: false
      }
    ]
    publicNetworkAccess: 'Enabled'
  }
}

// Allow Azure services (App Service, Container Apps, etc.) to reach the cluster.
// Tighten in production to a VNet integration.
resource fwAzure 'Microsoft.DocumentDB/mongoClusters/firewallRules@2024-07-01' = {
  parent: cluster
  name: 'AllowAllAzureServices'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

// -----------------------------------------------------------------------------
// Outputs (consumed by Container Apps env wiring)
// -----------------------------------------------------------------------------

output clusterName string = cluster.name
output databaseName string = databaseName
output connectionStringTemplate string = 'mongodb+srv://${adminUsername}:<password>@${cluster.name}.global.mongocluster.cosmos.azure.com/?tls=true&authSource=admin&retryWrites=false&maxIdleTimeMS=120000&appName=${namePrefix}'
