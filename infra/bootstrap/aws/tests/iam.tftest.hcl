mock_provider "aws" {}

run "deployment_role_boundaries" {
  command = plan

  assert {
    condition = (
      aws_iam_role_policy.deploy.role == "datalyzm-github-deploy" &&
      toset(keys(aws_iam_role.runtime)) == toset(["api", "analyzer"])
    )
    error_message = "Preserve the existing deployment role and separate execution roles."
  }

  assert {
    condition = toset([for action in flatten([
      for statement in jsondecode(aws_iam_role_policy.deploy.policy).Statement : statement.Action
    ]) : action if startswith(action, "iam:")]) == toset(["iam:PassRole"])
    error_message = "The deployment policy should only allow passing roles in IAM."
  }

  assert {
    condition = toset(flatten([
      for statement in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      statement.Action if statement.Sid == "ReadHttpApiTags"
    ])) == toset(["apigateway:GET"])
    error_message = "The deployment role must not be able to retag other APIs through the tag endpoint."
  }

  assert {
    condition = alltrue(flatten([
      for statement in jsondecode(aws_iam_role_policy.plan[0].policy).Statement : [
        for action in flatten([statement.Action]) : can(regex("^[a-z0-9]+:(get|list|describe)", lower(action)))
      ]
    ]))
    error_message = "The pull request planning role must have read-only AWS permissions."
  }
}

run "deployed_api_scope" {
  command = plan

  variables {
    deployed_api_id = "testapi123"
  }

  assert {
    condition = alltrue(flatten([
      for statement in jsondecode(aws_iam_role_policy.deploy.policy).Statement : [
        for arn in flatten([statement.Resource]) :
        strcontains(arn, "/apis/testapi123") || strcontains(arn, "%2Fapis%2Ftestapi123")
      ] if anytrue([for action in flatten([statement.Action]) : startswith(action, "apigateway:")])
    ]))
    error_message = "Every API Gateway permission must be pinned to the deployed HTTP API ID."
  }
}

run "first_api_deployment" {
  command = plan

  variables {
    deployed_api_id = null
  }

  assert {
    condition = anytrue([
      for statement in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      statement.Sid == "CreateTaggedHttpApi"
    ])
    error_message = "An explicitly approved first deployment must be able to create the tagged HTTP API."
  }
}
