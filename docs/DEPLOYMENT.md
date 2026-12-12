# Deployment runbook

Use Bash with Terraform 1.14.7, Azure CLI, AWS CLI, GitHub CLI, jq, Python 3.13, uv, and Node.js 22. Work from the repository root. The operator executes these commands after approving the cloud changes.

## 1. Bootstrap Azure state and site access

Sign into Azure as an operator who can create resource groups and Storage resources and manage custom RBAC definitions and assignments in the project scopes. The operator can register Microsoft.Storage if the subscription has never used it. Replace both storage account name placeholders first. The site account must start with `datalyzmweb` and have 3–13 additional lowercase letters or digits.

~~~bash
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Keeps Azure resource IDs intact in Git Bash on Windows.
az login --tenant 5028863c-4ab2-4b1e-a0a0-f97fc4963c82
az account set --subscription 68a24d37-0e0c-4f9c-883d-7d512a69fbd1
az provider register --namespace Microsoft.Storage --wait

sub=68a24d37-0e0c-4f9c-883d-7d512a69fbd1
state_rg=datalyzm-demo-state-rg
web_rg=datalyzm-demo-web-rg
state_account='REPLACE_WITH_AVAILABLE_STATE_NAME'
site_account='REPLACE_WITH_AVAILABLE_WEB_NAME'
state_scope="/subscriptions/$sub/resourceGroups/$state_rg"
web_scope="/subscriptions/$sub/resourceGroups/$web_rg"
deploy_oid=$(az ad sp show --id 54db8307-77c2-4fc1-8991-e8b780bfc532 --query id -o tsv)
operator_oid=$(az ad signed-in-user show --query id -o tsv)

test "$(az storage account check-name --name "$state_account" --query nameAvailable -o tsv)" = true
test "$(az storage account check-name --name "$site_account" --query nameAvailable -o tsv)" = true
test "$state_account" != "$site_account"
az group create --name "$state_rg" --location northeurope --tags Project=Datalyzm Environment=demo
az group create --name "$web_rg" --location northeurope --tags Project=Datalyzm Environment=demo
az storage account create -g "$state_rg" -n "$state_account" -l northeurope \
  --sku Standard_LRS --kind StorageV2 --access-tier Hot --min-tls-version TLS1_2 \
  --https-only true --allow-blob-public-access false --allow-shared-key-access false \
  --tags Project=Datalyzm Environment=demo
az storage account blob-service-properties update -g "$state_rg" -n "$state_account" \
  --enable-versioning true --enable-delete-retention true --delete-retention-days 7 \
  --enable-container-delete-retention true --container-delete-retention-days 7

for state_container in tfstate-azure tfstate-aws tfstate-bootstrap; do
  az storage container-rm create --name "$state_container" --storage-account "$state_account" \
    -g "$state_rg" --public-access off -o none
  container_scope="$state_scope/providers/Microsoft.Storage/storageAccounts/$state_account/blobServices/default/containers/$state_container"
  az role assignment create --assignee-object-id "$operator_oid" --assignee-principal-type User \
    --role 'Storage Blob Data Contributor' --scope "$container_scope" -o none
  if [[ "$state_container" != tfstate-bootstrap ]]; then
    az role assignment create --assignee-object-id "$deploy_oid" --assignee-principal-type ServicePrincipal \
      --role 'Storage Blob Data Contributor' --scope "$container_scope" -o none
  fi
done

role_json=$(jq -n --arg scope "$web_scope" '{
  Name: "Datalyzm Demo Static Site Manager",
  Description: "Manage storage account and static website configuration in the demo web group",
  Actions: [
    "Microsoft.Resources/subscriptions/resourceGroups/read",
    "Microsoft.Storage/storageAccounts/read",
    "Microsoft.Storage/storageAccounts/write",
    "Microsoft.Storage/storageAccounts/delete",
    "Microsoft.Storage/storageAccounts/blobServices/read",
    "Microsoft.Storage/storageAccounts/blobServices/write"
  ],
  NotActions: [], DataActions: [], NotDataActions: [], AssignableScopes: [$scope]
}')
az role definition create --role-definition "$role_json" -o none
az role assignment create --assignee-object-id "$deploy_oid" --assignee-principal-type ServicePrincipal \
  --role 'Datalyzm Demo Static Site Manager' --scope "$web_scope" -o none
az role assignment create --assignee-object-id "$deploy_oid" --assignee-principal-type ServicePrincipal \
  --role 'Storage Blob Data Contributor' --scope "$web_scope" -o none
~~~

The site data role covers the `$web` container created later. The state endpoint is reachable by hosted runners and requires Entra data-plane RBAC. Allow time for role assignments to propagate. [Azure Blob backend authentication and locking](https://developer.hashicorp.com/terraform/language/backend/azurerm) · [Azure custom roles](https://learn.microsoft.com/en-us/azure/role-based-access-control/custom-roles)

## 2. Bootstrap AWS IAM as an operator

Use a temporary AWS session for the Hello World member account, for example an existing IAM Identity Center profile. The operator needs IAM actions to create and tag the two named Lambda runtime roles, read and write their inline policies, and attach the named inline project policy to `datalyzm-github-deploy`. Review [the exact policy definitions](../infra/bootstrap/aws/main.tf). Keep the existing federation and deployment role trust in place.

~~~bash
export AWS_PROFILE='REPLACE_WITH_AUTHENTICATED_OPERATOR_PROFILE'
export AWS_REGION=eu-north-1
aws sso login --profile "$AWS_PROFILE"   # When this is an IAM Identity Center profile
test "$(aws sts get-caller-identity --query Account --output text)" = 040832393314
aws lambda get-account-settings --region eu-north-1 --query AccountLimit
mkdir -p build

terraform -chdir=infra/bootstrap/aws init -reconfigure -input=false -lockfile=readonly \
  -backend-config="storage_account_name=$state_account" \
  -backend-config="container_name=tfstate-bootstrap" -backend-config="key=demo.tfstate"
terraform -chdir=infra/bootstrap/aws plan -lock-timeout=2m -out=../../../build/datalyzm-iam.tfplan
terraform -chdir=infra/bootstrap/aws apply -lock-timeout=2m ../../../build/datalyzm-iam.tfplan
~~~

The Terraform provider restricts the AWS account. GitHub can pass only the two project runtime roles to Lambda. The IAM bootstrap keeps permission and trust edits with the operator. Confirm the member account is dedicated to this project before attaching the policy. The first deployment needs regional API Gateway child-resource paths because AWS assigns the HTTP API ID at creation and HTTP API routes and integrations cannot be tagged directly. Terraform supplies tags during API and stage creation. The deploy role can read tags through the tags endpoint. If AWS reports an activation or service denial, save the exact service, region, error code, and message. [AWS API Gateway tagging](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-tagging-supported-resources.html)

## 3. Configure GitHub and deploy Azure

Keep the existing repository variables `AWS_ROLE_ARN`, `AZURE_CLIENT_ID`, and `AZURE_TENANT_ID`. Add the following through Settings → Secrets and variables → Actions → Variables, or with GitHub CLI after approval.

~~~bash
repo=ulukayalperen7/datalyzm
gh variable set AZURE_SUBSCRIPTION_ID -R "$repo" -b 68a24d37-0e0c-4f9c-883d-7d512a69fbd1
gh variable set AZURE_STATE_ACCOUNT -R "$repo" -b "$state_account"
gh variable set AZURE_SITE_ACCOUNT -R "$repo" -b "$site_account"
gh variable set ENTRA_API_CLIENT_ID -R "$repo" -b 7794f600-f0e8-4025-93af-25f8f3325dff
gh variable set ENTRA_WEB_CLIENT_ID -R "$repo" -b c165a626-1212-4150-afa2-d990f4dd2fcf
~~~

Once the reviewed changes are merged into `main`, run **Deploy Datalyzm demo** on `main` with target `azure` and apply unchecked. Review the plan, then rerun that target with apply checked. The summary reports the exact `redirect.html` address. The Azure root enables static hosting using the Blob Services ARM API and reads its public HTTPS endpoint. [Azure Blob Services ARM API](https://learn.microsoft.com/en-us/rest/api/storagerp/blob-services/set-service-properties?view=rest-storagerp-2026-04-01)

## 4. Confirm Entra configuration and enable GA4

1. In **Datalyzm-API** → Manifest, set `api.requestedAccessTokenVersion` to `2` if needed. Under **Expose an API**, confirm the existing `api://7794f600-f0e8-4025-93af-25f8f3325dff/access_as_user` delegated scope is enabled. [Entra application manifest](https://learn.microsoft.com/en-us/entra/identity-platform/reference-microsoft-graph-app-manifest)
2. In **Datalyzm-Web** → Authentication → Single-page application, add the exact hosted `https://<output-host>/redirect.html` plus `https://<output-host>/` for sign-out. For local use, add `http://localhost:5173/redirect.html` and `http://localhost:5173/`. Keep the SPA registration single-tenant. Under **API permissions**, confirm delegated access to Datalyzm-API. Grant consent only as required by tenant policy. [MSAL redirect bridge](https://learn.microsoft.com/en-us/entra/msal/javascript/browser/redirect-bridge)
3. In GA4, open the Web data stream with Measurement ID `G-TB0CHVN3F5`. Confirm the deployed HTTPS site is configured for the stream and disable **Enhanced measurement** and Google signals for the demo. The deployment workflow already supplies this public ID. Set the optional GitHub repository variable `GA_DEBUG=true` for the DebugView run. For local builds, clear `VITE_GA_MEASUREMENT_ID` to disable analytics.

## 5. Plan and deploy the application

Run the workflow with target `application` and apply unchecked. It reads the Azure origin, builds the Lambda Linux archives, and plans AWS with that exact origin. Review the plan and rerun with apply checked. The workflow checks `/health` and an unauthenticated `401`, publishes immutable Vite assets first, then updates `redirect.html` and `index.html`.

Seed the Secrets Manager value before the first upload. Use a short-lived operator session with `secretsmanager:DescribeSecret` and `secretsmanager:PutSecretValue` scoped to the Terraform output ARN. The helper refuses an existing version and keeps key material in process memory and Secrets Manager.

~~~bash
# Copy the analysis_secret_arn output from the AWS apply.
analysis_secret_arn='REPLACE_WITH_EXACT_TERRAFORM_OUTPUT_ARN'
uv sync --locked --group api --group analyzer
uv run python scripts/seed_analysis_key.py --secret-arn "$analysis_secret_arn" --profile "$AWS_PROFILE"
~~~

Run the [demo checklist](DEMO.md), including the actual browser S3 PUT, wrong-size PUT rejection in a disposable upload, completed analysis, a second user's `404`, and a GA4 DebugView event. Capture request status and CORS headers with Bearer headers and signed query parameters redacted.

## Rollback and cleanup

- To roll back application code, revert the reviewed application change on `main` and redeploy target `application`. Rebuild with that commit's lockfiles and recheck `/health` and the sample. Apply an Azure rollback separately if the hosting configuration changed. Review each plan for resource replacement before applying.
- To retire the demo, back up authorized data and state, stop new uploads, and delete datasets through the UI. Inspect and empty only the project bucket if it still contains approved-to-delete objects. With human credentials, initialize each root against the same state and variables. Run `terraform plan -destroy -out=<private-plan>` and review and apply it in order: AWS application, Azure hosting, AWS IAM bootstrap. Package the last applicable commit first so the AWS root can evaluate its archive hashes. Secrets Manager schedules deletion with a seven-day recovery window.
- Remove the demo redirect URIs, dedicated Azure role assignments, and custom role after shutdown. Remove the two demo resource groups when the state backup and retention window are approved. Preserve the pre-existing AWS OIDC trust, Azure federated credential, app registrations, and budgets.
