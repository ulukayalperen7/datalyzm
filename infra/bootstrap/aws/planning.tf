# The GitHub environment is restricted to main. This subject cannot assume the deployment role.
resource "aws_iam_role" "plan" {
  count = var.deployed_api_id == null ? 0 : 1
  name  = "datalyzm-github-plan"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = "arn:aws:iam::${var.aws_account_id}:oidc-provider/token.actions.githubusercontent.com" }
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "repo:ulukayalperen7@163351170/datalyzm@1494122667:environment:datalyzm-plan"
      } }
    }]
  })
}

resource "aws_iam_role_policy" "plan" {
  count = length(aws_iam_role.plan)
  name  = "${local.prefix}-plan-read"
  role  = aws_iam_role.plan[count.index].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "lambda:GetFunction", "lambda:GetFunctionConfiguration", "lambda:ListVersionsByFunction",
          "lambda:GetFunctionCodeSigningConfig", "lambda:ListTags", "lambda:GetFunctionConcurrency",
          "lambda:GetPolicy", "lambda:GetFunctionEventInvokeConfig"
        ]
        Resource = local.lambda_arns
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:DescribeTable", "dynamodb:ListTagsOfResource", "dynamodb:DescribeContinuousBackups",
          "dynamodb:DescribeTimeToLive", "dynamodb:DescribeContributorInsights"
        ]
        Resource = local.table_arn
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket", "s3:GetBucket*", "s3:GetLifecycleConfiguration",
          "s3:GetReplicationConfiguration", "s3:GetEncryptionConfiguration", "s3:ListTagsForResource"
        ]
        Resource = local.bucket_arn
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy"]
        Resource = local.secret_arn
      },
      {
        Effect    = "Allow"
        Action    = "logs:DescribeLogGroups"
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestedRegion" = var.aws_region } }
      },
      {
        Effect   = "Allow"
        Action   = ["logs:ListTagsForResource", "logs:ListTagsLogGroup"]
        Resource = concat(local.log_group_arns, [for arn in local.log_group_arns : "${arn}:*"])
      },
      {
        Effect = "Allow"
        Action = "apigateway:GET"
        Resource = concat(
          [local.http_api_arn],
          flatten([for child in ["integrations", "routes", "stages"] : ["${local.http_api_arn}/${child}", "${local.http_api_arn}/${child}/*"]]),
          flatten([for arn in [local.http_api_arn, local.v2_api_arn] : [
            "${local.tag_arn_prefix}/${urlencode(arn)}", "${local.tag_arn_prefix}/${urlencode("${arn}/stages/")}*"
          ]])
        )
      }
    ]
  })
}
