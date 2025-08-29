# Temporal Fantasy Football Data Architecture

## Problem Statement
We need to track **roster changes over time** and **standings over time** for comprehensive fantasy football analytics.

## Current State vs Desired State

### Current State (What We Have)
- ✅ **Current ownership**: Who owns what players right now
- ✅ **Current standings**: League positions today
- ✅ **Point-in-time snapshots**: Single moment data

### Desired State (What We Need)
- 📈 **Roster change events**: Every transfer, trade, captain change
- 📈 **Standings progression**: Weekly ranking history
- 📈 **Performance trends**: Point accumulation over time
- 📈 **Decision tracking**: What moves led to success/failure

## Data Architecture Options

### Option 1: Event-Driven Architecture (Recommended)
**Store every change as an immutable event**

```
Events Table Structure:
- event_id (UUID)
- event_type (roster_change, standings_update, transaction)
- manager_id 
- gameweek/timestamp
- before_state (JSON)
- after_state (JSON)
- event_details (JSON)
```

**Pros**: 
- Complete audit trail
- Can reconstruct any historical state
- Supports complex time-travel queries

**Cons**: 
- Higher storage requirements
- More complex queries for current state

### Option 2: Snapshot + Delta Architecture  
**Weekly full snapshots + change deltas between snapshots**

```
Weekly_Snapshots Table:
- snapshot_id
- gameweek
- full_state (JSON: all rosters, standings)

Change_Deltas Table:
- delta_id
- from_snapshot
- to_snapshot  
- changes (JSON array of diffs)
```

**Pros**: 
- Efficient queries for weekly data
- Reasonable storage requirements
- Good for weekly reporting

**Cons**: 
- Less granular than events
- Harder to track mid-week changes

### Option 3: Hybrid Time-Series
**Combine current state tables with historical tracking**

```
Current State: Keep existing flat files
Historical Tables: 
- manager_performance_history
- roster_changes_log  
- standings_snapshots
```

**Pros**: 
- Doesn't break existing system
- Easier migration path
- Optimized for different query patterns

## Specific Tracking Requirements

### Roster Changes to Track

**FPL Changes**:
- Transfers in/out (player_id, cost, timestamp)
- Captain/vice-captain changes  
- Formation changes (3-4-3 → 4-3-3)
- Bench order changes
- Triple captain, wildcard, free hit usage

**Fantrax Changes**:
- Draft picks (round, position, player)
- Waiver claims (priority, successful/failed)
- Trades (players exchanged, approval status)
- Drops/adds (free agency moves)
- Lineup changes (starter ↔ bench)

### Standings Changes to Track

**FPL Metrics**:
- Weekly points scored
- Overall rank progression  
- League rank progression
- Points gap to leader/next position

**Fantrax Metrics**:
- Win/loss record progression
- Points for/against each week
- Playoff positioning
- Head-to-head record vs each opponent

## Implementation Strategy

### Phase 1: Add Historical Snapshots (Low Risk)
1. **Weekly snapshot job**: Save current state every week
2. **Minimal schema changes**: Add `gameweek` and `snapshot_date` to existing tables
3. **Backwards compatible**: Don't break current flat files

### Phase 2: Event Tracking (Medium Risk)  
1. **Add event capture**: Hook into API calls to log changes
2. **Event storage**: New tables for roster/standings events
3. **Event replay**: Ability to reconstruct historical states

### Phase 3: Advanced Analytics (High Value)
1. **Trend analysis**: Identify patterns in successful managers
2. **Change attribution**: Which moves led to point gains
3. **Predictive modeling**: Success probability of moves

## Storage Considerations

### Data Volume Estimates
- **22 FPL managers × 38 gameweeks × ~50 fields** = ~42K records/season
- **14 Fantrax teams × 17 weeks × ~30 fields** = ~7K records/season  
- **Roster events**: ~500-1000 events/season across all managers
- **Total storage**: < 50MB/season for structured data

### Query Patterns
- **Current state**: "What's the standings now?" → Fast lookup
- **Historical**: "How did Manager X's rank change?" → Time-series query
- **Comparative**: "Who improved most weeks 5-10?" → Window functions
- **Correlation**: "Do early transfers predict success?" → Cross-time analysis

## Questions for Decision

1. **How granular should event tracking be?**
   - Every API call? Daily snapshots? Weekly only?

2. **What's the primary use case?**
   - Season review? Real-time alerts? Predictive modeling?

3. **Storage vs Performance tradeoffs?**
   - Optimize for writes (simple logging) or reads (fast analytics)?

4. **Integration complexity?**
   - Bolt-on to existing system or redesign data layer?

## Recommended Approach

**Start with Phase 1 (Weekly Snapshots)**:
- Add `gameweek` column to existing flat files
- Run pipeline weekly, append to historical tables
- Creates time-series data with minimal risk
- Can evolve to event-driven later

This gives us **standings over time** and **roster state over time** as a foundation for more advanced change tracking later.
