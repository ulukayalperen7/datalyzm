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
}
