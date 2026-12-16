# Deployment runbook

Use Bash with Terraform 1.14.7, Azure CLI, AWS CLI, GitHub CLI, Python 3.13, uv, and Node.js 22. Work from the repository root. When using the workspace CLIs, keep the Azure configuration directory from sign-in and use the local executables if they are outside PATH. The operator executes these commands after approving the cloud changes.

## 0. Verify operator access and billing

Use interactive Entra sign-in and a temporary AWS operator session from IAM Identity Center or AWS CLI v2 console sign-in. Verify the targets before proceeding. A completed sign-in is required for these read-only checks.

For the workspace copies of the CLIs on Windows, run this from the repository root. Complete the account and MFA prompts yourself. In the AWS access portal select the Hello World member account `040832393314` and its existing operator permission set.

~~~powershell
$azCli = '.\.tools\azure-cli-2.94.1\bin\az.cmd'
$awsCli = '.\.tools\aws-cli-v2\Programs\Amazon\AWSCLIV2\aws.exe'
$env:AZURE_CONFIG_DIR = Join-Path (Resolve-Path -LiteralPath .tools).Path 'azure-operator'
& $azCli login --tenant 5028863c-4ab2-4b1e-a0a0-f97fc4963c82 --use-device-code
& $awsCli configure sso --profile datalyzm-operator
~~~

If the SSO profile already exists, use `& $awsCli sso login --profile datalyzm-operator`. If the existing AWS operator uses console sign-in rather than IAM Identity Center, use `& $awsCli login --profile datalyzm-operator --region us-east-1` with an eligible existing identity. The latter login region is for sign-in. The AWS service probes and deployment still target Stockholm. [AWS CLI console sign-in](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) · [Azure CLI interactive sign-in](https://learn.microsoft.com/en-us/cli/azure/authenticate-azure-cli-interactively)

~~~bash
set -euo pipefail
azure_tenant=5028863c-4ab2-4b1e-a0a0-f97fc4963c82
azure_subscription=68a24d37-0e0c-4f9c-883d-7d512a69fbd1
export AWS_PROFILE=datalyzm-operator
export AWS_REGION=eu-north-1

az account show --subscription "$azure_subscription" --query '{subscription:id,tenant:tenantId,state:state}' -o json
test "$(az account show --subscription "$azure_subscription" --query tenantId -o tsv)" = "$azure_tenant"
test "$(az account show --subscription "$azure_subscription" --query state -o tsv)" = Enabled
test "$(aws sts get-caller-identity --query Account --output text)" = 040832393314
~~~

After both identity checks pass, verify Storage provider registration and proposed names. Run the AWS probes in Stockholm. Each successful probe verifies read access to that service. A permission denial establishes the need to check the operator policy or organization SCP. Record an explicit activation error if AWS returns one.

On resume, the storage name check may report the provisioned state name as unavailable. Inspect it with the resource and configuration checks in boundary A.

AWS probe permissions are `lambda:GetAccountSettings`, `apigateway:GET` on the regional API collection, `dynamodb:ListTables`, `s3:ListAllMyBuckets`, `secretsmanager:ListSecrets`, `logs:DescribeLogGroups`, and `iam:GetRole` on `datalyzm-github-deploy`. Azure name and registration checks use subscription read access and the Microsoft.Storage name availability operation.

~~~bash
az provider show --namespace Microsoft.Storage --subscription "$azure_subscription" \
  --query registrationState -o tsv
az storage account check-name --name datalyzmst68a24d37 --subscription "$azure_subscription" \
  --query nameAvailable -o tsv
az storage account check-name --name datalyzmweb68a24d37 --subscription "$azure_subscription" \
  --query nameAvailable -o tsv

aws lambda get-account-settings --region eu-north-1 --query AccountLimit
aws apigatewayv2 get-apis --region eu-north-1 --max-items 1 --query 'length(Items)'
aws dynamodb list-tables --region eu-north-1 --max-items 1 --query 'length(TableNames)'
aws s3api list-buckets --region eu-north-1 --bucket-region eu-north-1 --max-buckets 1 \
  --no-paginate --query 'length(Buckets)'
aws secretsmanager list-secrets --region eu-north-1 --max-items 1 --query 'length(SecretList)'
aws logs describe-log-groups --region eu-north-1 --log-group-name-prefix '/aws/lambda/datalyzm-demo-' \
  --max-items 1 --query 'length(logGroups)'
aws iam get-role --role-name datalyzm-github-deploy --query Role.Arn --output text
~~~

In **AWS Billing → Credits**, check the balance, expiry, eligible services, and whether the credit is owned by the member account or shared from the payer. Record eligibility for API Gateway, Lambda, DynamoDB, S3, Secrets Manager, and CloudWatch, plus transfer if the credit covers it. In **Billing and Cost Management → Budgets**, open the $5 budget and inspect the email recipients for the $1 and $5 alerts. If a direct email recipient is **Pending**, the recipient opens the verification link while signed into the AWS account that owns the budget. Resend from the budget detail page if necessary. If the budget uses SNS, confirm the SNS email subscription instead. [AWS credit application and sharing](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/useconsolidatedbilling-credits.html) · [Budget email verification](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-email-recipients.html)

## 1. Bootstrap Azure state and site access

**Approval boundary A.** Create `datalyzm-demo-state-rg`, `datalyzm-demo-web-rg`, and the private Standard LRS state account and three private containers in North Europe. Register Microsoft.Storage only if the provider read check shows registration is needed and the registration was approved. Confirm the proposed storage names are available. The site account name must start with `datalyzmweb` and have 3–13 additional lowercase letters or digits. The site storage account is provisioned later by the Azure application plan.

The operator needs resource-group read and write on the target subscription for initial group creation. State account, blob service, and container read and write can be scoped to the state group after it exists. Storage provider registration requires `Microsoft.Storage/register/action` if registration is needed. The state-only estimate is below **$0.01 gross per month** at 0.05 GB stored, 1,000 reads, and 1,000 writes including retained versions. Group and RBAC operations add no workload charges. The [demo cost model](COSTS.md) estimates about $0.68 gross for the complete demo month.

~~~bash
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Keeps Azure resource IDs intact in Git Bash on Windows.
sub=68a24d37-0e0c-4f9c-883d-7d512a69fbd1
test "$(az account show --subscription "$sub" --query tenantId -o tsv)" = 5028863c-4ab2-4b1e-a0a0-f97fc4963c82
test "$(az account show --subscription "$sub" --query state -o tsv)" = Enabled
az account set --subscription "$sub"
region=northeurope
test "$(az rest --method get --subscription "$sub" \
  --url "https://management.azure.com/subscriptions/$sub/locations?api-version=2022-12-01" \
  --query "value[?name=='$region'].name | [0]" -o tsv)" = "$region"
# Run the next command separately only if registration is needed and approved.
# az provider register --namespace Microsoft.Storage --subscription "$sub" --wait
test "$(az provider show --namespace Microsoft.Storage --query registrationState -o tsv)" = Registered
state_rg=datalyzm-demo-state-rg
web_rg=datalyzm-demo-web-rg
state_account=datalyzmst68a24d37
site_account=datalyzmweb68a24d37
state_scope="/subscriptions/$sub/resourceGroups/$state_rg"
web_scope="/subscriptions/$sub/resourceGroups/$web_rg"

test "$state_account" != "$site_account"
for group in "$state_rg" "$web_rg"; do
  if [[ "$(az group exists --name "$group" -o tsv)" == false ]]; then
    az group create --name "$group" --location "$region" --tags Project=Datalyzm Environment=demo
  fi
  test "$(az group show --name "$group" \
    --query "location=='$region' && properties.provisioningState=='Succeeded' && tags.Project=='Datalyzm' && tags.Environment=='demo'" \
    -o tsv)" = true
done

existing_account=$(az storage account list --resource-group "$state_rg" \
  --query "[?name=='$state_account'].name | [0]" -o tsv)
if [[ -z "$existing_account" ]]; then
  test "$(az storage account check-name --name "$state_account" --query nameAvailable -o tsv)" = true
  az storage account create -g "$state_rg" -n "$state_account" -l "$region" \
    --sku Standard_LRS --kind StorageV2 --access-tier Hot --min-tls-version TLS1_2 \
    --https-only true --allow-blob-public-access false --allow-shared-key-access false \
    --tags Project=Datalyzm Environment=demo
fi
test "$(az storage account show -g "$state_rg" -n "$state_account" --query \
  "location=='$region' && provisioningState=='Succeeded' && sku.name=='Standard_LRS' && kind=='StorageV2' && accessTier=='Hot' && enableHttpsTrafficOnly==\`true\` && minimumTlsVersion=='TLS1_2' && allowSharedKeyAccess==\`false\` && allowBlobPublicAccess==\`false\` && tags.Project=='Datalyzm' && tags.Environment=='demo'" \
  -o tsv)" = true

blob_query='isVersioningEnabled==`true` && deleteRetentionPolicy.enabled==`true` && deleteRetentionPolicy.days==`7` && containerDeleteRetentionPolicy.enabled==`true` && containerDeleteRetentionPolicy.days==`7`'
blob_settings=$(az storage account blob-service-properties show -g "$state_rg" -n "$state_account" \
  --query "$blob_query" -o tsv)
if [[ "$blob_settings" != true ]]; then
  az storage account blob-service-properties update -g "$state_rg" -n "$state_account" \
    --enable-versioning true --enable-delete-retention true --delete-retention-days 7 \
    --enable-container-delete-retention true --container-delete-retention-days 7
  test "$(az storage account blob-service-properties show -g "$state_rg" -n "$state_account" \
    --query "$blob_query" -o tsv)" = true
fi

existing_containers=$(az storage container-rm list --storage-account "$state_account" \
  -g "$state_rg" --query '[].name' -o tsv)
while IFS= read -r found; do
  case "$found" in
    ''|tfstate-azure|tfstate-aws|tfstate-bootstrap) ;;
    *) printf 'Unexpected existing container %s\n' "$found" >&2; exit 1 ;;
  esac
done <<< "$existing_containers"
for state_container in tfstate-azure tfstate-aws tfstate-bootstrap; do
  if ! grep -Fxq "$state_container" <<< "$existing_containers"; then
    az storage container-rm create --name "$state_container" --storage-account "$state_account" \
      -g "$state_rg" --public-access off -o none
  fi
  test "$(az storage container-rm show --name "$state_container" --storage-account "$state_account" \
    -g "$state_rg" --query "publicAccess==\`null\` || publicAccess=='None' || publicAccess=='Off'" \
    -o tsv)" = true
done
~~~

Probe Blob access with `az storage blob list --account-name "$state_account" --container-name "$state_container" --auth-mode login --num-results 1` for each container. A denial requires inspecting the effective Blob DataActions and awaiting the separate RBAC approval. Keep shared keys and anonymous access disabled.

On 2026-12-13, all boundary A resources and approved settings were verified through ARM. A partial run was resumed by inspecting both groups, the account, and its retention settings before creating the missing containers. The operator's initial Entra Blob list probes were denied on all three containers. Boundary B resolved this denial. [Verified status](STATUS.md#azure-boundary-a-on-2026-12-13)

**Approval boundary B.** Assign Storage Blob Data Contributor on all three state containers to the signed-in operator. Assign that role on `tfstate-azure`, `tfstate-aws`, and `datalyzm-demo-web-rg` to the existing deployment service principal with object ID `38a63cbc-758e-4750-8e65-8c6358a8d538`. Assign the custom Datalyzm Demo Static Site Manager role to the same service principal at `datalyzm-demo-web-rg`. The operator needs `Microsoft.Authorization/roleDefinitions/read` and `write` at the web group to create the custom role, `Microsoft.Authorization/roleAssignments/read` and `write` within the target scopes, and directory read access to resolve the two principals. Keep the IAM bootstrap container operator-only.

~~~bash
deploy_oid=$(az ad sp show --id 54db8307-77c2-4fc1-8991-e8b780bfc532 --query id -o tsv)
operator_oid=$(az ad signed-in-user show --query id -o tsv)
test -n "$deploy_oid"
test -n "$operator_oid"

for state_container in tfstate-azure tfstate-aws tfstate-bootstrap; do
  container_scope="$state_scope/providers/Microsoft.Storage/storageAccounts/$state_account/blobServices/default/containers/$state_container"
  az role assignment create --assignee-object-id "$operator_oid" --assignee-principal-type User \
    --role 'Storage Blob Data Contributor' --scope "$container_scope" -o none
  if [[ "$state_container" != tfstate-bootstrap ]]; then
    az role assignment create --assignee-object-id "$deploy_oid" --assignee-principal-type ServicePrincipal \
      --role 'Storage Blob Data Contributor' --scope "$container_scope" -o none
  fi
done

role_json=$(cat <<EOF
{
  "Name": "Datalyzm Demo Static Site Manager",
  "Description": "Manage storage account and static website configuration in the demo web group",
  "Actions": [
    "Microsoft.Resources/subscriptions/resourceGroups/read",
    "Microsoft.Storage/storageAccounts/read",
    "Microsoft.Storage/storageAccounts/write",
    "Microsoft.Storage/storageAccounts/delete",
    "Microsoft.Storage/storageAccounts/blobServices/read",
    "Microsoft.Storage/storageAccounts/blobServices/write"
  ],
  "NotActions": [],
  "DataActions": [],
  "NotDataActions": [],
  "AssignableScopes": ["$web_scope"]
}
EOF
)
az role definition create --role-definition "$role_json" -o none
az role assignment create --assignee-object-id "$deploy_oid" --assignee-principal-type ServicePrincipal \
  --role 'Datalyzm Demo Static Site Manager' --scope "$web_scope" -o none
az role assignment create --assignee-object-id "$deploy_oid" --assignee-principal-type ServicePrincipal \
  --role 'Storage Blob Data Contributor' --scope "$web_scope" -o none
~~~

The site data role covers the `$web` container created later. The state endpoint is reachable by hosted runners and requires Entra data-plane RBAC. Boundary B read-back confirmed all seven assignments and the custom role. The operator's Entra listings and effective Blob read, write, and delete permissions were verified on all three containers. To repeat the listing without revealing state, use `--auth-mode login --prefix demo.tfstate --num-results 1 --output none`. Allow time for role assignments to propagate. Verify Terraform lease locking during the separately approved bootstrap run. [Azure Blob backend authentication and locking](https://developer.hashicorp.com/terraform/language/backend/azurerm) · [Azure custom roles](https://learn.microsoft.com/en-us/azure/role-based-access-control/custom-roles)

## 2. Bootstrap AWS IAM as an operator

**Approval boundary C.** Completed on 2026-12-13. Use a temporary operator session for the Hello World member account `040832393314` for future approved changes. Scope role creation, tagging, and policy writes to `datalyzm-demo-api-execution` and `datalyzm-demo-analyzer-execution`. Scope the deployment inline policy write to the existing `datalyzm-github-deploy` role. The operator needs `iam:CreateRole` and `iam:TagRole` on the runtime roles, and `iam:GetRole`, inline-policy reads, and `iam:PutRolePolicy` on the three named roles. Review the generated plan before authorizing apply, and preserve the existing OIDC trust. [Exact IAM policy definitions](../infra/bootstrap/aws/main.tf) · [IAM pricing](https://aws.amazon.com/iam/faqs/)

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
~~~

The Terraform provider restricts the AWS account. The IAM bootstrap keeps permission and trust edits with the operator. On 2026-12-13, STS verified the temporary `datalyzm-operator` session in `040832393314`. The live `datalyzm-github-deploy` trust allowed only the account's GitHub OIDC provider with audience `sts.amazonaws.com` and subject `repo:ulukayalperen7@163351170/datalyzm@1494122667:ref:refs/heads/main`.

Review the IAM plan against five intended additions. The two new execution roles trust only `lambda.amazonaws.com`. Each gets its own `project-runtime` inline policy. The API role writes and deletes project dataset objects and manages records in the project DynamoDB table. The analyzer reads and deletes project dataset objects and reads and updates records in that table. Both can read the project analysis secret and write their own Lambda logs. The fifth addition is `datalyzm-demo-resources` on the existing `datalyzm-github-deploy` role. It authorizes project resource management and `iam:PassRole` on the two exact execution-role ARNs, with `iam:PassedToService = lambda.amazonaws.com`. Changing project Lambda code can exercise those roles' runtime permissions. [AWS PassRole conditions](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html)

| Wildcard in the configuration | Scope and reason |
| --- | --- |
| S3 `datasets/*` and `s3:GetBucket*` | The object prefix covers generated dataset keys in one bucket. The action family covers bucket configuration reads for that exact bucket during Terraform refresh. |
| Secrets Manager `-??????` | Matches the generated six-character suffix after the exact project secret name in the target account and region. |
| CloudWatch Logs stream and ARN suffixes, and `DescribeLogGroups` on `*` | Stream names are generated under the two project log groups. The list operation can see regional log-group metadata and is constrained to Stockholm. |
| API Gateway child and encoded tag suffixes | The deployed policy pins the API, child collections, and encoded tag paths to `cu90csijo8`. The suffix wildcards match child IDs or stage names within that API. Encoded tag writes require all three project tags and the restricted tag-key set. |

AWS assigns the API ID at creation. `deployed_api_id` defaults to the live demo ID in `infra/bootstrap/aws`; this removes the regional creation grant. For an approved first deployment in a separate environment, choose `deployed_api_id = null` in the operator's Terraform inputs, review the temporary policy, and reapply the operator IAM plan with the new ID as soon as it is known. Until then, the wildcard exposes child operations on other HTTP and WebSocket APIs in that region. In a shared account, review dedicated API creation and import so the child paths can start with the exact ID. [API Gateway V2 actions and resource types](https://docs.aws.amazon.com/service-authorization/latest/reference/list_apigatewayv2.html) · [API Gateway tag support](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-tagging-supported-resources.html)

The approved plan's checksum matched before apply. Terraform reported five additions, zero changes, and zero deletions. Live IAM returned both Lambda execution roles with their planned trust and inline policies, the planned deployment inline policy, and the same GitHub OIDC trust as before apply. Read-back confirmed only the two exact Lambda role ARNs can be passed, with `iam:PassedToService = lambda.amazonaws.com`. Terraform state listed the five expected IAM addresses, and an Entra-authenticated blob read confirmed `unlocked` on `tfstate-bootstrap/demo.tfstate`. Keep saved binary plans private in the ignored `build/` directory. Keep the existing federated trust outside Terraform. Review any plan with trust replacement, unrelated resources, or deletions separately.

For future changes, use the authenticated operator session and a fresh, separately approved saved plan. If AWS rejects a write, record the service, region, error code, and message. The following command was used for boundary C.

~~~bash
terraform -chdir=infra/bootstrap/aws apply -lock-timeout=2m ../../../build/datalyzm-iam.tfplan
~~~

## 3. Configure GitHub and deploy Azure

Keep the existing repository variables `AWS_ROLE_ARN`, `AZURE_CLIENT_ID`, and `AZURE_TENANT_ID`. Add the following through Settings → Secrets and variables → Actions → Variables, or with GitHub CLI after approval.

~~~bash
repo=ulukayalperen7/datalyzm
gh variable set AZURE_SUBSCRIPTION_ID -R "$repo" -b 68a24d37-0e0c-4f9c-883d-7d512a69fbd1
gh variable set AZURE_STATE_ACCOUNT -R "$repo" -b datalyzmst68a24d37
gh variable set AZURE_SITE_ACCOUNT -R "$repo" -b datalyzmweb68a24d37
gh variable set ENTRA_API_CLIENT_ID -R "$repo" -b 7794f600-f0e8-4025-93af-25f8f3325dff
gh variable set ENTRA_WEB_CLIENT_ID -R "$repo" -b c165a626-1212-4150-afa2-d990f4dd2fcf
~~~

The deployment workflow is on `main` from PR #1. The Azure target needs the subscription and both storage account variables. The application target also needs the two Entra app client IDs. Once the variables are set, run **Deploy Datalyzm demo** on `main` with target `azure` and apply unchecked. Review the plan and obtain separate approval before rerunning with apply checked. The summary reports the exact `redirect.html` address. The Azure root enables static hosting using the Blob Services ARM API and reads its public HTTPS endpoint. [Azure Blob Services ARM API](https://learn.microsoft.com/en-us/rest/api/storagerp/blob-services/set-service-properties?view=rest-storagerp-2026-04-01)

On 2026-12-13, the active Azure subscription and the state account were verified, the `datalyzmweb68a24d37` name check passed, and the two single-tenant app registrations matched the API scope and SPA delegation. GitHub read-back verified all five configured variables and the three original OIDC values.

The [plan-only run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49082867562) succeeded on `main` at `0d0e5a00e9f180f8bc8bd0717243a9e7dc638830`. The workflow uses a Boolean `apply` input and gates Azure apply on `inputs.target == 'azure' && inputs.apply`. Run details confirmed Azure apply, AWS work and frontend publishing were skipped. The complete plan showed two additions, zero changes, and zero deletions. It creates North Europe Hot Standard LRS StorageV2 `datalyzmweb68a24d37` in `datalyzm-demo-web-rg` and enables static website hosting on its Blob service; the endpoint read is deferred until apply. The site account requires HTTPS and TLS 1.2, disables shared keys and anonymous Blob access, and defaults to OAuth authentication. The intended public website endpoint serves static assets, with app authentication and data access enforced separately. [GitHub Boolean workflow inputs](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onworkflow_dispatchinputs) · [Azure static website access](https://learn.microsoft.com/en-us/azure/storage/blobs/storage-blob-static-website)

Azure OIDC login, backend initialization, and planning passed. The backend initialized `tfstate-azure/demo.tfstate` with 181 bytes of empty state and released its lease. The state account, Blob service security settings, three private containers, and the other state blobs matched preflight. The web group remained empty after planning. The Azure estimate for site and state is about $0.10 gross for a demo month under the [cost model](COSTS.md), including modeled outbound traffic before allowances.

For the initial deployment, dispatch `target=azure`, `apply=true` on the reviewed `main` revision. The workflow validates the fresh saved plan with `terraform show -json` before applying it. The [scope check](../scripts/check_azure_hosting_plan.py) requires the two approved additions, the expected endpoint read, and the reviewed storage properties. It fails on drift, replacements, or other changes. The workflow verifies the plan file checksum and applies that same file. The initial-creation check also stops a repeat apply after resources exist. Use a separately reviewed plan and scope for future hosting changes.

The [guarded Azure deployment](https://github.com/ulukayalperen7/datalyzm/actions/runs/49084938824) passed on `main` at `9cb56b97b7278509f6723f6ac9f22d1ea70aa69e`. The guard accepted two additions, zero changes, and zero deletions. Terraform applied that scope and returned `https://datalyzmweb68a24d37.z16.web.core.windows.net/`. Azure read-back verified the planned site settings, private `$web` container, and unlocked remote state with the two managed resources and expected endpoint read. The other state blobs and the state account settings matched preflight. The HTTPS endpoint returned `404 WebContentNotFound`, as expected before publishing. The AWS and frontend publishing steps were skipped.

## 4. Confirm Entra configuration and enable GA4

After the operator's portal update on 2026-12-13, read-only Graph queries verified `requestedAccessTokenVersion=2`, both hosted SPA URIs below, and the preserved `http://localhost:5173` URI. Both registrations remained single-tenant. The SPA declares delegated `access_as_user` and Microsoft Graph `User.Read`. The owner later verified hosted member and invited non-admin Guest sign-in. [Owner-observed evidence](STATUS.md#owner-observed-demo-on-2026-12-13)

1. In **Datalyzm-API** → Manifest, set `api.requestedAccessTokenVersion` to `2` if needed. Under **Expose an API**, confirm the existing `api://7794f600-f0e8-4025-93af-25f8f3325dff/access_as_user` delegated scope is enabled. [Entra application manifest](https://learn.microsoft.com/en-us/entra/identity-platform/reference-microsoft-graph-app-manifest)
2. In **Datalyzm-Web** → Authentication → Single-page application, add `https://datalyzmweb68a24d37.z16.web.core.windows.net/redirect.html` plus `https://datalyzmweb68a24d37.z16.web.core.windows.net/` for sign-out. For local use, add `http://localhost:5173/redirect.html` and `http://localhost:5173/`. Keep the SPA registration single-tenant. Under **API permissions**, confirm delegated access to Datalyzm-API. Grant consent only as required by tenant policy. [MSAL redirect bridge](https://learn.microsoft.com/en-us/entra/msal/javascript/browser/redirect-bridge)
3. In GA4, open the Web data stream with Measurement ID `G-TB0CHVN3F5`. The operator reported setting its URL to the deployed Azure site on 2026-12-13. Confirm **Enhanced measurement** and Google signals are off. After an opted-in upload completes, capture the event under **Reports → Realtime → Event count by event name**. Set `GA_DEBUG=true` and republish only if supplemental DebugView evidence is needed. For local builds, clear `VITE_GA_MEASUREMENT_ID` to disable analytics. [GA4 Realtime](https://support.google.com/analytics/answer/9271392)

## 5. Plan and deploy the application

Run the workflow with target `application` and apply unchecked. It reads the Azure origin, builds the Lambda Linux archives, and plans AWS with that exact origin. Review the plan and rerun with apply checked. The workflow checks `/health` and an unauthenticated `401`, publishes immutable Vite assets first, then updates `redirect.html` and `index.html`.

The [application plan-only run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49096382791) succeeded on `main` at `9cb56b9`. Azure and AWS OIDC both authenticated. Terraform planned 19 additions, zero changes, and zero deletions in AWS account `040832393314`, `eu-north-1`. It included four API Gateway objects, two log groups, one DynamoDB table, two Lambda functions, an analyzer retry configuration, two invocation permissions, six S3 resources including the bucket and notification, and one Secrets Manager metadata record. The AWS and Azure apply steps and frontend publishing were skipped. The private Azure Blob key `tfstate-aws/demo.tfstate` held an empty state with its lease released after planning.

The live Lambda quota was five shared concurrent executions and zero existing functions. Both functions planned `reserved_concurrent_executions=-1`, with no provisioned concurrency. S3 uses all four public access blocks, SSE-S3, HTTPS enforcement, and conditional writes. Both CORS configurations allow only `https://datalyzmweb68a24d37.z16.web.core.windows.net`. The HTTP API forwards to FastAPI, where dataset routes require Entra v2 access tokens and enforce ownership. `/health` is public. The reviewed policy simulator allowed tagged API creation when supplied `aws:RequestedRegion=eu-north-1`, allowed passing both exact roles to Lambda, and denied passing a role to EC2 or passing the deployment role. It allowed the deployment role to create and describe the named secret metadata and denied secret-value reads and writes. [Lambda quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html) · [IAM simulator limits](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html)

The initial application apply uses Terraform JSON to verify exactly 19 reviewed additions and the pinned identities, region, origin, and Lambda settings. It applies the same saved file after checking its checksum. [PR #5](https://github.com/ulukayalperen7/datalyzm/pull/5) added the guard. The [first apply dispatch](https://github.com/ulukayalperen7/datalyzm/actions/runs/49097623252) stopped while state was empty because Terraform represented the workflow's disabled-localhost variable as the string `"false"`. [PR #6](https://github.com/ulukayalperen7/datalyzm/pull/6) corrected that representation check, and the [second dispatch](https://github.com/ulukayalperen7/datalyzm/actions/runs/49098444897) passed the guard on `ea8efc9` and began applying.

### Recover the partial AWS application apply

AWS returned HTTP 403 for the GitHub deployment role in Stockholm. Both Lambda creates succeeded at AWS, but the provider's post-create `lambda:ListVersionsByFunction` read was denied on `arn:aws:lambda:eu-north-1:040832393314:function:datalyzm-demo-api` and `arn:aws:lambda:eu-north-1:040832393314:function:datalyzm-demo-analyzer`. `CreateApi` also required `apigateway:POST` on `arn:aws:apigateway:eu-north-1::/tags/arn%3Aaws%3Aapigateway%3Aeu-north-1%3A%3A%2Fv2%2Fapis%2F*` for the tagged API creation. The earlier IAM simulation checked the `/apis` collection and missed this additional authorization. [Lambda authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_lambda.html) · [API Gateway tags endpoint](https://docs.aws.amazon.com/apigatewayv2/latest/api-reference/tags-resource-arn.html)

On 2026-12-13, the operator applied the checksum-verified `build/datalyzm-iam-recovery.tfplan`. Terraform reported **zero additions, one in-place update, and zero deletions** on `datalyzm-github-deploy/datalyzm-demo-resources`. SHA-256 was `05e137558125d79de69c76646d9ef273495d8fd7beea937a7d5c4da3d34b4e64`. Live policy matched the saved plan, and the OIDC trust matched preflight. Bootstrap retained its lineage and five instances. The AWS application payload and the Azure hosting state metadata matched preflight. All leases were unlocked, and the application state still held eleven instances and two taints. The [recovery guard PR](https://github.com/ulukayalperen7/datalyzm/pull/7) merged at `aa66960` after both CI jobs passed.

The added API Gateway grant is POST-only on the encoded Stockholm ARN above. It requires `Project=Datalyzm`, `Environment=demo`, and `ManagedBy=Terraform` in request tags and restricts `aws:TagKeys` to those three keys when supplied. The generated ID requires the suffix wildcard. The pattern can match other V2 API paths with that prefix if the requested tag conditions are met, so keep this initial grant in the dedicated account and remove or narrow it once the ID exists. The API inventory was empty. The existing permission for tagged creation on `/apis` stays in place. IAM Access Analyzer returned no findings on the two changed statements. Simulation allowed the encoded path with the expected request tags and denied it without those tags. The service must still supply the request-tag context during the live dependent check.

Live-policy simulation allowed tagged API creation and read-back, route and integration create/read, Lambda permission and analyzer retry configuration calls, and S3 notification set/read on the project resources. Both exact version-list calls were allowed and an unrelated function was denied. The encoded API POST needed the request tags. Terraform creates the API directly and uses a Lambda proxy integration with no API Gateway integration credentials. The CloudFormation permissions for S3-backed API import and integration `iam:PassRole` are outside this configuration. [AWS API Gateway authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_apigatewayv2.html) · [Locked Lambda read](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/internal/service/lambda/function.go#L2073-L2085)

`CreateStage` remains a recovery apply risk. The locked provider sends the default tags. The Stockholm CloudFormation Stage schema lists `apigateway:TagResource` alongside POST, and the AWS authorization reference lists PUT for `CreateStage`. Simulation allowed the stage collection POST, stage GET, and POST on the encoded `/v2/apis/<id>/stages/$default` tag path with project tags. It denied the alternate encoded path without `/v2`, stage collection PUT, and the separate `TagResource` action on both tested paths. The simulator cannot establish which dependent checks the live service will make for this stage. Review that risk before approving the recovery apply. [AWS Stage API](https://docs.aws.amazon.com/apigatewayv2/latest/api-reference/apis-apiid-stages.html) · [Locked stage create](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/internal/service/apigatewayv2/stage.go#L193-L242)

The two approved state-only untaints completed on 2026-12-13. Both active functions matched the reviewed hashes, roles, Python 3.13 x86_64 runtime, handler, timeout, memory, and environment. The private pre-change Blob version `2026-12-13T10:31:54.4939664Z` remained accessible through Entra authentication. Comparison normalized the ordering of Terraform's variable check records and found only the two cleared taints and application state serial `3` → `5`. All eleven resources persisted. The AWS IAM and Azure hosting Blob versions matched the untaint preflight.

The [guarded OIDC recovery plan-only run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49109216017) stopped during refresh on HTTP 403 for `lambda:GetFunctionCodeSigningConfig` on both functions. The pinned provider reads signing configuration for ZIP functions in Stockholm even without a configured signing policy. The partial error output is unsuitable for review. A separate local operator preview with hash-verified copies of the deployed Lambda archives reported exactly eight creates and eleven no-ops, with zero remote modifications, deletes, or replacements. The guard rejected the preview because the earlier partial apply left seven refresh-only metadata observations to reconcile. These include Lambda qualified identifiers and defaults, the bucket's already-live policy and CORS, and empty explicit tag maps. [Provider code-signing read](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/internal/service/lambda/function.go#L2090-L2113)

An AWS expert runtime test of a tagged HTTP stage showed that the literal `apigateway:TagResource` on its stage collection resolved the dependent 403. The reviewed example used CloudFormation in another region with automatic deployment disabled. Our proposed permission is only `arn:aws:apigateway:eu-north-1::/apis/*/stages`, restricted to Stockholm and to the Datalyzm project when either tag condition is supplied. It retains an API ID wildcard until AWS assigns the ID. IAM simulation allowed this candidate, rejected a conflicting project, and denied the action on a route collection. Access Analyzer flags the literal action `INVALID_ACTION`. This discrepancy remains a live-service compatibility risk. The current provider makes a tagged `CreateStage` call followed by reads. The proposal excludes generic PUT and tag endpoint grants. Azure read-back confirmed the deployment identity has Blob Data Contributor for publishing in the web group. [AWS expert Stage test](https://repost.aws/questions/QUMw9zvPe8RQ6SiE7YDEKmRQ/http-api-createstage-denies-tagresource-but-iam-access-analyzer-says-the-action-is-invalid) · [Pinned stage provider](https://github.com/hashicorp/terraform-provider-aws/blob/v6.75.0/internal/service/apigatewayv2/stage.go#L193-L242)

1. Review and separately approve the [two-action IAM proposal](https://github.com/ulukayalperen7/datalyzm/pull/8) and its saved plan. The plan adds `lambda:GetFunctionCodeSigningConfig` on only the two exact project function ARNs and the Stage collection permission above. It contains zero additions, one inline policy update, and zero deletions. SHA-256 is `1d48f4663530b52a5e4519201c24bd6314b109093bcd7b2ffb92c62eabea033a`. Use the authenticated operator session and verify live IAM on approval.

   ~~~bash
   sha256sum build/aws-recovery-provider-permissions.tfplan
   terraform -chdir=infra/bootstrap/aws apply -input=false -lock-timeout=2m ../../../build/aws-recovery-provider-permissions.tfplan
   ~~~

2. Separately approve the state-only refresh plan. `build/aws-recovery-refresh-only.tfplan` has SHA-256 `dbfc6847d38ee3d3dbe4b922090a99b5d9d66798130042ff16db7428758752f1`. It records the seven verified metadata observations and has no managed resource actions or resolved API URL. Verify the private predecessor remains available, then apply only this saved refresh-only plan and confirm the same eleven AWS addresses and released lease.

   ~~~bash
   sha256sum build/aws-recovery-refresh-only.tfplan
   terraform -chdir=infra/aws apply -input=false -lock-timeout=2m ../../build/aws-recovery-refresh-only.tfplan
   terraform -chdir=infra/aws state list
   ~~~

3. Dispatch recovery with apply disabled. The JSON guard requires four API Gateway objects, two Lambda invoke permissions, the analyzer retry configuration, and the S3 notification as creates. The eleven existing addresses must be unchanged. Drift, unexpected resources, replacements, updates, and deletions fail the check.

   ~~~bash
   gh workflow run deploy.yml --repo ulukayalperen7/datalyzm --ref main \
     -f target=application -f recovery=true -f apply=false -f publish_frontend=false
   ~~~

4. The [guarded recovery plan](https://github.com/ulukayalperen7/datalyzm/actions/runs/49111361198) and [guarded apply](https://github.com/ulukayalperen7/datalyzm/actions/runs/49111676113) passed on `main` at `d36143b`. The workflow recomputed and checked the saved plan, applied exactly eight additions, and kept publication disabled. The original application path retains the nineteen-create requirement. These creation guards are for the corresponding pre-deployment states.

The approved IAM correction and first state-only refresh both applied. AWS accepted the scoped literal Stage `TagResource` action and the tagged `$default` stage was created during the guarded apply. Access Analyzer still reports `INVALID_ACTION` for that literal. The actual deployment is the live authorization evidence. The AWS application state has 19 addresses, including the API and S3 notification. Its private predecessors remain Entra-readable. The AWS IAM bootstrap policy was then narrowed to the deployed ID, `cu90csijo8`, and live read-back matched the one saved policy update. The Azure hosting state remained unchanged. [Deployment status and evidence](STATUS.md#aws-backend-recovery-completed-on-2026-12-13)

The API endpoint is `https://cu90csijo8.execute-api.eu-north-1.amazonaws.com`. Browser-style `OPTIONS` preflight initially returned 405 from the default integration. [PR #11](https://github.com/ulukayalperen7/datalyzm/pull/11) corrected it in the API Lambda. For a reviewed API-only code change, use `target=application` with `api_package_update=true`, `recovery=false` and `publish_frontend=false`. Start with `apply=false`. The guard requires one in-place Lambda package update that matches the packaged hash, 18 unchanged resources, and zero additions, deletions or replacements. For an approved apply, the workflow checks the saved plan checksum and probes `/health`, the unauthenticated dataset route, and preflight. [API Gateway HTTP CORS](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-cors.html)

The [package-only apply](https://github.com/ulukayalperen7/datalyzm/actions/runs/49114447127) updated one Lambda in place and live preflight returned `204`. Run the final full read-only plan with the command below. The [verified final run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49114866036) reported no changes or drift after IAM narrowing.

~~~bash
gh workflow run deploy.yml --repo ulukayalperen7/datalyzm --ref main \
  -f target=application -f recovery=false -f api_package_update=false \
  -f apply=false -f publish_frontend=false
~~~

For approved frontend-only publication, dispatch the exact reviewed `main` revision. This target uses the existing Azure OIDC principal and reads only Terraform outputs from the private state, verifies the API and CORS, and uploads Vite artifacts to `$web`. The AWS federation, infrastructure planning, and apply steps are skipped. The deployed public configuration includes the verified Entra IDs and `VITE_GA_MEASUREMENT_ID=G-TB0CHVN3F5`.

~~~bash
gh workflow run deploy.yml --repo ulukayalperen7/datalyzm --ref main \
  -f target=frontend -f apply=false -f recovery=false \
  -f api_package_update=false -f publish_frontend=true
~~~

Verify `/`, `/redirect.html`, and the served JS configuration. The redirect bridge page must be served without a Cross-Origin-Opener-Policy header. [MSAL redirect bridge](https://learn.microsoft.com/en-us/entra/msal/javascript/browser/redirect-bridge)

The analysis secret's fixed fee is about $0.40 gross per month. The [cost model](COSTS.md) estimates about $0.58 gross for AWS and $0.68 gross across both clouds for the modeled month.

Seed the Secrets Manager value before the first upload. Use a short-lived operator session with `secretsmanager:DescribeSecret` and `secretsmanager:PutSecretValue` scoped to the Terraform output ARN. The helper refuses an existing version and keeps key material in process memory and Secrets Manager.

~~~bash
# Copy the analysis_secret_arn output from the AWS apply.
analysis_secret_arn='REPLACE_WITH_EXACT_TERRAFORM_OUTPUT_ARN'
uv sync --locked --group api --group analyzer
uv run python scripts/seed_analysis_key.py --secret-arn "$analysis_secret_arn" --profile "$AWS_PROFILE"
~~~

On 2026-12-13, the existing operator profile used the AWS login credential provider. The operator used a disposable `uv run --no-project --python 3.13 --with 'boto3[crt]==1.44.23'` environment for the same helper and verified exactly one `AWSCURRENT` version via `list-secret-version-ids`. Keep the existing version. Do not retrieve its value for evidence.

For release verification, check `/health`, authenticated listing, a direct browser PUT, the completed sample analysis, rename and reload persistence, account isolation, deletion, and the opt-in GA4 Realtime event. The deployed release has owner-observed evidence in [the status log](STATUS.md#owner-observed-demo-on-2026-12-13). For stronger live negative coverage, use a disposable upload to check wrong-size PUT rejection, and use the second account to request a known dataset ID and check for `404`. Capture status and CORS headers. Redact Bearer tokens, signed query parameters, secret values, owner IDs in object paths, and personal profile details before sharing evidence.

## 6. Pull request plans and automatic deployment

Normal pull requests run tests, lint, builds, dependency and history scans, and Terraform validation with no cloud access. Successful checks on a same-repository, owner-authored pull request to `main` trigger the live planning workflow from `main`. The planner verifies the repository and owner IDs, current head, base, and both parents of the candidate merge. Source packaging runs without cloud credentials. The protected planning job reads the candidate's Terraform files with the trusted provider locks and uses the ZIPs only as binary inputs. Forks and other untrusted contexts do not receive planning credentials. [GitHub workflow security](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)

Provision the planning identities separately. An operator applies `infra/bootstrap/aws/planning.tf` using the existing private IAM bootstrap state. Create a single-tenant `Datalyzm-GitHub-Plan` Entra app and service principal with a federated credential from `https://token.actions.githubusercontent.com` and audience `api://AzureADTokenExchange`. Both planning trusts use `repo:ulukayalperen7@163351170/datalyzm@1494122667:environment:datalyzm-plan`. Configure that GitHub environment to allow only the `main` branch. Assign Azure **Reader** on `datalyzm-demo-web-rg` and **Storage Blob Data Reader** separately on `tfstate-aws` and `tfstate-azure` in `datalyzmst68a24d37`. Set `AWS_PLAN_ROLE_ARN` and `AZURE_PLAN_CLIENT_ID` to the resulting planning identities. `tfstate-bootstrap` remains operator-only. The deployment identities and their existing `main` trust stay separate.

PR plans read the existing states with `-lock=false` because acquiring a Blob lease would require write access. They publish action counts and a status on the exact PR head, with a link to the trusted run. Review both plan results before merging. A change to the base or candidate requires a fresh run. Binary plans, state, and raw Terraform output remain private. [AzureRM backend](https://developer.hashicorp.com/terraform/language/backend/azurerm)

Automatic deployment requires `DATALYZM_AUTO_DEPLOY=true`. A relevant merge into `main` must match a successful trusted plan for the exact merged tree. The workflow reruns CI and validates both fresh locked plans before either can apply. It rejects additions, deletions, replacements, drift, and fields outside the update policy. The current policy permits exact Lambda package updates, supported description changes, and the optional Azure storage `Description` tag with security configuration preserved. It applies only a checksum-verified saved plan with changes. A no-op skips apply. Changed frontend bytes publish through Azure OIDC. Documentation-only merges do not start deployment. The manual workflow remains available for reviewed recovery.

Before teardown, disable automatic deployment and confirm both deployment workflows have no active or queued jobs. Keep it off until a new environment is explicitly approved. The ongoing guard also rejects recreation after state has been destroyed.

~~~bash
gh variable set DATALYZM_AUTO_DEPLOY --repo ulukayalperen7/datalyzm --body false
gh run list --repo ulukayalperen7/datalyzm --workflow deploy-on-main.yml --limit 10
gh run list --repo ulukayalperen7/datalyzm --workflow deploy.yml --limit 10
~~~

## Rollback and cleanup

For an API-only rollback, revert the reviewed code on `main`, rebuild from its lockfiles, and use the reviewed API package update mode with publication disabled. Repeat the API checks. Review other rollback scopes separately.

### Plan the demo shutdown

1. Set `DATALYZM_AUTO_DEPLOY=false` and read it back. Confirm every automatic and manual deployment run is complete, including queued or waiting runs. Coordinate a freeze on manual dispatch and other writes for the rest of the shutdown. The manual workflow can still be dispatched while automatic deployment is off.
2. Use temporary operator sessions. Verify AWS STS account `040832393314` in `eu-north-1`, Azure subscription `68a24d37-0e0c-4f9c-883d-7d512a69fbd1` in tenant `5028863c-4ab2-4b1e-a0a0-f97fc4963c82`, and the two North Europe resource groups. Verify AWS resource IDs, names, and available project tags against state. Check the deployment role for non-project policies and leave them in place.
3. Inspect the project DynamoDB row count and the S3 bucket for objects, versions, delete markers, and incomplete multipart uploads in the exact bucket and expected owner account. Confirm data retention with the owner before removing any contents. Freeze uploads and repeat the checks before approval. Terraform state covers infrastructure and contains neither application data nor the HMAC key. Preserve authorized application data separately if needed.
4. Verify Entra-only access, versioning, and the unlocked leases on `demo.tfstate` in `tfstate-aws`, `tfstate-azure`, and `tfstate-bootstrap`. Back up all three current states to encrypted storage excluded from Git and restrict access to the operator. Record each version, state lineage, serial, and SHA-256 privately. Decrypt-test and compare the checksums. If using Windows DPAPI CurrentUser, copy or re-encrypt into an owner-controlled recoverable vault before deleting Azure state storage. DPAPI recovery depends on the Windows profile and its keys. Keep any retained historical blob versions required by the owner.
5. Initialize each of the following roots with the published Entra backend settings and read-only provider lockfiles. Use the deployed input values. Keep the deployed Linux ZIP inputs available for the AWS configuration. From each root, run `terraform plan -destroy -input=false -lock-timeout=2m -out=<absolute-private-plan-path>`. Inspect `terraform show -json <saved-plan>` privately. Compare addresses and live IDs to the backup inventory. Require only the exact managed deletions listed below, zero additions, updates or replacements, and no unexpected drift. Ensure each state has the same payload as before planning and the lease is released. Record the saved plan hashes privately. State and saved plans must stay out of workflow artifacts, PRs, and Git.

| Order | Terraform root and container | Expected deletion scope |
| --- | --- | --- |
| 1 | `infra/aws`, `tfstate-aws` | 19 addresses. The HTTP API, stage, route and integration, both Lambdas, both invoke grants, the analyzer retry configuration, both Lambda log groups, the DynamoDB table, the private dataset bucket and five S3 configurations, and the Secrets Manager analysis secret. |
| 2 | `infra/azure`, `tfstate-azure` | Two managed addresses for `datalyzmweb68a24d37` and its static website configuration. Deleting the storage account removes the site and `$web` contents. Azure endpoint data reads are outside the deletion count. |
| 3 | `infra/bootstrap/aws`, `tfstate-bootstrap` | Seven IAM addresses. The two Lambda execution roles and their two inline policies, the planning role and its inline policy, and the project inline policy on `datalyzm-github-deploy`. The existing deployment role and GitHub OIDC provider remain. |

The instructor's permission to shut down is recorded in [status](STATUS.md#shutdown-preparation-on-2026-12-16). Execution requires the owner's separate approval of the specific plans and any data removal. Keep the project live while approval is pending.

### Execute only after approval

1. Reconfirm the accounts, deployment freeze, state serials and lineage, absence of unexpected data, and approved plan digests. If a state or plan is stale or a resource changed, generate and review fresh plans before proceeding. Keep backend locking enabled.
2. Apply only each exact approved saved plan using `terraform apply -input=false -lock-timeout=2m <saved-plan>`, in the order above. After each apply, check the managed state is empty, verify resource removal in the provider, and take a protected copy of the resulting state. Stop on any partial failure and reconcile live inventory and state before proceeding. Do not delete the AWS roles or the state backend to bypass a failed apply.
3. Confirm the Secrets Manager secret is scheduled for deletion and record its recovery deadline privately. Terraform leaves a seven-day recovery window and scheduled secrets incur no secret storage charge. Retain the recovery window. [AWS Secrets Manager deletion and pricing](https://docs.aws.amazon.com/secretsmanager/latest/userguide/manage_delete-secret.html)
4. Inventory the remaining Azure resources, locks, and direct and inherited role assignments by ID. Remove only the project-scoped operator, deployer, and planner assignments from the three containers and the web group. Remove the Datalyzm custom Static Site Manager role definition after its assignments are gone. Remove the hosted Entra SPA redirect and logout URLs for the retired site and the dedicated planning federated credential if approved. Preserve the existing app registrations, local callback, and deployment federation. Treat the guest invitation separately and retain it if it has another tenant use. Keep billing settings, AWS Organizations, AWS OIDC, GitHub settings and history, GA4 evidence, and the recorded demo.
5. Confirm `datalyzm-demo-web-rg` is empty and `datalyzm-demo-state-rg` contains only `datalyzmst68a24d37`, with the three expected containers and no unrelated data. Wait until the agreed state retention period and validate a recoverable copy outside that account. Then remove the approved project storage account and these two groups. Container soft delete and versioning are no substitute for an independent backup when removing the account. [Azure storage account recovery limits](https://learn.microsoft.com/en-us/azure/storage/common/storage-account-recover)
6. Verify the project state backend and endpoints have shut down and check the next AWS and Azure billing snapshots for residual project charges. Keep automatic deployment off. Never use project shutdown to delete cloud accounts, subscriptions, unrelated resources, or unknown billing items.

### Redeploy after retirement

Keep `DATALYZM_AUTO_DEPLOY=false` during the transition. Repository CI can still test and build the source locally to GitHub Actions. Trusted live PR planning requires the Azure backend and both scoped planning identities, so it cannot complete again until those are reprovisioned.

1. Keep automatic deployment off. Recreate the two project groups, private state account, three containers, and the scoped Entra assignments from [Azure bootstrap](#1-bootstrap-azure-state-and-site-access). Initialize the three Terraform roots against fresh empty state for a new environment. Keep the archived pre-destroy state for audit and recovery of the original deployment only. Pushing archived state after a completed destroy would reintroduce deleted resource IDs.
2. Verify the retained AWS OIDC provider and deployment role trust. Initialize and apply the reviewed IAM bootstrap with `deployed_api_id = null` so the new AWS API ID can be assigned. Apply Azure hosting, register the new hosted Entra SPA URLs, and use the exact new website origin to build and deploy the AWS application. Pin the IAM bootstrap to the newly assigned API ID and restore planning roles and federation using [the CI/CD setup](#6-pull-request-plans-and-automatic-deployment). Update any old ID and endpoint assumptions in GitHub variables, guard inputs, and smoke checks before enabling automation.
3. If the old secret name is still pending deletion, let the seven-day recovery period finish before attempting the same name. For a fresh application and data store, seed the new secret once using `scripts/seed_analysis_key.py` as described above. If approved data recovery requires verifying old signed results, plan recovery of the original key during its recovery window before restoring data. Keep secret values private.
4. Publish the frontend against the new AWS API URL. Verify HTTPS, auth and CORS, opt-in analytics, a private CSV upload, and event-driven analysis. Run trusted PR plans to confirm OIDC and the rebuilt states. Re-enable automatic deployment only after the owner approves the new deployment.
