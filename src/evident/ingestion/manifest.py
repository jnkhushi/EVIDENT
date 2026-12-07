from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evident.utils import utc_now


class DatasetManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    source: str
    source_url: str | None = None
    license: str | None = None
    synthetic: bool = False
    description: str = ""
    files: list[dict[str, Any]] = Field(default_factory=list)
    preprocessing: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())
