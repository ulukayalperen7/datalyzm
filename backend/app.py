import logging
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, Header
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from mangum import Mangum
from starlette.exceptions import HTTPException

from backend.auth import EntraAuth
from backend.config import Settings
from backend.models import (
    CreateDataset,
    CreatedDataset,
    Dataset,
    DatasetDetail,
    DatasetPage,
    RenameDataset,
)
from backend.service import DatasetService
from shared.datasets import DatasetStore
from shared.integrity import AnalysisIntegrity

logger = logging.getLogger(__name__)


def create_app(settings=None, *, service=None, auth=None):
    settings = settings or Settings.from_env()
    auth = auth or EntraAuth(settings.tenant, settings.audience, settings.web_client)
    if service is None:
        config = Config(connect_timeout=3, read_timeout=4, retries={"total_max_attempts": 2})
        service = DatasetService(
            DatasetStore(boto3.resource("dynamodb", config=config).Table(settings.table)),
            boto3.client("s3", config=config.merge(Config(signature_version="s3v4"))),
            settings.bucket,
            AnalysisIntegrity(boto3.client("secretsmanager", config=config), settings.secret_arn),
        )
    app = FastAPI(title="Datalyzm API", docs_url=None, redoc_url=None, openapi_url=None)
    if settings.local_origin:
        app.add_middleware(
            CORSMiddleware, allow_origins=[settings.local_origin],
            allow_headers=["Authorization", "Content-Type"],
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
        )

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        route = request.scope.get("route")
        logger.info("%s %s %d", request.method, getattr(route, "path", "unmatched"), response.status_code)
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_request, error):
        return JSONResponse({"error": error.detail}, error.status_code, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _error):
        return JSONResponse({"error": "Check the dataset name, file size, or identifier."}, 422)

    @app.exception_handler(ClientError)
    @app.exception_handler(BotoCoreError)
    @app.exception_handler(RuntimeError)
    async def dependency_error(_request, error):
        code = error.response["Error"]["Code"] if isinstance(error, ClientError) else type(error).__name__
        logger.error("Dataset dependency error: %s", code)
        return JSONResponse({"error": "Dataset service temporarily unavailable. Try again."}, 503)

    def owner(authorization: str | None = Header(default=None)) -> str:
        return auth.owner(authorization)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.options("/datasets", status_code=204)
    @app.options("/datasets/{dataset_id}", status_code=204)
    def dataset_preflight():
        # API Gateway applies the exact-origin CORS policy to this response.
        return Response(status_code=204)

    @app.post("/datasets", status_code=201, response_model=CreatedDataset)
    def create_dataset(request: CreateDataset, identity: str = Depends(owner)):
        return service.create(identity, request)

    @app.get("/datasets", response_model=DatasetPage)
    def list_datasets(cursor: UUID | None = None, identity: str = Depends(owner)):
        return service.list(identity, str(cursor) if cursor else None)

    @app.get("/datasets/{dataset_id}", response_model=DatasetDetail)
    def get_dataset(dataset_id: UUID, identity: str = Depends(owner)):
        return service.detail(identity, str(dataset_id))

    @app.patch("/datasets/{dataset_id}", response_model=Dataset)
    def rename_dataset(dataset_id: UUID, request: RenameDataset, identity: str = Depends(owner)):
        return service.rename(identity, str(dataset_id), request.name)

    @app.delete("/datasets/{dataset_id}", status_code=204)
    def delete_dataset(dataset_id: UUID, identity: str = Depends(owner)):
        service.delete(identity, str(dataset_id))

    return app


_lambda = None


def handler(event, context):
    global _lambda
    if _lambda is None:
        logger.setLevel(logging.INFO)
        _lambda = Mangum(create_app(), lifespan="off")
    return _lambda(event, context)
