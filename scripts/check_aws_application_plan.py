"""Validate the saved Terraform plan for the initial AWS demo deployment."""

import json
import sys

ACCOUNT = "040832393314"
REGION = "eu-north-1"
EXPECTED_VARIABLES = {
    "aws_account_id": ACCOUNT,
    "aws_region": REGION,
    "environment": "demo",
    "website_origin": "https://datalyzmweb68a24d37.z16.web.core.windows.net",
    "enable_localhost": False,
    "reserve_concurrency": False,
    "entra_tenant_id": "5028863c-4ab2-4b1e-a0a0-f97fc4963c82",
    "entra_api_client_id": "7794f600-f0e8-4025-93af-25f8f3325dff",
    "entra_web_client_id": "c165a626-1212-4150-afa2-d990f4dd2fcf",
}
EXPECTED_RESOURCES = {
    "aws_apigatewayv2_api.app",
    "aws_apigatewayv2_integration.api",
    "aws_apigatewayv2_route.app",
    "aws_apigatewayv2_stage.app",
    'aws_cloudwatch_log_group.functions["analyzer"]',
    'aws_cloudwatch_log_group.functions["api"]',
    "aws_dynamodb_table.datasets",
    'aws_lambda_function.app["analyzer"]',
    'aws_lambda_function.app["api"]',
    "aws_lambda_function_event_invoke_config.analyzer",
    "aws_lambda_permission.gateway",
    "aws_lambda_permission.s3",
    "aws_s3_bucket.datasets",
    "aws_s3_bucket_cors_configuration.datasets",
    "aws_s3_bucket_notification.datasets",
    "aws_s3_bucket_policy.datasets",
    "aws_s3_bucket_public_access_block.datasets",
    "aws_s3_bucket_server_side_encryption_configuration.datasets",
    "aws_secretsmanager_secret.analysis",
}


def approved(plan: object) -> bool:
    if (
        not isinstance(plan, dict)
        or plan.get("format_version") != "1.2"
        or plan.get("applyable") is not True
        or plan.get("complete") is not True
        or plan.get("errored") is not False
        or any(plan.get(key) for key in ("resource_drift", "deferred_changes", "action_invocations"))
    ):
        return False

    variables = plan.get("variables")
    if not isinstance(variables, dict):
        return False
    for name, expected in EXPECTED_VARIABLES.items():
        actual = variables.get(name)
        # Terraform saves the raw TF_VAR string before converting the typed input to bool.
        if name == "enable_localhost" and actual == {"value": "false"}:
            continue
        if actual != {"value": expected} or type(actual["value"]) is not type(expected):
            return False

    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(EXPECTED_RESOURCES):
        return False

    additions = {}
    for resource in changes:
        if not isinstance(resource, dict):
            return False
        address = resource.get("address")
        change = resource.get("change")
        if (
            not isinstance(address, str)
            or address not in EXPECTED_RESOURCES
            or address in additions
            or resource.get("mode") != "managed"
            or resource.get("provider_name") != "registry.terraform.io/hashicorp/aws"
            or any(key in resource for key in ("previous_address", "deposed"))
            or not isinstance(change, dict)
            or change.get("actions") != ["create"]
            or "importing" in change
            or change.get("replace_paths")
            or "before" not in change
            or change["before"] is not None
            or not isinstance(change.get("after"), dict)
            or change["after"].get("region") != REGION
        ):
            return False
        additions[address] = change["after"]

    for name in ("api", "analyzer"):
        function = additions[f'aws_lambda_function.app["{name}"]']
        if (
            function.get("function_name") != f"datalyzm-demo-{name}"
            or function.get("role") != f"arn:aws:iam::{ACCOUNT}:role/datalyzm-demo-{name}-execution"
            or function.get("runtime") != "python3.13"
            or function.get("architectures") != ["x86_64"]
            or function.get("reserved_concurrent_executions") != -1
        ):
            return False
    return True


def main() -> int:
    try:
        plan = json.load(sys.stdin)
    except (ValueError, RecursionError):
        plan = None
    if not approved(plan):
        print("AWS apply blocked: saved plan does not match the approved application scope.", file=sys.stderr)
        return 1
    print("Verified AWS application plan: 19 additions, 0 changes, 0 deletions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
