"""
Audits temporal comprehensive CSVs and generates a definitive schema report.

Outputs two artifacts under data/processed/:
- temporal_schema_report.json: machine-readable report with field presence, dtype samples, null %, sample values
- temporal_schema_report.md: concise markdown summary for humans

Reads only flat files (no API calls).
"""

from __future__ import annotations

import json
import os
import glob
from pathlib import Path
from typing import Dict, Any, List, Optional

import pandas as pd


DEFAULT_INPUT_GLOB = "data/comprehensive_temporal/player_manager_gameweek_*.csv"
OUT_JSON = Path("data/processed/temporal_schema_report.json")
OUT_MD = Path("data/processed/temporal_schema_report.md")


def _find_latest_csv(pattern: str = DEFAULT_INPUT_GLOB) -> Optional[str]:
    files = glob.glob(pattern)
    if not files:
        return None
    files.sort(key=lambda p: os.path.getmtime(p))
    return files[-1]


def _infer_dtype(series: pd.Series) -> str:
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    # Try datetime
    try:
        parsed = pd.to_datetime(series.dropna().head(50), errors="coerce")
        if parsed.notna().any():
            return "datetime"
    except Exception:
        pass
    return "string"


def _null_pct(series: pd.Series) -> float:
    n = len(series)
    if n == 0:
        return 0.0
    return float(series.isna().sum()) * 100.0 / n


def audit_temporal_schema(input_csv: Optional[str] = None) -> Dict[str, Any]:
    src = input_csv or _find_latest_csv()
    if not src or not Path(src).exists():
        raise FileNotFoundError(f"Temporal CSV not found. Looked for: {input_csv or DEFAULT_INPUT_GLOB}")

    df = pd.read_csv(src)

    report: Dict[str, Any] = {
        "source_csv": src,
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "fields": {},
    }

    # Analyze each column
    for col in df.columns:
        series = df[col]
        dtype = _infer_dtype(series)
        null_pct = _null_pct(series)
        # Sample non-null values
        samples = [str(v) for v in series.dropna().unique()[:5]]
        report["fields"][col] = {
            "dtype_inferred": dtype,
            "null_percent": round(null_pct, 2),
            "sample_values": samples,
        }

    # Write JSON
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with OUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Write Markdown summary
    lines: List[str] = []
    lines.append(f"Source: `{src}`\n")
    lines.append(f"Rows: {report['row_count']}, Columns: {report['column_count']}\n")
    lines.append("### Fields\n")
    # Limit to a readable subset, but include all with brief lines
    for name, meta in report["fields"].items():
        dtype = meta["dtype_inferred"]
        nullp = meta["null_percent"]
        samples = ", ".join(meta["sample_values"]) if meta["sample_values"] else ""
        lines.append(f"- **{name}** — {dtype}, null%: {nullp}, samples: {samples}")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"Wrote: {OUT_JSON}")
    print(f"Wrote: {OUT_MD}")
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Audit temporal CSV schema and emit JSON + Markdown")
    parser.add_argument("-i", "--input", help="Path to temporal CSV (defaults to latest)")
    args = parser.parse_args()
    audit_temporal_schema(args.input)


if __name__ == "__main__":
    main()


