Project Plan: Fantrax/FPL Automated Content Engine v2.0

Document Owner: Senior Technical Program Manager
Target Audience: Junior LLM Coder Team
Goal: To develop an end-to-end pipeline that ingests fantasy football data (Fantrax & FPL), computes advanced analytics, uses these analytics to seed a Large Language Model (LLM) for narrative generation, and automatically assembles a weekly content package.

Repo file references used below (as discussed):

Flat-file generator: scripts/generate_full_comprehensive_file.py

Stats configs: config/stats.yaml, config/Stats_Ideas.yaml

Notes: dev_notes/ideas.md

PDF helper (existing): src/content/pdf_generation.py

Entity maps (if present): data/aliases/master_player_mapping.csv, data/aliases/master_manager_mapping.csv

Structured LLM input (artifact): data/processed/llm_input_package.json

Prompt template (artifact): config/prompts/master_prompt.txt

LLM service (new module in this plan): src/content/LLM_Narrative_Generator.py

HTML/PDF outputs (artifacts): reports/weekly_report.html, reports/weekly_report.pdf

Phase 0: Baseline Validation & Data Integration

(No changes to this phase)

Goal: To establish a single source of truth by validating the existing data pipeline and ensuring flawless entity mapping across both Fantrax and FPL platforms.

Task 0.1: Full Pipeline Execution & Verification
Run: python scripts/generate_full_comprehensive_file.py
Verify outputs in data/processed/ (flat file(s) for GW1+GW2).

Task 0.2: Master ID Mapping & Entity Reconciliation
Validate/adjust: data/aliases/master_player_mapping.csv, data/aliases/master_manager_mapping.csv (if used).

Task 0.3: Data Integrity Audit & Schema Consistency
Audit the generated flat files in data/processed/ (no missing required columns; consistent schema across GWs).

Phase 1: Advanced Metrics & Cross-League Insights Engine

(No changes to this phase)

Goal: Deterministic analytical layer for both leagues, modularized for league-specific and cross-league analysis.

Task 1.1: Formalize & Implement Core Metric Calculations
Reference definitions from config/stats.yaml and ideas from config/Stats_Ideas.yaml + dev_notes/ideas.md.
Persist results to data/processed/metrics/ (e.g., metrics_gw{N}.parquet or .json).

Task 1.2: Implement League-Specific Metrics
Fantrax/H2H-specific + FPL-specific modules under src/metrics/ (e.g., src/metrics/fantrax_*.py, src/metrics/fpl_*.py).

Task 1.3: Develop Cross-League Comparative Analysis
Place shared logic in src/metrics/shared/.

Task 1.4: Store & Validate Metric Outputs
Write consolidated artifacts to data/processed/metrics/ and quick checks/logs to logs/metrics/.

Phase 2: Structured Data Assembly for LLM Ingestion

(No changes to this phase)

Goal: Transform computed metrics into a structured, deterministic data package (no prose).

Task 2.1: Implement Trigger-Based Fact Curation
Trigger config (if used): config/trigger_rules.yaml
Output curated facts to data/processed/llm_input_package.json.

Task 2.2: Design the Content Segment Schema
Store schema doc at docs/content_schema.md.

Task 2.3: Build the Structured Content Assembler
Code in src/content/assembler.py
Output remains data/processed/llm_input_package.json.

Phase 3: LLM-Powered Narrative Generation & Content Assembly

Goal: Use an LLM to convert structured data into narratives, then render final HTML/PDF.

Task 3.0: Manual Prompt Testing & Iteration (Pre-API)
Input: data/processed/llm_input_package.json
Working prompt drafts: config/prompts/master_prompt_draft.txt
Deliverables:

Finalized prompt: config/prompts/master_prompt.txt

Notes: dev_notes/prompt_testing_summary.md
Acceptance: Manual runs (3–5 GWs) produce accurate, on-tone output.

Task 3.1: Design the Master LLM Prompt Template
Final artifact: config/prompts/master_prompt.txt.

Task 3.2: Implement LLM API Integration & Parsing
Module: src/content/LLM_Narrative_Generator.py
Input: data/processed/llm_input_package.json + config/prompts/master_prompt.txt
Output (structured narrative object) persisted to data/processed/narrative/narrative_gw{N}.json.

Task 3.3: Build the Final Content Rendering Engine
HTML renderer: src/content/render_html.py → reports/weekly_report.html
PDF (optional): reuse src/content/pdf_generation.py → reports/weekly_report.pdf.

Task 3.4: Iterative Prompt Engineering & Quality Assurance
Update prompt in-place: config/prompts/master_prompt.txt
Log changes: dev_notes/prompt_change_log.md.

Notes on paths:

Where modules are “new” (e.g., src/content/LLM_Narrative_Generator.py, src/content/assembler.py, src/content/render_html.py), they’re listed here to standardize locations; adjust only if your repo already has equivalents.

All artifacts land under data/processed/ and final outputs under reports/ to keep working vs. publishable assets cleanly separated.