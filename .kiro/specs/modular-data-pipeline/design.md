# Design Document

## Overview

The Modular Data Pipeline with Master ID System implements a clean 3-layer architecture that transforms scattered fantasy football scripts into a unified, refreshable data pipeline. The system creates a comprehensive flat file containing all variables from FPL and Fantrax APIs, enabling analysis modules to consume exactly the data they need.

The architecture follows the **Data Ingestion → Analysis → Output** pattern with a Master ID system ensuring consistent entity identification across all platforms.

## Architecture

### High-Level System Flow

```mermaid
graph TD
    A[FPL API] --> D[Data Ingestion Layer]
    B[Fantrax API] --> D
    C[Draft Results CSV] --> D
    
    D --> E[Master ID Resolution]
    E --> F[Standardized Data Objects]
    F --> G[Comprehensive Flat File]
    
    G --> H[Analysis Layer]
    H --> I[Draft Analysis Module]
    H --> J[Weekly Review Module]
    H --> K[Preseason Module]
    H --> L[Custom Analysis Modules]
    
    I --> M[Output Layer]
    J --> M
    K --> M
    L --> M
    
    M --> N[PDF Reports]
    M --> O[CSV Exports]
    M --> P[JSON Data]
    M --> Q[Future: LLM Narrative Generation]
    
    R[Master Mapping Files] --> E
```

### 3-Layer Architecture

#### Layer 1: Data Ingestion & Unification
- **Purpose**: Abstract external API complexities and create standardized data objects
- **Components**: API clients, Master ID resolver, data validators
- **Output**: Standardized data objects with consistent master_ids

#### Layer 2: Analysis Engine  
- **Purpose**: Perform analytical tasks on standardized data
- **Components**: Modular analysis modules that consume the flat file
- **Output**: Structured analysis results (JSON/CSV)

#### Layer 3: Content Generation
- **Purpose**: Transform analysis results into user-facing content
- **Components**: PDF generators, export utilities, future content formats
- **Future Enhancement**: LLM integration for narrative generation (currently manual GPT workflow)
- **Output**: Reports, visualizations, data exports, narrative content

## Components and Interfaces

### Master ID System

#### ID Schema Design
```
Players: player_master_{sequential_id}
  - Links to: player_fpl_{fpl_id}, player_fx_{fantrax_id}
  
Managers: manager_master_{sequential_id}  
  - Links to: manager_fpl_{fpl_id}, manager_fx_{fantrax_id}
  
Teams: team_master_{sequential_id}
  - Links to: team_fpl_{fpl_id}, team_fx_{fantrax_id}
```

#### Mapping File Structure
```
data/aliases/
├── master_player_mapping.csv
│   ├── master_id, fpl_id, fantrax_id, primary_name, aliases
├── master_team_mapping.csv  
│   ├── master_id, fpl_id, fantrax_id, primary_name, aliases
└── master_manager_mapping.csv
    ├── master_id, fpl_id, fantrax_id, primary_name, aliases
```

### Data Ingestion Layer

#### API Client Architecture
```python
class BaseAPIClient:
    def fetch_data(self) -> RawData
    def validate_response(self, data) -> bool
    def handle_errors(self, error) -> None

class FPLAPIClient(BaseAPIClient):
    def get_bootstrap_data(self) -> StandardizedPlayers
    def get_league_data(self) -> StandardizedManagers
    def get_gameweek_data(self, gw: int) -> StandardizedGameweek

class FantraxAPIClient(BaseAPIClient):  
    def get_league_info(self) -> StandardizedLeague
    def get_rosters(self, week: int) -> StandardizedRosters
    def get_transactions(self) -> StandardizedTransactions
```

#### Standardized Data Objects
```python
@dataclass
class StandardizedPlayer:
    master_id: str
    platform_ids: Dict[str, str]  # {'fpl': '123', 'fantrax': '456'}
    name: str
    position: str
    team_master_id: str
    current_price: float
    ownership_pct: float
    # ... all available attributes

@dataclass  
class StandardizedManager:
    master_id: str
    platform_ids: Dict[str, str]
    name: str
    team_name: str
    current_rank: int
    total_points: int
    # ... all available attributes
```

### Comprehensive Flat File

#### File Structure
```
data/processed/
├── master_flat_file.parquet  # Main comprehensive dataset
├── metadata.json             # Data freshness, source info
└── quality_report.json       # Validation results
```

#### Flat File Schema
```python
# All player variables across platforms
player_master_id, player_name, fpl_id, fantrax_id, 
position, team_master_id, current_price_fpl, current_price_fx,
ownership_fpl, ownership_fx, points_gw1, points_gw2, ...,
transfers_in_fpl, transfers_out_fpl, selected_by_fpl,
roster_status_fx, waiver_priority_fx, faab_spent_fx,
# ... hundreds of variables from all sources

# All manager variables  
manager_master_id, manager_name, fpl_id, fantrax_id,
team_name_fpl, team_name_fx, rank_fpl, rank_fx,
points_total_fpl, points_total_fx, transfers_made_fpl,
lineup_efficiency_fx, bench_points_fx,
# ... all manager metrics

# All team/fixture variables
team_master_id, team_name, fpl_id, fantrax_id,
fixtures_gw1, fixtures_gw2, difficulty_fpl,
# ... fixture and team data
```

### Analysis Layer Interface

#### Data Access Pattern
```python
class AnalysisDataProvider:
    def __init__(self, flat_file_path: str):
        self.data = pd.read_parquet(flat_file_path)
    
    def get_player_data(self, columns: List[str] = None, 
                       filters: Dict = None) -> pd.DataFrame:
        """Return filtered player data with specified columns"""
        
    def get_manager_data(self, columns: List[str] = None,
                        filters: Dict = None) -> pd.DataFrame:
        """Return filtered manager data with specified columns"""
        
    def get_historical_data(self, entity_type: str, 
                           weeks: List[int]) -> pd.DataFrame:
        """Return time-series data for specified weeks"""
```

#### Analysis Module Template
```python
class BaseAnalysisModule:
    def __init__(self, data_provider: AnalysisDataProvider):
        self.data = data_provider
        
    def run_analysis(self) -> Dict:
        """Execute analysis and return structured results"""
        pass
        
    def get_required_columns(self) -> List[str]:
        """Define what data this module needs"""
        pass
```

## Data Models

### Master ID Resolution Process

```mermaid
sequenceDiagram
    participant API as API Client
    participant Resolver as ID Resolver
    participant Mapping as Mapping Files
    participant Output as Standardized Object
    
    API->>Resolver: Raw player data
    Resolver->>Mapping: Lookup existing mapping
    alt Player exists
        Mapping-->>Resolver: Return master_id
    else New player
        Resolver->>Resolver: Generate new master_id
        Resolver->>Mapping: Store new mapping
    end
    Resolver->>Output: Create standardized object with master_id
```

### Data Flow Architecture

```mermaid
graph LR
    subgraph "Data Sources"
        A[FPL API]
        B[Fantrax API] 
        C[Draft CSV]
    end
    
    subgraph "Ingestion Layer"
        D[API Clients]
        E[ID Resolver]
        F[Data Validator]
    end
    
    subgraph "Storage"
        G[Flat File]
        H[Metadata]
        I[Quality Reports]
    end
    
    subgraph "Analysis Layer"
        J[Draft Analysis]
        K[Weekly Review]
        L[Custom Modules]
    end
    
    A --> D
    B --> D
    C --> D
    D --> E
    E --> F
    F --> G
    F --> H
    F --> I
    G --> J
    G --> K
    G --> L
```

## Error Handling

### Data Ingestion Errors
- **API Failures**: Continue with other sources, log errors, use cached data if available
- **Mapping Conflicts**: Log conflicts, provide manual resolution interface
- **Validation Failures**: Block downstream processing, generate detailed error reports

### ID Resolution Errors  
- **Ambiguous Matches**: Flag for manual review, use confidence scoring
- **Missing Mappings**: Auto-generate new IDs, log for verification
- **Duplicate Detection**: Merge entities or flag conflicts based on confidence

### Pipeline Errors
- **Partial Failures**: Continue processing, mark affected data as incomplete
- **Complete Failures**: Preserve previous flat file, alert operators
- **Concurrent Access**: Lock mechanisms to prevent data corruption

## Testing Strategy

### Unit Testing
- **API Clients**: Mock external APIs, test data transformation
- **ID Resolver**: Test mapping logic, conflict resolution
- **Data Validators**: Test validation rules, error handling

### Integration Testing  
- **End-to-End Pipeline**: Test full data flow from APIs to flat file
- **Analysis Module Integration**: Test modules consume flat file correctly
- **Error Scenarios**: Test graceful handling of various failure modes

### Data Quality Testing
- **Mapping Accuracy**: Verify ID resolution correctness
- **Data Completeness**: Check for missing required fields
- **Consistency Checks**: Validate data relationships across platforms

### Performance Testing
- **Large Dataset Handling**: Test with full season data
- **Refresh Performance**: Measure pipeline execution time
- **Memory Usage**: Monitor resource consumption during processing