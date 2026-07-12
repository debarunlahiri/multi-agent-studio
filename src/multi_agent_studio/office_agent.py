from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import oracledb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]


def _project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


CATALOG_PATH = _project_path(
    os.getenv("OFFICE_QUERY_CATALOG", "config/oracle_queries.json")
)
INDEX_PATH = _project_path(
    os.getenv("OFFICE_VECTOR_INDEX", "data/office_query_index.npz")
)
EMBED_MODEL = os.getenv("OFFICE_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
MIN_SCORE = float(os.getenv("OFFICE_MIN_SCORE", "0.35"))
MAX_ROWS = int(os.getenv("OFFICE_MAX_ROWS", "100"))
LOCK = threading.RLock()


@dataclass
class QueryDefinition:
    id: str
    description: str
    examples: list[str]
    sql: str
    parameters: list[str]


def _catalog() -> list[QueryDefinition]:
    raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    queries = []
    for item in raw.get("queries", []):
        if not item.get("enabled", True):
            continue
        sql = item["sql"].strip().rstrip(";")
        if not re.match(r"^(SELECT|WITH)\b", sql, re.IGNORECASE):
            raise ValueError(f"Query {item['id']} is not read-only SELECT/WITH SQL")
        if re.search(
            r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|TRUNCATE|GRANT|REVOKE|EXECUTE|BEGIN)\b",
            sql,
            re.IGNORECASE,
        ):
            raise ValueError(f"Query {item['id']} contains a blocked SQL keyword")
        queries.append(
            QueryDefinition(
                id=item["id"],
                description=item["description"],
                examples=item.get("examples", []),
                sql=sql,
                parameters=item.get("parameters", []),
            )
        )
    if not queries:
        raise RuntimeError(f"No enabled Oracle queries exist in {CATALOG_PATH}")
    return queries


def _model() -> SentenceTransformer:
    if not hasattr(_model, "instance"):
        _model.instance = SentenceTransformer(EMBED_MODEL)
    return _model.instance


def rebuild_index() -> int:
    """Embed the approved Oracle query catalog and save the local vector index."""
    queries = _catalog()
    texts = [q.description + "\n" + "\n".join(q.examples) for q in queries]
    vectors = _model().encode(texts, normalize_embeddings=True, show_progress_bar=True)
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        INDEX_PATH, ids=np.array([q.id for q in queries]), vectors=vectors
    )
    return len(queries)


def _index(queries: list[QueryDefinition]):
    expected = [q.id for q in queries]
    if not INDEX_PATH.is_file():
        rebuild_index()
    data = np.load(INDEX_PATH, allow_pickle=False)
    ids, vectors = data["ids"].tolist(), data["vectors"]
    if ids != expected:
        rebuild_index()
        data = np.load(INDEX_PATH, allow_pickle=False)
        ids, vectors = data["ids"].tolist(), data["vectors"]
    return ids, vectors


def select_query(question: str) -> tuple[QueryDefinition, float]:
    queries = _catalog()
    ids, vectors = _index(queries)
    query_vector = _model().encode([question], normalize_embeddings=True)[0]
    scores = vectors @ query_vector
    position = int(np.argmax(scores))
    score = float(scores[position])
    if score < MIN_SCORE:
        raise ValueError(
            f"No approved office query matched confidently (best score {score:.3f})"
        )
    by_id = {query.id: query for query in queries}
    return by_id[ids[position]], score


def _connection():
    required = {
        name: os.getenv(name, "").strip()
        for name in ("ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_DSN")
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing Oracle configuration: {', '.join(missing)}")
    return oracledb.connect(
        user=required["ORACLE_USER"],
        password=required["ORACLE_PASSWORD"],
        dsn=required["ORACLE_DSN"],
    )


def ask_office(
    question: str, parameters: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Route a question to an approved Oracle query and return rows."""
    parameters = parameters or {}
    with LOCK:
        definition, score = select_query(question)
        missing = [name for name in definition.parameters if name not in parameters]
        unexpected = [name for name in parameters if name not in definition.parameters]
        if missing:
            raise ValueError(
                f"Selected query '{definition.id}' requires parameters: {', '.join(missing)}"
            )
        if unexpected:
            raise ValueError(
                f"Unexpected parameters for '{definition.id}': {', '.join(unexpected)}"
            )
        with _connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(definition.sql, parameters)
                columns = [item[0].lower() for item in cursor.description]
                rows = [dict(zip(columns, row)) for row in cursor.fetchmany(MAX_ROWS)]
        return {
            "query_id": definition.id,
            "match_score": score,
            "row_count": len(rows),
            "rows": rows,
        }
