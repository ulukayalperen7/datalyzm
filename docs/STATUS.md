# Project status

Development pass on 2026-12-12. Pre-commit review on 2026-12-13. CSE415 submission is due December 13, 2026, at 23:59 Türkiye time.

## Implemented locally

- The React dashboard, MSAL entry and redirect bridge, authenticated FastAPI API, owner-scoped CRUD, private upload protocol, asynchronous Pandas analyzer, and HMAC verification are implemented. The sample produces six rows, four columns, one missing value, and a units mean of 10.6.
- AWS and Azure application Terraform, operator IAM bootstrap, private state configuration, dependency lockfiles, push/PR CI, and manual main-branch deployment workflows are in place.
- The existing `cloud-auth-check.yml` was preserved byte-for-byte according to Git. The operator reported a prior pass of both OIDC jobs. The Azure check used `allow-no-subscriptions: true`. Deployment authorization is still pending.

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
| Entra discovery | The public tenant issuer and tenant-specific JWKS URI were read successfully. An access token issued after live user sign-in is still required |
| Costs | Published prices give about $0.68 gross for the assumed demo month. An actual bill is pending |

## Required human actions

1. Follow [Azure bootstrap](DEPLOYMENT.md#1-bootstrap-azure-state-and-site-access) to create the two North Europe resource groups and private state account. The three container names are `tfstate-azure`, `tfstate-aws`, and `tfstate-bootstrap`. Resolve the service principal object ID from deployment app client ID `54db8307-77c2-4fc1-8991-e8b780bfc532`. Grant the dedicated web-scoped custom role and the documented Blob data roles. Keep the IAM bootstrap container operator-only.
2. In the AWS Hello World member account `040832393314`, use temporary operator credentials in `eu-north-1`. Check `aws lambda get-account-settings --region eu-north-1`, then review and apply the [IAM bootstrap](DEPLOYMENT.md#2-bootstrap-aws-iam-as-an-operator). It creates two execution roles and adds the scoped resource policy to the existing `datalyzm-github-deploy` role. The AWS account verification and budget email confirmation are still pending. If AWS refuses a service call, record its exact error and region.
3. After reviewing and authorizing the repository changes, merge them to `main`. Set `AZURE_SUBSCRIPTION_ID=68a24d37-0e0c-4f9c-883d-7d512a69fbd1`, the chosen `AZURE_STATE_ACCOUNT` and `AZURE_SITE_ACCOUNT`, `ENTRA_API_CLIENT_ID=7794f600-f0e8-4025-93af-25f8f3325dff`, and `ENTRA_WEB_CLIENT_ID=c165a626-1212-4150-afa2-d990f4dd2fcf`. The pre-commit review verified the values of the three existing OIDC variables and found these five deployment variables missing. Review a plan-only `azure` dispatch before authorizing its apply. [GitHub variables and deployment](DEPLOYMENT.md#3-configure-github-and-deploy-azure)
4. Confirm the API manifest has `api.requestedAccessTokenVersion=2` and the SPA has the existing delegated scope. Add the exact redirect bridge URI from the Azure workflow summary and the documented sign-out URI. Add localhost URIs if testing locally. Confirm the GA4 stream `G-TB0CHVN3F5`, turn off enhanced measurement, and temporarily enable `GA_DEBUG`. The frontend deployment supplies the measurement ID. [Entra and GA4 steps](DEPLOYMENT.md#4-confirm-entra-configuration-and-enable-ga4)
5. Review a plan-only `application` dispatch before authorizing its apply. Copy the exact `analysis_secret_arn` and run `uv run python scripts/seed_analysis_key.py --secret-arn "$analysis_secret_arn" --profile "$AWS_PROFILE"` with the documented two Secrets Manager permissions. Seed the secret before uploading. [Deployment and secret setup](DEPLOYMENT.md#5-plan-and-deploy-the-application)
6. Run the [ten-minute demonstration](DEMO.md) and fill in the live evidence in the [requirements matrix](REQUIREMENTS.md). Minimum evidence includes Azure hosting, a real Entra access token accepted by the AWS API, S3 → Lambda → DynamoDB on a real upload, two-user isolation, deletion, remote state, a successful GitHub deployment, and the GA4 event in DebugView.

Feature-branch review precedes deployment. Live authorization, deployment, and GA4 receipt are pending.
