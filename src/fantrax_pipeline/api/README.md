# API Client Architecture

## Overview

This package provides standardized API client wrappers with Master ID integration. These clients are designed to **complement** (not replace) the existing integrations in `../integrations/`.

## Architecture Comparison

### Existing Integrations (`../integrations/`)
- **Purpose**: Direct database integration and bulk data processing
- **Operations**: Async operations for pipeline processing
- **Storage**: Saves data directly to SQLite database
- **Usage**: Main pipeline orchestrator, scheduled data pulls
- **Focus**: Data ingestion and persistence

### API Clients (`./` - this package)
- **Purpose**: Standardized API wrappers with Master ID resolution
- **Operations**: Synchronous operations for analysis and discovery
- **Storage**: Returns structured data objects (no direct DB writes)
- **Usage**: Analysis modules, data exploration, reporting
- **Focus**: Entity resolution and data standardization

## When to Use Which

### Use Integrations (`../integrations/`) when:
- Running the main data pipeline
- Saving data to database
- Bulk data processing
- Scheduled data pulls
- Need async operations

### Use API Clients (`./`) when:
- Discovering unmapped players/teams/managers
- Analysis modules need standardized data
- Interactive data exploration
- Need Master ID resolution
- Building reports or dashboards
- Want structured data objects

## Components

### Base Components
- `BaseAPIClient`: Abstract base class with HTTP functionality, retry logic, error handling
- `RequestConfig`: Configuration for API requests (timeout, retries, headers)
- `APIResponse`/`PaginatedResponse`: Standardized response wrappers
- `ResponseValidator`: Utility for validating API responses

### FPL Client (`fpl_client.py`)
- `FPLAPIClient`: Wraps existing FPL integration with Master ID resolution
- `FPLPlayerData`: Standardized FPL player data with Master ID
- `FPLTeamData`: Standardized FPL team data with Master ID
- `FPLManagerData`: Standardized FPL manager data with Master ID

### Fantrax Client (`fantrax_client.py`)
- `FantraxAPIClient`: Wraps existing Fantrax integration with Master ID resolution
- `FantraxPlayerData`: Standardized Fantrax player data with Master ID
- `FantraxTeamData`: Standardized Fantrax team data with Master ID
- `FantraxRosterData`: Standardized roster data

## Master ID Integration

All API clients automatically:
1. **Resolve entities** to Master IDs using fuzzy matching
2. **Track unmapped entities** for later addition to Master ID system
3. **Provide confidence scores** for resolution quality
4. **Generate mapping reports** showing resolution statistics

## Example Usage

```python
from fantrax_pipeline.api import FPLAPIClient, FantraxAPIClient
from fantrax_pipeline.master_id import MasterIDResolver

# Initialize with Master ID resolution
resolver = MasterIDResolver()
fpl_client = FPLAPIClient(master_id_resolver=resolver)
fantrax_client = FantraxAPIClient(master_id_resolver=resolver)

# Get players with Master ID resolution
fpl_players = await fpl_client.get_players_with_master_ids()
fantrax_teams = fantrax_client.get_teams_with_master_ids()

# Check for unmapped entities
unmapped = fpl_client.get_unmapped_entities()
print(f"Found {len(unmapped['players'])} unmapped FPL players")

# Generate mapping report
report = fpl_client.get_mapping_report()
```

## Benefits

1. **Standardized Interface**: Consistent API across different data sources
2. **Master ID Integration**: Automatic entity resolution and tracking
3. **Error Handling**: Robust error handling with retry logic
4. **Monitoring**: Built-in metrics and logging
5. **Extensibility**: Easy to add new data sources
6. **Separation of Concerns**: Clear separation between data ingestion and analysis