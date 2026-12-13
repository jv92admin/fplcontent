"""
Trial stats generator from temporal flat CSVs (no API calls).

Reads the latest temporal player-manager CSV (or a provided path) and writes a
compact JSON with sanity metrics useful for validating downstream content
assembly. Keeps strictly to flat files to avoid any data leakage.

Outputs: data/processed/trial_stats.json (by default)
"""

from __future__ import annotations

import json
import os
import glob
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

import pandas as pd


DEFAULT_INPUT_GLOB = "data/comprehensive_temporal/player_manager_gameweek_*.csv"
DEFAULT_OUTPUT = Path("data/processed/trial_stats.json")


def _find_latest_temporal_csv(pattern: str = DEFAULT_INPUT_GLOB) -> Optional[str]:
    candidates = glob.glob(pattern)
    if not candidates:
        return None
    candidates.sort(key=lambda p: os.path.getmtime(p))
    return candidates[-1]


def _to_float(val: Any) -> Optional[float]:
    try:
        f = float(val)
        if pd.isna(f):
            return None
        return f
    except Exception:
        return None


def _safe_col(df: pd.DataFrame, name: str) -> bool:
    return name in df.columns


def build_trial_stats(input_csv: Optional[str] = None, output_json: Path = DEFAULT_OUTPUT) -> str:
    src = input_csv or _find_latest_temporal_csv()
    if not src or not Path(src).exists():
        raise FileNotFoundError(f"Temporal CSV not found. Looked for: {input_csv or DEFAULT_INPUT_GLOB}")

    df = pd.read_csv(src)

    # Basic summary
    rows = int(len(df))
    cols = int(len(df.columns))

    # Ensure expected columns exist gracefully
    has_owned = _safe_col(df, "fx_owned_status")
    has_manager = _safe_col(df, "canonical_manager_name") or _safe_col(df, "fx_fantrax_team_name")
    has_fx_pts_gw = _safe_col(df, "fx_fpts_gw")
    has_fpl_pts_gw = _safe_col(df, "fpl_total_points_gw")
    has_player_name = _safe_col(df, "canonical_player_name")
    has_gameweek = _safe_col(df, "gameweek")

    # Gameweeks present
    gameweeks: List[int] = []
    if has_gameweek:
        try:
            gameweeks = sorted({int(x) for x in df["gameweek"].dropna().unique().tolist()})
        except Exception:
            pass

    # Global owned/free counts
    owned_rows = int(df[df["fx_owned_status"].astype(str) == "owned"].shape[0]) if has_owned else None
    free_rows = int(df[df["fx_owned_status"].astype(str) == "not_owned"].shape[0]) if has_owned else None

    result: Dict[str, Any] = {
        "source_csv": src,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "summary": {
            "rows": rows,
            "columns": cols,
            "owned_rows": owned_rows,
            "free_agent_rows": free_rows,
        },
        "gw_stats": {}
    }

    # Per-GW stats
    for gw in gameweeks:
        gw_df = df[df["gameweek"].astype(str) == str(gw)] if has_gameweek else df

        owned_ct = int(gw_df[gw_df["fx_owned_status"].astype(str) == "owned"].shape[0]) if has_owned else None
        free_ct = int(gw_df[gw_df["fx_owned_status"].astype(str) == "not_owned"].shape[0]) if has_owned else None

        # Top FX GW players
        top_fx: List[Dict[str, Any]] = []
        if has_fx_pts_gw and has_player_name:
            tmp = gw_df[["canonical_player_name", "fx_fpts_gw"]].copy()
            if has_manager:
                mgr_col = "canonical_manager_name" if "canonical_manager_name" in gw_df.columns else "fx_fantrax_team_name"
                tmp[mgr_col] = gw_df[mgr_col]
            tmp["fx_fpts_gw"] = pd.to_numeric(tmp["fx_fpts_gw"], errors="coerce").fillna(0.0)
            tmp = tmp.sort_values("fx_fpts_gw", ascending=False)
            for _, r in tmp.head(15).iterrows():
                entry = {
                    "player": r.get("canonical_player_name"),
                    "points": float(r.get("fx_fpts_gw", 0.0)),
                }
                if has_manager:
                    entry["manager"] = r.get("canonical_manager_name") or r.get("fx_fantrax_team_name")
                top_fx.append(entry)

        # Top FPL GW players
        top_fpl: List[Dict[str, Any]] = []
        if has_fpl_pts_gw and has_player_name:
            tmp2 = gw_df[["canonical_player_name", "fpl_total_points_gw"]].copy()
            tmp2["fpl_total_points_gw"] = pd.to_numeric(tmp2["fpl_total_points_gw"], errors="coerce").fillna(0.0)
            tmp2 = tmp2.sort_values("fpl_total_points_gw", ascending=False)
            for _, r in tmp2.head(15).iterrows():
                top_fpl.append({
                    "player": r.get("canonical_player_name"),
                    "points": float(r.get("fpl_total_points_gw", 0.0)),
                })

        # Manager totals (FX points this GW)
        manager_totals: List[Dict[str, Any]] = []
        if has_fx_pts_gw and has_manager:
            mgr_col = "canonical_manager_name" if "canonical_manager_name" in gw_df.columns else "fx_fantrax_team_name"
            agg = (
                gw_df[[mgr_col, "fx_fpts_gw", "fx_owned_status"]]
                .assign(fx_fpts_gw=pd.to_numeric(gw_df["fx_fpts_gw"], errors="coerce").fillna(0.0))
            )
            # Count only non-free-agent rows if owned column exists
            if has_owned:
                agg = agg[agg["fx_owned_status"].astype(str) == "owned"]
            grp = agg.groupby(mgr_col, dropna=True)["fx_fpts_gw"].sum().reset_index()
            grp = grp.sort_values("fx_fpts_gw", ascending=False).head(15)
            for _, r in grp.iterrows():
                manager_totals.append({
                    "manager": r.get(mgr_col),
                    "points": float(r.get("fx_fpts_gw", 0.0))
                })

        result["gw_stats"][str(gw)] = {
            "owned": owned_ct,
            "free_agents": free_ct,
            "top_fx_players_gw": top_fx,
            "top_fpl_players_gw": top_fpl,
            "manager_totals_fx": manager_totals,
        }

    # Write
    output_json.parent.mkdir(parents=True, exist_ok=True)
    with output_json.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"Wrote: {output_json}")
    return str(output_json)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Generate trial stats JSON from temporal flat CSVs")
    parser.add_argument("-i", "--input", help="Path to temporal CSV (defaults to latest)")
    parser.add_argument("-o", "--output", help="Output JSON path", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()

    build_trial_stats(args.input, Path(args.output))


if __name__ == "__main__":
    main()


