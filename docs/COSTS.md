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

On 2026-12-13, the operator reported $120 in active AWS credits with credit sharing enabled across all three accounts. The portal showed $0.00 for AWS and less than $0.01 for Azure. Usage reporting can lag. These are portal observations. The final bill, AWS credit eligibility for individual charges, and submission screenshots remain pending.

Pricing sources. [AWS Price List API](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/price-changes.html) · [Stockholm API Gateway rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonApiGateway/current/eu-north-1/index.json) · [Stockholm Lambda rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSLambda/current/eu-north-1/index.json) · [Stockholm DynamoDB rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonDynamoDB/current/eu-north-1/index.json) · [Stockholm S3 rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/eu-north-1/index.json) · [Stockholm Secrets Manager rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSSecretsManager/current/eu-north-1/index.json) · [Stockholm CloudWatch rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonCloudWatch/current/eu-north-1/index.json) · [Stockholm transfer rates](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSDataTransfer/current/eu-north-1/index.json) · [Azure Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices) · [Azure Blob pricing](https://azure.microsoft.com/en-us/pricing/details/storage/blobs/) · [Azure bandwidth](https://azure.microsoft.com/en-us/pricing/details/bandwidth/)

## Operating limits

- A 2 MiB upload cap bounds S3 storage per dataset and the work per analyzer event. The API throttles at 8 requests per second with a burst of 16. The analyzer has a 35-second timeout, two retries, and a five-minute event age limit. Seven-day CloudWatch retention controls log growth.
- Lambda concurrency remains unreserved by default so accounts with low initial quotas can deploy. To reserve 5 API and 2 analyzer slots after verifying sufficient headroom, use `reserve_concurrency=true` in a reviewed AWS plan. AWS retains 100 unreserved slots when allocating reservations. [Lambda reserved concurrency](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html)
- The operator confirmed a $5 AWS monthly budget with two alerts and verified email delivery registration, and a $5 Azure monthly budget with $1 and $5 actual-cost alerts. Budgets send notifications. Check both billing dashboards and retire the demo with the [cleanup steps](DEPLOYMENT.md#rollback-and-cleanup).
