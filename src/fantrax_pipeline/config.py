from __future__ import annotations

import os
from typing import Any, Dict

import yaml


DEFAULTS: Dict[str, Any] = {
    "league_size": 14,
    "paths": {
        "inputs_root": ".",
        "outputs_root": "data/processed",
        "qa_root": "data/qa",
        "aliases_root": ".",
    },
    "fixture": {"early_window_gw_start": 1, "early_window_gw_end": 6},
    "thresholds": {
        "news_top_round_max": 4,
        "news_abs_voe_min": 20,
        "news_abs_yoy_adp_min": 30,
    },
    "columns": {
        "draft_player_col": "Player",
        "draft_team_code_col": "Team",
        "fantasy_team_col": "Fantasy Team",
    },
    "rules": {"rules_file": "Rules.csv"},
}


def deep_update(base: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = deep_update(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path: str | None) -> Dict[str, Any]:
    config = DEFAULTS.copy()
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            user_cfg = yaml.safe_load(f) or {}
        config = deep_update(config, user_cfg)

    # Resolve absolute paths
    for key in ["inputs_root", "outputs_root", "qa_root", "aliases_root"]:
        p = config["paths"][key]
        config["paths"][key] = os.path.abspath(p)

    return config


