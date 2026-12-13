import json
import sys
from copy import deepcopy
from io import StringIO

import pytest

from scripts import check_azure_hosting_plan as gate


@pytest.fixture
def plan():
    return {
        "format_version": "1.2",
        "applyable": True,
        "complete": True,
        "errored": False,
        "resource_changes": [
            {
                "address": gate.SITE_ADDRESS,
                "mode": "managed",
                "change": {
                    "actions": ["create"],
                    "before": None,
                    "after": {
                        "type": gate.SITE_TYPE,
                        "name": "datalyzmweb68a24d37",
                        "parent_id": gate.SITE_PARENT,
                        "location": "northeurope",
                        "body": deepcopy(gate.SITE_BODY),
                    },
                },
            },
            {
                "address": gate.WEBSITE_ADDRESS,
                "mode": "managed",
                "change": {
                    "actions": ["create"],
                    "before": None,
                    "after": {
                        "type": "Microsoft.Storage/storageAccounts/blobServices@2026-04-01",
                        "body": deepcopy(gate.WEBSITE_BODY),
                    },
                },
            },
            {
                "address": gate.ENDPOINT_ADDRESS,
                "mode": "data",
                "change": {
                    "actions": ["read"],
                    "before": None,
                    "after": {
                        "type": gate.SITE_TYPE,
                        "response_export_values": ["properties.primaryEndpoints.web"],
                    },
                },
            },
        ],
    }


def test_accepts_two_approved_creates_and_endpoint_read(plan):
    plan["resource_changes"].reverse()
    assert gate.approved(plan)


@pytest.mark.parametrize("actions", [["update"], ["delete"], ["delete", "create"], ["no-op"]])
def test_rejects_every_non_create_managed_action(plan, actions):
    plan["resource_changes"][0]["change"]["actions"] = actions
    assert not gate.approved(plan)


@pytest.mark.parametrize("address", ["azapi_resource.unreviewed", gate.WEBSITE_ADDRESS])
def test_rejects_unapproved_or_duplicate_addresses(plan, address):
    plan["resource_changes"][0]["address"] = address
    assert not gate.approved(plan)


def test_rejects_extra_and_missing_resources(plan):
    changes = plan["resource_changes"]
    changes.append({"address": "azapi_resource.unreviewed"})
    assert not gate.approved(plan)
    del changes[2:]
    assert not gate.approved(plan)


@pytest.mark.parametrize(
    ("key", "value"),
    [("complete", False), ("errored", True), ("resource_drift", [{"address": gate.SITE_ADDRESS}])],
)
def test_rejects_unsafe_plan_metadata(plan, key, value):
    plan[key] = value
    assert not gate.approved(plan)


def test_rejects_unreviewed_location_and_storage_security(plan):
    after = plan["resource_changes"][0]["change"]["after"]
    after["location"] = "westeurope"
    assert not gate.approved(plan)
    after["location"] = "northeurope"
    after["body"]["properties"]["allowSharedKeyAccess"] = True
    assert not gate.approved(plan)


def test_rejects_website_changes_to_state_account(plan):
    after = plan["resource_changes"][1]["change"]["after"]
    after["resource_id"] = gate.WEBSITE_ID.replace(gate.SITE_NAME, "datalyzmst68a24d37")
    assert not gate.approved(plan)


@pytest.mark.parametrize("payload", ['{"before":"sensitive-marker"', '{"secret":"sensitive-marker"}'])
def test_fails_closed_without_printing_input(monkeypatch, capsys, payload):
    monkeypatch.setattr(sys, "stdin", StringIO(payload))
    assert gate.main() == 1
    assert "sensitive-marker" not in "".join(capsys.readouterr())


def test_cli_accepts_approved_json(monkeypatch, capsys, plan):
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(plan)))
    assert gate.main() == 0
    assert "2 additions, 0 changes, 0 deletions" in capsys.readouterr().out
