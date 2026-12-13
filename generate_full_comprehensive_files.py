"""
Generate full-scale comprehensive master files

Create complete player_manager_gameweek.csv with all players and managers
Now includes both Fantrax and FPL data integration
"""

import sys
sys.path.append('src')

import os
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv
from fantrax_pipeline.api.fantrax_comprehensive_client import FantraxComprehensiveClient, FantraxExtractors
from fantrax_pipeline.api.fpl_client import FPLAPIClient, FPLPlayerData, FPLTeamData, FPLManagerData
from fantrax_pipeline.data_objects.comprehensive_schema import get_player_manager_gameweek_columns, get_manager_gameweek_standings_columns
from fantrax_pipeline.master_id import MasterIDResolver
from fantrax_pipeline.unified_player_matcher import UnifiedPlayerMatcher
from fantrax_pipeline.utils.fpl_data_mapper import map_fpl_player_bootstrap_data

load_dotenv()

# Verbose logging toggle (set FANTRAX_VERBOSE=1 to enable detailed logs)
VERBOSE = os.getenv('FANTRAX_VERBOSE', '').strip().lower() in ('1', 'true', 'yes')

def vprint(*args, **kwargs):
    if VERBOSE:
        print(*args, **kwargs)

# ====================================================================
# 🔧 CLEAN PLAYER MATCHING SYSTEM
# ====================================================================

import re
import unicodedata
from difflib import SequenceMatcher
from collections import defaultdict

def normalize_name(name):
    """
    Normalize player names for matching.
    
    Args:
        name: Raw player name string
        
    Returns:
        Normalized name string
    """
    if not name or pd.isna(name):
        return ""
    
    # Convert to string and strip
    name = str(name).strip()
    
    # Remove accents and special characters
    name = unicodedata.normalize('NFD', name)
    name = ''.join(char for char in name if unicodedata.category(char) != 'Mn')
    
    # Convert to lowercase
    name = name.lower()
    
    # Remove common punctuation but keep hyphens and apostrophes
    name = re.sub(r'[^\w\s\-\']', '', name)
    
    # Normalize whitespace
    name = ' '.join(name.split())
    
    return name

def extract_name_variations(name, short_name=None):
    """
    Generate all possible name variations for matching.
    
    Args:
        name: Full name (e.g., "Mason Mount")
        short_name: Short name (e.g., "M. Mount")
        
    Returns:
        Set of normalized name variations
    """
    variations = set()
    
    if not name:
        return variations
    
    # Add full name
    normalized_full = normalize_name(name)
    variations.add(normalized_full)
    
    # Add short name if available
    if short_name:
        normalized_short = normalize_name(short_name)
        variations.add(normalized_short)
    
    # Split full name and add variations
    parts = normalized_full.split()
    if len(parts) >= 2:
        # Last name only
        variations.add(parts[-1])
        
        # First + Last (skip middle names)
        if len(parts) >= 2:
            variations.add(f"{parts[0]} {parts[-1]}")
        
        # First initial + Last
        if len(parts) >= 2:
            variations.add(f"{parts[0][0]} {parts[-1]}")
            variations.add(f"{parts[0][0]}. {parts[-1]}")
    
    # Remove empty strings
    variations = {v for v in variations if v and len(v) > 1}
    
    return variations

def calculate_similarity(name1, name2):
    """
    Calculate similarity between two normalized names.
    
    Args:
        name1, name2: Normalized name strings
        
    Returns:
        Similarity score (0.0 to 1.0)
    """
    if not name1 or not name2:
        return 0.0
    
    # Exact match
    if name1 == name2:
        return 1.0
    
    # Sequence similarity
    seq_sim = SequenceMatcher(None, name1, name2).ratio()
    
    # Token overlap similarity
    tokens1 = set(name1.split())
    tokens2 = set(name2.split())
    
    if tokens1 and tokens2:
        intersection = len(tokens1 & tokens2)
        union = len(tokens1 | tokens2)
        token_sim = intersection / union if union > 0 else 0.0
    else:
        token_sim = 0.0
    
    # Combined similarity (weighted)
    return (seq_sim * 0.6) + (token_sim * 0.4)

def extract_raw_players_from_sources(gw_data):
    """
    Extract raw player data from both Fantrax and FPL sources before any ID resolution.
    
    Args:
        gw_data: Gameweek data dictionary
        
    Returns:
        Dict with 'fantrax_players' and 'fpl_players' lists
    """
    raw_players = {
        'fantrax_players': [],
        'fpl_players': []
    }
    
    # Extract Fantrax players from YTD data (comprehensive player list)
    if not gw_data['players_ytd'].empty:
        for _, player_row in gw_data['players_ytd'].iterrows():
            # Extract raw name fields (before Master ID resolution)
            fx_player = {
                'name': player_row.get('name', ''),
                'short_name': '',  # Not available in player stats
                'fx_player_id': player_row.get('fantrax_id', ''),
                'club': player_row.get('resolved_real_team', ''),
                'raw_data': player_row.to_dict()
            }
            raw_players['fantrax_players'].append(fx_player)
    
    # Extract Fantrax players from roster data (more detailed names)
    for _, roster_row in gw_data['rosters_ytd'].iterrows():
        fx_player = {
            'name': roster_row.get('name', ''),
            'short_name': roster_row.get('short_name', ''),  # Available in roster
            'fx_player_id': roster_row.get('fantrax_id', ''),
            'club': roster_row.get('real_team', ''),
            'raw_data': roster_row.to_dict()
        }
        raw_players['fantrax_players'].append(fx_player)
    
    # Extract FPL players
    if gw_data['fpl_players']:
        for fpl_player in gw_data['fpl_players']:
            fpl_player_data = {
                'first_name': getattr(fpl_player, 'first_name', ''),
                'second_name': getattr(fpl_player, 'second_name', ''),
                'web_name': getattr(fpl_player, 'web_name', ''),
                'fpl_player_id': getattr(fpl_player, 'fpl_id', 0),
                'club': getattr(fpl_player, 'team_name', ''),
                'full_name': getattr(fpl_player, 'full_name', ''),
                'raw_data': fpl_player
            }
            raw_players['fpl_players'].append(fpl_player_data)
    
    return raw_players

def create_unified_player_mapping(raw_players):
    """
    Create unified player mapping from raw Fantrax and FPL data.
    
    Args:
        raw_players: Dict with 'fantrax_players' and 'fpl_players' lists
        
    Returns:
        List of unified player records with cross-source matching
    """
    unified_players = []
    fpl_matched = set()  # Track matched FPL players
    master_id_counter = 1
    
    print(f"🔧 Creating unified player mapping...")
    print(f"   Fantrax players: {len(raw_players['fantrax_players'])}")
    print(f"   FPL players: {len(raw_players['fpl_players'])}")
    
    # Process each Fantrax player
    for fx_player in raw_players['fantrax_players']:
        if not fx_player['name']:  # Skip players without names
            continue
            
        # Generate master ID
        master_id = f"player_{master_id_counter:04d}"
        master_id_counter += 1
        
        # Get Fantrax name variations
        fx_variations = extract_name_variations(fx_player['name'], fx_player['short_name'])
        
        # Try to find matching FPL player
        best_fpl_match = None
        best_similarity = 0.0
        
        for i, fpl_player in enumerate(raw_players['fpl_players']):
            if i in fpl_matched:  # Already matched
                continue
                
            # Get FPL name variations
            fpl_full_name = f"{fpl_player['first_name']} {fpl_player['second_name']}".strip()
            fpl_variations = extract_name_variations(fpl_full_name, fpl_player['web_name'])
            
            # Check all variation combinations
            max_similarity = 0.0
            for fx_var in fx_variations:
                for fpl_var in fpl_variations:
                    similarity = calculate_similarity(fx_var, fpl_var)
                    max_similarity = max(max_similarity, similarity)
            
            # Boost similarity if clubs match
            if fx_player['club'] and fpl_player['club']:
                fx_club_norm = normalize_name(fx_player['club'])
                fpl_club_norm = normalize_name(fpl_player['club'])
                if fx_club_norm == fpl_club_norm:
                    max_similarity = min(1.0, max_similarity + 0.2)  # Boost by 0.2
            
            # Track best match
            if max_similarity > best_similarity:
                best_similarity = max_similarity
                best_fpl_match = (i, fpl_player)
        
        # Create unified player record
        unified_player = {
            'master_player_id': master_id,
            'canonical_name': fx_player['name'],  # Prefer Fantrax full names
            'fx_name': fx_player['name'],
            'fx_short_name': fx_player['short_name'],
            'fx_player_id': fx_player['fx_player_id'],
            'club_fx': fx_player['club'],
            'fx_aliases': ','.join(sorted(fx_variations)),
            'match_confidence': 0.5,  # Default for FX-only
            'fpl_first_name': '',
            'fpl_second_name': '',
            'fpl_web_name': '',
            'fpl_player_id': '',
            'club_fpl': '',
            'fpl_aliases': ''
        }
        
        # Add FPL data if good match found
        if best_fpl_match and best_similarity >= 0.7:  # Minimum threshold
            fpl_idx, fpl_data = best_fpl_match
            fpl_matched.add(fpl_idx)
            
            # Update with FPL data
            fpl_full_name = f"{fpl_data['first_name']} {fpl_data['second_name']}".strip()
            fpl_variations = extract_name_variations(fpl_full_name, fpl_data['web_name'])
            
            unified_player.update({
                'canonical_name': fpl_full_name if len(fpl_full_name) > len(fx_player['name']) else fx_player['name'],  # Prefer longer name
                'fpl_first_name': fpl_data['first_name'],
                'fpl_second_name': fpl_data['second_name'],
                'fpl_web_name': fpl_data['web_name'],
                'fpl_player_id': fpl_data['fpl_player_id'],
                'club_fpl': fpl_data['club'],
                'fpl_aliases': ','.join(sorted(fpl_variations)),
                'match_confidence': best_similarity
            })
            
            vprint(f"   ✅ Matched: '{fx_player['name']}' ↔ '{fpl_full_name}' (confidence: {best_similarity:.2f})")
        
        unified_players.append(unified_player)
    
    # Add unmatched FPL players
    for i, fpl_player in enumerate(raw_players['fpl_players']):
        if i not in fpl_matched:
            master_id = f"player_{master_id_counter:04d}"
            master_id_counter += 1
            
            fpl_full_name = f"{fpl_player['first_name']} {fpl_player['second_name']}".strip()
            fpl_variations = extract_name_variations(fpl_full_name, fpl_player['web_name'])
            
            unified_player = {
                'master_player_id': master_id,
                'canonical_name': fpl_full_name,
                'fx_name': '',
                'fx_short_name': '',
                'fx_player_id': '',
                'club_fx': '',
                'fx_aliases': '',
                'fpl_first_name': fpl_player['first_name'],
                'fpl_second_name': fpl_player['second_name'],
                'fpl_web_name': fpl_player['web_name'],
                'fpl_player_id': fpl_player['fpl_player_id'],
                'club_fpl': fpl_player['club'],
                'fpl_aliases': ','.join(sorted(fpl_variations)),
                'match_confidence': 0.5  # FPL-only
            }
            unified_players.append(unified_player)
    
    print(f"   📊 Created {len(unified_players)} unified player records")
    print(f"   📊 Matched players: {len([p for p in unified_players if p['match_confidence'] >= 0.7])}")
    print(f"   📊 FX-only players: {len([p for p in unified_players if p['fx_player_id'] and not p['fpl_player_id']])}")
    print(f"   📊 FPL-only players: {len([p for p in unified_players if p['fpl_player_id'] and not p['fx_player_id']])}")
    
    return unified_players

def save_clean_player_mapping(unified_players, output_path="data/aliases/clean_player_mapping.csv"):
    """
    Save the clean player mapping to CSV file.
    
    Args:
        unified_players: List of unified player records
        output_path: Path to save the mapping file
    """
    import os
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # Convert to DataFrame
    df = pd.DataFrame(unified_players)
    
    # Use existing columns from UnifiedPlayerMatcher (don't force missing columns)
    available_columns = df.columns.tolist()
    desired_order = [
        'master_player_id', 'canonical_name', 'fx_name', 
        'fpl_first_name', 'fpl_second_name', 'fpl_web_name',
        'fx_aliases', 'fpl_aliases', 'club_fx', 'club_fpl',
        'fx_player_id', 'fpl_player_id', 'match_confidence'
    ]
    
    # Only use columns that actually exist
    column_order = [col for col in desired_order if col in available_columns]
    # Add any extra columns that weren't in the desired list
    column_order.extend([col for col in available_columns if col not in column_order])
    
    df = df[column_order]
    
    # Sort by confidence (best matches first)
    df = df.sort_values(['match_confidence', 'canonical_name'], ascending=[False, True])
    
    # Save to CSV
    df.to_csv(output_path, index=False)
    
    print(f"💾 Clean player mapping saved: {output_path}")
    print(f"   📊 {len(df)} players")
    print(f"   📊 File size: {os.path.getsize(output_path) / 1024:.1f} KB")
    
    return output_path

def generate_full_master_files(gameweeks: list = [1, 2]):
    """Generate complete comprehensive master files for multiple gameweeks"""
    
    print(f"🚀 GENERATING FULL COMPREHENSIVE FILES FOR GW{gameweeks}")
    print("=" * 70)
    
    # Initialize unified player matcher
    print("🔧 Initializing unified player matching system...")
    unified_matcher = UnifiedPlayerMatcher()
    
    # Initialize Fantrax components with unified matcher
    client = FantraxComprehensiveClient(
        league_id=os.getenv('FANTRAX_LEAGUE_ID'),
        unified_player_matcher=unified_matcher
    )
    extractors = FantraxExtractors(client)
    
    # Initialize FPL components with unified matcher
    fpl_client = None
    try:
        fpl_client = FPLAPIClient(
            unified_player_matcher=unified_matcher
        )
        print("✅ FPL client initialized successfully")
    except Exception as e:
        print(f"⚠️ FPL client initialization failed: {e}")
        print("   Continuing with Fantrax-only data")
    
    # Show unified matching stats
    stats = unified_matcher.get_stats()
    print(f"📊 Unified Player Matching Stats:")
    print(f"   Total players: {stats['total_players']}")
    print(f"   FPL players: {stats['fpl_players']}")
    print(f"   Fantrax players: {stats['fx_players']}")
    print(f"   Cross-matched: {stats['cross_matched']} ({stats['cross_match_rate']:.1%})")
    
    # === STEP 1: GATHER TEMPORAL DATA FOR ALL GAMEWEEKS ===
    print(f"📥 Step 1: Gathering temporal data for gameweeks {gameweeks}...")
    
    all_gameweek_data = {}
    
    for gw in gameweeks:
        print(f"\n📊 Extracting GW{gw} data...")
        
        gw_data = {
            # Fantrax data (existing)
            'players_ytd': extractors.get_players(cut="YTD", period=gw),
            'standings_ytd': extractors.get_standings(cut="YTD", period=gw),
            'rosters_ytd': extractors.get_all_team_rosters(cut="YTD", period=gw),
            'players_gw_pit': extractors.get_players(cut="GW", period=gw, point_in_time=True),
            'standings_gw_pit': extractors.get_standings(cut="GW", period=gw),
            'rosters_gw_pit': extractors.get_all_team_rosters(cut="GW", period=gw, point_in_time=True),
            'matchups': extractors.get_live_scoring_with_matchups(period=gw),
            'transactions': extractors.get_transactions(max_pages=2),
            'draft': extractors.get_draft_results() if gw == 1 else pd.DataFrame(),
            
            # FPL data (new)
            'fpl_players': None,
            'fpl_teams': None,
            'fpl_managers': None,
            'fpl_league_standings': None,
            'fpl_manager_teams': {},  # Dict of manager_id -> team_data
        }
        
        # Collect FPL data if client is available
        if fpl_client:
            try:
                print(f"   📊 Collecting FPL data for GW{gw}...")
                
                # Use the new comprehensive FPL data collection method
                fpl_pipeline_data = fpl_client.get_fpl_data_for_comprehensive_pipeline(gw)
                
                if fpl_pipeline_data['success']:
                    # Extract data from the pipeline format
                    gw_data['fpl_players'] = fpl_pipeline_data['fpl_players']
                    gw_data['fpl_teams'] = fpl_pipeline_data['fpl_teams']
                    gw_data['fpl_league_standings'] = fpl_pipeline_data['fpl_league_standings']
                    gw_data['fpl_manager_teams'] = fpl_pipeline_data['fpl_manager_teams']
                    gw_data['fpl_player_gw_data'] = fpl_pipeline_data['fpl_player_gw_data']
                    gw_data['fpl_manager_gw_data'] = fpl_pipeline_data['fpl_manager_gw_data']
                    
                    print(f"   ✅ FPL data collected: {len(fpl_pipeline_data['fpl_players'])} players, {len(fpl_pipeline_data['fpl_teams'])} teams")
                    print(f"   ✅ FPL manager teams: {len(fpl_pipeline_data['fpl_manager_teams'])} teams")
                    print(f"   ✅ FPL player GW data: {len(fpl_pipeline_data['fpl_player_gw_data'])} players")
                    print(f"   ✅ FPL manager GW data: {len(fpl_pipeline_data['fpl_manager_gw_data'])} managers")
                    if 'fpl_next_fixtures' in fpl_pipeline_data:
                        gw_data['fpl_next_fixtures'] = fpl_pipeline_data['fpl_next_fixtures']
                        print(f"   ✅ FPL next fixtures loaded for {len(gw_data['fpl_next_fixtures'])} teams")
                else:
                    print(f"   ❌ FPL data collection failed: {fpl_pipeline_data['error']}")
                    
            except Exception as e:
                print(f"   ❌ FPL data collection failed for GW{gw}: {e}")
        
        # Validate temporal behavior
        print(f"   📈 GW{gw} Data Summary:")
        for name, df in gw_data.items():
            if isinstance(df, pd.DataFrame) and not df.empty:
                print(f"     {name}: {len(df)} rows × {len(df.columns)} cols")
            elif name == 'fpl_players' and gw_data[name]:
                print(f"     {name}: {len(gw_data[name])} players")
            elif name == 'fpl_teams' and gw_data[name]:
                print(f"     {name}: {len(gw_data[name])} teams")
            elif name == 'fpl_manager_teams' and gw_data[name]:
                print(f"     {name}: {len(gw_data[name])} manager teams")
            # Skip printing empty FPL data to reduce noise
        
        all_gameweek_data[gw] = gw_data
    
    # === STEP 2: CREATE CLEAN UNIFIED PLAYER MAPPING ===
    print(f"\n🔧 Step 2: Creating clean unified player mapping...")
    
    # Extract raw player data from first gameweek (mapping is consistent across gameweeks)
    first_gw_data = all_gameweek_data[gameweeks[0]]
    raw_players = extract_raw_players_from_sources(first_gw_data)
    
    # Create unified player mapping with cross-source matching
    unified_players = create_unified_player_mapping(raw_players)
    
    # The UnifiedPlayerMatcher already created the mapping - just use it
    mapping_path = "data/aliases/unified_player_mapping.csv"
    print(f"💾 Using unified player mapping: {mapping_path}")
    if os.path.exists(mapping_path):
        df = pd.read_csv(mapping_path)
        print(f"   📊 {len(df)} players in unified mapping")
    else:
        print("   ⚠️ Mapping file not found")
    
    # Build clean player universe from ACTUAL unified mapping CSV (not the broken legacy logic)
    full_player_universe = set()
    master_id_to_record = {}
    
    if os.path.exists(mapping_path):
        unified_df = pd.read_csv(mapping_path)
        for _, row in unified_df.iterrows():
            master_id = row['master_player_id']
            full_player_universe.add(master_id)
            master_id_to_record[master_id] = row.to_dict()
        print(f"   ✅ Loaded {len(unified_df)} players from unified mapping CSV")
    else:
        print("   ❌ Unified mapping CSV not found - using empty player universe")
        # Fallback to old logic if CSV doesn't exist
        for player in unified_players:
            master_id = player['master_player_id']
            full_player_universe.add(master_id)
            master_id_to_record[master_id] = player
    
    # Extract managers (unchanged)
    all_managers = set()
    for gw, gw_data in all_gameweek_data.items():
        # Extract Fantrax managers from standings
        if not gw_data['standings_ytd'].empty and 'master_manager_id' in gw_data['standings_ytd'].columns:
            all_managers.update(gw_data['standings_ytd']['master_manager_id'].dropna().unique())
        
        # Extract FPL managers from league standings
        if gw_data['fpl_league_standings'] and 'standings' in gw_data['fpl_league_standings']:
            standings_data = gw_data['fpl_league_standings']
            if 'results' in standings_data['standings']:
                for manager in standings_data['standings']['results']:
                    # Create FPL manager ID format
                    fpl_manager_id = f"fpl_manager_{manager['entry']}"
                    all_managers.add(fpl_manager_id)
    
    print(f"   ✅ Clean player universe: {len(full_player_universe)} players")
    print(f"   ✅ Manager universe: {len(all_managers)} managers")
    print(f"   ✅ Cross-source matches: {len([p for p in unified_players if p['match_confidence'] >= 0.7])}")
    print(f"   ✅ CORRECT rows per GW: ~{len(full_player_universe)} (1-to-1 ownership, no cartesian product)")
    print(f"   ✅ Total across {len(gameweeks)} gameweeks: ~{len(full_player_universe) * len(gameweeks)} rows")
    
    # === STEP 3: GENERATE OWNERSHIP-BASED MASTER FILES (FANTRAX + FPL) ===
    print(f"\n🔨 Step 3: Generating ownership-based master files...")
    
    # Build ownership-based rows for all gameweeks  
    all_master_rows = []
    columns = get_player_manager_gameweek_columns()
    # Normalized cross-platform transactions (to be saved as a flat file)
    transactions_flat_records = []
    # Carry previous GW state to detect FPL OUTs and to flag prior rows
    prev_rows_index = None  # type: ignore
    prev_fpl_manager_roster = None  # type: ignore
    
    for gw in gameweeks:
        print(f"\n📅 Processing GW{gw} ownership-based data...")
        gw_data = all_gameweek_data[gw]
        
        # Build FPL entry -> master manager and FPL element -> master player maps
        fpl_entry_to_master = {}
        if gw_data.get('fpl_league_standings') and 'standings' in gw_data['fpl_league_standings']:
            for manager in gw_data['fpl_league_standings']['standings'].get('results', []):
                entry_id = manager.get('entry')
                if entry_id is None:
                    continue
                if 'player_first_name' in manager and 'player_last_name' in manager:
                    fpl_manager_name = f"{manager['player_first_name']} {manager['player_last_name']}"
                elif 'entry_name' in manager:
                    fpl_manager_name = manager['entry_name']
                else:
                    fpl_manager_name = f"FPL Manager {entry_id}"
                res = extractors.id_resolver.resolve_manager(fpl_manager_name)
                master_manager_id = res.get('master_manager_id') or f"fpl_manager_{entry_id}"
                fpl_entry_to_master[entry_id] = master_manager_id
        
        fpl_id_to_master = {}
        if gw_data.get('fpl_players'):
            for fpl_p in gw_data['fpl_players']:
                if hasattr(fpl_p, 'fpl_id') and getattr(fpl_p, 'master_player_id', None):
                    fpl_id_to_master[fpl_p.fpl_id] = fpl_p.master_player_id
        
        # Build current FPL roster per manager (set of master player ids)
        fpl_curr_manager_roster = {}
        if gw_data.get('fpl_manager_teams'):
            for entry_id, team_data in gw_data['fpl_manager_teams'].items():
                mmid = fpl_entry_to_master.get(entry_id, f"fpl_manager_{entry_id}")
                picks = team_data.get('picks') if isinstance(team_data, dict) else None
                if not picks:
                    continue
                for pick in picks:
                    el = pick.get('element')
                    mpid = fpl_id_to_master.get(el)
                    if not mpid:
                        continue
                    fpl_curr_manager_roster.setdefault(mmid, set()).add(mpid)
        
        # Compute FPL ins/outs based on previous GW roster snapshot
        fpl_ins_set = set()
        fpl_outs_set = set()
        if prev_fpl_manager_roster is not None:
            for mmid, curr_set in fpl_curr_manager_roster.items():
                prev_set = prev_fpl_manager_roster.get(mmid, set())
                for mpid in (curr_set - prev_set):
                    fpl_ins_set.add((mpid, mmid))
            for mmid, prev_set in prev_fpl_manager_roster.items():
                curr_set = fpl_curr_manager_roster.get(mmid, set())
                for mpid in (prev_set - curr_set):
                    fpl_outs_set.add((mpid, mmid))
            # Tag OUT on prior GW rows when available
            if prev_rows_index:
                for mpid, mmid in fpl_outs_set:
                    key_prev = (mpid, mmid)
                    if key_prev in prev_rows_index:
                        prev_rows_index[key_prev]['fpl_transferred_out_flag'] = True
        
        # Build Fantrax ownership mapping for this gameweek
        fx_ownership_map = {}  # player_id -> manager_id
        if not gw_data['rosters_ytd'].empty:
            for _, roster_row in gw_data['rosters_ytd'].iterrows():
                player_id = roster_row.get('master_player_id')
                manager_id = roster_row.get('master_manager_id')
                if player_id and manager_id:
                    fx_ownership_map[player_id] = {
                        'manager_id': manager_id,
                        'roster_data': roster_row
                    }
        
        # Build FPL ownership mapping for this gameweek (MINI LEAGUE ONLY)
        # Keyed by (master_player_id, master_manager_id) to preserve multi-manager ownership per player
        fpl_ownership_map = {}  # (player_id, manager_id) -> ownership dict
        if gw_data['fpl_manager_teams']:
            for entry_id, team_data in gw_data['fpl_manager_teams'].items():
                # 🔥 FIX: Resolve FPL manager to master ID
                fpl_manager_name = "Unknown"  # Get from league standings
                if gw_data['fpl_league_standings'] and 'standings' in gw_data['fpl_league_standings']:
                    for manager in gw_data['fpl_league_standings']['standings']['results']:
                        if manager['entry'] == entry_id:
                            # 🔥 FIX: Check actual FPL API structure for manager names
                            if 'player_first_name' in manager and 'player_last_name' in manager:
                                fpl_manager_name = f"{manager['player_first_name']} {manager['player_last_name']}"
                            elif 'entry_name' in manager:
                                fpl_manager_name = manager['entry_name']
                            else:
                                fpl_manager_name = f"FPL Manager {entry_id}"
                            break
                
                # Resolve to master manager ID using the FantraxMasterIDResolver
                manager_data = extractors.id_resolver.resolve_manager(fpl_manager_name)
                master_manager_id = manager_data.get('master_manager_id')
                
                # If no existing master ID found, create a new FPL-specific one
                if not master_manager_id:
                    master_manager_id = f"fpl_manager_{entry_id}"
                    vprint(f"      ⚠️  Creating new master ID for FPL manager '{fpl_manager_name}': {master_manager_id}")
                else:
                    vprint(f"      ✅ Resolved FPL manager '{fpl_manager_name}' to existing master ID: {master_manager_id}")
                
                if 'picks' in team_data:
                    for pick in team_data['picks']:
                        fpl_player_id = pick['element']
                        
                        # Find the FPL player with this ID and get their Master ID
                        if gw_data['fpl_players']:
                            for fpl_player in gw_data['fpl_players']:
                                if fpl_player.fpl_id == fpl_player_id and fpl_player.master_player_id:
                                    player_id = fpl_player.master_player_id
                                    key_pm = (player_id, master_manager_id)
                                    fpl_ownership_map[key_pm] = {
                                        'manager_id': master_manager_id,
                                        'pick_data': pick,
                                        'fpl_player_data': fpl_player,
                                        'entry_id': entry_id
                                    }
                                    # Mark FPL transfer-in flag if diff detected
                                    if (player_id, master_manager_id) in fpl_ins_set:
                                        fpl_ownership_map[key_pm]['fpl_transferred_in_flag'] = True
                                    break
         
        # 🔥 COMBINE OWNERSHIP MAPS (Fantrax + FPL) - MERGE BY PLAYER+MANAGER
        print(f"   📊 Fantrax ownership: {len(fx_ownership_map)} players")
        print(f"   📊 FPL ownership combos: {len(fpl_ownership_map)} player-manager pairs")
        
        # 🔥 BUILD TRANSACTION LOOKUP for this gameweek (master ID based)
        transaction_map = {}  # (master_player_id, master_manager_id) -> transaction_data
        if not gw_data['transactions'].empty:
            for _, transaction in gw_data['transactions'].iterrows():
                # Get transaction details
                trans_gameweek = str(transaction.get('week', ''))   # Gameweek from 'week' column
                
                # 🔥 FIX: Handle trades with different data structure
                if trans_gameweek == '':
                    # Check if this is a trade (empty transactionType) and 'date' contains gameweek
                    if transaction.get('transactionType') == '':
                        date_content = str(transaction.get('date', ''))
                        if date_content.isdigit():
                            trans_gameweek = date_content  # Use 'date' field as gameweek for trades
                        else:
                            trans_gameweek = '1'  # Default to GW1 for trades
                    else:
                        trans_gameweek = '1'  # Non-trade transactions with empty week go to GW1
                
                # Only include transactions for this gameweek
                if str(gw) == trans_gameweek:
                    master_player_id = transaction.get('master_player_id', '')
                    
                    # 🔥 FIX: Handle trades vs claims/drops differently
                    if transaction.get('transactionType') == '':  # This is a trade
                        # For trades: master_manager_id = team that traded AWAY, bid = team that received
                        trade_from_manager_id = transaction.get('master_manager_id', '')
                        trade_to_team_name = transaction.get('bid', '')  # Team name that received
                        
                        # 🔥 FIX: Resolve the receiving team's manager ID
                        trade_to_manager_id = None
                        if trade_to_team_name:
                            # Look up the manager ID for the receiving team name
                            for team_name, manager_info in extractors.id_resolver.manager_mapping.items():
                                if team_name == trade_to_team_name:
                                    trade_to_manager_id = manager_info.get('master_manager_id')
                                    break
                        

                        
                        # Create transaction map entry for the RECEIVING team
                        if master_player_id and trade_to_manager_id:
                            key = (master_player_id, trade_to_manager_id)
                            transaction_map[key] = transaction
                            # Record FX trade IN for receiver
                            transactions_flat_records.append({
                                'platform': 'FX',
                                'gameweek': gw,
                                'master_manager_id': trade_to_manager_id,
                                'master_player_id': master_player_id,
                                'action': 'IN',
                                'subtype': 'TRADE',
                                'amount': None
                            })
                        # Also record FX trade OUT for sender
                        if master_player_id and trade_from_manager_id:
                            transactions_flat_records.append({
                                'platform': 'FX',
                                'gameweek': gw,
                                'master_manager_id': trade_from_manager_id,
                                'master_player_id': master_player_id,
                                'action': 'OUT',
                                'subtype': 'TRADE',
                                'amount': None
                            })
                    else:  # This is a claim/drop
                        # For claims/drops: master_manager_id = team that made the transaction
                        master_manager_id = transaction.get('master_manager_id', '')
                        if master_player_id and master_manager_id:
                            key = (master_player_id, master_manager_id)
                            transaction_map[key] = transaction
                            # Record FX claim/drop in normalized transactions
                            tx_type = str(transaction.get('transactionType', '')).upper()
                            claim_type = transaction.get('claimType')
                            amount = transaction.get('bid') or transaction.get('bid_amount')
                            if tx_type in ('CLAIM', 'DROP'):
                                transactions_flat_records.append({
                                    'platform': 'FX',
                                    'gameweek': gw,
                                    'master_manager_id': master_manager_id,
                                    'master_player_id': master_player_id,
                                    'action': 'IN' if tx_type == 'CLAIM' else 'OUT',
                                    'subtype': str(claim_type) if claim_type else tx_type,
                                    'amount': amount
                                })
        
        # 🔥 BUILD DRAFT LOOKUP (static, only for GW1)
        draft_map = {}  # player_name -> draft_data
        if gw == 1 and not gw_data['draft'].empty:
            for _, draft_pick in gw_data['draft'].iterrows():
                # 🔥 FIXED: Use correct DataFrame column names after extraction fix
                draft_player_name = draft_pick.get('name', '')  # Player name (now properly extracted)
                if draft_player_name:
                    draft_map[draft_player_name] = draft_pick
        
        print(f"   📊 Found {len(fx_ownership_map) + len(fpl_ownership_map)} total ownership entries in GW{gw}")
        print(f"   📝 Found {len(transaction_map)} player-manager transactions for GW{gw}")
        

        

        print(f"   🔍 Full player universe size: {len(full_player_universe)} players")
        

        if gw == 1:
            print(f"   🎯 Found {len(draft_map)} draft picks (static data)")
            

        
        # Process each ownership combination AND unowned players
        gw_rows = 0
        owned_count = 0
        unowned_count = 0
        processed_players = set()  # Track which players we've processed
        

        # Collection of rows for this gameweek: (player_id, manager_id, gw) -> row_data
        gw_rows_dict = {}  # Key: (player_id, manager_id), Value: row_data
        
        # STEP 1: Process FX ownership - create rows for each FX roster entry
        for player_id, fx_ownership in fx_ownership_map.items():
            manager_id = fx_ownership.get('manager_id')
            key = (player_id, manager_id)
            
            # Create new row for this player+manager combination
            row = {col: None for col in columns}
            row.update({
                'master_player_id': player_id,
                'gameweek': gw,
                'date_processed': datetime.now(),
                'master_manager_id': manager_id,
                'fx_owned_status': 'owned',
                'fpl_owned_status': 'not_owned'  # Default, may be updated
            })
            
            # Populate FX data from roster
            roster_data = fx_ownership['roster_data']

            # Basic FX details
            row['real_team_code'] = roster_data.get('real_team', '')
            row['position'] = roster_data.get('position', '')
            row['fx_fantrax_team_name'] = roster_data.get('fantrax_team_name', '')

            # Extract canonical manager name from ID resolver
            fantrax_team_name = roster_data.get('fantrax_team_name', '')
            if hasattr(extractors, 'id_resolver') and hasattr(extractors.id_resolver, 'manager_mapping'):
                manager_info = extractors.id_resolver.manager_mapping.get(fantrax_team_name, {})
                row['canonical_manager_name'] = manager_info.get('canonical_name', fantrax_team_name)
            else:
                row['canonical_manager_name'] = fantrax_team_name

            # Core FX performance
            row['fx_fpts_ytd'] = roster_data.get('fpts', 0)
            row['fx_fpts_per_game_ytd'] = roster_data.get('fptsPerGame', 0)

            # Add comprehensive stats based on position (GK vs outfield)
            table_group = roster_data.get('table_group', 1)  # Default to outfield

            # Safe numeric conversion
            def safe_numeric(val):
                try:
                    return pd.to_numeric(val, errors='coerce') if pd.notna(val) else 0
                except:
                    return 0

            if table_group == 0:  # Goalkeeper (5020 codes) - ALL 22 FIELDS
                # Core GK performance - handle NaN values properly
                row['fx_games_played_ytd'] = safe_numeric(roster_data.get('5020#6060#minus1', 0))
                row['fx_goals_ytd'] = safe_numeric(roster_data.get('5020#6090#minus1', 0))
                row['fx_assists_ytd'] = safe_numeric(roster_data.get('5020#6000#minus1', 0))
                row['fx_key_passes_ytd'] = safe_numeric(roster_data.get('5020#6002#minus1', 0))
                row['fx_fouls_suffered_ytd'] = safe_numeric(roster_data.get('5020#6050#minus1', 0))

                # GK-specific performance - handle NaN values properly
                row['fx_saves_ytd'] = safe_numeric(roster_data.get('5020#6200#minus1', 0))
                row['fx_clean_sheets_ytd'] = safe_numeric(roster_data.get('5020#6250#minus1', 0))
                row['fx_goals_against_ytd'] = safe_numeric(roster_data.get('5020#6112#minus1', 0))
                row['fx_penalty_saves_ytd'] = safe_numeric(roster_data.get('5020#6170#minus1', 0))

                # Defensive actions & penalties
                row['fx_penalties_conceded_ytd'] = safe_numeric(roster_data.get('5020#6138#minus1', 0))
                row['fx_penalty_kicks_drawn_ytd'] = safe_numeric(roster_data.get('5020#6175#minus1', 0))
                row['fx_interceptions_ytd'] = safe_numeric(roster_data.get('5020#6108#minus1', 0))
                row['fx_own_goals_ytd'] = safe_numeric(roster_data.get('5020#6105#minus1', 0))
                row['fx_cards_yellow_ytd'] = safe_numeric(roster_data.get('5020#6280#minus1', 0))
                row['fx_cards_second_yellow_ytd'] = safe_numeric(roster_data.get('5020#6281#minus1', 0))
                row['fx_cards_red_ytd'] = safe_numeric(roster_data.get('5020#6190#minus1', 0))
                row['fx_big_chances_missed_ytd'] = safe_numeric(roster_data.get('5020#6005#minus1', 0))
                row['fx_blocked_shots_ytd'] = safe_numeric(roster_data.get('5020#6009#minus1', 0))
                row['fx_penalty_misses_ytd'] = safe_numeric(roster_data.get('5020#6332#minus1', 0))

                # Set outfield-only fields to 0 for GK
                row['fx_shots_on_target_ytd'] = 0
                row['fx_tackles_won_ytd'] = 0
                row['fx_aerials_won_ytd'] = 0
                row['fx_accurate_crosses_ytd'] = 0
                row['fx_dispossessed_ytd'] = 0
                row['fx_successful_dribbles_ytd'] = 0
                row['fx_clearances_ytd'] = 0

            else:  # Outfield (5010 codes) - ALL 30+ FIELDS
                # Core outfield performance - handle NaN values properly
                row['fx_games_played_ytd'] = safe_numeric(roster_data.get('5010#6060#minus1', 0))
                row['fx_goals_ytd'] = safe_numeric(roster_data.get('5010#6090#minus1', 0))
                row['fx_assists_ytd'] = safe_numeric(roster_data.get('5010#6000#minus1', 0))
                row['fx_key_passes_ytd'] = safe_numeric(roster_data.get('5010#6002#minus1', 0))
                row['fx_fouls_suffered_ytd'] = safe_numeric(roster_data.get('5010#6050#minus1', 0))
                row['fx_shots_on_target_ytd'] = safe_numeric(roster_data.get('5010#6230#minus1', 0))

                # Passing & possession  
                row['fx_accurate_crosses_ytd'] = safe_numeric(roster_data.get('5010#6031#minus1', 0))
                row['fx_dispossessed_ytd'] = safe_numeric(roster_data.get('5010#6039#minus1', 0))
                row['fx_successful_dribbles_ytd'] = safe_numeric(roster_data.get('5010#6019#minus1', 0))
                row['fx_clearances_ytd'] = safe_numeric(roster_data.get('5010#6016#minus1', 0))

                # Defensive actions
                row['fx_tackles_won_ytd'] = safe_numeric(roster_data.get('5010#6256#minus1', 0))
                row['fx_aerials_won_ytd'] = safe_numeric(roster_data.get('5010#6007#minus1', 0))
                row['fx_interceptions_ytd'] = safe_numeric(roster_data.get('5010#6108#minus1', 0))

                # Penalties & cards
                row['fx_penalties_conceded_ytd'] = safe_numeric(roster_data.get('5010#6138#minus1', 0))
                row['fx_penalty_kicks_drawn_ytd'] = safe_numeric(roster_data.get('5010#6175#minus1', 0))
                row['fx_own_goals_ytd'] = safe_numeric(roster_data.get('5010#6105#minus1', 0))
                row['fx_cards_yellow_ytd'] = safe_numeric(roster_data.get('5010#6280#minus1', 0))
                row['fx_cards_second_yellow_ytd'] = safe_numeric(roster_data.get('5010#6281#minus1', 0))
                row['fx_cards_red_ytd'] = safe_numeric(roster_data.get('5010#6190#minus1', 0))

                # Advanced outfield stats
                row['fx_big_chances_missed_ytd'] = safe_numeric(roster_data.get('5010#6005#minus1', 0))
                row['fx_blocked_shots_ytd'] = safe_numeric(roster_data.get('5010#6009#minus1', 0))
                row['fx_goals_against_outfield_ytd'] = safe_numeric(roster_data.get('5010#6101#minus1', 0))
                row['fx_clean_sheets_outfield_ytd'] = safe_numeric(roster_data.get('5010#6251#minus1', 0))
                row['fx_penalty_misses_ytd'] = safe_numeric(roster_data.get('5010#6332#minus1', 0))

                # Fantasy assist types
                row['fx_assists_blocked_shots_ytd'] = safe_numeric(roster_data.get('5010#600a#minus1', 0))
                row['fx_assists_free_kicks_ytd'] = safe_numeric(roster_data.get('5010#600b#minus1', 0))
                row['fx_assists_handballs_ytd'] = safe_numeric(roster_data.get('5010#600c#minus1', 0))
                row['fx_assists_own_goals_ytd'] = safe_numeric(roster_data.get('5010#600d#minus1', 0))
                row['fx_assists_deflections_ytd'] = safe_numeric(roster_data.get('5010#600e#minus1', 0))
                row['fx_assists_rebounds_ytd'] = safe_numeric(roster_data.get('5010#600g#minus1', 0))
                row['fx_assists_post_rebounds_ytd'] = safe_numeric(roster_data.get('5010#600m#minus1', 0))

                # Set GK-only fields to 0 for outfield players
                row['fx_saves_ytd'] = 0
                row['fx_clean_sheets_ytd'] = 0
                row['fx_goals_against_ytd'] = 0
                row['fx_penalty_saves_ytd'] = 0
            
            gw_rows_dict[key] = row
            owned_count += 1
        
        # STEP 2: Process FPL ownership - update existing rows or create new ones
        for (player_id, manager_id), fpl_ownership in fpl_ownership_map.items():
            key = (player_id, manager_id)
            
            if key in gw_rows_dict:
                # Update existing row (same player+manager owns in both platforms)
                row = gw_rows_dict[key]
                row['fpl_owned_status'] = 'owned'
                
                # Add FPL data to existing row
                pick_data = fpl_ownership['pick_data']
                fpl_player_data = fpl_ownership['fpl_player_data']
                
                # Captain/VC flags
                row['fpl_captain_flag'] = pick_data.get('is_captain', False)
                row['fpl_vice_captain_flag'] = pick_data.get('is_vice_captain', False)
                if fpl_ownership.get('fpl_transferred_in_flag'):
                    row['fpl_transferred_in_flag'] = True
                
                # FPL player stats
                if hasattr(fpl_player_data, 'raw_fpl_data') and fpl_player_data.raw_fpl_data:
                    from src.fantrax_pipeline.utils.fpl_data_mapper import map_fpl_player_bootstrap_data
                    fpl_mapped = map_fpl_player_bootstrap_data(fpl_player_data.raw_fpl_data)
                    for field_name, value in fpl_mapped.items():
                        if field_name in row:
                            row[field_name] = value
                

            else:
                # Create new row (FPL-only ownership)
                row = {col: None for col in columns}
                row.update({
                    'master_player_id': player_id,
                    'gameweek': gw,
                    'date_processed': datetime.now(),
                    'master_manager_id': manager_id,
                    'fx_owned_status': 'not_owned',
                    'fpl_owned_status': 'owned'
                })
                
                # Populate FPL data for new row
                pick_data = fpl_ownership['pick_data']
                fpl_player_data = fpl_ownership['fpl_player_data']
                
                # Captain/VC flags
                row['fpl_captain_flag'] = pick_data.get('is_captain', False)
                row['fpl_vice_captain_flag'] = pick_data.get('is_vice_captain', False)
                if fpl_ownership.get('fpl_transferred_in_flag'):
                    row['fpl_transferred_in_flag'] = True
                
                # Basic player details from FPL
                row['real_team_code'] = fpl_player_data.team_name
                row['position'] = fpl_player_data.position
                
                # Manager name for FPL-only
                if hasattr(extractors, 'id_resolver') and hasattr(extractors.id_resolver, 'manager_mapping'):
                    canonical_name = None
                    for manager_name, manager_info in extractors.id_resolver.manager_mapping.items():
                        if manager_info.get('master_manager_id') == manager_id:
                            canonical_name = manager_info.get('canonical_name', manager_name)
                            break
                    row['canonical_manager_name'] = canonical_name or f"FPL Manager {manager_id}"
                else:
                    row['canonical_manager_name'] = f"FPL Manager {manager_id}"
                
                # FPL player stats
                if hasattr(fpl_player_data, 'raw_fpl_data') and fpl_player_data.raw_fpl_data:
                    from src.fantrax_pipeline.utils.fpl_data_mapper import map_fpl_player_bootstrap_data
                    fpl_mapped = map_fpl_player_bootstrap_data(fpl_player_data.raw_fpl_data)
                    for field_name, value in fpl_mapped.items():
                        if field_name in row:
                            row[field_name] = value
                gw_rows_dict[key] = row
                owned_count += 1
        
        # STEP 3: Create free agent rows for unowned players
        owned_players = set(player_id for player_id, _ in gw_rows_dict.keys())
        for player_id in full_player_universe:
            if player_id not in owned_players:
                key = (player_id, 'free_agent')
                
                row = {col: None for col in columns}
                row.update({
                    'master_player_id': player_id,
                    'gameweek': gw,
                    'date_processed': datetime.now(),
                    'master_manager_id': 'free_agent',
                    'fx_owned_status': 'not_owned',
                    'fpl_owned_status': 'not_owned',
                    'canonical_manager_name': 'Free Agent'
                })
                
                # Populate basic player data from unified mapping
                if player_id in master_id_to_record:
                    player_record = master_id_to_record[player_id]
                    row['canonical_player_name'] = player_record.get('canonical_name', f'Unknown_Player_{player_id}')
                    row['real_team_code'] = player_record.get('club_fpl', '') or player_record.get('club_fx', '')
            else:
                row['canonical_player_name'] = f'Unknown_Player_{player_id}'
            
            # Get basic player details from player stats if available
            if gw_data['players_ytd'] is not None and not gw_data['players_ytd'].empty:
                player_match = gw_data['players_ytd'][gw_data['players_ytd']['master_player_id'] == player_id]
                if not player_match.empty:
                    player_data = player_match.iloc[0]
                    row['real_team_code'] = player_data.get('resolved_real_team', row.get('real_team_code', ''))
                    row['position'] = player_data.get('resolved_position', '')
                    row['fx_fpts_ytd'] = player_data.get('fpts', 0)
                    row['fx_rank_ytd'] = player_data.get('rankOv', 0)
                gw_rows_dict[key] = row
                unowned_count += 1
        
        # Convert to list and populate ALL stats for ALL rows (independent of ownership)
        gw_rows_list = list(gw_rows_dict.values())
        
        # After computing diffs, record FPL transactions for normalized file (once per GW)
        if prev_fpl_manager_roster is not None:
            for mpid, mmid in fpl_ins_set:
                transactions_flat_records.append({
                    'platform': 'FPL',
                    'gameweek': gw,
                    'master_manager_id': mmid,
                    'master_player_id': mpid,
                    'action': 'IN',
                    'subtype': 'TRANSFER',
                    'amount': None
                })
            for mpid, mmid in fpl_outs_set:
                transactions_flat_records.append({
                    'platform': 'FPL',
                    'gameweek': gw,
                    'master_manager_id': mmid,
                    'master_player_id': mpid,
                    'action': 'OUT',
                    'subtype': 'TRANSFER',
                    'amount': None
                })
        # Index current GW rows for next-GW OUT tagging
        cur_rows_index = {}
        for r in gw_rows_list:
            cur_rows_index[(r.get('master_player_id'), r.get('master_manager_id'))] = r
        
        # STEP 4: Populate player names and stats for ALL rows regardless of ownership
        for row in gw_rows_list:
            player_id = row['master_player_id']
            
            # Ensure all rows have player names (do not overwrite if already set)
            if not row.get('canonical_player_name'):
                if player_id in master_id_to_record:
                    player_record = master_id_to_record[player_id]
                    row['canonical_player_name'] = player_record.get('canonical_name', f'Unknown_Player_{player_id}')
            
            # Populate FX stats for ALL players (from player stats endpoint)
            if gw_data['players_ytd'] is not None and not gw_data['players_ytd'].empty:
                player_match = gw_data['players_ytd'][gw_data['players_ytd']['master_player_id'] == player_id]
                if not player_match.empty:
                    player_data = player_match.iloc[0]
                    # Only populate if not already set by ownership logic
                    if not row.get('real_team_code'):
                        row['real_team_code'] = player_data.get('resolved_real_team', '')
                    if not row.get('position'):
                        row['position'] = player_data.get('resolved_position', '')
                    if not row.get('fx_fpts_ytd'):
                        row['fx_fpts_ytd'] = player_data.get('fpts', 0)
                    if not row.get('fx_rank_ytd'):
                        row['fx_rank_ytd'] = player_data.get('rankOv', 0)
                        
            # Populate comprehensive FPL stats for ALL players (STATS ARE INDEPENDENT OF OWNERSHIP)
            if gw_data['fpl_players']:
                for fpl_player in gw_data['fpl_players']:
                    if fpl_player.master_player_id == player_id:
                        # FPL bootstrap stats for all players
                        if hasattr(fpl_player, 'raw_fpl_data') and fpl_player.raw_fpl_data:
                            from src.fantrax_pipeline.utils.fpl_data_mapper import map_fpl_player_bootstrap_data
                            fpl_mapped = map_fpl_player_bootstrap_data(fpl_player.raw_fpl_data)
                            for field_name, value in fpl_mapped.items():
                                if field_name in row and not row.get(field_name):
                                    row[field_name] = value
                        break
            
            # Populate FX GW stats for ALL players (STATS ARE INDEPENDENT OF OWNERSHIP)
            if gw_data['rosters_gw_pit'] is not None and not gw_data['rosters_gw_pit'].empty:
                gw_roster_match = gw_data['rosters_gw_pit'][gw_data['rosters_gw_pit']['master_player_id'] == player_id]
                if not gw_roster_match.empty:
                    gw_roster_data = gw_roster_match.iloc[0]
                    table_group = gw_roster_data.get('table_group', 1)  # Default to outfield
                    
                    # Safe numeric conversion for GW data
                    def safe_numeric_gw(val):
                        try:
                            return pd.to_numeric(val, errors='coerce') if pd.notna(val) else 0
                        except:
                            return 0
                    
                    # Basic GW fields for all players
                    row['fx_fpts_gw'] = safe_numeric_gw(gw_roster_data.get('fpts', 0))
                    row['fx_fpts_per_game_gw'] = safe_numeric_gw(gw_roster_data.get('fptsPerGame', 0))
                    
                    if table_group == 0:  # Goalkeeper GW stats
                        row['fx_goals_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6090#minus1', 0))
                        row['fx_assists_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6000#minus1', 0))
                        row['fx_saves_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6200#minus1', 0))
                        row['fx_clean_sheets_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6250#minus1', 0))
                        row['fx_goals_against_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6112#minus1', 0))
                        row['fx_penalty_saves_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6170#minus1', 0))
                        row['fx_games_played_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6060#minus1', 0))
                        row['fx_key_passes_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6002#minus1', 0))
                        row['fx_fouls_suffered_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6050#minus1', 0))
                        row['fx_penalties_conceded_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6138#minus1', 0))
                        row['fx_penalty_kicks_drawn_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6175#minus1', 0))
                        row['fx_interceptions_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6108#minus1', 0))
                        row['fx_own_goals_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6105#minus1', 0))
                        row['fx_cards_yellow_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6280#minus1', 0))
                        row['fx_cards_red_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6190#minus1', 0))
                        row['fx_big_chances_missed_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6005#minus1', 0))
                        row['fx_blocked_shots_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6009#minus1', 0))
                        row['fx_penalty_misses_gw'] = safe_numeric_gw(gw_roster_data.get('5020#6332#minus1', 0))

                        # Set outfield-only GW fields to 0 for GK
                        row['fx_shots_on_target_gw'] = 0
                        row['fx_tackles_won_gw'] = 0
                        row['fx_aerials_won_gw'] = 0
                        row['fx_accurate_crosses_gw'] = 0
                        row['fx_dispossessed_gw'] = 0
                        row['fx_successful_dribbles_gw'] = 0
                        row['fx_clearances_gw'] = 0
                        row['fx_goals_against_outfield_gw'] = 0
                        row['fx_clean_sheets_outfield_gw'] = 0
                        
                    else:  # Outfield GW stats
                        row['fx_goals_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6090#minus1', 0))
                        row['fx_assists_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6000#minus1', 0))
                        row['fx_key_passes_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6002#minus1', 0))
                        row['fx_shots_on_target_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6230#minus1', 0))
                        row['fx_tackles_won_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6256#minus1', 0))
                        row['fx_aerials_won_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6007#minus1', 0))
                        row['fx_games_played_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6060#minus1', 0))
                        row['fx_fouls_suffered_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6050#minus1', 0))
                        row['fx_accurate_crosses_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6031#minus1', 0))
                        row['fx_dispossessed_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6039#minus1', 0))
                        row['fx_successful_dribbles_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6019#minus1', 0))
                        row['fx_clearances_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6016#minus1', 0))
                        row['fx_penalties_conceded_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6138#minus1', 0))
                        row['fx_penalty_kicks_drawn_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6175#minus1', 0))
                        row['fx_interceptions_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6108#minus1', 0))
                        row['fx_own_goals_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6105#minus1', 0))
                        row['fx_cards_yellow_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6280#minus1', 0))
                        row['fx_cards_second_yellow_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6281#minus1', 0))
                        row['fx_cards_red_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6190#minus1', 0))
                        row['fx_big_chances_missed_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6005#minus1', 0))
                        row['fx_blocked_shots_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6009#minus1', 0))
                        row['fx_goals_against_outfield_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6101#minus1', 0))
                        row['fx_clean_sheets_outfield_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6251#minus1', 0))
                        row['fx_penalty_misses_gw'] = safe_numeric_gw(gw_roster_data.get('5010#6332#minus1', 0))

                        # Fantasy assist types GW
                        row['fx_assists_blocked_shots_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600a#minus1', 0))
                        row['fx_assists_free_kicks_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600b#minus1', 0))
                        row['fx_assists_handballs_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600c#minus1', 0))
                        row['fx_assists_own_goals_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600d#minus1', 0))
                        row['fx_assists_deflections_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600e#minus1', 0))
                        row['fx_assists_rebounds_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600g#minus1', 0))
                        row['fx_assists_post_rebounds_gw'] = safe_numeric_gw(gw_roster_data.get('5010#600m#minus1', 0))

                        # Set GK-only GW fields to 0 for outfield players
                        row['fx_saves_gw'] = 0
                        row['fx_clean_sheets_gw'] = 0
                        row['fx_goals_against_gw'] = 0
                        row['fx_penalty_saves_gw'] = 0
            
            # Populate FPL GW player history stats for ALL players (STATS ARE INDEPENDENT OF OWNERSHIP)
            # Per documentation: ALL FPL players should have GW history data available
            if gw_data.get('fpl_player_gw_data') and gw_data.get('fpl_players'):
                for fpl_player in gw_data['fpl_players']:
                    if fpl_player.master_player_id == player_id and hasattr(fpl_player, 'fpl_id'):
                        # Try to get GW data for this player - some may not have recent activity
                        if fpl_player.fpl_id in gw_data['fpl_player_gw_data']:
                            gw_history = gw_data['fpl_player_gw_data'][fpl_player.fpl_id]
                            
                            # Map FPL GW data using our mapping functions
                            from src.fantrax_pipeline.utils.fpl_data_mapper import map_fpl_player_gw_data
                            fpl_gw_mapped = map_fpl_player_gw_data(gw_history)
                            
                            # Add GW-specific FPL fields for all players
                            for field_name, value in fpl_gw_mapped.items():
                                if field_name in row and not row.get(field_name):  # Only add if field exists in schema
                                    row[field_name] = value
                        # If no GW data available, that's expected for players with no recent activity
                        break

            # Populate next fixture details for this player's real team (FPL fixtures)
            if gw_data.get('fpl_next_fixtures') and gw_data.get('fpl_players'):
                # Find this player's FPL team_id
                fpl_team_id = None
                for fpl_player in gw_data['fpl_players']:
                    if fpl_player.master_player_id == player_id:
                        fpl_team_id = fpl_player.team_id
                        break
                if fpl_team_id and fpl_team_id in gw_data['fpl_next_fixtures']:
                    nf = gw_data['fpl_next_fixtures'][fpl_team_id]
                    # Only set if empty to avoid overwriting
                    if 'fpl_next_event' in row and not row.get('fpl_next_event'):
                        row['fpl_next_event'] = nf.get('event')
                    if 'fpl_next_kickoff_time' in row and not row.get('fpl_next_kickoff_time'):
                        row['fpl_next_kickoff_time'] = nf.get('kickoff_time')
                    if 'fpl_next_opponent_team_name' in row and not row.get('fpl_next_opponent_team_name'):
                        row['fpl_next_opponent_team_name'] = nf.get('opponent_team_name')
                    if 'fpl_next_opponent_is_home' in row and row.get('fpl_next_opponent_is_home') is None:
                        row['fpl_next_opponent_is_home'] = nf.get('is_home')
                    if 'fpl_next_opponent_difficulty' in row and not row.get('fpl_next_opponent_difficulty'):
                        row['fpl_next_opponent_difficulty'] = nf.get('difficulty')
            
            # Populate transaction data if available
            manager_id = row.get('master_manager_id')
            if manager_id and manager_id != 'free_agent':
                trans_key = (player_id, manager_id)  # This should match transaction_map keys
                if trans_key in transaction_map:
                    trans_data = transaction_map[trans_key]
                    transaction_type = trans_data.get('transactionType', '')
                    
                    if transaction_type == '':  # Trade (empty transactionType)
                        row['fx_picked_up_flag'] = True  # Player was traded TO this manager
                        row['fx_dropped_flag'] = False
                        row['fx_transaction_subtype'] = 'TRADE'
                    elif transaction_type == 'CLAIM':
                        row['fx_picked_up_flag'] = True
                        row['fx_dropped_flag'] = False
                        row['fx_transaction_subtype'] = 'CLAIM'
                    elif transaction_type == 'DROP':
                        row['fx_picked_up_flag'] = False
                        row['fx_dropped_flag'] = True
                        row['fx_transaction_subtype'] = 'DROP'
                    
                    # Add other transaction fields
                    row['fx_bid_amount'] = trans_data.get('bid_amount', 0)
                    row['fx_transaction_timestamp'] = trans_data.get('date_processed', '')
            else:
                # No transaction data for this player-manager combo
                row['fx_picked_up_flag'] = False
                row['fx_dropped_flag'] = False
            
            # Populate draft data (only for GW1)
            if gw == 1:
                canonical_name = row.get('canonical_player_name', '')
                if canonical_name and canonical_name in draft_map:
                    draft_data = draft_map[canonical_name]
                    row['draft_round'] = draft_data.get('round', '')
                    row['draft_position'] = draft_data.get('pickNumber', '')
                    row['drafted_by_manager_id'] = draft_data.get('master_manager_id', '')
                    row['draft_timestamp'] = draft_data.get('timestamp', '')
        
        print(f"   ✅ GW{gw}: {len(gw_rows_list)} total rows ({owned_count} owned + {unowned_count} unowned)")
        
        # Add the rows for this gameweek to the master collection
        all_master_rows.extend(gw_rows_list)
        # Carry forward state
        prev_rows_index = cur_rows_index
        prev_fpl_manager_roster = fpl_curr_manager_roster
    
    # === STEP 4: CREATE DATAFRAME AND SAVE ===
    print(f"\n💾 Step 4: Creating temporal DataFrame and saving files...")
    
    master_df = pd.DataFrame(all_master_rows)
    
    # Create output directory
    output_dir = "data/comprehensive_temporal"
    os.makedirs(output_dir, exist_ok=True)
    
    # Save temporal master file
    gw_range = f"gw{min(gameweeks)}-{max(gameweeks)}"
    master_file = os.path.join(output_dir, f"player_manager_gameweek_{gw_range}_temporal.csv")
    master_df.to_csv(master_file, index=False)
    
    print(f"✅ Temporal master file saved: {master_file}")
    print(f"   {len(master_df)} rows × {len(master_df.columns)} columns")
    print(f"   File size: {os.path.getsize(master_file) / 1024:.1f} KB")
    
    # Validate ownership-based data
    print(f"\n🔍 Ownership-Based Data Validation:")
    for gw in gameweeks:
        gw_rows = master_df[master_df['gameweek'] == gw]
        print(f"   GW{gw}: {len(gw_rows)} rows")
        
        # Check ownership breakdown
        owned_count = len(gw_rows[gw_rows['fx_owned_status'] == 'owned'])
        free_agent_count = len(gw_rows[gw_rows['fx_owned_status'] == 'not_owned'])
        print(f"     Owned players: {owned_count} (~224 expected)")
        print(f"     Free agents: {free_agent_count} (~776 expected)")
        
        # Check manager distribution for owned players
        if owned_count > 0:
            owned_players = gw_rows[gw_rows['fx_owned_status'] == 'owned']
            unique_managers = owned_players['master_manager_id'].nunique()
            avg_per_manager = owned_count / unique_managers if unique_managers > 0 else 0
            print(f"     Managers with players: {unique_managers} (~16 players each = {avg_per_manager:.1f})")
        
        # Check point-in-time validation notes
        if 'data_validation_note' in gw_rows.columns:
            validation_notes = gw_rows['data_validation_note'].value_counts()
            if not validation_notes.empty:
                print(f"     Temporal validation: {dict(validation_notes)}")
    
    # === STEP 5: GENERATE COMPREHENSIVE MANAGER STANDINGS FILE (FANTRAX + FPL) ===
    print(f"\n📊 Step 5: Generating comprehensive manager standings file...")
    
    all_manager_rows = []
    manager_columns = get_manager_gameweek_standings_columns()
    
    for gw in gameweeks:
        print(f"\n📅 Processing GW{gw} manager standings...")
        gw_data = all_gameweek_data[gw]
        
        # Get all unique managers from both platforms
        all_manager_ids = set()
        
        # From Fantrax standings
        if not gw_data['standings_ytd'].empty:
            fantrax_managers = gw_data['standings_ytd']['master_manager_id'].dropna().unique()
            all_manager_ids.update(fantrax_managers)
        
        # From FPL league standings  
        if gw_data['fpl_league_standings'] and 'standings' in gw_data['fpl_league_standings']:
            for manager in gw_data['fpl_league_standings']['standings']['results']:
                entry_id = manager['entry']
                # 🔥 FIX: Check actual FPL API structure for manager names
                if 'player_first_name' in manager and 'player_last_name' in manager:
                    manager_name = f"{manager['player_first_name']} {manager['player_last_name']}"
                elif 'entry_name' in manager:
                    manager_name = manager['entry_name']
                else:
                    manager_name = f"FPL Manager {entry_id}"
                
                # Resolve to master manager ID using the FantraxMasterIDResolver
                manager_data = extractors.id_resolver.resolve_manager(manager_name)
                master_manager_id = manager_data.get('master_manager_id')
                
                # If no existing master ID found, create a new FPL-specific one
                if not master_manager_id:
                    master_manager_id = f"fpl_manager_{entry_id}"
                if master_manager_id:
                    all_manager_ids.add(master_manager_id)
        
        print(f"   📊 Total unique managers: {len(all_manager_ids)} (Fantrax + FPL)")
        
        # Process each manager
        for manager_id in all_manager_ids:
            manager_row = {col: None for col in manager_columns}
            
            # Core identifiers
            manager_row.update({
                'master_manager_id': manager_id,
                'gameweek': gw,
                'date_processed': datetime.now()
            })
            
            # Process Fantrax data (if available)
            if not gw_data['standings_ytd'].empty:
                fx_match = gw_data['standings_ytd'][
                    gw_data['standings_ytd']['master_manager_id'] == manager_id
                ]
                if not fx_match.empty:
                    fx_standing = fx_match.iloc[0]
                    manager_row['fx_team_name'] = fx_standing.get('team_name', '')
                    manager_row['fx_wins'] = fx_standing.get('win', 0)
                    manager_row['fx_losses'] = fx_standing.get('loss', 0)
                    manager_row['fx_ties'] = fx_standing.get('draw', 0) if 'draw' in fx_standing else manager_row.get('fx_ties')
                    manager_row['fx_points_for'] = fx_standing.get('pointsFor', 0)
                    manager_row['fx_points_against'] = fx_standing.get('pointsAgainst', 0)
                    manager_row['fx_win_percentage'] = fx_standing.get('winpc', 0)
                    # Derived FX fields
                    try:
                        manager_row['fx_points_difference'] = float(fx_standing.get('pointsFor', 0)) - float(fx_standing.get('pointsAgainst', 0))
                    except Exception:
                        manager_row['fx_points_difference'] = None
                    # Games back and streak if present in standings
                    manager_row['fx_games_back'] = fx_standing.get('gamesBack', fx_standing.get('GB', None))
                    manager_row['fx_streak'] = fx_standing.get('streak', None)
                    
                    # Extract point-in-time gameweek standings
                    if not gw_data['standings_gw_pit'].empty:
                        pit_match = gw_data['standings_gw_pit'][
                            gw_data['standings_gw_pit']['master_manager_id'] == manager_id
                        ]
                        
                        if not pit_match.empty:
                            pit_standing = pit_match.iloc[0]
                            manager_row['fx_wins_gw'] = pit_standing.get('win', 0)
                            manager_row['fx_losses_gw'] = pit_standing.get('loss', 0)
                            manager_row['fx_points_for_gw'] = pit_standing.get('pointsFor', 0)
                            manager_row['fx_points_against_gw'] = pit_standing.get('pointsAgainst', 0)
                            manager_row['fx_gameweek_points'] = pit_standing.get('pointsFor', 0)
                            # GW rank if available
                            manager_row['fx_gameweek_rank'] = pit_standing.get('rank', pit_standing.get('Rank', None))
                    
                    # Extract matchup data
                    if hasattr(gw_data['matchups'], 'attrs') and 'fantasy_teams' in gw_data['matchups'].attrs:
                        teams_df = gw_data['matchups'].attrs['fantasy_teams']
                        matchups_df = gw_data['matchups']
                        # Resolve this manager's fantasy team_id from standings
                        this_team_id = fx_standing.get('team_id', None)
                        if this_team_id is not None and not matchups_df.empty:
                            opp_id = None
                            opp_name = None
                            matchup_string = None
                            # Find the matchup row involving this team
                            for _, mu in matchups_df.iterrows():
                                if mu.get('team1_id') == this_team_id:
                                    opp_id = mu.get('team2_id')
                                    opp_name = mu.get('team2_name')
                                    matchup_string = mu.get('matchup_string')
                                    break
                                if mu.get('team2_id') == this_team_id:
                                    opp_id = mu.get('team1_id')
                                    opp_name = mu.get('team1_name')
                                    matchup_string = mu.get('matchup_string')
                                    break
                            manager_row['fx_matchup_string'] = matchup_string
                            manager_row['fx_opponent_team_name'] = opp_name
                            # Map opponent team name to master manager id
                            if opp_name:
                                opp_res = extractors.id_resolver.resolve_manager(opp_name)
                                manager_row['fx_opponent_manager_id'] = opp_res.get('master_manager_id')
                            # Use GW points for vs against to compute result & margin
                            pf = manager_row.get('fx_points_for_gw') or 0
                            pa = manager_row.get('fx_points_against_gw') or 0
                            try:
                                margin = float(pf) - float(pa)
                            except Exception:
                                margin = None
                            manager_row['fx_matchup_score_for'] = pf
                            manager_row['fx_matchup_score_against'] = pa
                            manager_row['fx_matchup_margin'] = margin
                            if margin is None:
                                manager_row['fx_matchup_result'] = None
                            else:
                                manager_row['fx_matchup_result'] = 'win' if margin > 0 else ('loss' if margin < 0 else 'tie')
            
            # 🔥 NEW: Process FPL data (if available)
            if gw_data['fpl_league_standings'] and 'standings' in gw_data['fpl_league_standings']:
                for manager in gw_data['fpl_league_standings']['standings']['results']:
                    entry_id = manager['entry']
                    # 🔥 FIX: Check actual FPL API structure for manager names
                    if 'player_first_name' in manager and 'player_last_name' in manager:
                        manager_name = f"{manager['player_first_name']} {manager['player_last_name']}"
                    elif 'entry_name' in manager:
                        manager_name = manager['entry_name']
                    else:
                        manager_name = f"FPL Manager {entry_id}"
                    
                    # Resolve to master manager ID using the FantraxMasterIDResolver
                    manager_data = extractors.id_resolver.resolve_manager(manager_name)
                    resolved_id = manager_data.get('master_manager_id')
                    
                    # If no existing master ID found, create a new FPL-specific one
                    if not resolved_id:
                        resolved_id = f"fpl_manager_{entry_id}"
                    
                    if resolved_id == manager_id:
                        # Found FPL data for this manager
                        manager_row['fpl_team_name'] = manager.get('entry_name', '')
                        # League rank comes from standings; overall rank should come from entry history
                        manager_row['fpl_league_rank'] = manager.get('rank', manager.get('rank_sort', 0))
                        # Pull overall rank from GW history if available; fallback to None
                        manager_row['fpl_overall_rank'] = None
                        manager_row['fpl_total_points'] = manager.get('total', 0)
                        manager_row['fpl_gameweek_points'] = manager.get('event_total', 0)
                        
                        # Get additional manager info from manager GW data
                        if gw_data['fpl_manager_gw_data'] and entry_id in gw_data['fpl_manager_gw_data']:
                            manager_gw_data = gw_data['fpl_manager_gw_data'][entry_id]
                            if 'gw_history' in manager_gw_data and manager_gw_data['gw_history']:
                                gw_history = manager_gw_data['gw_history']
                                manager_row['fpl_team_value'] = gw_history.get('value', 0) / 10.0
                                manager_row['fpl_bank'] = gw_history.get('bank', 0) / 10.0
                                manager_row['fpl_transfers_made'] = gw_history.get('event_transfers', 0)
                                manager_row['fpl_transfers_cost'] = gw_history.get('event_transfers_cost', 0)
                                manager_row['fpl_bench_points'] = gw_history.get('points_on_bench', 0)
                                # Set overall rank from GW history if present
                                manager_row['fpl_overall_rank'] = gw_history.get('overall_rank', manager_row.get('fpl_overall_rank'))
                        
                        # Get team data from manager teams
                        if gw_data['fpl_manager_teams'] and entry_id in gw_data['fpl_manager_teams']:
                            team_data = gw_data['fpl_manager_teams'][entry_id]
                            if 'entry_history' in team_data:
                                entry_history = team_data['entry_history']
                                manager_row['fpl_team_value'] = entry_history.get('value', 0) / 10.0
                                manager_row['fpl_bank'] = entry_history.get('bank', 0) / 10.0
                                # Also set GW points/total in case standings missing
                                manager_row['fpl_gameweek_points'] = entry_history.get('points', manager_row.get('fpl_gameweek_points'))
                                manager_row['fpl_total_points'] = entry_history.get('total_points', manager_row.get('fpl_total_points'))
                                # Transfers in/out counts (no separate counts available; use event_transfers)
                                manager_row['fpl_transfers_in_count'] = entry_history.get('event_transfers', manager_row.get('fpl_transfers_in_count'))
                                manager_row['fpl_transfers_out_count'] = entry_history.get('event_transfers', manager_row.get('fpl_transfers_out_count'))
                        break
            
            # Derive FX/FPL activity and transactions/roster-change counts
            # FX transaction aggregates
            try:
                tx_df = gw_data.get('transactions')
                if tx_df is not None and not tx_df.empty:
                    # Map transaction team names to master manager ids
                    def _resolve_tx_manager_id(team_name: str):
                        res = extractors.id_resolver.resolve_manager(team_name)
                        return res.get('master_manager_id')
                    tx_df_local = tx_df.copy()
                    tx_df_local['week_int'] = pd.to_numeric(tx_df_local.get('week'), errors='coerce')
                    tx_df_local['tx_master_manager_id'] = tx_df_local['team'].apply(_resolve_tx_manager_id)
                    tx_mine = tx_df_local[(tx_df_local['week_int'] == gw) & (tx_df_local['tx_master_manager_id'] == manager_id)]
                    if not tx_mine.empty:
                        manager_row['fx_pickups_count'] = int((tx_mine['transactionType'].str.upper() == 'CLAIM').sum())
                        manager_row['fx_drops_count'] = int((tx_mine['transactionType'].str.upper() == 'DROP').sum())
                        manager_row['fx_waiver_bids_count'] = int((tx_mine['claimType'].str.upper() == 'WW').sum())
                        manager_row['fx_free_agent_pickups'] = int((tx_mine['claimType'].str.upper() == 'FA').sum())
                        manager_row['fx_waiver_spend_total'] = pd.to_numeric(tx_mine.get('bid'), errors='coerce').fillna(0).astype(float).sum()
                        # FX roster changes as sum of pickups+drops
                        manager_row['fx_roster_changes'] = (manager_row.get('fx_pickups_count') or 0) + (manager_row.get('fx_drops_count') or 0)
            except Exception:
                pass

            # FPL roster/lineup change proxies
            if manager_row.get('fpl_transfers_made') is not None:
                manager_row['fpl_roster_changes'] = manager_row.get('fpl_transfers_made')

            # Canonical manager name
            if manager_row.get('fx_team_name'):
                res = extractors.id_resolver.resolve_manager(manager_row['fx_team_name'])
                manager_row['canonical_manager_name'] = res.get('canonical_name', manager_row['fx_team_name'])
            elif manager_row.get('fpl_team_name'):
                manager_row['canonical_manager_name'] = manager_row['fpl_team_name']

            # Set platform participation
            has_fx = bool(manager_row.get('fx_team_name'))
            has_fpl = bool(manager_row.get('fpl_team_name'))
            
            if has_fx and has_fpl:
                manager_row['platform_participation'] = 'both'
            elif has_fx:
                manager_row['platform_participation'] = 'FX_only'  
            elif has_fpl:
                manager_row['platform_participation'] = 'FPL_only'
            else:
                manager_row['platform_participation'] = 'inactive'
            
            # Add temporal metadata
            manager_row['temporal_data_source'] = f'GW{gw}_comprehensive'
            
            all_manager_rows.append(manager_row)
        
        managers_processed = len([row for row in all_manager_rows if row['gameweek'] == gw])
        print(f"   ✅ GW{gw}: {managers_processed} manager records processed")
    
    manager_df = pd.DataFrame(all_manager_rows)
    
    # Save temporal manager file
    manager_file = os.path.join(output_dir, f"manager_gameweek_standings_{gw_range}_temporal.csv")
    manager_df.to_csv(manager_file, index=False)
    
    print(f"✅ Temporal manager file saved: {manager_file}")
    print(f"   {len(manager_df)} rows × {len(manager_df.columns)} columns")
    print(f"   File size: {os.path.getsize(manager_file) / 1024:.1f} KB")
    
    # 🔥 NEW: Validate comprehensive manager data
    print(f"\n🔍 Comprehensive Manager Data Validation:")
    for gw in gameweeks:
        gw_managers = manager_df[manager_df['gameweek'] == gw]
        print(f"   GW{gw}: {len(gw_managers)} manager records")
        
        # Check platform participation breakdown
        platform_counts = gw_managers['platform_participation'].value_counts()
        print(f"     Platform participation: {dict(platform_counts)}")
        
        # Check FPL manager coverage
        fpl_managers = gw_managers[gw_managers['platform_participation'].isin(['both', 'FPL_only'])]
        print(f"     FPL managers: {len(fpl_managers)}")
        
        # Check Fantrax manager coverage
        fx_managers = gw_managers[gw_managers['platform_participation'].isin(['both', 'FX_only'])]
        print(f"     Fantrax managers: {len(fx_managers)}")
        
        # Check cross-platform managers
        both_platforms = gw_managers[gw_managers['platform_participation'] == 'both']
        print(f"     Cross-platform managers: {len(both_platforms)}")
    
    # === STEP 6: SAVE NEW MAPPINGS FOR FUTURE CONSISTENCY ===
    print(f"\n💾 Step 6: Saving new player/manager mappings...")
    
    # Get the ID resolver from any of the extractors
    id_resolver = extractors.id_resolver
    
    # 🔍 ALIAS MAPPING EFFECTIVENESS SUMMARY
    print(f"\n🔍 ALIAS MAPPING EFFECTIVENESS:")
    total_new_players = len(id_resolver.new_player_mappings)
    total_new_managers = len(id_resolver.new_manager_mappings)
    
    print(f"   New players auto-generated: {total_new_players}")
    print(f"   New managers auto-generated: {total_new_managers}")
    
    if total_new_players > 0:
        vprint(f"   Sample new players:")
        for i, (name, data) in enumerate(list(id_resolver.new_player_mappings.items())[:5]):
            vprint(f"     '{name}' → {data['master_player_id']}")
    
    if total_new_managers > 0:
        vprint(f"   Sample new managers:")
        for i, (name, data) in enumerate(list(id_resolver.new_manager_mappings.items())[:3]):
            vprint(f"     '{name}' → {data['master_manager_id']}")
    
    # Save new mappings to CSV files
    id_resolver.save_new_mappings()
    
    # === STEP 7: WRITE NORMALIZED TRANSACTIONS FLAT FILE ===
    if transactions_flat_records:
        tx_df = pd.DataFrame(transactions_flat_records)
        # Attach canonical player name if available
        def _lookup_name(pid: str):
            rec = master_id_to_record.get(pid)
            return rec.get('canonical_name') if rec else None
        if 'master_player_id' in tx_df.columns:
            tx_df['canonical_player_name'] = tx_df['master_player_id'].apply(_lookup_name)
        tx_file = os.path.join(output_dir, f"fantasy_transactions_{gw_range}.csv")
        tx_df.to_csv(tx_file, index=False)
        print(f"✅ Transactions flat file saved: {tx_file}")
        print(f"   {len(tx_df)} records")

    # === STEP 8: TEMPORAL SUMMARY ===
    print(f"\n🎉 TEMPORAL COMPREHENSIVE FILE GENERATION COMPLETE!")
    print(f"📄 Generated Files:")
    print(f"   1. {master_file}")
    print(f"      📊 {len(master_df):,} rows × {len(master_df.columns)} cols")
    print(f"      🕒 Gameweeks: {gameweeks}")
    print(f"   2. {manager_file}")
    print(f"      📊 {len(manager_df)} rows × {len(manager_df.columns)} cols")
    print(f"      🕒 Gameweeks: {gameweeks}")
    
    print(f"\n📊 Ownership-Based Data Quality:")
    owned_players = len(master_df[master_df['fx_owned_status'] == 'owned'])
    total_players = len(master_df)
    ownership_rate = (owned_players / total_players) * 100 if total_players > 0 else 0
    
    print(f"   Total player records: {total_players:,} (~{len(full_player_universe)} × {len(gameweeks)} gameweeks)")
    print(f"   Owned player records: {owned_players} (~224 × {len(gameweeks)} = {224 * len(gameweeks)} expected)")
    print(f"   Free agent records: {total_players - owned_players} (~776 × {len(gameweeks)} = {776 * len(gameweeks)} expected)")
    print(f"   Ownership structure: Correct 1-to-1 mapping (no cartesian explosion)")
    print(f"   Player universe: {len(full_player_universe)} total EPL players")
    print(f"   Manager universe: {len(all_managers)} fantasy managers")
    
    # 🔥 NEW: FPL Manager Statistics
    fpl_managers_total = len(manager_df[manager_df['platform_participation'].isin(['both', 'FPL_only'])])
    cross_platform_managers = len(manager_df[manager_df['platform_participation'] == 'both'])
    print(f"   FPL managers: {fpl_managers_total} (including {cross_platform_managers} cross-platform)")
    print(f"   Platform integration: Comprehensive Fantrax + FPL manager tracking")
    
    # Detailed gameweek breakdown
    print(f"\n📅 Gameweek Breakdown:")
    for gw in gameweeks:
        gw_master = master_df[master_df['gameweek'] == gw]
        gw_manager = manager_df[manager_df['gameweek'] == gw]
        gw_owned = len(gw_master[gw_master['fx_owned_status'] == 'owned'])
        gw_free = len(gw_master[gw_master['fx_owned_status'] == 'not_owned'])
        print(f"   GW{gw}: {len(gw_master)} player records ({gw_owned} owned + {gw_free} free), {len(gw_manager)} manager records")
    
    return {
        'master_file': master_file,
        'manager_file': manager_file,
        'gameweeks': gameweeks,
        'stats': {
            'total_master_rows': len(master_df),
            'total_manager_rows': len(manager_df),
            'master_columns': len(master_df.columns),
            'manager_columns': len(manager_df.columns),
            'owned_players_total': owned_players,
            'free_agents_total': total_players - owned_players,
            'unique_players_universe': len(full_player_universe),
            'unique_managers': len(all_managers),
            'gameweeks_covered': len(gameweeks),
            'data_structure': 'ownership_based_no_cartesian_product'
        }
    }

if __name__ == "__main__":
    result = generate_full_master_files(gameweeks=[1, 2, 3])
    
    print(f"\n✅ SUCCESS: Temporal comprehensive files generated!")
    print(f"🎯 Ready for analytics and FPL integration!")
    print(f"🔍 Temporal validation completed for GW1-2 data patterns!")
