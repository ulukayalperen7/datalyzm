from time import time
from uuid import uuid4

from fastapi import HTTPException

from backend.models import Analysis, CreatedDataset, Dataset, DatasetDetail, DatasetPage, Upload
from shared.datasets import PROCESSING_WINDOW, UPLOAD_SECONDS, object_key


class DatasetService:
    def __init__(self, store, s3, bucket, integrity):
        self.store, self.s3, self.bucket, self.integrity = store, s3, bucket, integrity

    @staticmethod
    def _visible(item):
        if (
            item["status"] in {"pending_upload", "processing"}
            and int(time()) > item["created_at"] + PROCESSING_WINDOW
        ):
            return {
                **item, "status": "failed",
                "failure": "The upload or analysis timed out. Delete this entry and upload again.",
            }
        return item

    def create(self, owner, request):
        if not request.filename.lower().endswith(".csv"):
            raise HTTPException(422, "Choose a file with a .csv extension.")
        dataset_id = str(uuid4())
        url = self.s3.generate_presigned_url(
            "put_object", Params={
                "Bucket": self.bucket, "Key": object_key(owner, dataset_id),
                "ContentLength": request.size_bytes, "ContentType": "text/csv", "IfNoneMatch": "*",
            }, ExpiresIn=UPLOAD_SECONDS,
        )
        item = self.store.create(owner, dataset_id, request.name, request.size_bytes)
        return CreatedDataset(
            dataset=Dataset.model_validate(item),
            upload=Upload(url=url, expires_in=UPLOAD_SECONDS,
                          headers={"Content-Type": "text/csv", "If-None-Match": "*"}),
        )

    def list(self, owner, cursor):
        items, next_cursor = self.store.list(owner, cursor)
        return DatasetPage(items=[Dataset.model_validate(self._visible(i)) for i in items],
                           next_cursor=next_cursor)

    def detail(self, owner, dataset_id):
        item = self._visible(self._found(self.store.get(owner, dataset_id)))
        if item["status"] == "completed":
            if not self.integrity.verify(item):
                raise HTTPException(503, "Analysis integrity check failed. Contact support.")
            item["analysis"] = Analysis.model_validate_json(item["analysis_json"])
        return DatasetDetail.model_validate(item)

    def rename(self, owner, dataset_id, name):
        return Dataset.model_validate(self._visible(self._found(
            self.store.rename(owner, dataset_id, name)
        )))

    def delete(self, owner, dataset_id):
        self._found(self.store.start_delete(owner, dataset_id))
        self.s3.delete_object(Bucket=self.bucket, Key=object_key(owner, dataset_id))
        self.store.finish_delete(owner, dataset_id)

    @staticmethod
    def _found(item):
        if item is None:
            raise HTTPException(404, "Dataset not found.")
        return item
