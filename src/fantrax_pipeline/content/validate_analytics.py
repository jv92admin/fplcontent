from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _load_json(path: str) -> Dict[str, Any]:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _count(items: List[Dict[str, Any]], metric_id: str, gw: int | None = None) -> int:
    c = 0
    for it in items:
        if it.get('metric_id') == metric_id and (gw is None or it.get('gameweek') == gw):
            c += 1
    return c


def validate(path: str) -> None:
    data = _load_json(path)
    meta = data.get('metadata', {})
    modules = data.get('modules', []) or []
    gws = meta.get('gameweeks', [])
    identity = meta.get('identity', {})
    players = identity.get('players', {})
    managers = identity.get('managers', {})

    print(f"Gameweeks: {gws}")
    print(f"Players mapped: {len(players)} | Managers mapped: {len(managers)}")

    by_id: Dict[int, List[Dict[str, Any]]] = {}
    for mod in modules:
        gw = mod.get('gameweek')
        by_id.setdefault(gw, []).append(mod)

    for gw in gws:
        mods = by_id.get(gw, [])
        print(f"\nGW{gw}:")
        for m in mods:
            m_id = m.get('id')
            items = m.get('items', [])
            print(f"  {m_id}: {len(items)} items")
        # Quick checks
        # Names present for top scorer items
        for m in mods:
            if m.get('id') == 'player_performance':
                items = m.get('items', [])
                if items:
                    it = items[0]
                    pid = it.get('player_id'); mid = it.get('manager_id')
                    pn = players.get(str(pid)); mn = managers.get(str(mid))
                    if pn is None or mn is None:
                        print("  WARN: Missing name mapping for top player_performance row")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Validate analytics_report.json structure and coverage')
    parser.add_argument('-i', '--input', type=str, default='data/processed/analytics_report.json')
    args = parser.parse_args()
    validate(args.input)


if __name__ == '__main__':
    main()


