LLM Usage Guide (Consuming analytics_report.json)

Purpose
- Guide the LLM to transform structured analytics into narratives for weekly reports, aligned with Phase 3 of the project plan. No API calls; flat-file outputs only.

Input Contract
- File: `data/processed/analytics_report.json`
- Keys: `metadata`, `summary_kpis`, `modules`
- `metadata.identity.players` and `metadata.identity.managers` map IDs → human-readable names. Always render names using these maps; never show raw IDs.
- Modules include: `player_performance`, `manager_performance`, `transfer_activity`, `captaincy_lineup`, `anomaly_report`, `value_and_bargains`, `fixtures_outlook`.

Core Instructions to the LLM
- Use only data present in the JSON; do not fetch external data.
- Always mention platform where relevant (FX vs FPL).
- Resolve names: `player_name = metadata.identity.players[player_id]`, `manager_name = metadata.identity.managers[manager_id]`.
- Prefer concise fact lists with optional highlighted narratives.

Suggested Narrative Structure
- League Summary
  - KPIs: `league_total_transfers_*`, `fx_waiver_claims_count`, `fx_trades_count`, `league_median_points_gw_fx`.
- Player Standouts
  - From `player_points_gw_top_n`; include owning manager and platform.
- Matchups & Captaincy
  - From `manager_points_gw_all` (with `matchup`) and `fpl_captaincy_all`; note `fx_bench_pain_all` and `fx_lineup_efficiency_all`.
- Transfer ROI
  - From `transfer_roi_rolling`; link transfers to rolling points windows.
- Anomaly Report
  - From `fx_luck_index_all`, `fx_bad_beat`, `fpl_xgi_outlier`.
- Value & Bargains
  - From `fpl_value_gem`, `fx_value_gem`.
- Fixtures Outlook
  - From `manager_team_difficulty` for next GW.

Style & Anti-Hallucination
- Quote numbers and IDs exactly as provided.
- If a field is null or missing, avoid speculation and omit that detail.
- Summarize all matchups and captaincy decisions, then optionally highlight extremes.

Example Prompt Snippets (to be included in master prompt)
- “Using summary_kpis for GW {N}, write a 2–3 sentence league activity overview.”
- “From player_performance for GW {N}, list the top 10 players with owning manager and platform.”
- “From transfer_activity for GW {N}, identify the 3 best `transfer_roi_rolling` cases (window=3).”
- “From captaincy_lineup for GW {N}, summarize captaincy results and lineup efficiency.”
- “From anomaly_report for GW {N}, describe notable luck and xGI outliers.”
- “From fixtures_outlook for GW {N+1}, rank 5 toughest upcoming squads by `difficulty_score`.”

Operational Notes
- Mini-league scope: already enforced by upstream pipeline; use IDs as-is.
- Rendering layer can convert IDs to human-readable names using mapping files if desired.


