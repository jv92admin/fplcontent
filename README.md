# Fantasy football reporting

## Handoff 12/13 · 2026

This is the legacy Fantrax and FPL reporting pipeline. The [project outline](dev_notes/PROJECT_OUTLINE.md) describes how weekly CSVs become report inputs. New product work lives in FantasyHQ.

**Progress.** The handoff preserves the expanded schema, salience rules, manager cards, report assembly and validation scripts. The [metrics guide](docs/ANALYTICS_METRICS.md) and [usage guide](docs/LLM_USAGE_GUIDE.md) explain the outputs. The changed Python files passed a syntax check. The analytics pipeline has not been rerun.

**Resume.** Keep private league exports and the local database out of public commits. Check the input weeks before regenerating a report. Generated Python bytecode is unnecessary.
