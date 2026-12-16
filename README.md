# Datalyzm

Datalyzm is a serverless CSV analysis workspace built for CSE415 Fundamentals of Cloud Computing at Akdeniz University. Users sign in with Microsoft Entra ID, upload a private CSV, and view data completeness, numeric summaries, and category frequencies. Each user can list, open, rename, and delete their own datasets.

The submitted application deployment has been retired. The recorded demo remains available, and the runbook explains how to deploy a fresh environment. [Shutdown record](docs/STATUS.md#shutdown-execution) · [Redeployment](docs/DEPLOYMENT.md#redeploy-after-retirement)

## Demo video

**[Watch the recorded Datalyzm demo on Google Drive](https://drive.google.com/file/d/1zcVrFOaeDyWYvyAhJx0eIYzYAYuocprA/view?usp=drive_link)** (8 min 58 sec)

## Architecture

```mermaid
flowchart LR
    U[User in browser]
    subgraph Azure[Microsoft Azure · North Europe]
        Web[Blob Storage static website]
        Entra[Microsoft Entra ID]
    end
    subgraph AWS[AWS · Stockholm]
        Gate[API Gateway HTTP API]
        Api[FastAPI Lambda]
        Data[(DynamoDB)]
        Files[(Private S3 bucket)]
        Worker[Pandas analyzer Lambda]
        Key[Secrets Manager · HMAC key]
        Logs[CloudWatch]
    end
    GA[Google Analytics 4]
    Web -->|React assets over HTTPS| U
    U <-->|Authorization code with PKCE| Entra
    U <-->|Bearer token, upload URL, status and results| Gate
    Gate <-->|Lambda proxy 2.0| Api
    Api -->|OIDC discovery and public signing keys| Entra
    Api <-->|Owner-scoped metadata and result retrieval| Data
    U -->|Direct presigned PUT| Files
    Api -->|Delete original CSV| Files
    Files -->|"ObjectCreated:Put for datasets/*.csv"| Worker
    Worker -->|Read original CSV| Files
    Worker -->|Persist signed result and status| Data
    Worker -->|Read key to sign results| Key
    Api -->|Read key version to verify results| Key
    Api -.->|Logs and metrics| Logs
    Worker -.->|Logs and metrics| Logs
    U -->|Opt-in completion event| GA
```

```mermaid
flowchart LR
    PR[Trusted pull request] --> Plan[GitHub Actions · checks and read-only plans]
    Main[Reviewed merge to main] --> Deploy[GitHub Actions · validated deployment]
    Plan -->|AWS and Azure OIDC · reads| Infra[AWS application and Azure hosting]
    Deploy -->|AWS and Azure OIDC · approved updates| Infra
    Plan -->|Scoped Entra reads| State[(Private Azure Blob Terraform state)]
    Deploy -->|Scoped Entra reads, leases, and state writes| State
```

| Where | Components and rationale |
| --- | --- |
| Azure | Blob static hosting serves the Vite build without a web server. Entra supplies single-tenant identity for members and invited guests. A separate private Blob account provides versioned Terraform state and deployment locks. |
| AWS | API Gateway and Python Lambda handle requests on demand. S3 stores CSVs and triggers a second Lambda for analysis. DynamoDB on-demand stores owner-scoped records and results. Secrets Manager holds the signing key. CloudWatch records operational logs and metrics. |
| GitHub and Google Analytics | GitHub Actions verifies, plans, packages, and deploys with short-lived OIDC credentials. The frontend sends one opt-in event type to GA4. Application data stays in AWS and Azure. |

The Azure-hosted frontend runs in the browser and calls the AWS API over HTTPS. The API validates the Entra v2 token's RS256 signature, tenant and issuer, API audience, time claims, delegated scope, and authorized SPA. It derives the owner from `tid:oid`. Each upload starts with a DynamoDB record and a 120-second S3 URL bound to the generated object key, file size, CSV media type, and conditional creation. S3 blocks public access, enforces TLS, and encrypts at rest. The analyzer validates the file and signs its result. The API checks the HMAC before returning the analysis. The GA4 event carries no dataset fields, filenames, tokens, emails, or app-supplied user IDs. [Architecture and data flow](docs/ARCHITECTURE.md) · [Security controls](docs/SECURITY.md)

## Build and deploy

**Stack.** React, TypeScript, Vite, MSAL, Python 3.13, FastAPI, Mangum, Pandas, Terraform 1.14, and GitHub Actions.

Install Python 3.13, uv, Node.js 22, and Terraform 1.14. From the repository root on Windows:

```powershell
uv sync --locked --group api --group analyzer
uv run ruff check .
uv run pytest -q
npm.cmd ci --prefix frontend
npm.cmd run lint --prefix frontend
npm.cmd run typecheck --prefix frontend
npm.cmd test --prefix frontend
npm.cmd run build --prefix frontend
terraform fmt -check -recursive infra
```

For a local frontend, copy `frontend/.env.example` to `frontend/.env.local` and run `npm.cmd run dev --prefix frontend`. For a local API, configure `backend/.env` from `backend/.env.example` and run `uv run --env-file backend/.env uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000`. The local API needs an authorized temporary AWS session. For a live API from localhost, register the SPA redirect and add the exact origin to both API and S3 CORS through a separately reviewed configuration change. The supplied [synthetic CSV](samples/retail.csv) requires no real personal data.

1. Bootstrap the Azure resource groups, private state storage, identity federation, and scoped permissions using the runbook. Initialize `infra/bootstrap/aws`, `infra/azure`, and `infra/aws` against their separate private state containers with Entra authentication. Keep the IAM bootstrap container operator-only.
2. Apply the reviewed AWS IAM bootstrap and Azure hosting plans. Register the hosted Entra redirect, use the Azure website origin in the AWS stack, and package Lambda ZIPs for Linux x86_64 with `uv run python scripts/package_lambdas.py`. Review the saved AWS plan before applying.
3. Initialize the HMAC key directly in Secrets Manager with the operator helper and publish the Vite build using the Terraform API URL. Trusted PRs run real read-only plans for both clouds. Relevant reviewed merges to `main` replan, validate exact saved plans before any apply, and publish updated frontend assets. Planning and deployment use separate OIDC identities. README and `docs/` changes skip deployment. Manual recovery remains available. [Deployment runbook](docs/DEPLOYMENT.md)

### Manual configuration

| Owner configuration | Why it is manual |
| --- | --- |
| Cloud accounts, AWS Organizations and shared credits, Azure subscription, and AWS and Azure budget alerts | These are billing and administrative prerequisites outside the application stacks. |
| Azure resource groups, private state account, and three containers | Terraform needs its remote backend before it can manage the application. Versioning, soft delete, and Entra-only access protect the state. |
| Entra SPA and API registrations, delegated API scope and consent, callback URLs, and the non-admin Guest invitation | The tenant owner manages users and app registrations independently of application deployment. |
| AWS GitHub OIDC provider and deployment-role trust, Azure deployment and planning service principals and federation, custom Azure deploy role and scoped RBAC | An operator establishes the trust boundary before Actions runs. The deployment jobs cannot grant themselves these permissions. AWS planning and Lambda roles and their policies are Terraform-managed. |
| GitHub repository variables, `datalyzm-plan` environment restricted to `main`, and `DATALYZM_AUTO_DEPLOY` | The repository owner controls public deployment identifiers, which jobs may federate, and when automatic deployment is enabled. |
| Initial HMAC key and GA4 property, stream, and privacy settings | The key is generated in memory and stored directly in Secrets Manager. Terraform manages only secret metadata. The analytics settings belong to the GA4 property owner. |

## Costs and evidence

| Provider | Gross estimate for one demo month | December portal snapshot on December 13, 2026 |
| --- | ---: | ---: |
| AWS | USD 0.58 | [USD 0.00 estimated bill](docs/evidence/aws-actual-cost.png) |
| Azure | USD 0.10 | [Less than USD 0.01 across both resource groups](docs/evidence/azure-actual-cost.png) |
| Total | **USD 0.68** before credits and tax | Final invoices and out-of-pocket payments unconfirmed |

The owner observed USD 120 in available AWS promotional credits with sharing enabled. Azure is **Pay-As-You-Go**, with no student credits available. The observed spend is within the USD 30 ceiling. The paid Azure subscription means the free-offer-only condition is **partially met**. Both providers have USD 5 monthly budgets. AWS has two alerts and a verified email recipient. Azure alerts on actual cost at USD 1 and USD 5. The AWS management budget's member-account coverage is unconfirmed. The budgets send notifications and spending can continue after an alert. Static hosting, on-demand services, a 2 MiB upload cap, throttling, and seven-day log retention keep costs low. [AWS budget](docs/evidence/aws-budget.png) · [Azure budget](docs/evidence/azure-budget.png) · [Cost assumptions](docs/COSTS.md)

## Verification

On December 13, 2026, the project owner confirmed Entra sign-in, an authenticated upload, automated analysis, six rows, four columns, one missing value, numeric and categorical results, rename, reload persistence, and deletion with an empty S3 bucket afterward. An invited non-admin Guest signed in separately and saw an empty dataset list. Known-ID access across users is covered in automated tests. The owner did not exercise that case live. Lambda and GA4 each recorded the expected demo activity. [Analyzer trigger and metrics](docs/evidence/cloudwatch-analysis.png) · [GA4 custom event](docs/evidence/ga4-custom-event.png)

The recorded engineering checks include 76 Python tests, eight frontend tests, real Terraform plans on AWS and Azure, and automatic deployment after a reviewed merge. The release preserved remote state and passed HTTPS, token rejection, and CORS probes. [PR checks](https://github.com/ulukayalperen7/datalyzm/actions/runs/49122510489) · [Real PR plans](https://github.com/ulukayalperen7/datalyzm/actions/runs/49122616890) · [Automatic deployment](https://github.com/ulukayalperen7/datalyzm/actions/runs/49122810938) · [Instructor requirements and evidence](docs/REQUIREMENTS.md)

## Contribution

**Alperen Ulukaya**, the repository's recorded contributor and project owner, contributed the application, cloud architecture and Terraform, CI/CD, testing, and live demonstration evidence.

## Teardown

Keep the environment available until it is no longer needed for grading or review. Then set `DATALYZM_AUTO_DEPLOY=false`, wait for both deployment workflows to be idle, back up authorized state, and review saved Terraform destroy plans in order for the AWS application, Azure hosting, and AWS IAM bootstrap. Remove manual bootstrap resources after state retention and backups have been confirmed. Check both billing consoles afterward. [Rollback and cleanup runbook](docs/DEPLOYMENT.md#rollback-and-cleanup)
