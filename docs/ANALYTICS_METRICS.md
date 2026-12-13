Analytics Metrics (Flat-File Only)

Purpose
- Define the structured analytics we generate from flat files only (no direct API calls), to feed the LLM layer in Phase 3 of the project plan.

Inputs (sources)
- player_manager_temporal: latest data/comprehensive_temporal/player_manager_gameweek_gwX-Y_temporal.csv
- manager_temporal: latest data/comprehensive_temporal/manager_gameweek_standings_gwX-Y_temporal.csv
- transactions: latest data/comprehensive_temporal/fantasy_transactions_gwX-Y.csv

Output
- data/processed/analytics_report.json
- Top-level keys: metadata, summary_kpis, modules

Calling pattern
- Python: ContentAssembler.build_report(gameweeks: List[int], manager_id: Optional[str])
- CLI: python src/fantrax_pipeline/content/assembler.py --gws 1-3 -o data/processed/analytics_report.json

Summary KPIs
- id: league_total_transfers_global_in/out (FPL)
  - value: sum across players’ fpl_transfers_in_event/fpl_transfers_out_event in GW
  - source: player_manager_temporal
- id: league_total_transfers_mini_in/out (FPL)
  - value: count of IN/OUT in normalized transactions for mini-league only
  - source: transactions
- id: fx_waiver_claims_count, fx_trades_count (FX)
  - value: count of FX events by subtype in GW
  - source: transactions
- id: league_median_points_gw_fx (FX)
  - value: median of fx_gameweek_points across managers in GW
  - source: manager_temporal
- id: gw_top_scorer_with_owner (FX & FPL)
  - value: max of fx_fpts_gw (FX) or fpl_total_points_gw (FPL) with manager_id
  - source: player_manager_temporal

Modules and Metrics

1) player_performance
- player_points_gw_top_n
  - fields: player_id, manager_id, platform(FX|FPL|null), value, position(GK/DEF/MID/FWD), team
  - ranking: prefer FX points (fx_fpts_gw), fallback to fpl_total_points_gw
  - duplicates: same player may appear twice if scored for both platforms under different owners (by design)

2) manager_performance
- manager_points_gw_all
  - fields: manager_id, value, rank, matchup{opponent_manager_id,result,margin}
  - ranking: by FX points where available else FPL points

3) transfer_activity
- transfer_roi_rolling (FPL only)
  - fields: manager_id, player_id, transfer_gw, window(3|5), points_post_transfer
  - source: transactions + fpl_total_points_gw windows from player temporal
- league_most_transferred_in/out (FPL global)
  - fields: player_id, count
- mini_league_most_transferred_in/out (FPL mini-league)
  - fields: player_id, count, from normalized transactions

4) captaincy_lineup
- fpl_captaincy_all
  - fields: manager_id, captain_id, captain_points, delta_vs_optimal
- fx_bench_pain_all
  - fields: manager_id, bench_points
- fx_lineup_efficiency_all
  - fields: manager_id, efficiency_pct (clamped ≤ 100)
  - optimal XI constraints used for FX and FPL selection logic: 1 GK; DEF 3–5; MID 3–5; FWD 1–3; total 11; squad = starters + bench

5) anomaly_report
- fx_luck_index_all
  - fields: manager_id, value (= team_points − league_median), baseline: league_median_gw
- fx_bad_beat
  - fields: manager_id, points, lost_to, lost_by (loss with score ≥ league 75th percentile)
- fpl_xgi_outlier
  - fields: player_id, xgi, points, category(overperformer|underperformer); regression-based residual threshold

6) value_and_bargains
- fpl_value_gem
  - fields: player_id, now_cost, selected_by_percent, points_gw
  - criteria: under position medians for cost and ownership; top quartile points
- fx_value_gem
  - fields: player_id, draft_round, points_gw
  - criteria: draft_round > 10; top quartile FX points

7) fixtures_outlook
- manager_team_difficulty
  - fields: manager_id, difficulty_score, method: avg_starters_next_fixture_difficulty_fpl_index
  - selection: approximate via optimal XI proxy; difficulty averaged across selected XI

LLM Phase (Phase 3) Considerations
- The LLM reads summary_kpis and modules to produce narratives. It must not call APIs.
- Always include platform in narratives where relevant (FX vs FPL).
- Attribute players to managers via manager_id when present.
- Suggested narrative sections: League Summary, Player Standouts, Matchups & Captaincy, Transfer ROI, Anomalies, Value Gems, Fixtures Outlook.

Examples
- Build via code:
  - from src.fantrax_pipeline.content.assembler import ContentAssembler
  - report = ContentAssembler().build_report([1,2,3])
- CLI:
  - python src/fantrax_pipeline/content/assembler.py --gws 1-3 -o data/processed/analytics_report.json


