"""Validate the saved plan for the initial AWS deployment or its reviewed recovery."""

import argparse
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
RECOVERY_ADDITIONS = {
    "aws_apigatewayv2_api.app",
    "aws_apigatewayv2_integration.api",
    "aws_apigatewayv2_route.app",
    "aws_apigatewayv2_stage.app",
    "aws_lambda_function_event_invoke_config.analyzer",
    "aws_lambda_permission.gateway",
    "aws_lambda_permission.s3",
    "aws_s3_bucket_notification.datasets",
}
API_FUNCTION = 'aws_lambda_function.app["api"]'
CODE_METADATA = {"code_sha256", "last_modified", "source_code_size", "source_code_hash"}


def contains_unknown(value: object) -> bool:
    if isinstance(value, dict):
        return any(contains_unknown(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_unknown(item) for item in value)
    return value is not False


def approved(plan: object, *, recovery: bool = False, api_package_hash: str | None = None) -> bool:
    if (
        (recovery and api_package_hash is not None)
        or not isinstance(plan, dict)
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

    creates = set() if api_package_hash is not None else RECOVERY_ADDITIONS if recovery else EXPECTED_RESOURCES
    resources = {}
    for resource in changes:
        if not isinstance(resource, dict):
            return False
        address = resource.get("address")
        change = resource.get("change")
        if (
            not isinstance(address, str)
            or address not in EXPECTED_RESOURCES
            or address in resources
            or resource.get("mode") != "managed"
            or resource.get("provider_name") != "registry.terraform.io/hashicorp/aws"
            or any(key in resource for key in ("previous_address", "deposed"))
            or not isinstance(change, dict)
            or "importing" in change
            or change.get("replace_paths")
            or "before" not in change
            or not isinstance(change.get("after"), dict)
            or change["after"].get("region") != REGION
        ):
            return False
        if address in creates:
            if change.get("actions") != ["create"] or change["before"] is not None:
                return False
        elif address == API_FUNCTION and api_package_hash is not None:
            before, after = change["before"], change["after"]
            unknown = change.get("after_unknown", {})
            if (
                change.get("actions") != ["update"]
                or not isinstance(before, dict)
                or not isinstance(unknown, dict)
                or any(contains_unknown(value) for key, value in unknown.items() if key not in CODE_METADATA)
                or before.get("source_code_hash") == api_package_hash
                or after.get("source_code_hash") != api_package_hash
                or {key: value for key, value in before.items() if key not in CODE_METADATA}
                != {key: value for key, value in after.items() if key not in CODE_METADATA}
            ):
                return False
        elif change.get("actions") != ["no-op"] or change["before"] != change["after"]:
            return False
        resources[address] = change["after"]

    for name in ("api", "analyzer"):
        function = resources[f'aws_lambda_function.app["{name}"]']
        if (
            function.get("function_name") != f"datalyzm-demo-{name}"
            or function.get("role") != f"arn:aws:iam::{ACCOUNT}:role/datalyzm-demo-{name}-execution"
            or function.get("runtime") != "python3.13"
            or function.get("architectures") != ["x86_64"]
            or function.get("reserved_concurrent_executions") != -1
        ):
            return False
    return True


def main(*, recovery: bool = False, api_package_hash: str | None = None) -> int:
    try:
        plan = json.load(sys.stdin)
    except (ValueError, RecursionError):
        plan = None
    if not approved(plan, recovery=recovery, api_package_hash=api_package_hash):
        print("AWS apply blocked: saved plan does not match the approved application scope.", file=sys.stderr)
        return 1
    if api_package_hash is not None:
        print("Verified AWS API package plan: 18 preserved, 1 code update, 0 additions, 0 deletions.")
    elif recovery:
        print("Verified AWS recovery plan: 8 additions, 11 preserved, 0 changes, 0 deletions.")
    else:
        print("Verified AWS application plan: 19 additions, 0 changes, 0 deletions.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--recovery", action="store_true")
    scope.add_argument("--api-package-hash")
    sys.exit(main(**vars(parser.parse_args())))
