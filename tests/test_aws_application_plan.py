import sys
from io import StringIO

import pytest

from scripts import check_aws_application_plan as gate


@pytest.fixture
def plan():
    resources = []
    for address in sorted(gate.EXPECTED_RESOURCES):
        after = {"region": gate.REGION}
        if address.startswith("aws_lambda_function.app"):
            name = address.split('"')[1]
            after.update(
                function_name=f"datalyzm-demo-{name}",
                role=f"arn:aws:iam::{gate.ACCOUNT}:role/datalyzm-demo-{name}-execution",
                runtime="python3.13",
                architectures=["x86_64"],
                reserved_concurrent_executions=-1,
            )
        resources.append(
            {
                "address": address,
                "mode": "managed",
                "provider_name": "registry.terraform.io/hashicorp/aws",
                "change": {"actions": ["create"], "before": None, "after": after},
            }
        )
    return {
        "format_version": "1.2",
        "applyable": True,
        "complete": True,
        "errored": False,
        "variables": {name: {"value": value} for name, value in gate.EXPECTED_VARIABLES.items()},
        "resource_changes": resources,
    }


def test_accepts_the_nineteen_reviewed_creates(plan):
    assert len(plan["resource_changes"]) == 19
    assert gate.approved(plan)


def test_accepts_disabled_localhost_from_workflow_environment(plan):
    plan["variables"]["enable_localhost"]["value"] = "false"
    assert gate.approved(plan)


@pytest.mark.parametrize("actions", [["update"], ["delete"], ["delete", "create"], ["no-op"]])
def test_rejects_any_other_action(plan, actions):
    plan["resource_changes"][0]["change"]["actions"] = actions
    assert not gate.approved(plan)


@pytest.mark.parametrize(
    "address",
    [
        "aws_lambda_provisioned_concurrency_config.unreviewed",
        "aws_secretsmanager_secret_version.unreviewed",
        "aws_dynamodb_table.datasets",
    ],
)
def test_rejects_unreviewed_or_duplicate_addresses(plan, address):
    plan["resource_changes"][0]["address"] = address
    assert not gate.approved(plan)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("aws_account_id", "999999999999"),
        ("aws_region", "us-east-1"),
        ("website_origin", "https://unreviewed.example"),
        ("reserve_concurrency", True),
        ("enable_localhost", True),
        ("enable_localhost", "true"),
        ("enable_localhost", 0),
    ],
)
def test_rejects_unreviewed_inputs(plan, name, value):
    plan["variables"][name]["value"] = value
    assert not gate.approved(plan)


def test_rejects_reserved_concurrency_in_resource_even_with_safe_variable(plan):
    function = next(
        resource for resource in plan["resource_changes"]
        if resource["address"] == 'aws_lambda_function.app["api"]'
    )
    function["change"]["after"]["reserved_concurrent_executions"] = 2
    assert not gate.approved(plan)


def test_fails_closed_without_printing_input(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", StringIO('{"invalid":"sensitive-marker"'))
    assert gate.main() == 1
    assert "sensitive-marker" not in "".join(capsys.readouterr())
