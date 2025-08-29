# 📊 COMPREHENSIVE DATA MAPPING - ALL SOURCES

## 🎯 Target Master File Structure
- **`player_manager_gameweek.csv`** - Primary master file (player + manager + gameweek granularity)
- **`manager_gameweek_standings.csv`** - Manager performance by gameweek
- **`draft_history.csv`** - Reference data (one-time)

---

## 🔵 FPL DATA SOURCES

### ✅ Player Performance Data (100+ Fields)
**Source**: FPL API player stats
**Granularity**: Player + Gameweek
**Integration**: Add to master file with `fpl_` prefix

```python
# Performance metrics (YTD + This GW):
fpl_total_points, fpl_event_points          # Points scored
fpl_goals_scored, fpl_goals_conceded         # Goals
fpl_assists, fpl_clean_sheets                # Performance
fpl_yellow_cards, fpl_red_cards             # Discipline  
fpl_saves, fpl_bonus                        # Position-specific
fpl_bps, fpl_influence, fpl_creativity      # Advanced metrics
fpl_threat, fpl_ict_index                   # More advanced
fpl_minutes, fpl_starts                     # Playing time
fpl_expected_goals, fpl_expected_assists    # xG metrics
fpl_value, fpl_selected_by_percent          # Market data

# Aggregate stats (season-long):
fpl_transfers_in, fpl_transfers_out         # Market activity
fpl_transfers_in_event, fpl_transfers_out_event  # This GW activity
```

### ✅ Manager Roster Data
**Source**: FPL API team picks by gameweek
**Granularity**: Manager + Gameweek + Player
**Integration**: Ownership status in master file

```python
# Per manager per gameweek:
roster_ids = ["fpl_123", "fpl_456", ..., "fpl_789"]     # 15 players owned
starters = ["fpl_123", "fpl_456", ..., "fpl_567"]       # 11 starters  
bench = ["fpl_789", "fpl_890", "fpl_901", "fpl_234"]    # 4 bench players
captain_id = "fpl_123"                                   # Captain choice
vice_captain_id = "fpl_456"                             # Vice-captain choice

# Derived from roster comparison:
fpl_transferred_in_this_gw = True/False                 # New acquisition  
fpl_transferred_out_this_gw = True/False                # Player sold
```

### ✅ Manager Performance Data  
**Source**: FPL API league standings + team history
**Granularity**: Manager + Gameweek
**Integration**: Separate manager standings file

```python
# Per manager per gameweek:
fpl_overall_rank                    # Global FPL rank
fpl_gameweek_rank                   # GW rank in mini-league
fpl_total_points                    # Season points total
fpl_gameweek_points                 # Points scored this GW
fpl_team_value                      # Squad value in millions
fpl_bank                           # Money in bank
fpl_transfers_cost                  # Points deducted for transfers
fpl_chips_used = ["wildcard"]       # Chips activated this GW
```

---

## 🟠 FANTRAX DATA SOURCES

### ✅ 1. Player Performance (`getPlayerStats`)
**Source**: 100+ fields, YTD + GW cuts with PERIOD_ONLY vs FROM_SEASON_START
**Granularity**: Player + Gameweek (point-in-time or cumulative)
**Integration**: Add to master file with `fx_` prefix

```python
# Core performance (YTD + GW versions):
fx_goals_ytd, fx_goals_gw                    # Goals scored
fx_assists_ytd, fx_assists_gw                # Assists  
fx_shots_ytd, fx_shots_gw                    # Shot attempts
fx_shots_on_target_ytd, fx_shots_on_target_gw  # Shots on target
fx_passes_ytd, fx_passes_gw                  # Passing
fx_tackles_ytd, fx_tackles_gw                # Defensive actions
fx_interceptions_ytd, fx_interceptions_gw    # More defensive
fx_fouls_ytd, fx_fouls_gw                    # Discipline
fx_cards_yellow_ytd, fx_cards_yellow_gw      # Bookings
fx_cards_red_ytd, fx_cards_red_gw            # Red cards
fx_points_ytd, fx_points_gw                  # Fantasy points

# Goalkeeper specific:
fx_saves_ytd, fx_saves_gw                    # Saves made
fx_goals_conceded_ytd, fx_goals_conceded_gw  # Goals allowed
fx_clean_sheets_ytd, fx_clean_sheets_gw      # Clean sheets

# 90+ more fields from comprehensive analysis...
```

**❓ QUESTION**: Should we include BOTH `fx_goals_ytd` AND `fx_goals_gw` in the master file for every player-gameweek row? Or focus on GW-specific data only?

### ✅ 2. Team Standings (`getStandings`)  
**Source**: Win/loss records, points for/against, team performance
**Granularity**: Manager + Gameweek
**Integration**: Add to manager standings file

```python
# Per fantasy team per gameweek:
fx_wins, fx_losses, fx_ties                  # Win-loss record
fx_win_percentage                            # Win rate
fx_points_for, fx_points_against             # Scoring totals
fx_points_difference                         # Point differential
fx_rank                                      # League standing
fx_streak                                    # Current win/loss streak
fx_games_back                               # Games behind leader

# Team context:
fantrax_team_id, canonical_team_name        # Team identification
```

### ✅ 3. Team Rosters (`getTeamRosterInfo`)
**Source**: Complete ownership by team, 294 players across 14 teams
**Granularity**: Manager + Player + Gameweek
**Integration**: Ownership status in master file

```python
# Per manager per player per gameweek:
fx_owned_status                             # "owned", "not_owned"
fx_roster_position                          # "starter", "bench", position eligibility
fx_fantrax_team_name                        # Which fantasy team owns them
fx_position_eligibility                     # ["D", "M"] - eligible positions

# Player context from roster:
player_name, team_name                      # Player + real team info
```

**❓ QUESTION**: The roster endpoint gives us 63 fields per player-team combo. Should we include roster-specific metrics (snap counts, etc.) or just ownership status?

### ✅ 4. Draft History (`getDraftResults`)
**Source**: 224 draft picks showing draft order and timing  
**Granularity**: One-time reference data
**Integration**: Separate draft reference file

```python
# Draft reference (one-time):
draft_pick_number, round_number             # Draft position
master_manager_id, master_player_id         # Who drafted whom
draft_timestamp                             # When drafted
draft_position_selected                     # Position drafted for
```

### ✅ 5. Transaction History (`getTransactionDetailsHistory`)
**Source**: DIRECT claim/drop events with exact timing
**Granularity**: Transaction event (Player + Manager + Time)
**Integration**: Transaction flags in master file

```python
# Per transaction event:
fx_transaction_type                         # "Claim", "Drop"  
fx_claim_type                              # "FA", "WW" (Free Agent vs Waiver Wire)
fx_bid_amount                              # Waiver bid amount
fx_transaction_date                        # Exact timestamp
fx_gameweek                                # GW when transaction processed

# Integration into master file:
fx_picked_up_this_gw = True                # Boolean flag
fx_dropped_this_gw = True                  # Boolean flag
fx_transaction_details                     # JSON of full transaction data
```

### ✅ 6. Matchups & Schedule (`getLiveScoringStats` with `mobileMatchupView=true`)
**Source**: H2H matchups, fantasy team mapping, live performance
**Granularity**: Manager + Gameweek (matchup pairings)
**Integration**: Opponent context in manager standings file

```python
# Matchup data per gameweek:
fx_opponent_manager_id                      # Who they play this GW
fx_opponent_team_name                       # Opponent team name
fx_matchup_string                          # Raw "teamId1_teamId2" format

# Fantasy team mapping (canonical names):
canonical_team_name                         # Resolved from fantasyTeams array
fantrax_team_id                            # Primary team ID
team_short_name                            # Team abbreviation

# Live performance context:
fx_live_score                              # Real-time scoring
fx_matchup_result                          # "win", "loss", "tie" (if completed)
```

**❓ QUESTION**: Should matchup results be calculated post-gameweek, or do we get live W/L data during games?

---

## ✅ INTEGRATION DECISIONS (RESOLVED)

### 1. **Temporal Data Strategy**: ✅ INCLUDE BOTH
- **YTD + GW columns**: Include both `fx_goals_ytd` and `fx_goals_gw` for every row
- **Comprehensive temporal tracking**: Track YTD progression gameweek by gameweek

### 2. **Ownership Granularity**: ✅ UNIVERSAL PLAYER SET
- **Unknown class of players**: Include all players, document stats regardless of ownership
- **Cross-platform ownership**: Same manager has separate FPL roster + FX roster
- **Platform-specific columns**: `fpl_owned_status`, `fx_owned_status` for same manager

### 3. **Transaction Integration**: ✅ STRUCTURED COLUMNS + FLAGS
- **Key columns from JSON**: `transaction_subtype`, `currency_used`, `fx_picked_up_flag`, `fx_dropped_flag`
- **Simple flags**: 1/0 boolean flags for easy analysis

### 4. **Manager ID Consistency**: ✅ UNIFIED MANAGER, SEPARATE OWNERSHIP
- **Same manager_id**: Same IRL person gets same `master_manager_id` across platforms
- **Separate ownership**: Handle via different columns (`fpl_owned`, `fx_owned`)

### 5. **Performance Data Scope**: ✅ ALL FIELDS
- **Include all 100+ fields**: From both platforms for comprehensive analysis
- **Full data foundation**: Build analytics on top of complete raw data

---

## 🎯 MASTER FILE SCHEMA (FINAL)

### **`player_manager_gameweek.csv` - PRIMARY MASTER FILE**

**Granularity**: Every player × Every manager × Every gameweek  
**Row count**: ~500 players × 20 managers × 38 gameweeks = ~380K rows  
**Columns**: ~300 fields (comprehensive data)

```python
# === CORE IDENTIFIERS ===
master_player_id,                    # player_001 (unified across platforms)
master_manager_id,                   # manager_001 (same person across platforms)  
gameweek,                           # 1-38
date_processed,                     # When this gameweek data was captured

# === PLATFORM OWNERSHIP (SEPARATE COLUMNS) ===
fpl_owned_status,                   # "owned", "bench", "not_owned", "unavailable"
fpl_roster_position,                # "starter", "bench", null
fpl_is_captain,                     # Boolean - captained by this manager this GW
fpl_is_vice_captain,                # Boolean - vice-captained by this manager

fx_owned_status,                    # "owned", "bench", "not_owned", "free_agent", "waiver"
fx_roster_position,                 # "starter", "bench", position eligibility
fx_fantrax_team_name,               # Which fantasy team owns them (if any)

# === TRANSACTION FLAGS & DETAILS ===
fpl_transferred_in_flag,            # 1/0 - derived from roster comparison
fpl_transferred_out_flag,           # 1/0 - derived from roster comparison

fx_picked_up_flag,                  # 1/0 - from direct transaction data
fx_dropped_flag,                    # 1/0 - from direct transaction data
fx_transaction_subtype,             # "FA", "WW", null (Free Agent vs Waiver Wire)
fx_currency_used,                   # "FAAB", null (currency type for transaction)
fx_bid_amount,                      # 0.25, null (actual bid amount)
fx_transaction_timestamp,           # Exact date/time of transaction

# === FPL PERFORMANCE (YTD + GW) ===
# Core stats:
fpl_total_points, fpl_event_points,           # Fantasy points (YTD, this GW)
fpl_goals_scored, fpl_goals_scored_gw,        # Goals (YTD, this GW)  
fpl_assists, fpl_assists_gw,                  # Assists (YTD, this GW)
fpl_clean_sheets, fpl_clean_sheets_gw,        # Clean sheets (YTD, this GW)
fpl_minutes, fpl_minutes_gw,                  # Playing time (YTD, this GW)

# Advanced stats:
fpl_expected_goals, fpl_expected_goals_gw,    # xG (YTD, this GW)
fpl_expected_assists, fpl_expected_assists_gw, # xA (YTD, this GW)
fpl_bonus, fpl_bonus_gw,                      # Bonus points (YTD, this GW)
fpl_bps, fpl_bps_gw,                          # Bonus Point System (YTD, this GW)
fpl_influence, fpl_creativity, fpl_threat,    # ICT index components
fpl_ict_index, fpl_ict_index_gw,             # ICT index (YTD, this GW)

# Discipline & defense:
fpl_yellow_cards, fpl_yellow_cards_gw,       # Bookings (YTD, this GW)
fpl_red_cards, fpl_red_cards_gw,             # Red cards (YTD, this GW)
fpl_saves, fpl_saves_gw,                     # Goalkeeper saves (YTD, this GW)
fpl_goals_conceded, fpl_goals_conceded_gw,   # Goals conceded (YTD, this GW)

# Market data:
fpl_value,                                    # Current player value
fpl_selected_by_percent,                      # % of FPL managers who own
fpl_transfers_in, fpl_transfers_out,          # Total season transfers
fpl_transfers_in_event, fpl_transfers_out_event, # This GW transfers

# === FANTRAX PERFORMANCE (YTD + GW) ===
# Core stats:
fx_points_ytd, fx_points_gw,                  # Fantasy points
fx_goals_ytd, fx_goals_gw,                    # Goals scored
fx_assists_ytd, fx_assists_gw,                # Assists
fx_shots_ytd, fx_shots_gw,                    # Shot attempts
fx_shots_on_target_ytd, fx_shots_on_target_gw, # Shots on target

# Passing & possession:
fx_passes_ytd, fx_passes_gw,                  # Total passes
fx_pass_accuracy_ytd, fx_pass_accuracy_gw,    # Pass completion %
fx_key_passes_ytd, fx_key_passes_gw,          # Key passes made
fx_crosses_ytd, fx_crosses_gw,                # Crosses attempted

# Defensive actions:
fx_tackles_ytd, fx_tackles_gw,                # Tackles made
fx_interceptions_ytd, fx_interceptions_gw,    # Interceptions
fx_clearances_ytd, fx_clearances_gw,          # Clearances
fx_blocks_ytd, fx_blocks_gw,                  # Blocks

# Discipline:
fx_fouls_ytd, fx_fouls_gw,                    # Fouls committed
fx_cards_yellow_ytd, fx_cards_yellow_gw,      # Yellow cards
fx_cards_red_ytd, fx_cards_red_gw,            # Red cards

# Goalkeeper specific:
fx_saves_ytd, fx_saves_gw,                    # Saves made
fx_goals_conceded_ytd, fx_goals_conceded_gw,  # Goals allowed
fx_clean_sheets_ytd, fx_clean_sheets_gw,      # Clean sheets

# Advanced metrics:
fx_aerial_duels_won_ytd, fx_aerial_duels_won_gw, # Aerial duels
fx_dribbles_ytd, fx_dribbles_gw,              # Successful dribbles
fx_possession_lost_ytd, fx_possession_lost_gw, # Times dispossessed
fx_offside_ytd, fx_offside_gw,                # Offside calls

# === PLAYER META DATA ===
canonical_player_name,              # Resolved master name
real_team_code,                     # EPL team ("ARS", "MCI", etc.)
position,                           # Primary position ("GK", "DEF", "MID", "FWD") 
position_eligibility,               # All eligible positions ["DEF", "MID"]
platform_availability,             # "FPL_only", "FX_only", "both"
injury_status,                      # Current injury status
news,                              # Latest player news

# === MANAGER META DATA ===
canonical_manager_name,             # Resolved master name  
fpl_team_name,                      # FPL team name (if applicable)
fx_team_name,                       # Fantrax team name (if applicable)
```

### **Row Examples**:
```python
# Same manager, different platform ownership:
player_001, manager_001, 5, "owned", "starter", True, False, "not_owned", null, ...
player_001, manager_002, 5, "not_owned", null, False, False, "owned", "starter", ...

# Transaction example:  
player_123, manager_005, 8, "not_owned", null, False, False, "owned", "bench", 1, 0, "WW", "FAAB", 0.75, "2025-08-19 09:00:00", ...
```

**This structure gives us COMPLETE data coverage with maximum analytical flexibility!** 🚀

---

### **`manager_gameweek_standings.csv` - MANAGER PERFORMANCE FILE**

**Granularity**: Every manager × Every gameweek  
**Row count**: ~20 managers × 38 gameweeks = ~760 rows  
**Columns**: ~50 fields (performance + matchup data)

```python
# === CORE IDENTIFIERS ===
master_manager_id,                   # manager_001 (unified across platforms)
gameweek,                           # 1-38
date_processed,                     # When this gameweek data was captured

# === FPL MANAGER PERFORMANCE ===
fpl_team_name,                      # FPL team name  
fpl_overall_rank,                   # Global FPL ranking
fpl_league_rank,                    # Rank within mini-league
fpl_gameweek_points,                # Points scored this GW
fpl_total_points,                   # Season points total
fpl_gameweek_rank,                  # GW rank in mini-league
fpl_team_value,                     # Squad value in millions
fpl_bank,                          # Money in bank
fpl_transfers_made,                 # Number of transfers this GW
fpl_transfers_cost,                 # Points deducted for transfers
fpl_chips_used,                     # Chips activated this GW (JSON array)
fpl_captain_points,                 # Points from captain choice
fpl_vice_captain_points,            # Points from vice-captain choice
fpl_bench_points,                   # Points left on bench
fpl_lineup_efficiency,              # % of optimal lineup achieved

# === FANTRAX MANAGER PERFORMANCE ===
fx_team_name,                       # Fantrax team name
fx_canonical_team_name,             # Resolved canonical name
fx_wins,                           # Total wins this season
fx_losses,                         # Total losses this season  
fx_ties,                           # Total ties this season
fx_win_percentage,                 # Win rate (wins/total games)
fx_rank,                           # Current league standing
fx_points_for,                     # Total points scored this season
fx_points_against,                 # Total points allowed this season
fx_points_difference,              # Point differential (+/-)
fx_games_back,                     # Games behind leader
fx_streak,                         # Current win/loss streak
fx_gameweek_points,                # Points scored this GW
fx_gameweek_rank,                  # GW rank (if available)

# === FANTRAX MATCHUP DATA (THIS GAMEWEEK) ===
fx_opponent_manager_id,            # Who they play this GW
fx_opponent_team_name,             # Opponent team name
fx_matchup_string,                 # Raw "teamId1_teamId2" format
fx_matchup_result,                 # "win", "loss", "tie", "pending"
fx_matchup_score_for,              # Points scored in this matchup
fx_matchup_score_against,          # Opponent points in this matchup
fx_matchup_margin,                 # Point margin (+/- from opponent)

# === TRANSACTION ACTIVITY (THIS GAMEWEEK) ===
fpl_transfers_in_count,            # Number of players brought in
fpl_transfers_out_count,           # Number of players sold
fx_pickups_count,                  # Number of claims/pickups
fx_drops_count,                    # Number of drops
fx_waiver_bids_count,              # Number of waiver bids placed
fx_waiver_spend_total,             # Total FAAB spent this GW
fx_free_agent_pickups,             # Number of free agent claims

# === ROSTER MANAGEMENT ===
fpl_roster_changes,                # Total roster moves this GW
fx_roster_changes,                 # Total roster moves this GW
fpl_lineup_changes,                # Starter/bench changes
fx_lineup_changes,                 # Starter/bench changes

# === MANAGER META DATA ===
canonical_manager_name,            # Resolved master name
platform_participation,           # "FPL_only", "FX_only", "both"
manager_active_flag,               # Boolean - actively managing this GW
```

### **Row Examples**:
```python
# Manager active on both platforms:
manager_001, 5, "2025-08-20", "TeamName FC", "Hopeless FC", 45234, 3, 67, 435, 1, 105.2, 0.5, 1, 4, ["wildcard"], 14, 2, 8, 85.5, 7, 4, 1, 0.875, 1, 1156, 987, 169, 0, "W3", 89, 2, manager_003, "Rice Rice Baby", "p1l3e5qhme3q53a7_iw7hcbixme3q53a6", "win", 89, 76, 13, 1, 1, 2, 1, 1, 0.75, 1, 3, 2, 0, 0, "John Smith", "both", True

# Manager on Fantrax only:
manager_002, 5, "2025-08-20", null, "mBapa FC", null, null, null, null, null, null, null, null, null, null, null, null, null, 6, 3, 1, 0.75, 4, 1045, 1123, -78, 1, "L1", 78, 4, manager_001, "Hopeless FC", "n8e42echme3q53a6_espjbqdame3q53a7", "loss", 78, 89, -11, 0, 0, 1, 1, 0, 0, 0, 0, 1, 1, 1, "Jane Doe", "FX_only", True
```

**This gives us complete manager performance tracking across both platforms with matchup context!** 🚀
