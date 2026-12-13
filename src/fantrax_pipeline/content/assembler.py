from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, List, Optional

import pandas as pd


PLAYER_TEMPORAL_GLOB = "data/comprehensive_temporal/player_manager_gameweek_*.csv"
MANAGER_TEMPORAL_GLOB = "data/comprehensive_temporal/manager_gameweek_standings_*.csv"
TX_GLOB = "data/comprehensive_temporal/fantasy_transactions_*.csv"


def _latest(path_glob: str) -> Optional[Path]:
    paths = sorted(Path(p) for p in Path().glob(path_glob))
    return paths[-1] if paths else None


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _to_int(val: Any) -> Optional[int]:
    try:
        return int(val)
    except Exception:
        return None


class ContentAssembler:
    def __init__(self,
                 player_temporal: Optional[Path] = None,
                 manager_temporal: Optional[Path] = None,
                 transactions: Optional[Path] = None) -> None:
        self.player_path = player_temporal or _latest(PLAYER_TEMPORAL_GLOB)
        self.manager_path = manager_temporal or _latest(MANAGER_TEMPORAL_GLOB)
        self.tx_path = transactions or _latest(TX_GLOB)

        self.player_df = _read_csv(self.player_path) if self.player_path else pd.DataFrame()
        self.manager_df = _read_csv(self.manager_path) if self.manager_path else pd.DataFrame()
        self.tx_df = _read_csv(self.tx_path) if self.tx_path else pd.DataFrame()

        # Normalize common types
        if not self.player_df.empty and 'gameweek' in self.player_df.columns:
            self.player_df['gameweek'] = pd.to_numeric(self.player_df['gameweek'], errors='coerce').astype('Int64')
        if not self.manager_df.empty and 'gameweek' in self.manager_df.columns:
            self.manager_df['gameweek'] = pd.to_numeric(self.manager_df['gameweek'], errors='coerce').astype('Int64')
        if not self.tx_df.empty and 'gameweek' in self.tx_df.columns:
            self.tx_df['gameweek'] = pd.to_numeric(self.tx_df['gameweek'], errors='coerce').astype('Int64')

        # Name caches and used-id trackers
        self._player_name_cache: Dict[str, str] = {}
        self._manager_name_cache: Dict[str, str] = {}
        self._used_player_ids: set[str] = set()
        self._used_manager_ids: set[str] = set()

    def build_report(self, gameweeks: List[int], manager_id: Optional[str] = None) -> Dict[str, Any]:
        gw_min = min(gameweeks)
        gw_max = max(gameweeks)
        # Try to infer season from manager temporal if present
        season_val = None
        if not self.manager_df.empty and 'season' in self.manager_df.columns:
            seasons = self.manager_df['season'].dropna().unique()
            if len(seasons) > 0:
                season_val = seasons[0]
        sources = {
            'player_manager_temporal': str(self.player_path) if self.player_path else None,
            'manager_temporal': str(self.manager_path) if self.manager_path else None,
            'transactions': str(self.tx_path) if self.tx_path else None,
        }

        # reset used ids per build
        self._used_player_ids.clear()
        self._used_manager_ids.clear()
        modules: List[Dict[str, Any]] = []
        # Phase A-C: progressively include modules as implemented
        for gw in gameweeks:
            modules.append({
                'id': 'player_performance',
                'gameweek': gw,
                'items': self.player_performance_gw_top_n(gw, top_n=15, manager_filter=manager_id)
            })
            modules.append({
                'id': 'manager_performance',
                'gameweek': gw,
                'items': self.manager_performance_gw_all(gw, manager_filter=manager_id)
            })
            modules.append({
                'id': 'transfer_activity',
                'gameweek': gw,
                'items': self.transfer_activity_items(gw)
            })
            modules.append({
                'id': 'captaincy_lineup',
                'gameweek': gw,
                'items': self.captaincy_lineup_items(gw)
            })
            modules.append({
                'id': 'anomaly_report',
                'gameweek': gw,
                'items': self.anomaly_items(gw)
            })
            modules.append({
                'id': 'value_and_bargains',
                'gameweek': gw,
                'items': self.value_gem_items(gw)
            })
            modules.append({
                'id': 'fixtures_outlook',
                'gameweek': gw,
                'items': self.manager_team_difficulty(gw, next_gw=gw + 1)
            })

        return {
            'metadata': {
                'version': 'v2',
                'season': season_val,
                'gameweeks': gameweeks,
                'generated_at': pd.Timestamp.utcnow().isoformat() + 'Z',
                'sources': sources
            },
            'summary_kpis': self._summary_kpis(gameweeks),
            'modules': modules
        }

    def player_performance_gw_top_n(self, gameweek: int, top_n: int = 15, manager_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        if self.player_df.empty:
            return []
        df = self.player_df[self.player_df['gameweek'] == gameweek].copy()
        if manager_filter:
            df = df[df['master_manager_id'] == manager_filter]
        # Prefer FX points for GW ranking; fall back to FPL points if FX missing
        fx_vals = pd.to_numeric(df.get('fx_fpts_gw'), errors='coerce')
        fpl_vals = pd.to_numeric(df.get('fpl_total_points_gw'), errors='coerce')
        df['score'] = fx_vals.fillna(0.0)
        alt = fpl_vals.fillna(0.0)
        df['score'] = df['score'].where(df['score'] > 0, alt)
        df = df.sort_values('score', ascending=False).head(top_n)
        items: List[Dict[str, Any]] = []
        for _, r in df.iterrows():
            # Derive platform used for scoring
            fx_v = pd.to_numeric(r.get('fx_fpts_gw'), errors='coerce')
            fpl_v = pd.to_numeric(r.get('fpl_total_points_gw'), errors='coerce')
            if pd.notna(fx_v) and float(fx_v) > 0:
                platform = 'FX'
            elif pd.notna(fpl_v) and float(fpl_v) > 0:
                platform = 'FPL'
            else:
                platform = None
            # Normalize position bucket
            pos_raw = r.get('position')
            pos_up = str(pos_raw or '').upper()
            if pos_up.startswith('G'):
                pos_bucket = 'GK'
            elif pos_up.startswith('D'):
                pos_bucket = 'DEF'
            elif pos_up.startswith('M'):
                pos_bucket = 'MID'
            elif pos_up.startswith('F'):
                pos_bucket = 'FWD'
            else:
                pos_bucket = None
            items.append({
                'metric_id': 'player_points_gw_top_n',
                'entity_type': 'player',
                'gameweek': gameweek,
                'player_id': r.get('master_player_id'),
                'player_name': self._resolve_player_name(r.get('master_player_id')),
                'manager_id': r.get('master_manager_id'),
                'manager_name': self._resolve_manager_name(r.get('master_manager_id')),
                'platform': platform,
                'value': float(r.get('score') or 0.0),
                'position': pos_bucket,
                'team': r.get('real_team_code')
            })
        return items

    def manager_performance_gw_all(self, gameweek: int, manager_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        if self.manager_df.empty:
            return []
        df = self.manager_df[self.manager_df['gameweek'] == gameweek].copy()
        if manager_filter:
            df = df[df['master_manager_id'] == manager_filter]
        # Rank by FX GW points when available; otherwise use FPL GW points
        df['fx_val'] = pd.to_numeric(df.get('fx_gameweek_points'), errors='coerce')
        df['fpl_val'] = pd.to_numeric(df.get('fpl_gameweek_points'), errors='coerce')
        df['score'] = df['fx_val'].fillna(df['fpl_val']).fillna(0.0)
        df['rank_calc'] = (-df['score']).rank(method='min')
        df = df.sort_values(['rank_calc', 'master_manager_id'])
        items: List[Dict[str, Any]] = []
        for _, r in df.iterrows():
            # sanitize matchup fields to None when missing
            opp = r.get('fx_opponent_manager_id')
            res = r.get('fx_matchup_result')
            marg = pd.to_numeric(r.get('fx_matchup_margin'), errors='coerce') if 'fx_matchup_margin' in r else pd.NA
            opp_s = None if pd.isna(opp) else opp
            res_s = None if pd.isna(res) else res
            marg_s = None if pd.isna(marg) else float(marg)
            items.append({
                'metric_id': 'manager_points_gw_all',
                'entity_type': 'manager',
                'gameweek': gameweek,
                'manager_id': r.get('master_manager_id'),
                'manager_name': self._resolve_manager_name(r.get('master_manager_id')),
                'value': float(r.get('score') or 0.0),
                'rank': _to_int(r.get('rank_calc')),
                'matchup': {
                    'opponent_manager_id': opp_s,
                    'opponent_manager_name': self._resolve_manager_name(opp_s) if opp_s else None,
                    'result': res_s,
                    'margin': marg_s
                }
            })
        return items

    # -------------------------
    # Transfers
    # -------------------------
    def transfer_activity_items(self, gameweek: int) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        # ROI since transfer (FPL only) using tx flat file
        if not self.tx_df.empty:
            fpl_tx = self.tx_df[(self.tx_df['platform'] == 'FPL') & (self.tx_df['gameweek'] == gameweek) & (self.tx_df['action'] == 'IN')]
            # compute rolling over next 3 and 5 weeks
            for window in (3, 5):
                for _, tx in fpl_tx.iterrows():
                    mpid = tx.get('master_player_id')
                    mmid = tx.get('master_manager_id')
                    points = self._sum_player_points_over_window(mpid, start_gw=gameweek, window=window, platform='FPL')
                    if points is None:
                        continue
                    items.append({
                        'metric_id': 'transfer_roi_rolling',
                        'platform': 'FPL',
                        'entity_type': 'player_manager',
                        'manager_id': mmid,
                        'manager_name': self._resolve_manager_name(mmid),
                        'player_id': mpid,
                        'player_name': self._resolve_player_name(mpid),
                        'transfer_gw': gameweek,
                        'window': window,
                        'points_post_transfer': points
                    })

        # Most transferred in/out (global) from FPL bootstrap event counts
        if not self.player_df.empty:
            df_gw = self.player_df[self.player_df['gameweek'] == gameweek]
            # aggregate by master_player_id taking max to avoid duplicates across managers/free agent
            grp = df_gw.groupby('master_player_id', as_index=False).agg({
                'fpl_transfers_in_event': 'max',
                'fpl_transfers_out_event': 'max'
            })
            top_in = grp.sort_values('fpl_transfers_in_event', ascending=False).head(10)
            for _, r in top_in.iterrows():
                if pd.notna(r.get('fpl_transfers_in_event')) and r.get('fpl_transfers_in_event') > 0:
                    items.append({
                        'metric_id': 'league_most_transferred_in',
                        'platform': 'FPL',
                        'entity_type': 'player',
                        'gameweek': gameweek,
                        'player_id': r.get('master_player_id'),
                        'player_name': self._resolve_player_name(r.get('master_player_id')),
                        'count': int(r.get('fpl_transfers_in_event'))
                    })
            top_out = grp.sort_values('fpl_transfers_out_event', ascending=False).head(10)
            for _, r in top_out.iterrows():
                if pd.notna(r.get('fpl_transfers_out_event')) and r.get('fpl_transfers_out_event') > 0:
                    items.append({
                        'metric_id': 'league_most_transferred_out',
                        'platform': 'FPL',
                        'entity_type': 'player',
                        'gameweek': gameweek,
                        'player_id': r.get('master_player_id'),
                        'player_name': self._resolve_player_name(r.get('master_player_id')),
                        'count': int(r.get('fpl_transfers_out_event'))
                    })

        # Mini-league most transferred in/out (FPL) from normalized transactions
        if not self.tx_df.empty:
            tx_gw = self.tx_df[(self.tx_df['platform'] == 'FPL') & (self.tx_df['gameweek'] == gameweek)]
            if not tx_gw.empty:
                cnt_in = tx_gw[tx_gw['action'] == 'IN'].groupby('master_player_id').size().sort_values(ascending=False).head(10)
                for pid, cnt in cnt_in.items():
                    items.append({
                        'metric_id': 'mini_league_most_transferred_in',
                        'platform': 'FPL',
                        'entity_type': 'player',
                        'gameweek': gameweek,
                        'player_id': pid,
                        'player_name': self._resolve_player_name(pid),
                        'count': int(cnt)
                    })
                cnt_out = tx_gw[tx_gw['action'] == 'OUT'].groupby('master_player_id').size().sort_values(ascending=False).head(10)
                for pid, cnt in cnt_out.items():
                    items.append({
                        'metric_id': 'mini_league_most_transferred_out',
                        'platform': 'FPL',
                        'entity_type': 'player',
                        'gameweek': gameweek,
                        'player_id': pid,
                        'player_name': self._resolve_player_name(pid),
                        'count': int(cnt)
                    })
        return items

    # -------------------------
    # Summary KPIs (top-level)
    # -------------------------
    def _summary_kpis(self, gameweeks: List[int]) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for gw in gameweeks:
            # FPL global transfers (from bootstrap event counts in player temporal)
            if not self.player_df.empty and {'fpl_transfers_in_event', 'fpl_transfers_out_event'}.issubset(self.player_df.columns):
                df_gw = self.player_df[self.player_df['gameweek'] == gw]
                if not df_gw.empty:
                    grp = df_gw.groupby('master_player_id', as_index=False).agg({
                        'fpl_transfers_in_event': 'max',
                        'fpl_transfers_out_event': 'max'
                    })
                    total_in = int(pd.to_numeric(grp.get('fpl_transfers_in_event'), errors='coerce').fillna(0).sum())
                    total_out = int(pd.to_numeric(grp.get('fpl_transfers_out_event'), errors='coerce').fillna(0).sum())
                    items.append({'id': 'league_total_transfers_global_in', 'platform': 'FPL', 'gameweek': gw, 'value': total_in})
                    items.append({'id': 'league_total_transfers_global_out', 'platform': 'FPL', 'gameweek': gw, 'value': total_out})

            # Mini-league FPL transfers (from normalized transactions flat)
            if not self.tx_df.empty:
                tx_gw = self.tx_df[(self.tx_df['platform'] == 'FPL') & (self.tx_df['gameweek'] == gw)]
                if not tx_gw.empty:
                    in_cnt = int((tx_gw['action'] == 'IN').sum())
                    out_cnt = int((tx_gw['action'] == 'OUT').sum())
                    items.append({'id': 'league_total_transfers_mini_in', 'platform': 'FPL', 'gameweek': gw, 'value': in_cnt})
                    items.append({'id': 'league_total_transfers_mini_out', 'platform': 'FPL', 'gameweek': gw, 'value': out_cnt})

            # FX transaction counts
            if not self.tx_df.empty:
                tx_fx = self.tx_df[(self.tx_df['platform'] == 'FX') & (self.tx_df['gameweek'] == gw)]
                if not tx_fx.empty and 'subtype' in tx_fx.columns:
                    waiver_cnt = int(tx_fx['subtype'].isin(['CLAIM', 'WW']).sum())
                    trade_cnt = int((tx_fx['subtype'] == 'TRADE').sum())
                    items.append({'id': 'fx_waiver_claims_count', 'platform': 'FX', 'gameweek': gw, 'value': waiver_cnt})
                    items.append({'id': 'fx_trades_count', 'platform': 'FX', 'gameweek': gw, 'value': trade_cnt})

            # League median points (FX)
            if not self.manager_df.empty and 'fx_gameweek_points' in self.manager_df.columns:
                m_gw = self.manager_df[self.manager_df['gameweek'] == gw]
                if not m_gw.empty:
                    med = pd.to_numeric(m_gw.get('fx_gameweek_points'), errors='coerce').dropna()
                    if not med.empty:
                        items.append({'id': 'league_median_points_gw_fx', 'platform': 'FX', 'gameweek': gw, 'value': float(med.median())})

            # Top scorer with owner (FX)
            if not self.player_df.empty and 'fx_fpts_gw' in self.player_df.columns:
                p_gw = self.player_df[self.player_df['gameweek'] == gw]
                fx_sorted = p_gw.copy()
                fx_sorted['fx_val'] = pd.to_numeric(fx_sorted.get('fx_fpts_gw'), errors='coerce')
                fx_sorted = fx_sorted.dropna(subset=['fx_val']).sort_values('fx_val', ascending=False)
                if not fx_sorted.empty:
                    top = fx_sorted.iloc[0]
                    top_val = float(top.get('fx_val') or 0.0)
                    if top_val > 0.0:
                        items.append({
                            'id': 'gw_top_scorer_with_owner',
                            'platform': 'FX',
                            'gameweek': gw,
                            'player_id': top.get('master_player_id'),
                            'player_name': self._resolve_player_name(top.get('master_player_id')),
                            'manager_id': top.get('master_manager_id'),
                            'manager_name': self._resolve_manager_name(top.get('master_manager_id')),
                            'value': top_val
                        })

            # Top scorer with owner (FPL)
            if not self.player_df.empty and 'fpl_total_points_gw' in self.player_df.columns:
                p_gw2 = self.player_df[self.player_df['gameweek'] == gw]
                fpl_sorted = p_gw2.copy()
                fpl_sorted['fpl_val'] = pd.to_numeric(fpl_sorted.get('fpl_total_points_gw'), errors='coerce')
                fpl_sorted = fpl_sorted.dropna(subset=['fpl_val']).sort_values('fpl_val', ascending=False)
                if not fpl_sorted.empty:
                    top2 = fpl_sorted.iloc[0]
                    top_val2 = float(top2.get('fpl_val') or 0.0)
                    if top_val2 > 0.0:
                        items.append({
                            'id': 'gw_top_scorer_with_owner',
                            'platform': 'FPL',
                            'gameweek': gw,
                            'player_id': top2.get('master_player_id'),
                            'player_name': self._resolve_player_name(top2.get('master_player_id')),
                            'manager_id': top2.get('master_manager_id'),
                            'manager_name': self._resolve_manager_name(top2.get('master_manager_id')),
                            'value': top_val2
                        })
        return items

    # -------------------------
    # Identity maps (names)
    # -------------------------
    def _build_name_maps(self, gameweeks: List[int]) -> Dict[str, Dict[str, Any]]:
        players: Dict[str, Any] = {}
        managers: Dict[str, Any] = {}

        # Player names from temporal
        if not self.player_df.empty and 'master_player_id' in self.player_df.columns:
            p = self.player_df[self.player_df['gameweek'].isin(gameweeks)].copy()
            # Candidate name columns in order of preference
            p_name_cols = [
                'canonical_player_name',
                'player_name',
                'fpl_web_name',
                'fx_player_name'
            ]
            for _, r in p.iterrows():
                pid = r.get('master_player_id')
                if pd.isna(pid) or pid in players:
                    continue
                name_val = None
                for c in p_name_cols:
                    if c in p.columns and pd.notna(r.get(c)):
                        name_val = str(r.get(c))
                        break
                if name_val:
                    players[str(pid)] = name_val

        # Manager names from manager temporal (fallback to any available manager display column)
        if not self.manager_df.empty and 'master_manager_id' in self.manager_df.columns:
            m = self.manager_df[self.manager_df['gameweek'].isin(gameweeks)].copy()
            m_name_cols = [
                'manager_display_name',
                'canonical_manager_name',
                'fx_manager_name',
                'fpl_manager_name',
                'manager_name'
            ]
            for _, r in m.iterrows():
                mid = r.get('master_manager_id')
                if pd.isna(mid) or mid in managers:
                    continue
                name_val = None
                for c in m_name_cols:
                    if c in m.columns and pd.notna(r.get(c)):
                        name_val = str(r.get(c))
                        break
                if name_val:
                    managers[str(mid)] = name_val

        return {
            'players': players,
            'managers': managers
        }

    def _resolve_player_name(self, player_id: Any) -> Optional[str]:
        if player_id is None:
            return None
        pid = str(player_id)
        self._used_player_ids.add(pid)
        if pid in self._player_name_cache:
            return self._player_name_cache[pid]
        # Try lookups from player_df
        if not self.player_df.empty:
            rows = self.player_df[self.player_df['master_player_id'] == player_id]
            if not rows.empty:
                for c in ['canonical_player_name', 'player_name', 'fpl_web_name', 'fx_player_name']:
                    if c in rows.columns:
                        val = rows[c].dropna()
                        if not val.empty:
                            name = str(val.iloc[0])
                            self._player_name_cache[pid] = name
                            return name
        return None

    def _resolve_manager_name(self, manager_id: Any) -> Optional[str]:
        if manager_id is None:
            return None
        mid = str(manager_id)
        self._used_manager_ids.add(mid)
        if mid in self._manager_name_cache:
            return self._manager_name_cache[mid]
        if not self.manager_df.empty:
            rows = self.manager_df[self.manager_df['master_manager_id'] == manager_id]
            if not rows.empty:
                for c in ['manager_display_name', 'canonical_manager_name', 'fx_manager_name', 'fpl_manager_name', 'manager_name']:
                    if c in rows.columns:
                        val = rows[c].dropna()
                        if not val.empty:
                            name = str(val.iloc[0])
                            self._manager_name_cache[mid] = name
                            return name
        return None

    def _build_name_maps_from_used(self) -> Dict[str, Dict[str, Any]]:
        # Build identity maps only for IDs referenced in this report
        players: Dict[str, Any] = {}
        managers: Dict[str, Any] = {}
        for pid in sorted(self._used_player_ids):
            nm = self._resolve_player_name(pid)
            if nm:
                players[pid] = nm
        for mid in sorted(self._used_manager_ids):
            nm = self._resolve_manager_name(mid)
            if nm:
                managers[mid] = nm
        return {'players': players, 'managers': managers}

    def _sum_player_points_over_window(self, master_player_id: Any, start_gw: int, window: int, platform: str) -> Optional[float]:
        if self.player_df.empty:
            return None
        if platform == 'FPL':
            val_col = 'fpl_total_points_gw'
        else:
            val_col = 'fx_fpts_gw'
        df = self.player_df[(self.player_df['master_player_id'] == master_player_id) &
                            (self.player_df['gameweek'] >= start_gw) &
                            (self.player_df['gameweek'] < start_gw + window)]
        if df.empty:
            return None
        return float(pd.to_numeric(df.get(val_col), errors='coerce').fillna(0.0).sum())

    # -------------------------
    # Captaincy & Lineup
    # -------------------------
    def captaincy_lineup_items(self, gameweek: int) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        if self.player_df.empty:
            return items
        df = self.player_df[self.player_df['gameweek'] == gameweek].copy()
        # FPL captaincy all
        fpl = df[(df['fpl_owned_status'].isin(['owned', 'not_owned', 'bench'])) | df['fpl_owned_status'].notna()]
        if not fpl.empty:
            # captain row per manager
            cap = fpl[fpl['fpl_captain_flag'] == True]
            for mmid, g in cap.groupby('master_manager_id'):
                cap_row = g.iloc[0]
                _v = pd.to_numeric(cap_row.get('fpl_total_points_gw'), errors='coerce')
                cap_pts = 0.0 if pd.isna(_v) else float(_v)
                # best alternative among entire squad (starters + bench)
                squad = fpl[fpl['master_manager_id'] == mmid]
                best = float(pd.to_numeric(squad.get('fpl_total_points_gw'), errors='coerce').fillna(0.0).max()) if not squad.empty else 0.0
                delta = best - cap_pts
                items.append({
                    'metric_id': 'fpl_captaincy_all',
                    'platform': 'FPL',
                    'entity_type': 'manager',
                    'gameweek': gameweek,
                    'manager_id': mmid,
                    'manager_name': self._resolve_manager_name(mmid),
                    'captain_id': cap_row.get('master_player_id'),
                    'captain_name': self._resolve_player_name(cap_row.get('master_player_id')),
                    'captain_points': cap_pts,
                    'delta_vs_optimal': float(delta)
                })

        # FX lineup efficiency and bench pain from optimal XI vs manager actual
        if self.manager_df.empty:
            return items
        mdf = self.manager_df[self.manager_df['gameweek'] == gameweek]
        for mmid in mdf['master_manager_id'].dropna().unique():
            optimal = self._optimal_xi_points(df[df['master_manager_id'] == mmid], platform='FX')
            actual = float(pd.to_numeric(mdf[mdf['master_manager_id'] == mmid].get('fx_gameweek_points'), errors='coerce').fillna(0.0).max() or 0.0)
            if optimal is None:
                continue
            bench_pain = max(0.0, optimal - actual)
            efficiency = float((actual / optimal) * 100.0) if optimal > 0 else 0.0
            if efficiency > 100.0:
                efficiency = 100.0
            items.append({
                'metric_id': 'fx_bench_pain_all',
                'platform': 'FX',
                'entity_type': 'manager',
                'gameweek': gameweek,
                'manager_id': mmid,
                'bench_points': round(bench_pain, 2)
            })
            items.append({
                'metric_id': 'fx_lineup_efficiency_all',
                'platform': 'FX',
                'entity_type': 'manager',
                'gameweek': gameweek,
                'manager_id': mmid,
                'efficiency_pct': round(efficiency, 2)
            })
        return items

    def _optimal_xi_points(self, df_manager_players: pd.DataFrame, platform: str) -> Optional[float]:
        if df_manager_players.empty:
            return None
        if platform == 'FX':
            pts_col = 'fx_fpts_gw'
        else:
            pts_col = 'fpl_total_points_gw'
        # Position buckets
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
        df['pos_bucket'] = df['position'].apply(_bucket)
        df['score'] = pd.to_numeric(df.get(pts_col), errors='coerce').fillna(0.0)
        # sort by score desc
        df = df.sort_values('score', ascending=False)
        selected: List[int] = []
        counts = {'GK': 0, 'DEF': 0, 'MID': 0, 'FWD': 0}
        # hard constraints: 1 GK; DEF 3-5; MID 3-5; FWD 1-3; total 11
        for _, r in df.iterrows():
            if len(selected) >= 11:
                break
            b = r.get('pos_bucket')
            if b is None:
                continue
            # feasibility check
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
        # If minimums not met, try to fill from remaining by bucket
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
        # ensure GK
        if counts['GK'] == 0:
            rem_gk = df[df['pos_bucket'] == 'GK']
            if not rem_gk.empty and len(selected) < 11:
                selected.append(rem_gk.iloc[0])
                counts['GK'] = 1
        total = sum(float(s.get('score') or 0.0) for s in selected[:11])
        return total

    # -------------------------
    # Anomalies
    # -------------------------
    def anomaly_items(self, gameweek: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        if self.manager_df.empty or self.player_df.empty:
            return out
        # FX luck index vs league median
        gwm = self.manager_df[self.manager_df['gameweek'] == gameweek]
        fx_vals = pd.to_numeric(gwm.get('fx_gameweek_points'), errors='coerce').dropna()
        if not fx_vals.empty:
            median = float(fx_vals.median())
            for _, r in gwm.iterrows():
                val = float(pd.to_numeric(r.get('fx_gameweek_points'), errors='coerce') or 0.0)
                out.append({
                    'metric_id': 'fx_luck_index_all',
                    'platform': 'FX',
                    'entity_type': 'manager',
                    'gameweek': gameweek,
                    'manager_id': r.get('master_manager_id'),
                    'value': round(val - median, 2),
                    'baseline': 'league_median_gw'
                })
        # FX bad beat (loss with top quartile score)
        if not gwm.empty:
            q75 = float(pd.to_numeric(gwm.get('fx_gameweek_points'), errors='coerce').dropna().quantile(0.75)) if 'fx_gameweek_points' in gwm.columns else 0.0
            for _, r in gwm.iterrows():
                res = str(r.get('fx_matchup_result') or '').lower()
                val = float(pd.to_numeric(r.get('fx_gameweek_points'), errors='coerce') or 0.0)
                if res == 'loss' and val >= q75:
                    out.append({
                        'metric_id': 'fx_bad_beat',
                        'platform': 'FX',
                        'entity_type': 'manager',
                        'gameweek': gameweek,
                        'manager_id': r.get('master_manager_id'),
                        'points': val,
                        'lost_to': r.get('fx_opponent_manager_id'),
                        'lost_by': r.get('fx_matchup_margin')
                    })
        # FPL xGI outliers
        gwp = self.player_df[self.player_df['gameweek'] == gameweek]
        if not gwp.empty and 'fpl_expected_goal_involvements_gw' in gwp.columns and 'fpl_total_points_gw' in gwp.columns:
            # simple regression slope/intercept
            d = gwp[['fpl_expected_goal_involvements_gw', 'fpl_total_points_gw']].copy()
            d = d.replace([pd.NA], 0).fillna(0)
            x = pd.to_numeric(d['fpl_expected_goal_involvements_gw'], errors='coerce').fillna(0.0)
            y = pd.to_numeric(d['fpl_total_points_gw'], errors='coerce').fillna(0.0)
            n = len(d)
            if n > 2 and x.sum() + y.sum() > 0:
                sumx = float(x.sum()); sumy = float(y.sum())
                sumxy = float((x * y).sum()); sumx2 = float((x * x).sum())
                denom = n * sumx2 - (sumx ** 2)
                if denom != 0:
                    m = (n * sumxy - sumx * sumy) / denom
                    b = (sumy - m * sumx) / n
                    residual = y - (m * x + b)
                    thr = max(3.0, residual.std() * 0.75)
                    for _, r in gwp.iterrows():
                        xi = float(pd.to_numeric(r.get('fpl_expected_goal_involvements_gw'), errors='coerce') or 0.0)
                        yi = float(pd.to_numeric(r.get('fpl_total_points_gw'), errors='coerce') or 0.0)
                        diff = yi - (m * xi + b)
                        if abs(diff) >= thr:
                            out.append({
                                'metric_id': 'fpl_xgi_outlier',
                                'platform': 'FPL',
                                'entity_type': 'player',
                                'gameweek': gameweek,
                                'player_id': r.get('master_player_id'),
                                'xgi': xi,
                                'points': yi,
                                'category': 'overperformer' if diff > 0 else 'underperformer'
                            })
        return out

    # -------------------------
    # Value Gems
    # -------------------------
    def value_gem_items(self, gameweek: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        if self.player_df.empty:
            return out
        df = self.player_df[self.player_df['gameweek'] == gameweek].copy()
        # FPL value gems: under median cost & ownership by position bucket, top quartile of GW points
        if {'fpl_now_cost', 'fpl_selected_by_percent', 'fpl_total_points_gw', 'position'}.issubset(df.columns):
            for bucket, prefix in [('GK', 'G'), ('DEF', 'D'), ('MID', 'M'), ('FWD', 'F')]:
                dpos = df[df['position'].astype(str).str.upper().str.startswith(prefix)]
                if dpos.empty:
                    continue
                cost_med = float(pd.to_numeric(dpos.get('fpl_now_cost'), errors='coerce').dropna().median() or 0.0)
                own_med = float(pd.to_numeric(dpos.get('fpl_selected_by_percent'), errors='coerce').dropna().median() or 0.0)
                pts_q75 = float(pd.to_numeric(dpos.get('fpl_total_points_gw'), errors='coerce').dropna().quantile(0.75) or 0.0)
                cand = dpos[(pd.to_numeric(dpos['fpl_now_cost'], errors='coerce') <= cost_med) &
                            (pd.to_numeric(dpos['fpl_selected_by_percent'], errors='coerce') <= own_med) &
                            (pd.to_numeric(dpos['fpl_total_points_gw'], errors='coerce') >= pts_q75)]
                for _, r in cand.head(10).iterrows():
                    out.append({
                        'metric_id': 'fpl_value_gem',
                        'platform': 'FPL',
                        'entity_type': 'player',
                        'gameweek': gameweek,
                        'player_id': r.get('master_player_id'),
                        'now_cost': float(pd.to_numeric(r.get('fpl_now_cost'), errors='coerce') or 0.0),
                        'selected_by_percent': float(pd.to_numeric(r.get('fpl_selected_by_percent'), errors='coerce') or 0.0),
                        'points_gw': float(pd.to_numeric(r.get('fpl_total_points_gw'), errors='coerce') or 0.0),
                        'criteria': 'under_pos_median_cost_ownership_top_quartile_points'
                    })
        # FX value gems: draft round > 10 and top quartile FX points
        if {'draft_round', 'fx_fpts_gw'}.issubset(df.columns):
            fxq = float(pd.to_numeric(df.get('fx_fpts_gw'), errors='coerce').dropna().quantile(0.75) or 0.0)
            cand = df[(pd.to_numeric(df['draft_round'], errors='coerce') > 10) & (pd.to_numeric(df['fx_fpts_gw'], errors='coerce') >= fxq)]
            for _, r in cand.head(10).iterrows():
                out.append({
                    'metric_id': 'fx_value_gem',
                    'platform': 'FX',
                    'entity_type': 'player',
                    'gameweek': gameweek,
                    'player_id': r.get('master_player_id'),
                    'draft_round': _to_int(r.get('draft_round')),
                    'points_gw': float(pd.to_numeric(r.get('fx_fpts_gw'), errors='coerce') or 0.0),
                    'criteria': 'draft_round_gt_10_top_quartile_points'
                })
        return out

    # -------------------------
    # Fixtures / Difficulty
    # -------------------------
    def manager_team_difficulty(self, gameweek: int, next_gw: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        if self.manager_df.empty or self.player_df.empty:
            return out
        df = self.player_df[self.player_df['gameweek'] == gameweek]
        mdf = self.manager_df[self.manager_df['gameweek'] == gameweek]
        for mmid in mdf['master_manager_id'].dropna().unique():
            # compute optimal XI for next GW difficulty using fpl_next_opponent_difficulty
            squad = df[df['master_manager_id'] == mmid]
            # reuse optimal selection but with scores as -difficulty to pick best for higher average difficulty insight? We'll average difficulty of selected XI
            if squad.empty:
                continue
            # Approximate selection by using current GW points ordering; pragmatic approach for now
            xi_pts = self._optimal_xi_points(squad, platform='FPL')  # selection based on FPL GW points as proxy
            # difficulty avg among top 11 by difficulty field
            s2 = squad.copy()
            s2['diff'] = pd.to_numeric(s2.get('fpl_next_opponent_difficulty'), errors='coerce').fillna(3.0)
            # pick 11 with lowest difficulty (harder = higher; for a manager burden metric we want average difficulty of selected XI)
            # use highest difficulty to measure challenge
            s2 = s2.sort_values('diff', ascending=False).head(11)
            avg_diff = float(s2['diff'].mean()) if not s2.empty else None
            if avg_diff is None:
                continue
            out.append({
                'metric_id': 'manager_team_difficulty',
                'platform': 'combined',
                'entity_type': 'manager',
                'gameweek': next_gw,
                'manager_id': mmid,
                'difficulty_score': round(avg_diff, 2),
                'method': 'avg_starters_next_fixture_difficulty_fpl_index'
            })
        return out


def save_report_json(report: Dict[str, Any], output_path: str) -> str:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # sanitize NaNs to null for strict JSON
    def _sanitize(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: _sanitize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [_sanitize(v) for v in value]
        try:
            if pd.isna(value):
                return None
        except Exception:
            pass
        return value
    sanitized = _sanitize(report)
    with path.open('w', encoding='utf-8') as f:
        json.dump(sanitized, f, ensure_ascii=False, indent=2, allow_nan=False)
    return str(path)


def export_point_in_time_flat(player_df: pd.DataFrame,
                              manager_df: pd.DataFrame,
                              gameweek_review: int,
                              gameweek_preview: int,
                              output_csv: str = 'data/processed/point_in_time_gw{review}-{preview}.csv') -> Optional[str]:
    """
    Export a simplified flat CSV for the LLM containing:
    - Full FX/FPL squads for the review week (GW_review)
    - Availability flags for waivers (FX free agents) in the review week
    - Next-GW fixture difficulty per player for preview week (GW_preview)
    """
    if player_df.empty:
        return None
    df = player_df[player_df['gameweek'] == gameweek_review].copy()
    # Basic columns
    cols = [
        'master_manager_id', 'master_player_id', 'canonical_player_name', 'real_team_code', 'position',
        'fx_fpts_gw', 'fpl_total_points_gw', 'draft_round', 'draft_pick',
        'fpl_now_cost', 'fpl_selected_by_percent',
        'fx_owned_status', 'fpl_owned_status',
        'fpl_next_opponent_difficulty'
    ]
    existing = [c for c in cols if c in df.columns]
    out = df[existing].copy()
    # Waiver/free agent availability (FX)
    if 'fx_owned_status' in out.columns:
        out['fx_available_waivers'] = out['fx_owned_status'].astype(str).str.lower().isin(['not_owned', 'free_agent', 'waiver'])
    # Normalize position bucket
    out['position_bucket'] = out['position'].astype(str).str.upper().str[0].map({'G': 'GK', 'D': 'DEF', 'M': 'MID', 'F': 'FWD'}) if 'position' in out.columns else None
    # Attach preview difficulty if present in preview week rows
    if 'fpl_next_opponent_difficulty' not in out.columns and 'fpl_next_opponent_difficulty' in df.columns:
        out['fpl_next_opponent_difficulty'] = df['fpl_next_opponent_difficulty']
    # Write
    out_path = output_csv.format(review=gameweek_review, preview=gameweek_preview)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_path, index=False)
    return out_path


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Build weekly analytics JSON from temporal flat files')
    parser.add_argument('--gws', type=str, default='1-3', help='Gameweeks range, e.g., 1-3 or comma list 1,2,3')
    parser.add_argument('--export-flat', action='store_true', help='Also export a point-in-time flat CSV for LLM consumption')
    parser.add_argument('-o', '--output', type=str, default='data/processed/analytics_report.json')
    args = parser.parse_args()

    # parse gameweeks
    gws: List[int] = []
    if '-' in args.gws:
        a, b = args.gws.split('-', 1)
        gws = list(range(int(a), int(b) + 1))
    else:
        gws = [int(x) for x in args.gws.split(',') if x.strip()]

    assembler = ContentAssembler()
    report = assembler.build_report(gws)
    path = save_report_json(report, args.output)
    print(f"Wrote: {path}")
    if args.export_flat:
        if len(gws) == 2:
            review, preview = gws[0], gws[1]
        else:
            review, preview = min(gws), max(gws)
        flat_path = export_point_in_time_flat(assembler.player_df, assembler.manager_df, review, preview,
                                              output_csv='data/processed/point_in_time_gw{review}-{preview}.csv')
        if flat_path:
            print(f"Wrote: {flat_path}")


if __name__ == '__main__':
    main()
