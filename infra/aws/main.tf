locals {
  prefix  = "datalyzm-${var.environment}"
  bucket  = "${local.prefix}-${var.aws_account_id}-${var.aws_region}-datasets"
  origins = concat([var.website_origin], var.enable_localhost ? ["http://localhost:5173"] : [])
  functions = {
    api = {
      handler = "backend.app.handler"
      memory  = 384
      timeout = 25
    }
    analyzer = {
      handler = "functions.analyzer.handler.handler"
      memory  = 512
      timeout = 35
    }
  }
  application_env = {
    DATASET_TABLE       = aws_dynamodb_table.datasets.name
    DATASET_BUCKET      = aws_s3_bucket.datasets.id
    ANALYSIS_SECRET_ARN = aws_secretsmanager_secret.analysis.arn
  }
}

resource "aws_dynamodb_table" "datasets" {
  name         = "${local.prefix}-datasets"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "owner"
  range_key    = "id"

  attribute {
    name = "owner"
    type = "S"
  }
  attribute {
    name = "id"
    type = "S"
  }
}

resource "aws_s3_bucket" "datasets" {
  bucket = local.bucket
}

resource "aws_s3_bucket_public_access_block" "datasets" {
  bucket                  = aws_s3_bucket.datasets.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "datasets" {
  bucket = aws_s3_bucket.datasets.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_cors_configuration" "datasets" {
  bucket = aws_s3_bucket.datasets.id
  cors_rule {
    allowed_origins = local.origins
    allowed_methods = ["PUT"]
    allowed_headers = ["content-type", "content-length", "if-none-match"]
    max_age_seconds = 300
  }
}

resource "aws_s3_bucket_policy" "datasets" {
  bucket = aws_s3_bucket.datasets.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource  = [aws_s3_bucket.datasets.arn, "${aws_s3_bucket.datasets.arn}/*"]
        Condition = { Bool = { "aws:SecureTransport" = "false", "aws:PrincipalIsAWSService" = "false" } }
      },
      {
        Sid       = "RequireConditionalPut"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${aws_s3_bucket.datasets.arn}/datasets/*"
        Condition = { Null = { "s3:if-none-match" = "true" } }
      }
    ]
  })
  depends_on = [aws_s3_bucket_public_access_block.datasets]
}

resource "aws_secretsmanager_secret" "analysis" {
  name                    = "${local.prefix}/analysis-integrity"
  description             = "Base64 HMAC-SHA-256 analysis signing key, seeded out of band"
  recovery_window_in_days = 7
}

resource "aws_cloudwatch_log_group" "functions" {
  for_each          = local.functions
  name              = "/aws/lambda/${local.prefix}-${each.key}"
  retention_in_days = 7
}

resource "aws_lambda_function" "app" {
  for_each                       = local.functions
  function_name                  = "${local.prefix}-${each.key}"
  role                           = "arn:aws:iam::${var.aws_account_id}:role/${local.prefix}-${each.key}-execution"
  filename                       = "${path.root}/../../build/${each.key}.zip"
  source_code_hash               = filebase64sha256("${path.root}/../../build/${each.key}.zip")
  handler                        = each.value.handler
  runtime                        = "python3.13"
  architectures                  = ["x86_64"]
  memory_size                    = each.value.memory
  timeout                        = each.value.timeout
  reserved_concurrent_executions = var.reserve_concurrency ? (each.key == "api" ? 5 : 2) : -1

  environment {
    variables = merge(local.application_env, each.key == "api" ? {
      ENTRA_TENANT_ID     = var.entra_tenant_id
      ENTRA_API_CLIENT_ID = var.entra_api_client_id
      ENTRA_WEB_CLIENT_ID = var.entra_web_client_id
    } : {})
  }

  depends_on = [aws_cloudwatch_log_group.functions]
}

resource "aws_lambda_function_event_invoke_config" "analyzer" {
  function_name                = aws_lambda_function.app["analyzer"].function_name
  maximum_event_age_in_seconds = 300
  maximum_retry_attempts       = 2
}

resource "aws_lambda_permission" "s3" {
  statement_id   = "AllowDatasetNotifications"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.app["analyzer"].function_name
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.datasets.arn
  source_account = var.aws_account_id
}

resource "aws_s3_bucket_notification" "datasets" {
  bucket = aws_s3_bucket.datasets.id
  lambda_function {
    lambda_function_arn = aws_lambda_function.app["analyzer"].arn
    events              = ["s3:ObjectCreated:Put"]
    filter_prefix       = "datasets/"
    filter_suffix       = ".csv"
  }
  depends_on = [aws_lambda_permission.s3, aws_lambda_function_event_invoke_config.analyzer]
}

resource "aws_apigatewayv2_api" "app" {
  name          = "${local.prefix}-http"
  protocol_type = "HTTP"
  cors_configuration {
    allow_origins = local.origins
    allow_methods = ["GET", "POST", "PATCH", "DELETE", "OPTIONS"]
    allow_headers = ["authorization", "content-type"]
    max_age       = 300
  }
}

resource "aws_apigatewayv2_stage" "app" {
  api_id      = aws_apigatewayv2_api.app.id
  name        = "$default"
  auto_deploy = true
  default_route_settings {
    throttling_burst_limit = 16
    throttling_rate_limit  = 8
  }
}

resource "aws_apigatewayv2_integration" "api" {
  api_id                 = aws_apigatewayv2_api.app.id
  integration_type       = "AWS_PROXY"
  integration_method     = "POST"
  integration_uri        = aws_lambda_function.app["api"].invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 28000
}

resource "aws_apigatewayv2_route" "app" {
  api_id    = aws_apigatewayv2_api.app.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.api.id}"
}

resource "aws_lambda_permission" "gateway" {
  statement_id  = "AllowProjectGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.app["api"].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.app.execution_arn}/$default/*"
}
