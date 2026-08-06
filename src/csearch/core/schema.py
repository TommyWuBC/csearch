"""Versioned output schema shared by every csearch interface."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SchemaModel(BaseModel):
    """Base configuration for the frozen schema contract."""

    model_config = ConfigDict(extra="forbid")


class IndexMeta(SchemaModel):
    """Metadata describing the index used for a query."""

    repo_root: str
    indexed_at: str
    embedding_model: str
    graph_source: str
    stale_files: int


class RelatedItem(SchemaModel):
    """A code location structurally related to a result."""

    relation: str
    file_path: str
    line: int
    symbol: str
    edge_confidence: Literal["EXTRACTED", "INFERRED", "AMBIGUOUS"]


class OpenCommands(SchemaModel):
    """Commands and locations used to open a result."""

    vscode: str
    generic: str


class ResultItem(SchemaModel):
    """One ranked code span returned for a query."""

    rank: int
    file_path: str
    start_line: int
    end_line: int
    kind: str
    symbol: str
    language: str
    score: float
    matched_via: list[str]
    explanation: str
    snippet: str
    open: OpenCommands
    related: list[RelatedItem] = Field(default_factory=list)


class QueryResult(SchemaModel):
    """Top-level csearch query response, schema version 1.0."""

    schema_version: Literal["1.0"] = "1.0"
    query: str
    index_meta: IndexMeta
    results: list[ResultItem]
    no_confident_match: bool

