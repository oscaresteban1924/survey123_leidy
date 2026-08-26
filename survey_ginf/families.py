from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
import hashlib

import pandas as pd

from .io_utils import read_table
from .textnorm import normalize_text


def normalized_columns(columns: Iterable[object]) -> frozenset[str]:
    return frozenset(normalize_text(str(c)).replace(" ", "_") for c in columns if str(c).strip())


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


@dataclass
class SchemaFamily:
    family_id: str
    representative: str
    members: list[str]
    min_similarity: float


def cluster_schema_families(files: list[str | Path], threshold: float = 0.82) -> pd.DataFrame:
    """Suggest near-duplicate schema families without sharing recipes automatically.

    Exact fingerprints remain the execution boundary. Families are only a review aid:
    they show that several slightly different forms are probably variants of one design.
    """
    if not 0.0 < threshold <= 1.0:
        raise ValueError("threshold debe estar entre 0 y 1")
    items: list[tuple[Path, frozenset[str]]] = []
    for f in files:
        p = Path(f)
        df = read_table(p)
        items.append((p, normalized_columns(df.columns)))

    families: list[dict] = []
    assignments: list[dict] = []
    for p, cols in items:
        best_idx = None
        best_score = -1.0
        for i, fam in enumerate(families):
            score = jaccard(cols, fam["columns"])
            if score > best_score:
                best_idx, best_score = i, score
        if best_idx is None or best_score < threshold:
            raw = "|".join(sorted(cols)).encode("utf-8")
            family_id = "FAM-" + hashlib.sha256(raw).hexdigest()[:10].upper()
            families.append({"id": family_id, "representative": p.name, "columns": cols, "members": [p.name]})
            score = 1.0
            fam_id = family_id
            rep = p.name
        else:
            fam = families[best_idx]
            fam["members"].append(p.name)
            score = best_score
            fam_id = fam["id"]
            rep = fam["representative"]
        assignments.append({
            "archivo": p.name,
            "familia_esquema": fam_id,
            "representante_familia": rep,
            "similitud_columnas": round(float(score), 4),
            "nota": "SUGERENCIA; no reutiliza receta automaticamente",
        })
    return pd.DataFrame(assignments)
