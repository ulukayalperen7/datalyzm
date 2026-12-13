# Datalyzm

Datalyzm is a CSV analysis workspace for the CSE415 Fundamentals of Cloud Computing term project at Akdeniz University. Users sign in with Microsoft Entra ID, upload a private CSV, and view the row counts, missing values, numeric summaries, and category frequencies calculated by Pandas. They can list, rename, and delete their own datasets.

Azure Blob Storage hosts the React dashboard. AWS API Gateway and Lambda run the API, S3 holds the CSVs, and DynamoDB tracks ownership and processing. An S3 event starts a separate analysis Lambda. The API fetches public Entra signing keys and verifies the signature on each access token. The [architecture diagram](docs/ARCHITECTURE.md) explains the communication paths and trust boundaries.

## Local setup

Install Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js 22.13 or later in the 22 series, and Terraform 1.14. Run these from the repository root in PowerShell.

```powershell
uv sync --locked --group api --group analyzer
uv run ruff check .
uv run pytest -q
npm.cmd ci --prefix frontend
npm.cmd run lint --prefix frontend
npm.cmd run typecheck --prefix frontend
npm.cmd test --prefix frontend
npm.cmd run build --prefix frontend
uv run python scripts/package_lambdas.py

terraform fmt -check -recursive infra
foreach ($stack in 'infra/azure', 'infra/aws', 'infra/bootstrap/aws') {
    terraform "-chdir=$stack" init -backend=false -input=false -lockfile=readonly
    terraform "-chdir=$stack" validate
    terraform "-chdir=$stack" test
}
```

The Python suite uses local AWS test doubles and real RSA test signatures. Frontend tests drive the dashboard with a fake API. Terraform tests use mock providers. These checks need no project cloud credentials.

To run the dashboard against the deployed demo, copy `frontend/.env.example` to `frontend/.env.local`, set `VITE_API_BASE_URL` to the AWS stack's `api_url`, and run `npm.cmd run dev --prefix frontend`. Register `http://localhost:5173/redirect.html` as an Entra SPA redirect URI and enable the exact localhost origin on both API Gateway and S3 with `DATALYZM_ENABLE_LOCALHOST=true` and an application redeploy. A local API process can instead use the project AWS resources with an authorized temporary developer session. Copy `backend/.env.example` to `backend/.env`, fill in the Terraform outputs, and run `uv run --env-file backend/.env uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000`. For this path use `http://localhost:8000` as the API base URL and keep `LOCAL_FRONTEND_ORIGIN=http://localhost:5173`.

Use [retail.csv](samples/retail.csv) for the demonstration.

## Deployment and evidence

The [hosted demo](https://datalyzmweb68a24d37.z16.web.core.windows.net/) uses the [production API](https://cu90csijo8.execute-api.eu-north-1.amazonaws.com/health) and GA4 measurement ID `G-TB0CHVN3F5` for its opt-in completion event. The [status log](docs/STATUS.md#signing-key-and-frontend-on-2026-12-13) records the verified deployment and pending authenticated walkthrough and Realtime evidence.

GitHub runs CI checks on pull requests and real, read-only Azure and AWS Terraform plans for trusted PRs. Relevant reviewed merges deploy automatically through OIDC. The manual workflow remains available for scoped recovery. The operator creates the private state and federated identities first because deployment cannot grant permissions to itself. [CI/CD setup and shutdown](docs/DEPLOYMENT.md#6-pull-request-plans-and-automatic-deployment)

- [Status and required human actions](docs/STATUS.md)
- [Bootstrap, deployment, rollback, and cleanup](docs/DEPLOYMENT.md)
- [Requirement traceability matrix](docs/REQUIREMENTS.md)
- [Security controls](docs/SECURITY.md)
- [Cost model](docs/COSTS.md)
- [10-minute demonstration](docs/DEMO.md)
