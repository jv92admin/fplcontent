# Master Mapping System Design

## Philosophy

This mapping system creates a **single source of truth** for entity identification across all data sources in the FanTrax pipeline. Instead of scattered CSV files and hardcoded dictionaries, we have three clean, extensible master mapping files.

## Design Principles

### 1. **Canonical IDs**: Every entity gets a master ID
- `player_001`, `player_002`, etc.
- `team_001`, `team_002`, etc. 
- `manager_001`, `manager_002`, etc.

### 2. **Source-Specific Aliases**: Separate columns for each data source
- `fantrax_2025_name`, `fpl_2025_name`, `draft_2025_name`
- `fantrax_name`, `fpl_name`, `fixtures_name` (for teams)
- Easy to extend: just add new columns for new sources

### 3. **Validation Data**: Extra columns for data quality
- `position`, `real_team_code` (for players)
- `canonical_code`, `league` (for teams)
- `current_season`, `league_code` (for managers)

### 4. **Metadata Tracking**: Audit trail for changes
- `created_date`, `last_updated`, `notes`
- Track when mappings were added/modified

## File Structure

```
data/aliases/
├── master_player_mapping.csv    # All player aliases and IDs
├── master_team_mapping.csv      # All team aliases and IDs
├── master_manager_mapping.csv   # All manager aliases and IDs
└── README_MAPPING_SYSTEM.md     # This file
```

## Adding New Sources

To add a new data source (e.g., `espn_api`):

1. **Player mapping**: Add column `espn_api_name`
2. **Team mapping**: Add columns `espn_api_name`, `espn_api_code`  
3. **Manager mapping**: Add column `espn_api_manager_name`

No code changes needed - the system automatically picks up new columns!

## Usage in Code

```python
from scripts.data_inputs.master_id_system import MasterIDSystem

id_system = MasterIDSystem()

# Get canonical player ID from any source
player_id = id_system.get_player_id_by_alias("Mohamed Salah Ghaly", source="fantrax_2025")
# Returns: "player_001"

# Get canonical team ID  
team_id = id_system.get_team_id_by_alias("ARS", source="draft_code")
# Returns: "team_001"

# Get all aliases for a player
aliases = id_system.get_player_aliases("player_001")
# Returns: {"fantrax_2025_name": "Mohamed Salah Ghaly", "fpl_2025_name": "Mohamed Salah", ...}
```

## Migration Strategy

### Phase 1: Populate from existing data ✅ 
- Extract mappings from scattered CSV files in `data/raw/`
- Populate the master mapping files
- **You handle this step manually**

### Phase 2: Update code to use new mappings
- Modify `PlayerNameMatcher` to use master mappings
- Update data connectors to reference canonical IDs
- Remove dependency on old scattered files

### Phase 3: Extend for new sources
- Add new columns as needed
- System automatically supports new aliases

## Source Coverage

### Current Sources Planned:
- **FanTrax**: `fantrax_2025_name`, `fantrax_2024_name`
- **FPL**: `fpl_2025_name`, `fpl_2024_name`  
- **Draft Results**: `draft_2025_name`
- **Historical Data**: `historical_2024_name`
- **CSV Files**: `transfers_name`, `injuries_name`, `setpieces_name`

### Future Extensions:
- **ESPN API**: `espn_name`, `espn_id`
- **PremierLeague.com**: `official_name`, `official_id`
- **TransferMarkt**: `transfermarkt_name`, `transfermarkt_id`
- **Other Leagues**: `la_liga_name`, `bundesliga_name`

## Benefits

### ✅ **Eliminates Data Silos**
- One place to manage all entity mappings
- No more scattered CSV files or hardcoded dictionaries

### ✅ **Extensible Design** 
- Adding new sources requires no code changes
- Just add new columns to the mapping files

### ✅ **Data Quality**
- Validation columns help catch inconsistencies
- Audit trail tracks changes over time

### ✅ **Performance**
- Clean lookups by canonical ID
- No more fuzzy matching for known entities

### ✅ **Future-Proof**
- Designed to handle multiple leagues, seasons, platforms
- Can scale to hundreds of data sources
