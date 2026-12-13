"""Validate the saved Terraform plan for initial Azure demo hosting."""

import json
import sys

SITE_ADDRESS = "azapi_resource.site"
WEBSITE_ADDRESS = "azapi_update_resource.static_website"
ENDPOINT_ADDRESS = "data.azapi_resource.site"
SITE_TYPE = "Microsoft.Storage/storageAccounts@2025-06-01"
SITE_PARENT = (
    "/subscriptions/68a24d37-0e0c-4f9c-883d-7d512a69fbd1"
    "/resourceGroups/datalyzm-demo-web-rg"
)
SITE_NAME = "datalyzmweb68a24d37"
WEBSITE_ID = f"{SITE_PARENT}/providers/Microsoft.Storage/storageAccounts/{SITE_NAME}/blobServices/default"
SITE_BODY = {
    "kind": "StorageV2",
    "sku": {"name": "Standard_LRS"},
    "properties": {
        "accessTier": "Hot",
        "allowBlobPublicAccess": False,
        "allowSharedKeyAccess": False,
        "defaultToOAuthAuthentication": True,
        "minimumTlsVersion": "TLS1_2",
        "publicNetworkAccess": "Enabled",
        "supportsHttpsTrafficOnly": True,
    },
}
WEBSITE_BODY = {"properties": {"staticWebsite": {"enabled": True, "indexDocument": "index.html"}}}
EXPECTED_ACTIONS = {
    SITE_ADDRESS: ("managed", ["create"]),
    WEBSITE_ADDRESS: ("managed", ["create"]),
    ENDPOINT_ADDRESS: ("data", ["read"]),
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

    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(EXPECTED_ACTIONS):
        return False

    planned = {}
    for resource in changes:
        if not isinstance(resource, dict):
            return False
        address = resource.get("address")
        change = resource.get("change")
        if (
            not isinstance(address, str)
            or address not in EXPECTED_ACTIONS
            or address in planned
            or any(key in resource for key in ("previous_address", "deposed"))
            or not isinstance(change, dict)
            or (resource.get("mode"), change.get("actions")) != EXPECTED_ACTIONS[address]
            or "importing" in change
            or change.get("replace_paths")
            or "before" not in change
            or change["before"] is not None
            or not isinstance(change.get("after"), dict)
        ):
            return False
        planned[address] = change["after"]

    site = planned[SITE_ADDRESS]
    website = planned[WEBSITE_ADDRESS]
    endpoint = planned[ENDPOINT_ADDRESS]
    return (
        site.get("type") == SITE_TYPE
        and site.get("name") == SITE_NAME
        and site.get("parent_id") == SITE_PARENT
        and site.get("location") == "northeurope"
        and site.get("body") == SITE_BODY
        and website.get("type") == "Microsoft.Storage/storageAccounts/blobServices@2026-04-01"
        and website.get("resource_id") in (None, WEBSITE_ID)
        and website.get("body") == WEBSITE_BODY
        and endpoint.get("type") == SITE_TYPE
        and endpoint.get("response_export_values") == ["properties.primaryEndpoints.web"]
    )


def main() -> int:
    try:
        plan = json.load(sys.stdin)
    except (ValueError, RecursionError):
        plan = None
    if not approved(plan):
        print("Azure apply blocked: saved plan does not match the approved initial hosting scope.", file=sys.stderr)
        return 1
    print("Verified Azure hosting plan: 2 additions, 0 changes, 0 deletions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
