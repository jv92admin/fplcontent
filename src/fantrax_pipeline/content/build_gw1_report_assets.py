#!/usr/bin/env python3
"""
Builds data assets for the printable GW1 HTML report.

Reads the temporal CSV and produces a compact JSON with:
- xGI vs FPL points scatter (players with a goal or assist only), with category tags via regression
- Draft Round vs Fantrax GW points scatter (capped per manager)
- Optional KPIs: top manager score and median manager score
"""

from __future__ import annotations

import csv
import json
from math import sqrt
from pathlib import Path
from statistics import median
from typing import Dict, List, Optional


INPUT_CSV = Path("data/comprehensive_temporal/player_manager_gameweek_gw1-2_temporal.csv")
OUTPUT_JSON = Path("data/processed/gw1_report_data.json")


def _to_float(val: str) -> Optional[float]:
    try:
        return float(val)
    except Exception:
        return None


def _to_int(val: str) -> Optional[int]:
    try:
        return int(float(val))
    except Exception:
        return None


def _is_unknown_player(name: str) -> bool:
    n = (name or "").strip().lower()
    if not n:
        return True
    return ("unknown" in n) or n.startswith("player_") or n.startswith("unknown_")


def build_assets():
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"Missing CSV: {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Column names
    col_gw = "gameweek"
    col_player = "canonical_player_name"
    col_round = "draft_round"
    col_fx_pts_gw = "fx_fpts_gw"
    col_fpl_pts_gw = "fpl_total_points_gw"
    col_fpl_goals_gw = "fpl_goals_scored_gw"
    col_fpl_assists_gw = "fpl_assists_gw"
    col_fpl_xgi_gw = "fpl_expected_goal_involvements_gw"
    col_fpl_minutes_gw = "fpl_minutes_gw"
    col_manager_name = "fx_fantrax_team_name" if rows and "fx_fantrax_team_name" in rows[0] else "fx_team_name"

    # Filter for GW1
    gw1 = [r for r in rows if str(r.get(col_gw, "")).strip() == "1"]

    # Manager totals (for optional KPIs)
    manager_totals: Dict[str, float] = {}
    for r in gw1:
        name = r.get(col_manager_name) or ""
        pts = _to_float(r.get(col_fx_pts_gw, "")) or 0.0
        if not name:
            continue
        manager_totals[name] = manager_totals.get(name, 0.0) + pts

    top_manager = None
    top_manager_score = None
    if manager_totals:
        top_manager, top_manager_score = max(manager_totals.items(), key=lambda kv: kv[1])
    manager_median = median(manager_totals.values()) if manager_totals else None

    # xGI vs FPL points (players with minutes >= 30 and with at least one goal or assist)
    candidates: List[Dict] = []
    seen_players = set()
    for r in gw1:
        name = (r.get(col_player) or "").strip()
        if not name or name in seen_players or _is_unknown_player(name):
            continue
        minutes = _to_float(r.get(col_fpl_minutes_gw, "")) or 0.0
        xgi = _to_float(r.get(col_fpl_xgi_gw, ""))
        fpl_pts = _to_float(r.get(col_fpl_pts_gw, ""))
        goals = _to_int(r.get(col_fpl_goals_gw, "")) or 0
        assists = _to_int(r.get(col_fpl_assists_gw, "")) or 0
        if minutes < 30 or xgi is None or fpl_pts is None:
            continue
        if (goals + assists) <= 0:
            continue
        candidates.append({
            "player": name,
            "x": float(xgi),
            "y": float(fpl_pts),
            "goals": goals,
            "assists": assists,
        })
        seen_players.add(name)

    # Linear regression y = m*x + b for expected FPL points from xGI
    xgi_points: List[Dict] = []
    if len(candidates) >= 3:
        n = len(candidates)
        sumx = sum(p["x"] for p in candidates)
        sumy = sum(p["y"] for p in candidates)
        sumxy = sum(p["x"] * p["y"] for p in candidates)
        sumx2 = sum(p["x"] ** 2 for p in candidates)
        denom = n * sumx2 - (sumx ** 2)
        if denom != 0:
            m = (n * sumxy - sumx * sumy) / denom
            b = (sumy - m * sumx) / n
        else:
            m, b = 0.0, sumy / n
        # Residual-based threshold
        residuals = [p["y"] - (m * p["x"] + b) for p in candidates]
        mean_res = sum(residuals) / n
        var_res = sum((r - mean_res) ** 2 for r in residuals) / max(1, n - 1)
        std_res = sqrt(var_res)
        epsilon = max(3.0, 0.75 * std_res)
        for p in candidates:
            y_hat = m * p["x"] + b
            diff = p["y"] - y_hat
            if diff > epsilon:
                category = "overperformer"
            elif diff < -epsilon:
                category = "underperformer"
            else:
                category = "fair"
            xgi_points.append({
                "player": p["player"],
                "x": round(p["x"], 2),
                "y": round(p["y"], 2),
                "goals": p["goals"],
                "assists": p["assists"],
                "category": category,
            })
    else:
        xgi_points = candidates

    # Keep a manageable set: top by xGI and top by FPL points
    top_by_xgi = sorted(xgi_points, key=lambda d: d["x"], reverse=True)[:30]
    top_by_fpl = sorted(xgi_points, key=lambda d: d["y"], reverse=True)[:30]
    combined = []
    added = set()
    for item in top_by_xgi + top_by_fpl:
        key = item["player"]
        if key not in added:
            combined.append(item)
            added.add(key)
    xgi_points = combined

    # Draft Round vs Fantrax GW Points (cap per manager)
    draft_points: List[Dict] = []
    seen_players2 = set()
    for r in gw1:
        name = (r.get(col_player) or "").strip()
        if not name or name in seen_players2 or _is_unknown_player(name):
            continue
        round_val = _to_float(r.get(col_round, ""))
        fx_pts = _to_float(r.get(col_fx_pts_gw, ""))
        manager_name = (r.get(col_manager_name) or "").strip()
        if fx_pts is None:
            continue
        draft_points.append({
            "player": name,
            "round": int(round_val) if round_val is not None else None,
            "points": round(fx_pts, 2),
            "manager": manager_name
        })
        seen_players2.add(name)

    # Choose interesting subset
    top15 = sorted(draft_points, key=lambda d: d["points"], reverse=True)[:15]
    busts = [d for d in draft_points if d["points"] <= 0][:15]
    elites = [d for d in draft_points if (d["round"] is not None and d["round"] <= 2)]
    undrafted_hits = [d for d in draft_points if d["round"] is None and d["points"] >= 10]

    # Merge with per-manager cap
    MAX_PER_MANAGER = 3
    manager_count: Dict[str, int] = {}
    pick_set: List[Dict] = []

    def _try_add(item: Dict):
        mgr = item.get("manager", "")
        cnt = manager_count.get(mgr, 0)
        if cnt >= MAX_PER_MANAGER:
            return
        if item not in pick_set:
            pick_set.append(item)
            manager_count[mgr] = cnt + 1

    for group in (top15, busts, elites, undrafted_hits):
        for it in group:
            _try_add(it)

    # Global cap to keep the plot readable
    pick_set = sorted(pick_set, key=lambda d: d["points"], reverse=True)[:60]

    data = {
        "kpis": {
            "top_manager": top_manager,
            "top_manager_score": round(top_manager_score, 2) if top_manager_score is not None else None,
            "manager_median": round(manager_median, 2) if manager_median is not None else None,
        },
        "xgi_scatter": xgi_points,
        "draft_scatter": pick_set,
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Wrote: {OUTPUT_JSON}")


if __name__ == "__main__":
    build_assets()


