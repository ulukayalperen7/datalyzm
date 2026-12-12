import logging
import os
from functools import lru_cache
from time import time
from urllib.parse import unquote_plus
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from functions.analyzer.statistics import InvalidCsv, analyze_csv
from shared.datasets import MAX_UPLOAD_BYTES, DatasetStore, parse_object_key
from shared.integrity import AnalysisIntegrity

logger = logging.getLogger(__name__)


class Analyzer:
    def __init__(self, store, s3, bucket, integrity):
        self.store, self.s3, self.bucket, self.integrity = store, s3, bucket, integrity

    def process(self, record):
        if record.get("eventSource") != "aws:s3" or record.get("eventName") != "ObjectCreated:Put":
            return
        details = record["s3"]
        if details["bucket"]["name"] != self.bucket:
            return
        key = unquote_plus(details["object"]["key"])
        identity = parse_object_key(key)
        if identity is None:
            return
        owner, dataset_id = identity
        attempt = str(uuid4())
        item = self.store.claim(owner, dataset_id, attempt, int(time()))
        if item is None:
            current = self.store.get(owner, dataset_id)
            if current is None or current["status"] == "deleting":
                # A presigned upload may have started before the record was deleted.
                self.s3.delete_object(Bucket=self.bucket, Key=key)
                logger.info("Removed a CSV without an active dataset.")
            return
        try:
            content = self._download(key, int(item["size_bytes"]))
            result = analyze_csv(content)
        except InvalidCsv as error:
            if self.store.finish(owner, dataset_id, attempt, "failed", {"failure": str(error)}):
                logger.info("Analysis rejected the uploaded CSV.")
            return
        completed = self.store.finish(
            owner, dataset_id, attempt, "completed", self.integrity.sign(owner, dataset_id, result)
        )
        if completed:
            logger.info("Dataset analysis completed.")

    def _download(self, key, expected_size):
        try:
            response = self.s3.get_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in {"NoSuchKey", "404"}:
                raise InvalidCsv("The original upload is unavailable. Upload the file again.") from None
            raise
        with response["Body"] as body:
            if response["ContentLength"] != expected_size or expected_size > MAX_UPLOAD_BYTES:
                raise InvalidCsv("The uploaded file size did not match the requested size.")
            content = body.read(MAX_UPLOAD_BYTES + 1)
        if len(content) != expected_size:
            raise InvalidCsv("The uploaded file is incomplete. Upload the file again.")
        return content


@lru_cache(maxsize=1)
def runtime():
    logger.setLevel(logging.INFO)
    config = Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 2})
    return Analyzer(
        DatasetStore(boto3.resource("dynamodb", config=config).Table(os.environ["DATASET_TABLE"])),
        boto3.client("s3", config=config),
        os.environ["DATASET_BUCKET"],
        AnalysisIntegrity(boto3.client("secretsmanager", config=config), os.environ["ANALYSIS_SECRET_ARN"]),
    )


def handler(event, _context):
    for record in event.get("Records", []):
        try:
            runtime().process(record)
        except (BotoCoreError, ClientError, RuntimeError) as error:
            code = error.response["Error"]["Code"] if isinstance(error, ClientError) else type(error).__name__
            logger.error("Analyzer dependency error: %s", code)
            raise RuntimeError("Analysis dependency failed") from None
