# Architecture

```mermaid
flowchart LR
  Browser["User browser · React and MSAL"]
  GA["GA4 · opted-in completion"]
  subgraph Azure["Microsoft Azure"]
    Site["Azure Blob static website"]
    Entra["Microsoft Entra ID"]
    State["Private Azure Blob · Terraform state"]
  end
  subgraph AWS["AWS · eu-north-1"]
    Gateway["API Gateway HTTP API"]
    Api["FastAPI and Mangum Lambda"]
    Storage["Private S3 · CSVs"]
    Analyzer["Pandas analyzer Lambda"]
    Data["DynamoDB · metadata and results"]
    Secret["Secrets Manager · HMAC key"]
    Logs["CloudWatch Logs and metrics"]
  end
  Actions["GitHub Actions · trusted PR plans and main deployment"]
  Site -->|"Serves public static assets over HTTPS"| Browser
  Browser <-->|"OAuth 2.0 authorization code with PKCE"| Entra
  Browser -->|"Bearer access token over HTTPS"| Gateway
  Gateway --> Api
  Api -->|"OIDC metadata and JWKS over HTTPS"| Entra
  Api --> Data
  Api -->|"Signs one PUT and deletes CSVs"| Storage
  Browser -->|"Signed PUT over HTTPS"| Storage
  Storage -->|"ObjectCreated:Put"| Analyzer
  Analyzer -->|"Reads CSV, writes results"| Data
  Analyzer --> Secret
  Api --> Secret
  Api --> Logs
  Analyzer --> Logs
  Browser -->|"Completion event"| GA
  Actions -->|"OIDC reads or deployment Blob leases"| State
  Actions -->|"OIDC management and site publish"| Site
  Actions -->|"OIDC deployment role"| AWS
```

## Data flow and ownership

1. MSAL signs in against the single Entra tenant and asks for the custom API's delegated scope. FastAPI validates the v2 access token and derives the owner key from `tid:oid`.
2. The API creates a DynamoDB item keyed by owner and a generated UUID, then returns a SigV4 PUT URL. S3 verifies the exact object key, size, `text/csv`, and `If-None-Match: *` within 120 seconds. The browser uploads the file directly and polls the API for status.
3. An S3 event triggers the analyzer. The worker claims a conditional lease, validates and parses the actual bytes, and writes signed results or a readable failure. Repeated events cannot replace a completed result. An expired lease can be reclaimed, and a stale worker cannot finish a newer attempt.
4. FastAPI verifies the HMAC before it serves results. Rename changes the display name. Delete marks the item as deleting, removes the object, and removes the item. A late PUT event for an absent or deleting record removes the orphan and cannot recreate metadata.

## Cross-cloud boundaries

- On the main application path, code downloaded from Azure executes in the **browser**. The browser sends API requests to AWS using an Entra token and uploads the CSV directly to S3.
- The AWS API Lambda makes direct calls to the tenant-specific Entra discovery and JWKS endpoints. Those calls retrieve public signing metadata and keys over HTTPS.
- GitHub Actions uses separate federated planning and deployment identities in each cloud. Trusted PR planning reads both application state blobs. Main deployment locks each application state as it plans or applies. The deployed Azure origin configures AWS CORS. The IAM bootstrap state is private to the operator.
- GA4 receives an optional completion event from the browser. Google supplies analytics only. The dataset, processing, API, storage, and identity services run on AWS and Azure.

See [deployment order](DEPLOYMENT.md) and [security controls](SECURITY.md).
