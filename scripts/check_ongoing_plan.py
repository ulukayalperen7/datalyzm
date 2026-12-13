"""Allow no-ops and narrowly scoped updates to the existing demo stacks."""

import argparse
import json
import sys

from scripts.check_aws_application_plan import (
    EXPECTED_RESOURCES,
    EXPECTED_VARIABLES,
    contains_unknown,
)
from scripts.check_azure_hosting_plan import (
    ENDPOINT_ADDRESS,
    SITE_ADDRESS,
    SITE_BODY,
    SITE_NAME,
    SITE_PARENT,
    WEBSITE_ADDRESS,
    WEBSITE_BODY,
    WEBSITE_ID,
)

AWS_PROVIDER = "registry.terraform.io/hashicorp/aws"
AZURE_PROVIDER = "registry.terraform.io/azure/azapi"
AZURE_ADDRESSES = {SITE_ADDRESS, WEBSITE_ADDRESS}
LAMBDA_METADATA = {"code_sha256", "last_modified", "source_code_size"}
AZURE_TAGS = {"Project": "Datalyzm", "Environment": "demo", "ManagedBy": "Terraform"}


def without(values, keys):
    return {key: value for key, value in values.items() if key not in keys}


def aws_update(address, before, after, unknown, package_hashes):
    if address in package_hashes:
        permitted = LAMBDA_METADATA | {"source_code_hash", "description"}
        fingerprint = package_hashes[address]
        if after.get("source_code_hash") != fingerprint:
            return False
        if before.get("source_code_hash") == fingerprint and before.get("description") == after.get("description"):
            return False
    elif address in {"aws_apigatewayv2_api.app", "aws_apigatewayv2_stage.app", "aws_apigatewayv2_integration.api"}:
        permitted = {"description"}
        if before.get("description") == after.get("description"):
            return False
    else:
        return False
    return without(before, permitted) == without(after, permitted) and not any(
        contains_unknown(value) for key, value in unknown.items() if key not in permitted - {"source_code_hash", "description"}
    )


def azure_update(address, before, after, unknown):
    if address != SITE_ADDRESS or without(before, {"tags", "output"}) != without(after, {"tags", "output"}):
        return False
    tags = after.get("tags")
    return (
        isinstance(tags, dict)
        and without(tags, {"Description"}) == AZURE_TAGS
        and before.get("tags") != tags
        and not any(contains_unknown(value) for key, value in unknown.items() if key != "output")
    )


def review(plan, stack, package_hashes):
    if (
        plan.get("format_version") != "1.2"
        or plan.get("complete") is not True
        or plan.get("errored") is not False
        or any(plan.get(key) for key in ("resource_drift", "deferred_changes", "action_invocations"))
        or any(change.get("actions") != ["no-op"] for change in plan.get("output_changes", {}).values())
    ):
        raise ValueError("Unexpected plan status, drift, or output changes.")
    if stack == "aws":
        actual = plan["variables"]
        for key, value in EXPECTED_VARIABLES.items():
            raw = actual[key]["value"]
            if key == "enable_localhost" and raw == "false":
                continue
            if type(raw) is not type(value) or raw != value:
                raise ValueError("Unexpected AWS deployment input.")

    allowed = EXPECTED_RESOURCES if stack == "aws" else AZURE_ADDRESSES
    provider = AWS_PROVIDER if stack == "aws" else AZURE_PROVIDER
    seen = {}
    updates = 0
    for resource in plan.get("resource_changes", []):
        address, change = resource["address"], resource["change"]
        if (
            resource["provider_name"] != provider
            or any(key in resource for key in ("previous_address", "deposed"))
            or "importing" in change or change.get("replace_paths")
        ):
            raise ValueError("Unexpected provider, move, import, or replacement.")
        before, after = change["before"], change["after"]
        if stack == "azure" and address == ENDPOINT_ADDRESS and resource["mode"] == "data":
            if change["actions"] != ["no-op"] or before != after:
                raise ValueError("Unexpected Azure endpoint read.")
            continue
        if address not in allowed or address in seen or resource["mode"] != "managed":
            raise ValueError("Unexpected Terraform resource address.")
        if not isinstance(before, dict) or not isinstance(after, dict):
            raise ValueError("Resources must already exist.")
        seen[address] = after
        actions, unknown = change["actions"], change.get("after_unknown", {})
        if actions == ["no-op"] and before == after and not contains_unknown(unknown):
            continue
        if actions != ["update"] or not isinstance(unknown, dict):
            raise ValueError("Only an in-place update can be applied.")
        if not (aws_update(address, before, after, unknown, package_hashes) if stack == "aws"
                else azure_update(address, before, after, unknown)):
            raise ValueError("Update falls outside the approved scope.")
        updates += 1
    if seen.keys() != allowed or (updates > 0 and plan.get("applyable") is not True):
        raise ValueError("Managed resource inventory or applyability differs.")
    if stack == "azure":
        site, website = seen[SITE_ADDRESS], seen[WEBSITE_ADDRESS]
        if (
            site.get("name") != SITE_NAME or site.get("parent_id") != SITE_PARENT
            or site.get("location") != "northeurope" or site.get("body") != SITE_BODY
            or website.get("resource_id") != WEBSITE_ID or website.get("body") != WEBSITE_BODY
            or without(site.get("tags", {}), {"Description"}) != AZURE_TAGS
        ):
            raise ValueError("Azure hosting identity or security settings differ.")
    return updates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stack", choices=("azure", "aws"))
    parser.add_argument("--api-hash")
    parser.add_argument("--analyzer-hash")
    args = parser.parse_args()
    if args.stack == "aws" and not all((args.api_hash, args.analyzer_hash)):
        parser.error("AWS package hashes are required.")
    hashes = {f'aws_lambda_function.app["{name}"]': value for name, value in (
        ("api", args.api_hash), ("analyzer", args.analyzer_hash)
    )}
    try:
        updates = review(json.load(sys.stdin), args.stack, hashes)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print("Plan blocked by the ongoing deployment policy.", file=sys.stderr)
        return 1
    print(updates)
    return 0


if __name__ == "__main__":
    sys.exit(main())
