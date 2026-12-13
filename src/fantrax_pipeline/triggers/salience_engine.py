from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class SalienceRule:
    id: str
    any: Optional[List[str]] = None
    all: Optional[List[str]] = None


class SafeEvaluator:
    """
    Very limited evaluator for expressions over dictionaries.
    Supports attribute-style access via dotted keys and simple comparisons.
    """

    def __init__(self, context: Dict[str, Any]):
        self.ctx = context

    def get(self, dotted: str) -> Any:
        parts = dotted.split('.')
        cur: Any = self.ctx
        for p in parts:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                return None
        return cur

    def eval_pred(self, pred: str) -> bool:
        # Supported forms: "a.b >= 6", "a.b == 'win'", "a.b is not None"
        s = pred.strip()
        # handle None checks
        if ' is not None' in s:
            k = s.replace(' is not None', '').strip()
            return self.get(k) is not None
        if ' is None' in s:
            k = s.replace(' is None', '').strip()
            return self.get(k) is None
        # operators
        for op in ['>=', '<=', '==', '>', '<']:
            if op in s:
                left, right = [x.strip() for x in s.split(op, 1)]
                lval = self.get(left)
                # try to parse right as number or string
                rval: Any
                if right.startswith("'") and right.endswith("'"):
                    rval = right[1:-1]
                elif right.startswith('"') and right.endswith('"'):
                    rval = right[1:-1]
                else:
                    try:
                        rval = float(right)
                    except Exception:
                        rval = self.get(right)
                try:
                    if op == '==':
                        return lval == rval
                    if op == '>=':
                        return (lval is not None) and (rval is not None) and float(lval) >= float(rval)
                    if op == '<=':
                        return (lval is not None) and (rval is not None) and float(lval) <= float(rval)
                    if op == '>':
                        return (lval is not None) and (rval is not None) and float(lval) > float(rval)
                    if op == '<':
                        return (lval is not None) and (rval is not None) and float(lval) < float(rval)
                except Exception:
                    return False
        return False


class SalienceEngine:
    def __init__(self, rules_path: str) -> None:
        self.rules_path = rules_path
        self.rules = self._load_rules(rules_path)

    @staticmethod
    def _load_rules(path: str) -> Dict[str, Any]:
        with open(path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}

    def render_inline(self, template: str, context: Dict[str, Any]) -> str:
        # Simple dotted-key replacement: {a.b}
        out = template
        # Collect placeholders
        parts: List[str] = []
        idx = 0
        while True:
            i = out.find('{', idx)
            if i == -1:
                break
            j = out.find('}', i)
            if j == -1:
                break
            parts.append(out[i+1:j])
            idx = j + 1
        ev = SafeEvaluator(context)
        for key in parts:
            val = ev.get(key)
            rep = '' if val is None else str(val)
            out = out.replace('{' + key + '}', rep)
        return out[:250]  # enforce 250-char budget

    def evaluate(self, section: str, card: Dict[str, Any]) -> Dict[str, str]:
        sec = self.rules.get(section, {})
        inlines_spec = sec.get('inlines', {})
        fmt_spec = sec.get('format', {})
        result: Dict[str, str] = {}

        # For manager sections, the card is manager-centric already
        ctx = card
        ev = SafeEvaluator(ctx)
        for inline_id, cond in inlines_spec.items():
            passed = False
            # Support any/all lists
            any_list = cond.get('any') if isinstance(cond, dict) else None
            all_list = cond.get('all') if isinstance(cond, dict) else None
            if any_list:
                passed = any(ev.eval_pred(p) for p in any_list)
            if all_list and not passed:
                passed = all(ev.eval_pred(p) for p in all_list)
            if passed:
                tmpl = fmt_spec.get(inline_id)
                if tmpl:
                    result[inline_id] = self.render_inline(tmpl, ctx)
        return result


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Evaluate salience inlines for a single manager card JSON input')
    parser.add_argument('-r', '--rules', required=True, help='Path to salience_rules.yaml')
    parser.add_argument('-i', '--input', required=True, help='Path to single card JSON file or JSONL')
    args = parser.parse_args()

    engine = SalienceEngine(args.rules)
    path = Path(args.input)
    items: List[Dict[str, Any]] = []
    if path.suffix.lower() == '.jsonl':
        with path.open('r', encoding='utf-8') as f:
            for line in f:
                try:
                    items.append(json.loads(line))
                except Exception:
                    pass
    else:
        with path.open('r', encoding='utf-8') as f:
            items.append(json.load(f))

    for it in items:
        inlines = engine.evaluate('manager_section', it)
        print(json.dumps({'manager_id': it.get('manager_id'), 'gw': it.get('gw'), 'inlines': inlines}, ensure_ascii=False))


if __name__ == '__main__':
    main()


