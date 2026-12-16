# Cost estimate

One month of demo traffic is approximately **$0.68 gross**, before tax, free usage, or credits. The project's working budget is **$2 for the demo month** under these assumptions. Actual billing depends on usage, the subscription offer, and other account activity. Rates were checked on 2026-12-12 against Stockholm AWS public offers and North Europe Azure retail meters.

| Service | Usage and rate assumption | Gross USD |
| --- | --- | ---: |
| AWS HTTP API | 10,000 requests at $1.06 per million | $0.0106 |
| AWS Lambda x86_64 | 10,000 API requests at 384 MiB for 0.3 s, 100 analyzer requests at 512 MiB for 3 s. 1,275 GB-s at $0.0000166667 per GB-s plus $0.20 per million requests | $0.0233 |
| DynamoDB Standard on-demand | 0.1 GB-month at $0.269, 20,000 read units at $0.1345 per million, and 5,000 write units at $0.67 per million | $0.0329 |
| S3 Standard | 0.2 GB-month at $0.023, 1,000 PUT/list-class requests at $0.005 per 1,000, and 1,000 GETs at $0.0004 per 1,000 | $0.0100 |
| AWS Secrets Manager | One secret at $0.40 per month and 1,000 API calls at $0.05 per 10,000 | $0.4050 |
| CloudWatch Logs | 0.1 GB ingested at $0.54 and 0.1 GB-month archived at $0.028 | $0.0568 |
| AWS outbound | 0.5 GB at $0.09 per GB before allowances | $0.0450 |
| Azure Hot LRS Blob | 0.1 GB-month across site and state at $0.022, 10,000 reads at $0.004 per 10,000, and 1,000 writes at $0.05 per 10,000 | $0.0112 |
| Azure outbound | 1 GB at the first paid Europe bandwidth tier of $0.087 per GB, before the published allowance | $0.0870 |
| **Total** | One demo month | **$0.6818** |

This subtotal covers the provisioned data path and state. It assumes use of the existing Entra subscription, a standard GA4 property, and included GitHub Actions minutes. Review repository Actions usage and any subscription charges separately. Gross estimates exclude AWS promotional credits.

## December billing snapshot

| Provider | Gross monthly model | December 13, 2026 observation |
| --- | ---: | --- |
| AWS | USD 0.58 | [Estimated December bill of USD 0.00](evidence/aws-actual-cost.png) |
| Azure | USD 0.10 | [Reported December cost below USD 0.01 for both project resource groups combined](evidence/azure-actual-cost.png) |

The owner observed USD 120 in active AWS promotional credits on the management account, with sharing enabled across all three accounts. Eligibility for individual charges, final invoices, and out-of-pocket payments remain unconfirmed. Portal values can lag. Azure is on a paid Pay-As-You-Go subscription. The owner had already used Azure and has no available student credits. The observed total and the gross model are below the USD 30 ceiling. The paid Azure subscription leaves the free-offer-only requirement partially met.

The [AWS budget screenshot](evidence/aws-budget.png) shows a USD 5 monthly budget, two alerts, and a verified recipient. The [Azure budget screenshot](evidence/azure-budget.png) shows a USD 5 monthly budget with actual-cost alerts at USD 1 and USD 5. The project recorded both budgets during preflight. These budgets send notifications and allow spending to continue after an alert.

AWS member-account coverage remains unverified. The management-account screenshot leaves **Additional budget parameters** collapsed, and the local AWS operator session expired during the read-only check. In the management console, open **Budgets → AWS-Monthly-Cost-Control** and inspect the billing view and **Linked account** filter. Confirm the project member is included or the primary management view covers all linked accounts without a filter excluding it. No billing settings were changed. [AWS budget scope and filters](https://docs.aws.amazon.com/cost-management/latest/userguide/create-cost-budget.html) · [AWS billing views](https://docs.aws.amazon.com/cost-management/latest/userguide/access-data-budgets.html)

Pricing sources. [AWS Price List API](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/price-changes.html) · [Stockholm API Gateway rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonApiGateway/current/eu-north-1/index.json) · [Stockholm Lambda rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSLambda/current/eu-north-1/index.json) · [Stockholm DynamoDB rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonDynamoDB/current/eu-north-1/index.json) · [Stockholm S3 rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/eu-north-1/index.json) · [Stockholm Secrets Manager rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSSecretsManager/current/eu-north-1/index.json) · [Stockholm CloudWatch rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonCloudWatch/current/eu-north-1/index.json) · [Stockholm transfer rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSDataTransfer/current/eu-north-1/index.json) · [Azure Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices) · [Azure Blob pricing](https://azure.microsoft.com/en-us/pricing/details/storage/blobs/) · [Azure bandwidth](https://azure.microsoft.com/en-us/pricing/details/bandwidth/)

## December 16 shutdown billing check

The owner reported Azure usage less than USD 0.01, an AWS member-account estimated bill of USD 0.00, and AWS management-account usage cost of USD 0.03. These are portal observations. The management-account number can include activity across linked accounts. The project total, credit application, and final invoices remain subject to provider billing updates.

The AWS Payment Cryptography entry is unresolved. A repository and configuration review found no dependency on that service. The analyzer uses the application HMAC key in Secrets Manager, and AWS does not list a Payment Cryptography endpoint in the project's Stockholm region. Attribute the billing line by linked account, Region and usage type before drawing a conclusion. In the management console, filter December Cost Explorer to the Payment Cryptography service and group by **Linked account** and **Usage type**. Use the Region filter or the Bills detail to identify the region. Confirm the budget's linked-account scope during the same visit. With authorized read-only access to the billed account and region, review Payment Cryptography key or alias inventory and CloudTrail management events for `payment-cryptography.amazonaws.com`. An empty current inventory would not rule out historical usage. The console avoids per-request charges for programmatic Cost Explorer queries. Leave any unrelated keys and billing settings in place. [Service endpoints](https://docs.aws.amazon.com/general/latest/gr/payment-cryptography.html) · [Service pricing](https://aws.amazon.com/payment-cryptography/pricing/) · [CloudTrail events](https://docs.aws.amazon.com/payment-cryptography/latest/userguide/monitoring-cloudtrail.html) · [Cost Explorer API pricing](https://aws.amazon.com/aws-cost-management/aws-cost-explorer/pricing/)

The project member account reported zero member-owned budgets and a separate organization management account. In December CloudTrail Event History, the member account returned two `ListKeys` and two `ListAliases` events in Northern Virginia, all successful and read-only. Oregon returned zero events. An organization policy denied the other attempted regional lookups. This establishes that somebody listed service metadata in the member account. The events do not attribute the USD 0.03 management usage total or show key creation, and the investigation did not change any service resources or organization policy.

After shutdown, the project inventory showed no remaining billable Datalyzm infrastructure. The tagged analysis secret is in its recovery window and AWS waives storage charges while a secret is scheduled for deletion. Prior usage can still post later, and the Payment Cryptography entry and any other account usage still require the payer billing view. Verify final totals against the next billing snapshot. [Shutdown evidence](STATUS.md#shutdown-execution) · [Secrets Manager deletion and charges](https://docs.aws.amazon.com/secretsmanager/latest/userguide/manage_delete-secret.html)

## Operating limits

- A 2 MiB upload cap bounds S3 storage per dataset and the work per analyzer event. The API throttles at 8 requests per second with a burst of 16. The analyzer has a 35-second timeout, two retries, and a five-minute event age limit. Seven-day CloudWatch retention controls log growth.
- Lambda concurrency remains unreserved by default so accounts with low initial quotas can deploy. To reserve 5 API and 2 analyzer slots after verifying sufficient headroom, use `reserve_concurrency=true` in a reviewed AWS plan. AWS retains 100 unreserved slots when allocating reservations. [Lambda reserved concurrency](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html)
- Check both billing dashboards and retire the demo with the [cleanup steps](DEPLOYMENT.md#rollback-and-cleanup) after it is no longer needed for review.
