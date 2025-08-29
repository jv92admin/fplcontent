from __future__ import annotations

import os
import re
from typing import Any, Dict

import numpy as np
from unidecode import unidecode


def ensure_dir(path: str) -> None:
    if path and not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def normalize_player_name(raw: Any) -> str:
    """Normalize a player name to a stable `player_key`.

    Lowercase, strip, deaccent, collapse whitespace and punctuation.
    """
    if raw is None:
        return ""
    text = str(raw)
    text = unidecode(text)
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def coerce_numeric(series, errors: str = "coerce"):
    return np.where(series.isna(), np.nan, series).astype(object)


def to_numeric_safe(series):
    import pandas as pd

    return pd.to_numeric(series, errors="coerce")


def rename_if_exists(df, mapping: Dict[str, str]):
    cols = {k: v for k, v in mapping.items() if k in df.columns}
    return df.rename(columns=cols)


