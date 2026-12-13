# Fantrax/FPL Analytics Engine — Project Outline (Onboarding)

## What this project is

A flat-file–driven analytics engine for fantasy football that produces narrative-ready weekly reports for both Fantrax (FX) and Fantasy Premier League (FPL) mini‑leagues. The system ingests and normalizes data into temporal CSVs, computes per‑gameweek metrics, and assembles a structured JSON that an external LLM consumes to write reports. No direct API calls are required at analytics time; all analytics operate on local CSVs.

### Core goals
- Flat-file only analytics: compute exclusively from CSVs under `data/` (temporal snapshots, transactions). No live API calls for analytics.
- Gameweek-first, point-in-time: all metrics are computed at GW scope (not YTD) unless explicitly labeled.
- Unified identities: master player/manager IDs are resolved during data generation so analytics modules don’t need to map names/IDs.
- Callable analytics modules: functions accept `gameweeks` and optional `manager_id` to generate focused reports or slices.
- LLM-ready outputs: names are inlined; JSON is compact, hierarchical, and stable; optional flat CSV is available for simple tools.
- Deterministic, repeatable: CLI entrypoints, documented schemas, and a validator ensure consistency.

### High-level flow
1) Generate temporal flat files and normalized transactions
   - `generate_full_comprehensive_files.py` →
     - `data/comprehensive_temporal/player_manager_gameweek_gw{n}-{m}_temporal.csv`
     - `data/comprehensive_temporal/manager_gameweek_standings_gw{n}-{m}_temporal.csv`
     - `data/comprehensive_temporal/fantasy_transactions_gw{n}-{m}.csv`

2) Assemble analytics for the review/preview window
   - `src/fantrax_pipeline/content/assembler.py` →
     - JSON: `data/processed/analytics_report_gw{n}-{m}.json`
     - Optional flat CSV for LLM: `data/processed/point_in_time_gw{n}-{m}.csv`

3) Validate and iterate
   - `src/fantrax_pipeline/content/validate_analytics.py` prints coverage checks and null audits.

### Key artifacts
- Analytics JSON: `data/processed/analytics_report_gwX-Y.json`
- Point-in-time flat CSV (optional): `data/processed/point_in_time_gwX-Y.csv`
- Temporal inputs: `data/comprehensive_temporal/*.csv`
- Stats registry: `config/stats_definitions.yaml`
- Docs for LLM usage and metrics: `docs/LLM_USAGE_GUIDE.md`, `docs/ANALYTICS_METRICS.md`

### JSON contract (brief)
- `metadata`: run info (review_gw, preview_gw, generated_at, version)
- `summary_kpis`: key top-line numbers (waivers/trades counts, medians, top scorers)
- `modules`: lists by topic
  - `player_performance`, `manager_performance`, `transfer_activity`, `captaincy_lineup`, `anomaly_report`, `value_and_bargains`, `fixtures_outlook`
- Each item carries `platform`, `gameweek`, and inlined `player_name`/`manager_name` where relevant.

### Ground rules & pitfalls
- GW vs YTD: modules use GW fields (e.g., `fx_fpts_gw`, `fpl_event_points`). Don’t mix in YTD columns for weekly narratives unless explicitly intended.
- FPL multi-ownership: the base files preserve `(master_player_id, master_manager_id)` pairs to reflect the same player owned by multiple managers in the mini‑league.
- Names inline: avoid separate identity lookups in the LLM; everything needed is in each JSON item.

### How to run (Windows PowerShell)
```powershell
# Activate venv
.\fantrax-env\Scripts\Activate.ps1

# 1) Generate temporal files and transactions (reads sources; writes CSVs)
python generate_full_comprehensive_files.py

# 2) Build analytics JSON for a window (e.g., review GW2, preview GW3)
python src\fantrax_pipeline\content\assembler.py --gws 2-3 -o data\processed\analytics_report_gw2-3.json --export-flat

# 3) Validate
python src\fantrax_pipeline\content\validate_analytics.py -p data\processed\analytics_report_gw2-3.json
```

---

## Script and Module Reference (src/)

A quick map for new developers. Focus areas for analytics are under `content/` and `data_objects/`.

### content/ — analytics and outputs
- `content/assembler.py`
  - Core analytics engine that reads temporal CSVs and normalized transactions and assembles `analytics_report.json`.
  - Modules: player_performance (GW top‑N, rolling), manager_performance (GW points/ranks), transfer_activity (ROI windows), captaincy_lineup (optimal XI, deltas), anomaly_report (luck, outliers), value_and_bargains, fixtures_outlook/manager_team_difficulty.
  - Inlines `player_name` and `manager_name`. CLI supports `--gws` range, `--output`, and `--export-flat`.
- `content/manager_card_builder.py`
  - Builds canonical manager cards once per GW from flat files. Card key `(manager_id, gw)`, timestamp `version`. Includes FX/FPL GW stats, matchup, bench pain, lineup efficiency, captaincy delta, and transfer summaries. Writes JSONL: `data/processed/cards/manager_cards_gw{n}.jsonl`.
- `content/section_weaver.py`
  - Produces enriched per-section payloads by joining base module items with salience-based `inline` notes derived from cards. Writes: `data/processed/sections/manager_performance_gw{n}.json`.
- `content/validate_analytics.py`
  - Sanity checks for per‑GW coverage and nulls; prints counts per module/metric.
- `content/audit_temporal_schema.py`
  - Scans the latest temporal CSV to report column dtypes and null percentages for cleanup.
- `content/trial_stats_from_flat.py`
  - Lightweight prototype to compute example stats directly from temporal CSVs.
- `content/generator.py`
  - Legacy narrative scaffolding using triggers (not part of the current analytics JSON flow).
- `content/pdf_generator.py`, `content/build_gw1_report_assets.py`, `content/generate_pdf_report.ps1`
  - PDF/report asset generation (optional downstream outputs).

### data_objects/ — schemas, types, and semantics
- `data_objects/comprehensive_schema.py`
  - Canonical columns for temporal CSVs (player_manager_gameweek, manager_gameweek_standings). Normalized Fantrax `fx_fpts_*` families and FPL roster/transfer flags.
- `data_objects/flat_file_schema.py`
  - Typed flat-file schema builder; field metadata and validators.
- `data_objects/transaction_data.py`
  - Transaction and ownership dataclasses; shapes the normalized transactions used by transfer metrics.
- `data_objects/performance_data.py`
  - Player/manager/team performance dataclasses (GW vs season aggregates).
- `data_objects/core_entities.py`
  - Standardized entities (players, managers, teams) with rich attributes.
- `data_objects/metadata.py`
  - Data lineage and quality objects used across entities/metrics.
- `data_objects/platform_mappings.py`
  - Canonicalization helpers across FPL/Fantrax (positions, statuses, team names).
- `data_objects/schema_versioning.py`, `team_schema.py`, `fantasy_team_schema.py`, `validation.py`, `factories.py`
  - Versioning helpers, additional schemas, validators, and object factories.

### master_id/ — identity resolution
- `master_id/resolver.py`, `master_id/schema.py`, `master_id/file_manager.py`
  - Master ID CSV-backed mapping management for players, managers, and teams. Analytics consume resolved IDs from flat files.

### unified_player_matcher.py — cross-source player matching
- Persistent CSV of unified players with aliasing and fuzzy matching. Primarily used during ingestion/ID resolution, not by analytics once flat files exist.

### api/ and integrations/ — optional upstream data access
- `api/*` (FPL/Fantrax clients, response models) and `integrations/*` wrap live endpoints for discovery and mapping. Not required for the flat-file analytics path.
- `integrations/fantrax_safe.py` adds safer wrappers for brittle Fantrax data shapes.

### data_merger/
- `data_merger/data_merger.py`
  - Merges standardized FPL and Fantrax player data with conflict resolution. Useful for comprehensive datasets; not required if temporal CSVs are already unified.

### utilities and glue
- `utils/fpl_data_mapper.py`
  - Mapping utilities for raw FPL objects during ingestion.
- `utils.py`
  - General helpers (name normalization, renaming, numeric coercion).
- `config.py`
  - Loads project config and resolves absolute paths for inputs/outputs.
- `database.py`
  - Minimal SQLite cache helper (rarely needed for flat-file analytics).

---

## Data generation and inputs (context)
- Temporal CSVs: `data/comprehensive_temporal/*` (player × manager × GW; manager standings × GW; transactions).
- Aliases/mappings: `data/aliases/master_player_mapping.csv`, `data/aliases/master_manager_mapping.csv`, `data/aliases/unified_player_mapping.csv`.
- Endpoint behavior notes: see `dev_notes/FANTRAX_ENDPOINTS_DOCUMENTATION.md` for details on GW vs YTD semantics and field mappings.

## Metrics registry
- `config/stats_definitions.yaml` defines metric IDs, scopes, windows, filters, and ranking rules that the assembler uses to materialize items.
 - `config/salience_rules.yaml` defines deterministic salience conditions and inline templates per section (250‑char budget per inline).

## Validation checklist for a new window (example: GW2→GW3)
- Confirm `fantasy_transactions_gw2-3.csv` exists and has both FX (claim/drop/trade) and FPL (roster-diff) events.
- Check `point_in_time_gw2-3.csv` contains multiple entries for FPL multi‑owned players (e.g., Salah across managers).
- Ensure JSON module values use GW fields (`*_gw`) for the weekly narrative; YTD fields should not drive per‑GW items unless clearly labeled.

## Where to extend next
- Add new metrics to `config/stats_definitions.yaml` and corresponding assembler functions.
- Introduce trigger rules (optional) to pre‑select “worthy facts” for the LLM layer.
- Expand validation with per‑module invariants (e.g., captaincy completeness for all FPL managers each GW).

---

## Manager-first MVP runbook

Goal: prioritize manager cards for strong narratives, then weave enriched manager section JSON.

Windows PowerShell
```powershell
# 0) Activate venv
.\n+fantrax-env\Scripts\Activate.ps1

# 1) Generate temporal files (if needed)
python generate_full_comprehensive_files.py

# 2) Build manager cards for GW N
python src\fantrax_pipeline\content\manager_card_builder.py --gw 3 -o "data/processed/cards/manager_cards_gw{gw}.jsonl"

# 3) Weave enriched manager section (salience inlines ≤250 chars)
python -m src.fantrax_pipeline.content.section_weaver --gws 3 --rules config/salience_rules.yaml --cards data/processed/cards/manager_cards_gw3.jsonl -o data/processed/sections

# Output:
# - data/processed/cards/manager_cards_gw3.jsonl
# - data/processed/sections/manager_performance_gw3.json
```

Notes
- Cards are built strictly from flat files (no live API), aligned with analytics preferences.
- `version` is an ISO timestamp; optional `rules_hash` can be added later.
- Budgets: inline notes up to 250 chars; no per-section cap for MVP.

---

Questions? Start with:
- Temporal shapes and field meanings: `data_objects/comprehensive_schema.py`
- Endpoint behaviors and GW/YTD cuts: `dev_notes/FANTRAX_ENDPOINTS_DOCUMENTATION.md`
- Analytics assembly and module code paths: `content/assembler.py`
