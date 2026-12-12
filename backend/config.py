import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    table: str
    bucket: str
    secret_arn: str
    tenant: str
    audience: str
    web_client: str
    local_origin: str | None = None

    @classmethod
    def from_env(cls):
        return cls(
            os.environ["DATASET_TABLE"], os.environ["DATASET_BUCKET"],
            os.environ["ANALYSIS_SECRET_ARN"], os.environ["ENTRA_TENANT_ID"],
            os.environ["ENTRA_API_CLIENT_ID"], os.environ["ENTRA_WEB_CLIENT_ID"],
            os.getenv("LOCAL_FRONTEND_ORIGIN"),
        )
