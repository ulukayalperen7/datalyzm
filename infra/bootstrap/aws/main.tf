terraform {
  required_version = "~> 1.14"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
  backend "azurerm" {
    use_azuread_auth = true
  }
}

variable "aws_account_id" {
  type    = string
  default = "040832393314"
}

variable "aws_region" {
  type    = string
  default = "eu-north-1"
}

variable "environment" {
  type    = string
  default = "demo"
}

variable "deployed_api_id" {
  description = "Pin API Gateway permissions to the deployed HTTP API. Use null only during an approved first deployment."
  type        = string
  default     = "cu90csijo8"

  validation {
    condition     = var.deployed_api_id == null || can(regex("^[a-z0-9]{10}$", var.deployed_api_id))
    error_message = "Use the deployed 10-character HTTP API ID, or null for first deployment."
  }
}

provider "aws" {
  region              = var.aws_region
  allowed_account_ids = [var.aws_account_id]
  default_tags {
    tags = { Project = "Datalyzm", Environment = var.environment, ManagedBy = "Terraform" }
  }
}

locals {
  prefix         = "datalyzm-${var.environment}"
  regional_arn   = "arn:aws:%s:${var.aws_region}:${var.aws_account_id}:%s"
  bucket_arn     = "arn:aws:s3:::${local.prefix}-${var.aws_account_id}-${var.aws_region}-datasets"
  table_arn      = format(local.regional_arn, "dynamodb", "table/${local.prefix}-datasets")
  secret_arn     = format(local.regional_arn, "secretsmanager", "secret:${local.prefix}/analysis-integrity-??????")
  gateway_arn    = "arn:aws:apigateway:${var.aws_region}::"
  http_api_arn   = "${local.gateway_arn}/apis/${coalesce(var.deployed_api_id, "*")}"
  v2_api_arn     = "${local.gateway_arn}/v2/apis/${coalesce(var.deployed_api_id, "*")}"
  tag_arn_prefix = "${local.gateway_arn}/tags"
  functions      = toset(["api", "analyzer"])
  lambda_arns    = [for function in local.functions : format(local.regional_arn, "lambda", "function:${local.prefix}-${function}")]
  log_group_arns = [for function in local.functions : format(local.regional_arn, "logs", "log-group:/aws/lambda/${local.prefix}-${function}")]
}

resource "aws_iam_role" "runtime" {
  for_each = local.functions
  name     = "${local.prefix}-${each.key}-execution"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "runtime" {
  for_each = local.functions
  name     = "project-runtime"
  role     = aws_iam_role.runtime[each.key].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Effect   = "Allow"
        Resource = format(local.regional_arn, "logs", "log-group:/aws/lambda/${local.prefix}-${each.key}:log-stream:*")
      },
      {
        Action = concat(["dynamodb:GetItem", "dynamodb:UpdateItem"],
        each.key == "api" ? ["dynamodb:Query", "dynamodb:PutItem", "dynamodb:DeleteItem"] : [])
        Effect   = "Allow"
        Resource = local.table_arn
      },
      {
        Action   = concat(["s3:DeleteObject"], each.key == "api" ? ["s3:PutObject"] : ["s3:GetObject"])
        Effect   = "Allow"
        Resource = "${local.bucket_arn}/datasets/*"
      },
      {
        Action   = "secretsmanager:GetSecretValue"
        Effect   = "Allow"
        Resource = local.secret_arn
      },
    ]
  })
}

# The existing federated role is referenced by name. Its trust policy stays external.
resource "aws_iam_role_policy" "deploy" {
  name = "${local.prefix}-resources"
  role = "datalyzm-github-deploy"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [for statement in [
      {
        Sid       = "PassOnlyProjectRuntimeRolesToLambda"
        Effect    = "Allow"
        Action    = ["iam:PassRole"]
        Resource  = [for function in local.functions : "arn:aws:iam::${var.aws_account_id}:role/${local.prefix}-${function}-execution"]
        Condition = { StringEquals = { "iam:PassedToService" = "lambda.amazonaws.com" } }
      },
      {
        Sid    = "ProjectLambda"
        Effect = "Allow"
        Action = [
          "lambda:CreateFunction", "lambda:GetFunction", "lambda:GetFunctionConfiguration",
          "lambda:ListVersionsByFunction", "lambda:GetFunctionCodeSigningConfig",
          "lambda:DeleteFunction", "lambda:UpdateFunctionCode", "lambda:UpdateFunctionConfiguration",
          "lambda:ListTags", "lambda:TagResource", "lambda:UntagResource",
          "lambda:GetFunctionConcurrency", "lambda:PutFunctionConcurrency", "lambda:DeleteFunctionConcurrency",
          "lambda:GetPolicy", "lambda:AddPermission", "lambda:RemovePermission",
          "lambda:PutFunctionEventInvokeConfig", "lambda:GetFunctionEventInvokeConfig",
          "lambda:UpdateFunctionEventInvokeConfig", "lambda:DeleteFunctionEventInvokeConfig"
        ]
        Resource = local.lambda_arns
      },
      {
        Sid    = "ProjectTable"
        Effect = "Allow"
        Action = [
          "dynamodb:CreateTable", "dynamodb:DescribeTable", "dynamodb:UpdateTable",
          "dynamodb:DeleteTable", "dynamodb:ListTagsOfResource", "dynamodb:TagResource",
          "dynamodb:UntagResource", "dynamodb:DescribeContinuousBackups", "dynamodb:DescribeTimeToLive",
          "dynamodb:DescribeContributorInsights"
        ]
        Resource = local.table_arn
      },
      {
        Sid    = "ProjectBucketConfiguration"
        Effect = "Allow"
        Action = [
          "s3:CreateBucket", "s3:DeleteBucket", "s3:GetBucket*", "s3:ListBucket",
          "s3:GetLifecycleConfiguration", "s3:GetReplicationConfiguration", "s3:GetEncryptionConfiguration",
          "s3:PutBucketPublicAccessBlock", "s3:PutBucketCORS", "s3:PutBucketPolicy",
          "s3:DeleteBucketPolicy", "s3:PutBucketTagging", "s3:PutEncryptionConfiguration",
          "s3:PutBucketNotification", "s3:TagResource", "s3:UntagResource", "s3:ListTagsForResource",
          "s3:DeleteBucketTagging"
        ]
        Resource = local.bucket_arn
      },
      {
        Sid    = "ProjectSecretMetadata"
        Effect = "Allow"
        Action = [
          "secretsmanager:CreateSecret", "secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy",
          "secretsmanager:TagResource", "secretsmanager:UntagResource", "secretsmanager:DeleteSecret"
        ]
        Resource = local.secret_arn
      },
      {
        Sid       = "ListLogGroupsForProviderRefresh"
        Effect    = "Allow"
        Action    = "logs:DescribeLogGroups"
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestedRegion" = var.aws_region } }
      },
      {
        Sid    = "ProjectLogGroupConfiguration"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup", "logs:DeleteLogGroup", "logs:PutRetentionPolicy", "logs:DeleteRetentionPolicy",
          "logs:TagResource", "logs:UntagResource", "logs:ListTagsForResource",
          "logs:TagLogGroup", "logs:UntagLogGroup", "logs:ListTagsLogGroup"
        ]
        Resource = concat(local.log_group_arns, [for arn in local.log_group_arns : "${arn}:*"])
      },
      {
        Sid       = "CreateTaggedHttpApi"
        Effect    = "Allow"
        Action    = "apigateway:POST"
        Resource  = "${local.gateway_arn}/apis"
        Condition = { StringEquals = { "aws:RequestTag/Project" = "Datalyzm" } }
      },
      {
        Sid    = "ApplyInitialHttpApiTags"
        Effect = "Allow"
        Action = "apigateway:POST"
        Resource = var.deployed_api_id == null ? ["${local.tag_arn_prefix}/${urlencode("${local.gateway_arn}/v2/apis/")}*"] : [
          "${local.tag_arn_prefix}/${urlencode(local.v2_api_arn)}",
          "${local.tag_arn_prefix}/${urlencode("${local.v2_api_arn}/stages/")}*"
        ]
        Condition = {
          StringEquals = {
            "aws:RequestTag/Project"     = "Datalyzm"
            "aws:RequestTag/Environment" = var.environment
            "aws:RequestTag/ManagedBy"   = "Terraform"
          }
          "ForAllValues:StringEquals" = { "aws:TagKeys" = ["Project", "Environment", "ManagedBy"] }
        }
      },
      {
        Sid      = "TagInitialHttpApiStage"
        Effect   = "Allow"
        Action   = "apigateway:TagResource"
        Resource = "${local.http_api_arn}/stages"
        Condition = {
          StringEquals = { "aws:RequestedRegion" = var.aws_region }
          StringEqualsIfExists = {
            "aws:RequestTag/Project"  = "Datalyzm"
            "aws:ResourceTag/Project" = "Datalyzm"
          }
        }
      },
      {
        Sid       = "ManageTaggedProjectHttpApi"
        Effect    = "Allow"
        Action    = ["apigateway:GET", "apigateway:PATCH", "apigateway:DELETE"]
        Resource  = local.http_api_arn
        Condition = { StringEquals = { "aws:ResourceTag/Project" = "Datalyzm" } }
      },
      {
        Sid    = "ManageHttpApiChildResources"
        Effect = "Allow"
        Action = ["apigateway:GET", "apigateway:POST", "apigateway:PATCH", "apigateway:DELETE"]
        Resource = flatten([for child in ["integrations", "routes", "stages"] : [
          "${local.http_api_arn}/${child}", "${local.http_api_arn}/${child}/*"
        ]])
      },
      {
        Sid    = "ReadHttpApiTags"
        Effect = "Allow"
        Action = "apigateway:GET"
        Resource = var.deployed_api_id == null ? ["${local.tag_arn_prefix}/*"] : flatten([
          for arn in [local.http_api_arn, local.v2_api_arn] : [
            "${local.tag_arn_prefix}/${urlencode(arn)}",
            "${local.tag_arn_prefix}/${urlencode("${arn}/stages/")}*"
          ]
        ])
      }
    ] : statement if statement.Sid != "CreateTaggedHttpApi" || var.deployed_api_id == null]
  })
  depends_on = [aws_iam_role_policy.runtime]
}

output "deployment_role_name" {
  value = aws_iam_role_policy.deploy.role
}
