from copy import deepcopy

import pytest

from scripts.check_aws_application_plan import EXPECTED_RESOURCES, EXPECTED_VARIABLES
from scripts.check_azure_hosting_plan import (
    SITE_BODY,
    SITE_NAME,
    SITE_PARENT,
    WEBSITE_BODY,
    WEBSITE_ID,
)
from scripts.check_ongoing_plan import AWS_PROVIDER, AZURE_PROVIDER, AZURE_TAGS, review

API = 'aws_lambda_function.app["api"]'
HASHES = {API: "new-package"}


def resource(address, values, provider=AWS_PROVIDER):
    return {"address": address, "mode": "managed", "provider_name": provider,
            "change": {"actions": ["no-op"], "before": deepcopy(values), "after": values}}


def document(resources):
    return {"format_version": "1.2", "complete": True, "errored": False,
            "applyable": False, "resource_changes": resources}


@pytest.fixture
def aws_plan():
    plan = document([resource(address, {"id": address, "source_code_hash": "old-package", "timeout": 25})
                     for address in EXPECTED_RESOURCES])
    plan["variables"] = {key: {"value": value} for key, value in EXPECTED_VARIABLES.items()}
    return plan


@pytest.fixture
def azure_plan():
    return document([
        resource("azapi_resource.site", {"name": SITE_NAME, "parent_id": SITE_PARENT, "location": "northeurope",
                                        "body": deepcopy(SITE_BODY), "tags": deepcopy(AZURE_TAGS)}, AZURE_PROVIDER),
        resource("azapi_update_resource.static_website", {"resource_id": WEBSITE_ID, "body": deepcopy(WEBSITE_BODY)},
                 AZURE_PROVIDER),
    ])


def test_ongoing_plans_allow_no_ops(aws_plan, azure_plan):
    assert review(aws_plan, "aws", HASHES) == 0
    assert review(azure_plan, "azure", {}) == 0


def test_aws_scope_validates_exact_package_and_refuses_config_changes(aws_plan):
    change = next(item["change"] for item in aws_plan["resource_changes"] if item["address"] == API)
    aws_plan["applyable"] = True
    change.update(actions=["update"], after_unknown={"last_modified": True, "environment": [{"variables": {}}]})
    change["after"]["source_code_hash"] = "new-package"
    assert review(aws_plan, "aws", HASHES) == 1
    with pytest.raises(ValueError, match="scope"):
        review(aws_plan, "aws", {API: "wrong-package"})
    change["after"]["timeout"] = 60
    with pytest.raises(ValueError, match="scope"):
        review(aws_plan, "aws", HASHES)


@pytest.mark.parametrize("actions", [["create"], ["delete"], ["delete", "create"]])
def test_ongoing_aws_rejects_destructive_or_creating_actions(aws_plan, actions):
    aws_plan["resource_changes"][0]["change"]["actions"] = actions
    with pytest.raises(ValueError):
        review(aws_plan, "aws", HASHES)


def test_azure_allows_description_tag_and_blocks_storage_security_changes(azure_plan):
    azure_plan["applyable"] = True
    change = azure_plan["resource_changes"][0]["change"]
    change["actions"] = ["update"]
    change["after"]["tags"]["Description"] = "Datalyzm frontend"
    assert review(azure_plan, "azure", {}) == 1
    change["after"]["body"]["properties"]["allowSharedKeyAccess"] = True
    with pytest.raises(ValueError):
        review(azure_plan, "azure", {})
