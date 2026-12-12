from time import time
from uuid import UUID

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
UPLOAD_SECONDS = 120
PROCESSING_WINDOW = 600
LEASE_SECONDS = 50


def object_key(owner: str, dataset_id: str) -> str:
    return f"datasets/{owner}/{dataset_id}.csv"


def parse_object_key(key: str) -> tuple[str, str] | None:
    try:
        prefix, owner, filename = key.split("/")
        tenant, user = owner.split(":")
        dataset_id = str(UUID(filename.removesuffix(".csv")))
        normalized = f"{UUID(tenant)}:{UUID(user)}"
        if prefix == "datasets" and key == object_key(normalized, dataset_id):
            return normalized, dataset_id
    except ValueError:
        pass
    return None


class DatasetStore:
    def __init__(self, table):
        self.table = table

    def create(self, owner, dataset_id, name, size):
        now = int(time())
        item = {
            "owner": owner, "id": dataset_id, "name": name, "size_bytes": size,
            "created_at": now, "updated_at": now, "status": "pending_upload",
        }
        self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(id)")
        return item

    def get(self, owner, dataset_id):
        return self.table.get_item(
            Key={"owner": owner, "id": dataset_id}, ConsistentRead=True
        ).get("Item")

    def list(self, owner, cursor):
        options = {
            "KeyConditionExpression": Key("owner").eq(owner),
            "ProjectionExpression": "id, #name, size_bytes, created_at, updated_at, #status",
            "ExpressionAttributeNames": {"#name": "name", "#status": "status"},
            "Limit": 25,
            "ConsistentRead": True,
        }
        if cursor:
            options["ExclusiveStartKey"] = {"owner": owner, "id": cursor}
        response = self.table.query(**options)
        return response["Items"], response.get("LastEvaluatedKey", {}).get("id")

    def rename(self, owner, dataset_id, name):
        return self._update(
            owner, dataset_id, "SET #name = :name, updated_at = :now",
            "attribute_exists(id) AND #status <> :deleting",
            {":name": name, ":now": int(time()), ":deleting": "deleting"},
            {"#name": "name", "#status": "status"},
        )

    def start_delete(self, owner, dataset_id):
        return self._update(
            owner, dataset_id, "SET #status = :deleting, updated_at = :now",
            "attribute_exists(id)", {":deleting": "deleting", ":now": int(time())},
            {"#status": "status"},
        )

    def finish_delete(self, owner, dataset_id):
        self.table.delete_item(Key={"owner": owner, "id": dataset_id})

    def claim(self, owner, dataset_id, attempt, now):
        return self._update(
            owner, dataset_id,
            "SET #status = :processing, lease_until = :lease, attempt = :attempt, updated_at = :now",
            "created_at >= :oldest AND "
            "(#status = :pending OR (#status = :processing AND lease_until <= :now))",
            {
                ":processing": "processing", ":pending": "pending_upload", ":now": now,
                ":lease": now + LEASE_SECONDS, ":attempt": attempt,
                ":oldest": now - PROCESSING_WINDOW,
            },
            {"#status": "status"},
        )

    def finish(self, owner, dataset_id, attempt, status, attributes):
        names = {"#status": "status"}
        values = {
            ":status": status, ":attempt": attempt, ":now": int(time()), ":active": "processing"
        }
        updates = ["#status = :status", "updated_at = :now"]
        for index, (name, value) in enumerate(attributes.items()):
            names[f"#field{index}"] = name
            values[f":field{index}"] = value
            updates.append(f"#field{index} = :field{index}")
        return self._update(
            owner, dataset_id, f"SET {', '.join(updates)} REMOVE lease_until, attempt",
            "#status = :active AND attempt = :attempt", values, names,
        )

    def _update(self, owner, dataset_id, update, condition, values, names):
        try:
            return self.table.update_item(
                Key={"owner": owner, "id": dataset_id}, UpdateExpression=update,
                ConditionExpression=condition, ExpressionAttributeValues=values,
                ExpressionAttributeNames=names, ReturnValues="ALL_NEW",
            )["Attributes"]
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            return None
