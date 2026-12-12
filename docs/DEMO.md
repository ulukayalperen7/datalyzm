# Ten-minute demonstration

## Before presenting

Complete the [deployment runbook](DEPLOYMENT.md) and record evidence against the [requirements matrix](REQUIREMENTS.md). Have the Azure site, two authorized tenant test accounts, the sample file, GitHub runs, Terraform outputs, CloudWatch, and GA4 DebugView ready. Rehearse with the actual deployment. Use the synthetic file to avoid handling personal data.

| Time | Show | Evidence to capture |
| --- | --- | --- |
| 0:00–1:00 | The architecture and which calls cross the cloud boundary | Azure static origin, AWS API hostname, Entra JWKS flow on the diagram |
| 1:00–2:00 | Microsoft sign-in and the empty workspace | Hosted site with a test account signed in and an unauthenticated API response returning `401` |
| 2:00–4:15 | Upload `retail.csv` with completion analytics checked | Browser PUT response and status transition, CloudWatch analyzer invocation and completed result |
| 4:15–5:30 | Inspect the analysis and rename the dataset | Six rows, four columns, one missing value, units mean 10.6, revenue mean 116, and Online as the largest channel with three rows |
| 5:30–6:30 | Show isolation and deletion | Account B cannot read the UUID owned by account A. Deletion returns `204`, the next GET returns `404`, and the S3 object is absent |
| 6:30–8:00 | Show infrastructure and deployment | Successful CI jobs and manual deploy run, OIDC, private state containers, S3 public access block, Lambda trigger, and Secrets Manager version metadata |
| 8:00–9:00 | Show GA4 | DebugView event `dataset_analysis_completed` and its parameters |
| 9:00–10:00 | Explain spend and clean up demo records | Regional cost model, budget alert status, and empty demo workspace |

## Evidence checklist

- Record deployed commit, environment URLs, run IDs, UTC timestamps, and screenshots. Use DevTools to confirm the real SPA and API origins, status codes, and absence of sensitive analytics payload fields. Redact Authorization headers, SAS or presigned query parameters, secret values, object paths that contain owner IDs, and personal profile details.
- Before the live presentation, exercise an intentionally malformed synthetic CSV and a wrong-size request against a disposable signed URL. Record the rejection and clean up the corresponding dataset. Check that a browser GET or unauthenticated S3 URL cannot read the file.
- Capture GA4 DebugView after an opted-in upload. A network request or a local event spy alone leaves GA4 delivery unverified. Confirm Enhanced measurement is off and inspect the custom event fields. [GA4 events](https://developers.google.com/analytics/devguides/collection/ga4/events) · [GA4 DebugView](https://support.google.com/analytics/answer/7201382)
- If a live system is unavailable, use the sample's locally computed results and say which cloud checks are still pending. Keep the actual run results in the traceability matrix.
