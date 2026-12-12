# 0002 — Separate identity scopes and Azure Blob state

Accepted on 2026-12-12.

Use separate existing Entra app registrations for SPA, API, and GitHub deployment and preserve the AWS role's existing immutable-ID subject. The SPA requests a delegated v2 access token for the API. Both Terraform application states use separate containers in one dedicated Azure Storage account with Entra data-plane authorization and native Blob leases. The operator-only IAM root uses a third container.

Hosting and state use separate storage accounts because the website endpoint is public and state must be private. The human bootstrap owns runtime IAM trust and policy attachments, so the GitHub role can pass only the known runtime roles to Lambda. There is no application dependency on Terraform state.
