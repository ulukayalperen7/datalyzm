# Project status

Development pass on 2026-12-12. Pre-commit review on 2026-12-13. CSE415 submission is due December 13, 2026, at 23:59 Türkiye time.

## Cloud preflight on 2026-12-13

- [PR #1](https://github.com/ulukayalperen7/datalyzm/pull/1) merged to `main` at `0d0e5a00e9f180f8bc8bd0717243a9e7dc638830` after both PR checks passed. Local `main` was fast-forwarded and [post-merge CI passed](https://github.com/ulukayalperen7/datalyzm/actions/runs/49029798090). Git confirms the existing cloud auth check matches the original revision.
- Authenticated AWS STS confirmed member account `040832393314`. The S3, Lambda, DynamoDB, API Gateway, Secrets Manager, and CloudWatch Logs read probes succeeded in `eu-north-1`. Lambda reported five concurrent executions, all unreserved. The existing `datalyzm-github-deploy` role resolved. Create-time checks remain pending.
- The AWS member-account budgets query returned no visible entries. Credit balance, eligible products, and budget email confirmation still require the billing account's console. The [preflight runbook](DEPLOYMENT.md#0-verify-operator-access-and-billing) lists the billing checks.
- Azure confirmed tenant `5028863c-4ab2-4b1e-a0a0-f97fc4963c82` and Enabled subscription `68a24d37-0e0c-4f9c-883d-7d512a69fbd1`. Microsoft.Storage is registered. Both resource groups are absent, and the signed name checks found `datalyzmst68a24d37` and `datalyzmweb68a24d37` available. Azure listed all six expected resource and RBAC write actions. The existing deployment service principal resolved to object ID `38a63cbc-758e-4750-8e65-8c6358a8d538`.
- Azure bootstrap resource creation, scoped Azure role assignments, and AWS IAM apply each require separate approval. The state-only Azure estimate is below $0.01 gross per month at the stated assumptions. IAM has no usage fee. The full demo estimate is about $0.68 gross per month before credits.

## Azure boundary A on 2026-12-13

- Verified the approved tenant and enabled subscription, and confirmed North Europe in the subscription's locations list before creation. Both project-tagged resource groups exist in North Europe. The state group contains only `datalyzmst68a24d37`, and the web group is empty.
- Verified the account is Hot Standard LRS StorageV2 with HTTPS-only transport, TLS 1.2 minimum, shared-key authentication disabled, and anonymous Blob access disabled. Versioning and seven-day soft delete are enabled for blobs and containers.
- ARM lists exactly three private containers, `tfstate-azure`, `tfstate-aws`, and `tfstate-bootstrap`. The resumed run reused the already created resource groups and account after validating them.
- Before boundary B, Entra-authenticated Blob listings were denied on all three containers. The ARM permission read at `tfstate-azure` confirmed the operator lacked the Blob read DataAction.
- The state-only estimate remains below $0.01/month gross under the documented usage assumptions. Billing actuals are pending. The resource inventory matches boundary A.

## Azure boundary B

- Created and verified the custom Datalyzm Demo Static Site Manager role scoped only to `datalyzm-demo-web-rg` and all seven approved role assignments. The signed-in operator received Storage Blob Data Contributor on all three state containers. The existing deployment service principal received Blob data access on `tfstate-azure`, `tfstate-aws`, and the web group, plus the custom role on the web group.
- Read-back confirmed the operator is the only direct assignee at `tfstate-bootstrap`. The deployment principal had no direct or inherited scope assignment there.
- Entra-authenticated listing for the Terraform state prefix passed in all three containers. ARM effective permissions confirmed Blob read, write, and delete for the operator in each container. The probes used suppressed output and performed no state writes. Live OIDC Blob access for the deployment principal is pending.

## AWS IAM bootstrap on 2026-12-13

- Verified the enabled Azure subscription and initialized `infra/bootstrap/aws` with the Entra-authenticated `azurerm` backend on `datalyzmst68a24d37/tfstate-bootstrap/demo.tfstate`. Terraform reused the locked AWS provider and validation passed.
- Verified Azure state locking directly on `demo.tfstate`. Azure rejected a competing finite lease with `LeaseAlreadyPresent`. The probe lease was released and Azure reported the blob unlocked. The verification read no state contents.
- The refreshed `datalyzm-operator` session verified member account `040832393314` through STS. Live trust on `datalyzm-github-deploy` retained the exact GitHub OIDC provider, audience, and immutable-ID subject for this repository's `main` branch.
- Boundary C applied the checksum-verified `build/datalyzm-iam.tfplan` to account `040832393314` with `eu-north-1` configured. Terraform reported five additions, zero changes, and zero deletions. Both `datalyzm-demo-api-execution` and `datalyzm-demo-analyzer-execution` matched their planned Lambda-only trust and `project-runtime` inline policy. Live `datalyzm-demo-resources` on `datalyzm-github-deploy` matched the plan, including `iam:PassRole` on the two exact execution-role ARNs with `iam:PassedToService = lambda.amazonaws.com`. The complete GitHub OIDC trust matched its pre-apply document. The Azure backend listed the five expected resource addresses and ended unlocked.
- Pending security hardening after the first AWS application deployment. Replace the regional child-resource wildcard with the deployed API ID, review and separately approve the IAM change, then verify a GitHub OIDC plan and an approved deployment that updates an API Gateway child resource. [Scope and verification steps](DEPLOYMENT.md#5-plan-and-deploy-the-application)

## Azure hosting plan on 2026-12-13

- Verified the Azure subscription, private state account, available public-site account name, and both single-tenant Entra application IDs. GitHub read-back confirmed the five new repository variables and the three existing OIDC values. [Configuration](DEPLOYMENT.md#3-configure-github-and-deploy-azure)
- [The approved plan-only run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49082867562) passed both CI jobs, Azure OIDC login, and remote backend initialization on `main`. The complete plan showed two additions, zero changes, and zero deletions. It scopes a Hot Standard LRS site account and static website configuration to `datalyzm-demo-web-rg` in North Europe. Both apply steps, the AWS steps, and frontend publishing were skipped.
- Post-run read-back matched the original state account, Blob service security settings, private container settings, and AWS and IAM bootstrap state metadata. The workflow initialized `tfstate-azure/demo.tfstate` with a 181-byte state file containing zero resources and outputs. Its lease was unlocked, and the North Europe web group remained empty.
- The API app's token version was unset during preflight. The operator updated Entra after the hosting apply, and read-only Graph checks verified the saved configuration. [Entra configuration](DEPLOYMENT.md#4-confirm-entra-configuration-and-enable-ga4)

## Azure hosting deployed on 2026-12-13

- [PR #3](https://github.com/ulukayalperen7/datalyzm/pull/3) added a JSON check before the Azure apply. The 16 focused tests passed locally and the guard accepted a real saved Azure plan. Both PR CI jobs passed before merge.
- The [Azure apply workflow](https://github.com/ulukayalperen7/datalyzm/actions/runs/49084938824) on `main` at `9cb56b9` verified and applied exactly two additions. Azure OIDC authenticated successfully, and the AWS steps and frontend publishing were skipped.
- Live read-back verified the one North Europe `datalyzmweb68a24d37` Hot Standard LRS account, HTTPS-only, TLS 1.2, default OAuth, disabled shared keys and anonymous Blob access, and static hosting of `index.html`. The [HTTPS site](https://datalyzmweb68a24d37.z16.web.core.windows.net/) returned `404 WebContentNotFound` pending frontend publication.
- The private state account and three containers matched preflight. Azure state had two managed resources, one endpoint data read, two matching outputs, and an unlocked lease. AWS and IAM bootstrap state metadata matched preflight.

## AWS application plan on 2026-12-13

- The [application plan-only workflow](https://github.com/ulukayalperen7/datalyzm/actions/runs/49096382791) passed CI, Azure and AWS OIDC, Azure origin read, Linux Lambda packaging, and AWS planning. The reviewed plan for `040832393314` in `eu-north-1` has 19 additions, zero changes, and zero deletions. Both applies and frontend publishing were skipped. The private AWS state blob was initialized with zero resources and outputs and ended unlocked.
- Read-only Lambda account settings reported five concurrent executions, all shared, and zero functions. The plan leaves both functions unreserved. IAM simulation confirmed Lambda-only `iam:PassRole`, tagged API creation in Stockholm, and separation of secret metadata permissions from secret value access. The simulator's API Gateway probe required the request region to match the deployment. Live create-time authorization remains pending.
- Reviewed the exact Azure-origin CORS, private encrypted S3 configuration, Lambda roles and timeouts, DynamoDB on-demand mode, Entra validation in FastAPI, and the single Secrets Manager metadata resource. No plan blocker was identified. [Plan details and approval boundary](DEPLOYMENT.md#5-plan-and-deploy-the-application)

## AWS application apply partially completed on 2026-12-13

- [PR #5](https://github.com/ulukayalperen7/datalyzm/pull/5) added the exact 19-create safety check. The [first run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49097623252) stopped before apply on the raw representation of the disabled-localhost variable. [PR #6](https://github.com/ulukayalperen7/datalyzm/pull/6) fixed it, and CI plus the saved-plan reproduction passed.
- The [second run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49098444897) passed both OIDC logins and applied the checksum-verified initial plan on `ea8efc9` until AWS denied `lambda:ListVersionsByFunction` on both project functions and the tagged `CreateApi` authorization on the encoded API Gateway tag resource. AWS reported HTTP 403 and Terraform released the state lock. [Exact denied scopes and recovery steps](DEPLOYMENT.md#recover-the-partial-aws-application-apply)
- The AWS state recorded 11 approved addresses and ended unlocked. Both Python 3.13 x86_64 Lambdas were active with the approved roles, matching package hashes, and no reserved or provisioned concurrency. Terraform marked both tainted after its denied reads. All five account concurrency slots remained shared. The Azure hosting and IAM bootstrap blob versions matched preflight.
- Read-back verified two seven-day log groups, an active on-demand DynamoDB table, the private SSE-S3 dataset bucket, its exact Azure-origin PUT CORS, and HTTPS and conditional-write denies. Anonymous S3 access returned `403`. The secret metadata exists with zero versions at `arn:aws:secretsmanager:eu-north-1:040832393314:secret:datalyzm-demo/analysis-integrity-GQTOF6`. API Gateway inventory and the S3 notification configuration were empty. The Azure site still returned `404 WebContentNotFound` after frontend publication was skipped.

- [PR #7](https://github.com/ulukayalperen7/datalyzm/pull/7) merged the scoped IAM correction and strict eight-resource recovery guard at `aa66960` after both CI jobs passed. The checksum-verified IAM plan applied one inline policy update. Live read-back verified both permissions and the original OIDC trust. Bootstrap retained its lineage and five instances, all leases ended unlocked, and the unchanged AWS application payload still has eleven instances and two taints. The live-policy audit confirmed the expected encoded Stage tag POST while identifying denied Stage PUT and distinct `TagResource` checks as a remaining apply risk. [Recovery commands and authorization evidence](DEPLOYMENT.md#recover-the-partial-aws-application-apply)

## AWS recovery plan review on 2026-12-13

- Verified both active Lambdas against their reviewed configuration and package hashes. The approved untaints cleared only the two flags. The AWS state moved from serial 3 to 5 with eleven instances. Its private pre-change Blob version `2026-12-13T10:31:54.4939664Z` remains Entra-readable.
- [Guarded OIDC plan-only run](https://github.com/ulukayalperen7/datalyzm/actions/runs/49109216017) stopped on `lambda:GetFunctionCodeSigningConfig` HTTP 403 for both project functions during refresh. A local read-only operator preview with exact deployed ZIPs verified eight additions, eleven no-ops, and zero modifications, deletions, and replacements. The guard rejected unresolved metadata refresh on seven instances. A verified refresh-only plan has zero resource actions and awaits separate approval.
- [PR #8](https://github.com/ulukayalperen7/datalyzm/pull/8) proposes one IAM policy update covering the exact two Lambda signing-config reads and only the Stockholm API Gateway Stage collection tag action. Both CI jobs passed. Access Analyzer flags the literal Stage action even though the scoped IAM simulation and an AWS expert runtime test support it. The saved policy and state plans remain local. [Verification and recovery order](DEPLOYMENT.md#recover-the-partial-aws-application-apply)

## Implemented locally

- The React dashboard, MSAL entry and redirect bridge, authenticated FastAPI API, owner-scoped CRUD, private upload protocol, asynchronous Pandas analyzer, and HMAC verification are implemented. The sample produces six rows, four columns, one missing value, and a units mean of 10.6.
- AWS and Azure application Terraform, operator IAM bootstrap, private state configuration, dependency lockfiles, push/PR CI, and manual main-branch deployment workflows are in place.
- The existing `cloud-auth-check.yml` was preserved byte-for-byte according to Git. The operator reported a prior pass of both OIDC jobs. The Azure check used `allow-no-subscriptions: true`. The scoped deployment identities later passed the Azure hosting apply and the AWS application plan-only workflow.

## Verification

| Check | Evidence |
| --- | --- |
| API, JWT, ownership, CRUD, analyzer, integrity | 27 pytest tests passed and Ruff passed. Uses RSA test keys and Moto AWS doubles. Mangum emitted one event-loop deprecation warning in the entrypoint test |
| Frontend | Five Vitest tests passed. ESLint, TypeScript, and Vite production build passed after a clean install. Chrome locally rendered the computed sample at 1440 px and 390 px. npm marked the development-only ESLint 9 release deprecated |
| Upload wire behavior | Local Chrome cross-origin File PUT sent the expected Content-Length, Content-Type, and If-None-Match after CORS preflight. AWS signature acceptance requires the real bucket |
| Terraform | All three roots initialized with the backend disabled and validated. Three mock-provider plans passed. Local graph checks confirmed Lambda invocation permissions before S3 notification registration and Azure static-site configuration before the endpoint read |
| Workflows | actionlint passed. Track GitHub Actions checks on [PR #1](https://github.com/ulukayalperen7/datalyzm/pull/1/checks). Windows and Linux provider package checksums are pinned for read-only Terraform initialization |
| Pre-commit review | Checked the requirement matrix, local documentation links, staged credential patterns and generated paths. Confirmed GA4 ID `G-TB0CHVN3F5` in the configured production bundle |
| Supply chain | npm and the locked Lambda runtime audit reported zero known vulnerabilities. Linux x86_64 ZIPs passed architecture and size checks. Compressed sizes are 26,780,018 bytes for API and 45,898,040 bytes for analyzer. Linux import smoke tests are configured in CI |
| Entra | Public issuer and tenant-specific JWKS URI resolved. Graph verified v2 API tokens, both hosted SPA URIs, the preserved localhost URI, and the delegated `access_as_user` and `User.Read` declarations. A live sign-in and API token test are pending |
| Costs | Published prices give about $0.68 gross for the assumed demo month. An actual bill is pending |

## Required human actions

1. Review and authorize the scoped IAM correction and the state-only refresh as separate operations. Rerun the guarded plan-only workflow and review the Stage authorization risk before separately authorizing application apply and frontend publication. [Recovery runbook](DEPLOYMENT.md#recover-the-partial-aws-application-apply)
2. With separate approval, seed the existing Secrets Manager metadata using its exact ARN and the documented scoped operator permissions. Confirm the GA4 stream `G-TB0CHVN3F5`, turn off enhanced measurement, and temporarily enable `GA_DEBUG` before the DebugView check. The hosted Entra settings are verified. [Entra and GA4 steps](DEPLOYMENT.md#4-confirm-entra-configuration-and-enable-ga4)
3. Run the [ten-minute demonstration](DEMO.md) and fill in the live evidence in the [requirements matrix](REQUIREMENTS.md). Minimum evidence includes the published frontend, a real Entra access token accepted by the AWS API, S3 → Lambda → DynamoDB on a real upload, two-user isolation, deletion, remote state, a successful application deployment workflow, and the GA4 event in DebugView.

## Mandatory submission closeout

- Configure real Terraform plans on pull requests and automatic deployment for reviewed merges to `main` through scoped OIDC. The current deployment is manually dispatched. Review PR planning credentials and trust separately before giving any pull request workflow cloud access.
- Verify live Microsoft Entra sign-in, database CRUD, CSV upload, event-driven analysis, and the custom event in GA4 Realtime. Record the demo before cleanup.
- Review the README against every instructor requirement. Include actual cost screenshots and justify the operator-created resources and permissions.
- Clean the repository, scan the full Git history for secrets, and run separately approved infrastructure teardown after the demo recording. Verify the cleanup and billing afterward.
