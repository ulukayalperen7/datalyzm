output "api_url" {
  value = aws_apigatewayv2_stage.app.invoke_url
}

output "dataset_bucket" {
  value = aws_s3_bucket.datasets.id
}

output "dataset_table" {
  value = aws_dynamodb_table.datasets.name
}

output "analysis_secret_arn" {
  value = aws_secretsmanager_secret.analysis.arn
}
