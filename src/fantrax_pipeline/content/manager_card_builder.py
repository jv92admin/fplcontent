from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd


PLAYER_TEMPORAL_GLOB = "data/comprehensive_temporal/player_manager_gameweek_*.csv"
MANAGER_TEMPORAL_GLOB = "data/comprehensive_temporal/manager_gameweek_standings_*.csv"
TX_GLOB = "data/comprehensive_temporal/fantasy_transactions_*.csv"


def _latest(path_glob: str) -> Optional[Path]:
    paths = sorted(Path(p) for p in Path().glob(path_glob))
    return paths[-1] if paths else None


def _read_csv(path: Optional[Path]) -> pd.DataFrame:
    if not path or not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _to_ts() -> str:
    return pd.Timestamp.utcnow().isoformat() + "Z"


def _num(val: Any) -> Optional[float]:
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except Exception:
        return None


@dataclass
class BuilderSources:
    player_path: Optional[Path]
    manager_path: Optional[Path]
    tx_path: Optional[Path]


class ManagerCardBuilder:
    """
    Builds canonical manager cards for a given gameweek from temporal flat files.

    Card key: (manager_id, gw). Cards include FX/FPL GW stats, matchup context,
    lineup efficiency, bench pain, captaincy delta (FPL), and transaction summaries
    available from the manager standings file. Version is an ISO timestamp.
    """

    def __init__(self,
                 player_temporal: Optional[Path] = None,
                 manager_temporal: Optional[Path] = None,
                 transactions: Optional[Path] = None) -> None:
        self.sources = BuilderSources(
            player_path=player_temporal or _latest(PLAYER_TEMPORAL_GLOB),
            manager_path=manager_temporal or _latest(MANAGER_TEMPORAL_GLOB),
            tx_path=transactions or _latest(TX_GLOB),
        )
        self.player_df = _read_csv(self.sources.player_path)
        self.manager_df = _read_csv(self.sources.manager_path)
        self.tx_df = _read_csv(self.sources.tx_path)

        for df in (self.player_df, self.manager_df, self.tx_df):
            if not df.empty and 'gameweek' in df.columns:
                df['gameweek'] = pd.to_numeric(df['gameweek'], errors='coerce').astype('Int64')

    def _resolve_manager_name(self, manager_id: Any) -> Optional[str]:
        if manager_id is None or self.manager_df.empty:
            return None
        rows = self.manager_df[self.manager_df['master_manager_id'] == manager_id]
        if rows.empty:
            return None
        for c in ['manager_display_name', 'canonical_manager_name', 'fx_manager_name', 'fpl_manager_name', 'manager_name']:
            if c in rows.columns:
                val = rows[c].dropna()
                if not val.empty:
                    return str(val.iloc[0])
        return None

    def _resolve_player_name(self, player_id: Any) -> Optional[str]:
        if player_id is None or self.player_df.empty:
            return None
        rows = self.player_df[self.player_df['master_player_id'] == player_id]
        if rows.empty:
            return None
        for c in ['canonical_player_name', 'player_name', 'fpl_web_name', 'fx_player_name']:
            if c in rows.columns:
                val = rows[c].dropna()
                if not val.empty:
                    return str(val.iloc[0])
        return None

    def _fx_optimal_xi_points(self, df_manager_players: pd.DataFrame) -> Optional[float]:
        if df_manager_players.empty:
            return None
        pts_col = 'fx_fpts_gw'
        # Position bucket normalization similar to assembler
        def _bucket(p: Any) -> Optional[str]:
            p = (str(p or '')).upper()
            if p in ('G', 'GKP'):
                return 'GK'
            if p.startswith('D'):
                return 'DEF'
            if p.startswith('M'):
                return 'MID'
            if p.startswith('F'):
                return 'FWD'
            return None

        df = df_manager_players.copy()
        if 'position' in df.columns:
            df['pos_bucket'] = df['position'].apply(_bucket)
        else:
            df['pos_bucket'] = None
        df['score'] = pd.to_numeric(df.get(pts_col), errors='coerce').fillna(0.0)
        df = df.sort_values('score', ascending=False)
        selected: List[int] = []
        counts = {'GK': 0, 'DEF': 0, 'MID': 0, 'FWD': 0}
        for _, r in df.iterrows():
            if len(selected) >= 11:
                break
            b = r.get('pos_bucket')
            if b is None:
                continue
            if b == 'GK' and counts['GK'] >= 1:
                continue
            if b == 'DEF' and counts['DEF'] >= 5:
                continue
            if b == 'MID' and counts['MID'] >= 5:
                continue
            if b == 'FWD' and counts['FWD'] >= 3:
                continue
            selected.append(r)
            counts[b] += 1
        # Minimums
        def _fill_min(bucket: str, min_required: int):
            nonlocal selected
            current = counts[bucket]
            if current >= min_required:
                return
            rem = df[~df.index.isin([s.name for s in selected]) & (df['pos_bucket'] == bucket)]
            for _, rr in rem.iterrows():
                if len(selected) >= 11:
                    break
                selected.append(rr)
                counts[bucket] += 1
                if counts[bucket] >= min_required:
                    break
        _fill_min('DEF', 3)
        _fill_min('MID', 3)
        _fill_min('FWD', 1)
        if counts['GK'] == 0:
            rem_gk = df[df['pos_bucket'] == 'GK']
            if not rem_gk.empty and len(selected) < 11:
                selected.append(rem_gk.iloc[0])
                counts['GK'] = 1
        total = sum(float(s.get('score') or 0.0) for s in selected[:11])
        return total

    def _bench_and_efficiency_fx(self, gw_players_df: pd.DataFrame, manager_id: Any, gw: int) -> Tuple[Optional[float], Optional[float]]:
        df_mgr = gw_players_df[gw_players_df['master_manager_id'] == manager_id]
        if df_mgr.empty:
            return (None, None)
        optimal = self._fx_optimal_xi_points(df_mgr)
        mrow = None
        if not self.manager_df.empty:
            r = self.manager_df[(self.manager_df['master_manager_id'] == manager_id) & (self.manager_df['gameweek'] == gw)]
            if not r.empty:
                mrow = r.iloc[0]
        actual = _num(mrow.get('fx_gameweek_points')) if mrow is not None else None
        if optimal is None or actual is None:
            return (None, None)
        bench_pain = max(0.0, optimal - actual)
        eff = float((actual / optimal) * 100.0) if optimal > 0 else 0.0
        if eff > 100.0:
            eff = 100.0
        return (round(bench_pain, 2), round(eff, 2))

    def _fpl_captain_delta(self, gw_players_df: pd.DataFrame, manager_id: Any) -> Tuple[Optional[Any], Optional[str], Optional[float]]:
        fpl = gw_players_df
        if fpl.empty or 'fpl_captain_flag' not in fpl.columns:
            return (None, None, None)
        cap = fpl[(fpl['master_manager_id'] == manager_id) & (fpl['fpl_captain_flag'] == True)]
        if cap.empty:
            return (None, None, None)
        cap_row = cap.iloc[0]
        cap_pts = _num(cap_row.get('fpl_total_points_gw')) or 0.0
        squad = fpl[fpl['master_manager_id'] == manager_id]
        best = float(pd.to_numeric(squad.get('fpl_total_points_gw'), errors='coerce').fillna(0.0).max()) if not squad.empty else 0.0
        delta = best - cap_pts
        pid = cap_row.get('master_player_id')
        return (pid, self._resolve_player_name(pid), float(delta))

    def build_cards_for_gw(self, gw: int) -> List[Dict[str, Any]]:
        if self.manager_df.empty:
            return []
        version = _to_ts()
        m_gw = self.manager_df[self.manager_df['gameweek'] == gw].copy()
        p_gw = self.player_df[self.player_df['gameweek'] == gw].copy() if not self.player_df.empty else pd.DataFrame()
        # Precompute league median FX GW points
        median_fx = None
        if not m_gw.empty and 'fx_gameweek_points' in m_gw.columns:
            s = pd.to_numeric(m_gw.get('fx_gameweek_points'), errors='coerce').dropna()
            median_fx = float(s.median()) if not s.empty else None

        cards: List[Dict[str, Any]] = []
        for mmid in m_gw['master_manager_id'].dropna().unique():
            row = m_gw[m_gw['master_manager_id'] == mmid].iloc[0]
            fx_points = _num(row.get('fx_gameweek_points'))
            fpl_points = _num(row.get('fpl_gameweek_points'))
            fx_rank = _num(row.get('fx_gameweek_rank'))
            fpl_rank = _num(row.get('fpl_gameweek_rank'))
            opp = row.get('fx_opponent_manager_id') if 'fx_opponent_manager_id' in row.index else None
            result = row.get('fx_matchup_result') if 'fx_matchup_result' in row.index else None
            margin = _num(row.get('fx_matchup_margin')) if 'fx_matchup_margin' in row.index else None
            bench_pain, eff_pct = self._bench_and_efficiency_fx(p_gw, mmid, gw)
            cap_pid, cap_name, cap_delta = self._fpl_captain_delta(p_gw, mmid)
            luck_vs_median = None
            if median_fx is not None and fx_points is not None:
                luck_vs_median = round(fx_points - median_fx, 2)

            card: Dict[str, Any] = {
                'manager_id': row.get('master_manager_id'),
                'manager_name': self._resolve_manager_name(row.get('master_manager_id')),
                'gw': int(gw),
                'version': version,
                'fx': {
                    'points_gw': fx_points,
                    'rank_gw': fx_rank,
                    'matchup': {
                        'opponent_manager_id': opp,
                        'opponent_manager_name': self._resolve_manager_name(opp) if opp else None,
                        'result': result,
                        'margin': margin,
                    },
                    'bench_points': bench_pain,
                    'lineup_efficiency_pct': eff_pct,
                    'luck_vs_median': luck_vs_median,
                },
                'fpl': {
                    'points_gw': fpl_points,
                    'rank_gw': fpl_rank,
                    'captain': {
                        'player_id': cap_pid,
                        'player_name': cap_name,
                        'delta_vs_optimal': cap_delta,
                    }
                },
                'transfers': {
                    'fpl': {
                        'transfers_made': _num(row.get('fpl_transfers_made')),
                        'transfers_cost': _num(row.get('fpl_transfers_cost')),
                    },
                    'fx': {
                        'pickups_count': _num(row.get('fx_pickups_count')),
                        'drops_count': _num(row.get('fx_drops_count')),
                        'waiver_bids_count': _num(row.get('fx_waiver_bids_count')),
                        'waiver_spend_total': _num(row.get('fx_waiver_spend_total')),
                    }
                },
                'lineage': {
                    'sources': {
                        'player_manager_temporal': str(self.sources.player_path) if self.sources.player_path else None,
                        'manager_temporal': str(self.sources.manager_path) if self.sources.manager_path else None,
                        'transactions': str(self.sources.tx_path) if self.sources.tx_path else None,
                    }
                }
            }
            cards.append(card)
        return cards

    @staticmethod
    def write_cards_jsonl(cards: List[Dict[str, Any]], output_path: str) -> str:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', encoding='utf-8') as f:
            for c in cards:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        return str(path)


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Build manager cards (per manager_id, gw) from temporal flat files')
    parser.add_argument('--gw', type=int, required=True, help='Gameweek to build cards for')
    parser.add_argument('-o', '--output', type=str, default='data/processed/cards/manager_cards_gw{gw}.jsonl')
    args = parser.parse_args()

    builder = ManagerCardBuilder()
    cards = builder.build_cards_for_gw(args.gw)
    out = args.output.format(gw=args.gw)
    path = ManagerCardBuilder.write_cards_jsonl(cards, out)
    print(f"Wrote manager cards: {path}")


if __name__ == '__main__':
    main()


