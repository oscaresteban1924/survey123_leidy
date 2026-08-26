from __future__ import annotations

import re
import unicodedata


_NULL_TOKENS = {"", "nan", "none", "<na>", "<null>", "null", "nulo"}


def normalize_text(value: object) -> str:
    """Normaliza texto para comparación sin destruir palabras reales.

    Importante: versiones anteriores convertían accidentalmente palabras que
    comenzaban por ``no`` (p. ej. ``Nombre`` -> ``no mbre``). Aquí ``No.2``,
    ``No 2``, ``Nº2`` y ``N°2`` se normalizan de forma controlada, pero
    ``Nombre``, ``Norte`` o ``Noral`` permanecen intactos.
    """
    if value is None:
        return ""
    text = str(value).strip().lower()
    if text in _NULL_TOKENS:
        return ""

    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))

    # Variantes habituales de numeración en nombres oficiales de barrios.
    text = (
        text.replace("n.º", "no")
        .replace("n.°", "no")
        .replace("nº", "no")
        .replace("n°", "no")
    )
    # Solo interpretar "no" como abreviatura de número cuando antecede a dígitos.
    text = re.sub(r"\bno\.?\s*(?=\d)", "no ", text)

    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_header(value: object) -> str:
    return normalize_text(value).replace(" ", "_")
