mock_provider "aws" {}

run "demo_configuration" {
  command = plan

  variables {
    website_origin = "https://datalyzmwebexample.z12.web.core.windows.net"
  }

  assert {
    condition = (
      aws_s3_bucket_public_access_block.datasets.block_public_acls &&
      aws_s3_bucket_public_access_block.datasets.block_public_policy &&
      aws_s3_bucket_public_access_block.datasets.ignore_public_acls &&
      aws_s3_bucket_public_access_block.datasets.restrict_public_buckets
    )
    error_message = "Every S3 public access block must be enabled."
  }

  assert {
    condition = (
      toset(aws_apigatewayv2_api.app.cors_configuration[0].allow_origins) == toset([var.website_origin]) &&
      toset(one(aws_s3_bucket_cors_configuration.datasets.cors_rule).allowed_origins) == toset([var.website_origin])
    )
    error_message = "Both AWS endpoints must use the exact deployed origin by default."
  }

  assert {
    condition = (
      aws_lambda_function.app["analyzer"].runtime == "python3.13" &&
      one(aws_lambda_function.app["analyzer"].architectures) == "x86_64" &&
      aws_lambda_function.app["analyzer"].timeout < 50 &&
      toset(one(aws_s3_bucket_notification.datasets.lambda_function).events) == toset(["s3:ObjectCreated:Put"])
    )
    error_message = "The analyzer package, lease and S3 trigger must agree."
  }
}
