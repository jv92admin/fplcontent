from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .assembler import ContentAssembler
from ..triggers.salience_engine import SalienceEngine


class SectionWeaver:
    """
    Builds enriched section payloads by combining base module items with
    inlines derived from manager cards and salience rules.
    """

    def __init__(self, rules_path: str, cards_jsonl_path: str) -> None:
        self.engine = SalienceEngine(rules_path)
        self.cards = self._load_cards(cards_jsonl_path)
        # quick index by (manager_id, gw)
        self.card_index: Dict[tuple, Dict[str, Any]] = {}
        for c in self.cards:
            k = (str(c.get('manager_id')), int(c.get('gw')))
            self.card_index[k] = c

    @staticmethod
    def _load_cards(path: str) -> List[Dict[str, Any]]:
        p = Path(path)
        out: List[Dict[str, Any]] = []
        if not p.exists():
            return out
        if p.suffix.lower() == '.jsonl':
            with p.open('r', encoding='utf-8') as f:
                for line in f:
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        pass
        else:
            with p.open('r', encoding='utf-8') as f:
                j = json.load(f)
                if isinstance(j, list):
                    out.extend(j)
                elif isinstance(j, dict):
                    out.append(j)
        return out

    def _inline_for_manager(self, manager_id: Any, gw: int) -> Dict[str, str]:
        card = self.card_index.get((str(manager_id), int(gw)))
        if not card:
            return {}
        return self.engine.evaluate('manager_section', card)

    def weave_manager_sections(self, gws: List[int], output_dir: str) -> List[str]:
        assembler = ContentAssembler()
        outputs: List[str] = []
        for gw in gws:
            base_items = assembler.manager_performance_gw_all(gw)
            items: List[Dict[str, Any]] = []
            for it in base_items:
                mid = it.get('manager_id')
                inlines = self._inline_for_manager(mid, gw)
                it['inline'] = inlines
                items.append(it)
            payload = {
                'section': 'manager_performance',
                'gw': gw,
                'items': items,
                'identity': assembler._build_name_maps_from_used()
            }
            out_path = Path(output_dir) / f"manager_performance_gw{gw}.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with out_path.open('w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            outputs.append(str(out_path))
        return outputs


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Weave section payloads with salience-based inlines')
    parser.add_argument('--gws', type=str, default='1-3', help='Gameweeks range, e.g. 2-3 or 3')
    parser.add_argument('--rules', type=str, default='config/salience_rules.yaml')
    parser.add_argument('--cards', type=str, required=True, help='Path to manager_cards_gwX.jsonl')
    parser.add_argument('-o', '--output_dir', type=str, default='data/processed/sections')
    args = parser.parse_args()

    # parse gws
    if '-' in args.gws:
        a, b = args.gws.split('-', 1)
        gws = list(range(int(a), int(b) + 1))
    else:
        gws = [int(x) for x in args.gws.split(',') if x.strip()]

    weaver = SectionWeaver(args.rules, args.cards)
    paths = weaver.weave_manager_sections(gws, args.output_dir)
    for p in paths:
        print(f"Wrote: {p}")


if __name__ == '__main__':
    main()


