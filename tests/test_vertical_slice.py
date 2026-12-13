import base64
import json
from functools import partial
from pathlib import Path
from time import time
from urllib.parse import parse_qs, quote_plus, urlsplit
from uuid import uuid4

import boto3
import jwt
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from moto import mock_aws

import backend.app as api_entrypoint
from backend.app import create_app
from backend.auth import EntraAuth
from backend.config import Settings
from backend.service import DatasetService
from functions.analyzer.handler import Analyzer
from functions.analyzer.statistics import InvalidCsv, analyze_csv
from shared.datasets import DatasetStore, object_key
from shared.integrity import AnalysisIntegrity

TENANT, API, WEB, USER, OTHER = (str(uuid4()) for _ in range(5))
ISSUER = f"https://login.microsoftonline.com/{TENANT}/v2.0"
PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
HEADERS = {"kid": "test-key"}
CSV = Path("samples/retail.csv").read_bytes()


def authorization(oid=USER, *, remove=None, **claims):
    payload = {
        "aud": API, "iss": ISSUER, "tid": TENANT, "oid": oid, "azp": WEB,
        "exp": int(time()) + 120, "nbf": int(time()) - 1, "ver": "2.0",
        "scp": "access_as_user", **claims,
    }
    if remove:
        del payload[remove]
    return {"Authorization": "Bearer " + jwt.encode(payload, PRIVATE, "RS256", HEADERS)}


@pytest.fixture
def stack():
    with mock_aws():
        session = boto3.Session(region_name="eu-north-1", aws_access_key_id="test",
                                aws_secret_access_key="test")
        s3 = session.client("s3", config=Config(signature_version="s3v4"))
        bucket = "datalyzm-unit-test"
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "eu-north-1"})
        table = session.resource("dynamodb").create_table(
            TableName="datasets", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "owner", "KeyType": "HASH"},
                       {"AttributeName": "id", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": name, "AttributeType": "S"} for name in ("owner", "id")],
        )
        secrets = session.client("secretsmanager")
        secret = secrets.create_secret(Name="analysis", SecretString=base64.b64encode(b"k" * 32).decode())
        store = DatasetStore(table)
        integrity = AnalysisIntegrity(secrets, secret["ARN"])
        settings = Settings("datasets", bucket, secret["ARN"], TENANT, API, WEB)
        auth = EntraAuth(TENANT, API, WEB)
        jwks = jwt.PyJWKClient(f"{ISSUER}/keys")
        jwks.fetch_data = lambda: {"keys": [
            {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(PRIVATE.public_key())), **HEADERS}
        ]}
        auth.__dict__["jwks"] = jwks
        app = create_app(settings, service=DatasetService(store, s3, bucket, integrity), auth=auth)
        with TestClient(app) as client:
            yield client, store, s3, bucket, Analyzer(store, s3, bucket, integrity)


def create(client, content=CSV):
    return client.post("/datasets", headers=authorization(), json={
        "name": "Retail dataset", "filename": "retail.csv", "size_bytes": len(content),
    })


def upload(s3, bucket, dataset_id, content=CSV):
    key = object_key(f"{TENANT}:{USER}", dataset_id)
    s3.put_object(Bucket=bucket, Key=key, Body=content, ContentType="text/csv", IfNoneMatch="*")
    return {
        "eventSource": "aws:s3", "eventName": "ObjectCreated:Put",
        "s3": {"bucket": {"name": bucket}, "object": {"key": quote_plus(key)}},
    }


@pytest.mark.parametrize(("expected", "headers"), [
    (401, {}),
    (401, {"Authorization": "Bearer nonsense"}),
    (401, authorization(aud=WEB)),
    (401, authorization(tid=OTHER)),
    (401, authorization(iss=f"https://login.microsoftonline.com/{OTHER}/v2.0")),
    (401, authorization(exp=int(time()) - 1)),
    (401, authorization(nbf=int(time()) + 600)),
    (401, authorization(ver="1.0")),
    (401, authorization(remove="scp")),
    (401, authorization(oid="malformed")),
    (403, authorization(scp="other_access_as_user")),
    (403, authorization(azp=API)),
])
def test_access_tokens(stack, expected, headers):
    client, *_ = stack
    assert client.get("/datasets", headers=headers).status_code == expected


def test_rejects_forged_or_symmetric_signatures(stack):
    client, *_ = stack
    public_claims = jwt.decode(authorization()["Authorization"][7:], options={"verify_signature": False})
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for key, algorithm in [(other_key, "RS256"), ("x" * 32, "HS256")]:
        token = jwt.encode(public_claims, key, algorithm, HEADERS)
        assert client.get("/datasets", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_gateway_preflight_for_dataset_routes(stack):
    client = stack[0]
    for path in ("/datasets", "/datasets/9c6e05f2-4834-4a0b-9852-510043aa6fb2"):
        response = client.options(path, headers={
            "Origin": "https://datalyzmweb68a24d37.z16.web.core.windows.net",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        })
        assert response.status_code == 204
        assert response.content == b""


def test_mangum_http_api_entrypoint(stack, monkeypatch):
    client, *_ = stack
    monkeypatch.setattr(api_entrypoint, "create_app", lambda: client.app)
    monkeypatch.setattr(api_entrypoint, "_lambda", None)
    response = api_entrypoint.handler({
        "version": "2.0", "routeKey": "$default", "rawPath": "/health", "rawQueryString": "",
        "headers": {"host": "api.example.test"},
        "requestContext": {"stage": "$default", "http": {
            "method": "GET", "path": "/health", "sourceIp": "127.0.0.1"
        }},
        "isBase64Encoded": False,
    }, {})
    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"status": "ok"}
    assert response["headers"]["cache-control"] == "no-store"


def test_dataset_upload_analysis_and_crud(stack, monkeypatch):
    client, store, s3, bucket, analyzer = stack
    assert client.get("/health").json() == {"status": "ok"}
    response = create(client)
    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"
    created = response.json()
    dataset_id = created["dataset"]["id"]
    owner, resource = f"{TENANT}:{USER}", f"/datasets/{dataset_id}"
    assert store.get(owner, dataset_id)["status"] == "pending_upload"
    query = parse_qs(urlsplit(created["upload"]["url"]).query)
    assert query["X-Amz-SignedHeaders"] == ["content-length;content-type;host;if-none-match"]
    assert query["X-Amz-Expires"] == ["120"]
    assert client.get("/datasets", headers=authorization(OTHER)).json()["items"] == []
    for request in (client.get, partial(client.patch, json={"name": "Stolen"}), client.delete):
        assert request(resource, headers=authorization(OTHER)).status_code == 404
    assert client.get("/datasets", headers=authorization()).json()["items"][0]["id"] == dataset_id

    event = upload(s3, bucket, dataset_id)
    from functions.analyzer import handler as analyzer_entrypoint

    monkeypatch.setattr(analyzer_entrypoint, "runtime", lambda: analyzer)
    analyzer_entrypoint.handler({"Records": [event]}, {})
    first = store.get(owner, dataset_id)
    analyzer.process(event)
    assert store.get(owner, dataset_id) == first
    result = client.get(resource, headers=authorization()).json()
    assert result["status"] == "completed"
    assert result["analysis"]["rows"] == 6
    units = next(col for col in result["analysis"]["profiles"] if col["name"] == "units")
    assert units["missing"] == 1
    assert units["numeric"] == {"count": 5, "min": 7, "max": 15, "mean": 10.6, "median": 10}
    channel = next(col for col in result["analysis"]["profiles"] if col["name"] == "channel")
    assert channel["categories"][0] == {"value": "Online", "count": 3}

    renamed = client.patch(resource, headers=authorization(), json={"name": " Renamed "})
    assert renamed.json()["name"] == "Renamed"
    assert client.delete(resource, headers=authorization()).status_code == 204
    assert client.get(resource, headers=authorization()).status_code == 404
    late = upload(s3, bucket, dataset_id)
    analyzer.process(late)
    assert store.get(owner, dataset_id) is None
    assert s3.list_objects_v2(Bucket=bucket)["KeyCount"] == 0


def test_invalid_csv_and_result_integrity(stack):
    client, store, s3, bucket, analyzer = stack
    invalid = b"one,two\nx,y,z\n"
    failed_id = create(client, invalid).json()["dataset"]["id"]
    analyzer.process(upload(s3, bucket, failed_id, invalid))
    result = client.get(f"/datasets/{failed_id}", headers=authorization()).json()
    assert result["status"] == "failed" and result["failure"] and result["analysis"] is None

    signed_id = create(client).json()["dataset"]["id"]
    analyzer.process(upload(s3, bucket, signed_id))
    store.table.update_item(Key={"owner": f"{TENANT}:{USER}", "id": signed_id},
                            UpdateExpression="SET analysis_json = :body",
                            ExpressionAttributeValues={":body": '{"rows":1000}'})
    assert client.get(f"/datasets/{signed_id}", headers=authorization()).status_code == 503


def test_delete_retry_and_inflight_analysis(stack, monkeypatch):
    client, store, s3, bucket, analyzer = stack
    dataset_id = create(client).json()["dataset"]["id"]
    owner, resource = f"{TENANT}:{USER}", f"/datasets/{dataset_id}"
    upload(s3, bucket, dataset_id)
    now = int(time())
    assert store.claim(owner, dataset_id, "initial", now)
    assert store.claim(owner, dataset_id, "duplicate", now) is None
    assert store.claim(owner, dataset_id, "retry", now + 51)
    assert store.finish(owner, dataset_id, "initial", "failed", {"failure": "old"}) is None

    delete_object = s3.delete_object

    def unavailable(**kwargs):
        raise ClientError({"Error": {"Code": "ServiceUnavailable"}}, "DeleteObject")

    monkeypatch.setattr(s3, "delete_object", unavailable)
    assert client.delete(resource, headers=authorization()).status_code == 503
    assert store.get(owner, dataset_id)["status"] == "deleting"
    assert store.finish(owner, dataset_id, "retry", "failed", {"failure": "late"}) is None
    monkeypatch.setattr(s3, "delete_object", delete_object)
    assert client.delete(resource, headers=authorization()).status_code == 204
    assert store.finish(owner, dataset_id, "retry", "failed", {"failure": "late"}) is None
    assert store.get(owner, dataset_id) is None


def test_request_limits_and_pagination(stack):
    client, store, *_ = stack
    for overrides in ({"name": " "}, {"filename": "x.exe"}, {"size_bytes": 2 * 1024 * 1024 + 1},
                      {"owner": OTHER}, {"size_bytes": True}):
        body = {"name": "Dataset", "filename": "data.csv", "size_bytes": 10, **overrides}
        assert client.post("/datasets", headers=authorization(), json=body).status_code == 422
    for index in range(26):
        store.create(f"{TENANT}:{USER}", str(uuid4()), f"Dataset {index}", 10)
    first = client.get("/datasets", headers=authorization()).json()
    second = client.get("/datasets", headers=authorization(), params={"cursor": first["next_cursor"]}).json()
    assert len(first["items"]) == 25 and len(second["items"]) == 1
    assert second["items"][0]["id"] not in {item["id"] for item in first["items"]}


@pytest.mark.parametrize("data", [
    b"", b"first,second\n", b"first,first\nx,y\n", b'first,second\n"unfinished,y\n',
    b"first,second\ninvalid,\xff\n", b"first,second\nx,\x00\n", b"x\n" + b"y\n" * 20_001,
    b"x\n" + b"y" * (2 * 1024 * 1024),
])
def test_csv_rejects_invalid_data(data):
    with pytest.raises(InvalidCsv):
        analyze_csv(data)


def test_csv_preserves_identifiers_and_sanitizes_nonfinite_values():
    result = json.loads(analyze_csv(b"code,value,empty\n001,inf,\n002,1.7e308,\n003,1.7e308,\n"))
    code, quantity, empty = result["profiles"]
    assert code["kind"] == "categorical"
    assert quantity["numeric"]["mean"] == 1.7e308
    assert quantity["numeric"]["count"] == 2
    assert empty["missing"] == 3 and empty["categories"] == []
