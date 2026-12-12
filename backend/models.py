from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from shared.datasets import MAX_UPLOAD_BYTES

DatasetName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class RenameDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: DatasetName


class CreateDataset(RenameDataset):
    filename: Annotated[str, StringConstraints(min_length=5, max_length=255)]
    size_bytes: Annotated[int, Field(strict=True, ge=1, le=MAX_UPLOAD_BYTES)]


class NumberSummary(BaseModel):
    count: int
    min: float | None
    max: float | None
    mean: float | None
    median: float | None


class Category(BaseModel):
    value: str
    count: int


class Column(BaseModel):
    name: str
    missing: int
    kind: Literal["numeric", "categorical"]
    numeric: NumberSummary | None = None
    categories: list[Category] | None = None
    other_count: int | None = None
    distinct: int | None = None


class Analysis(BaseModel):
    rows: int
    columns: int
    profiles: list[Column]


class Dataset(BaseModel):
    id: UUID
    name: str
    status: Literal["pending_upload", "processing", "completed", "failed", "deleting"]
    size_bytes: int
    created_at: int
    updated_at: int


class DatasetDetail(Dataset):
    failure: str | None = None
    analysis: Analysis | None = None


class DatasetPage(BaseModel):
    items: list[Dataset]
    next_cursor: UUID | None


class Upload(BaseModel):
    url: str
    expires_in: int
    headers: dict[str, str]


class CreatedDataset(BaseModel):
    dataset: Dataset
    upload: Upload
