#!/usr/bin/env python3
"""
Regenerate Clean Player Mapping

Uses the improved clean data ingestion pipeline to create high-quality 
player mappings with proper full name prioritization.
"""

import pandas as pd
from pathlib import Path
from src.fantrax_pipeline.api.fantrax_comprehensive_client import FantraxExtractors
from src.fantrax_pipeline.utils import normalize_player_name

def regenerate_clean_mapping():
    """Regenerate player mapping using clean data ingestion."""
    
    print("🔥 REGENERATING CLEAN PLAYER MAPPING")
    print("=" * 50)
    
    # Initialize extractors with clean ingestion pipeline
    extractors = FantraxExtractors()
    
    print("📥 Step 1: Extracting high-quality player data...")
    
    # Get comprehensive player data using multiple sources
    sources = {
        "all_players": extractors.get_all_players("YTD"),
        "team_rosters": extractors.get_all_team_rosters("YTD"),
        "draft_results": extractors.get_draft_results()
    }
    
    # Collect all unique players with their best names
    all_players = {}  # {normalized_name: player_data}
    
    for source_name, df in sources.items():
        if df.empty:
            print(f"   ⚠️  {source_name}: No data")
            continue
            
        print(f"   ✅ {source_name}: {len(df)} records")
        
        # Extract players from this source
        for _, row in df.iterrows():
            # Get the best available name
            canonical_name = row.get('canonical_name', '')
            player_name = row.get('player_name', '')
            name = row.get('name', '')
            
            # Prioritize full names
            best_name = canonical_name or player_name or name
            if not best_name or pd.isna(best_name):
                continue
                
            best_name = str(best_name).strip()
            if not best_name or len(best_name) < 2:
                continue
            
            # Normalize for deduplication
            normalized = normalize_player_name(best_name)
            if not normalized:
                continue
            
            # Store best version (prefer longer/more complete names)
            if normalized not in all_players or len(best_name) > len(all_players[normalized]['canonical_name']):
                all_players[normalized] = {
                    'canonical_name': best_name,
                    'position': row.get('position', ''),
                    'real_team_code': row.get('real_team', ''),
                    'source': source_name
                }
    
    print(f"\n📊 Collected {len(all_players)} unique players")
    
    # Generate comprehensive aliases
    print("🔧 Step 2: Generating comprehensive aliases...")
    
    mapping_data = []
    player_id_counter = 1
    
    for normalized_name, player_data in all_players.items():
        canonical_name = player_data['canonical_name']
        master_player_id = f"player_{player_id_counter:03d}"
        player_id_counter += 1
        
        # Generate all alias variations
        aliases = set()
        
        # 1. Canonical name (exact)
        aliases.add(canonical_name)
        
        # 2. Normalized version
        aliases.add(normalized_name)
        
        # 3. Lowercase version
        aliases.add(canonical_name.lower())
        
        # 4. Last name only (for short name matching)
        name_parts = canonical_name.split()
        if len(name_parts) >= 2:
            last_name = name_parts[-1]
            aliases.add(last_name)
            aliases.add(last_name.lower())
            aliases.add(normalize_player_name(last_name))
        
        # 5. First + Last (common format)
        if len(name_parts) >= 2:
            first_last = f"{name_parts[0]} {name_parts[-1]}"
            aliases.add(first_last)
            aliases.add(first_last.lower())
            aliases.add(normalize_player_name(first_last))
        
        # Create mapping record for each alias
        for alias in aliases:
            if alias and alias.strip():
                mapping_data.append({
                    'master_player_id': master_player_id,
                    'canonical_name': canonical_name,
                    'alias': alias.strip(),
                    'position': player_data['position'],
                    'real_team_code': player_data['real_team_code'],
                    'source': player_data['source']
                })
    
    # Create DataFrame and save
    print("💾 Step 3: Saving comprehensive mapping...")
    
    mapping_df = pd.DataFrame(mapping_data)
    
    # Create CSV in the expected format (alias as first column)
    output_df = pd.DataFrame()
    
    # Group by master_player_id to create one row per player
    for player_id in mapping_df['master_player_id'].unique():
        player_records = mapping_df[mapping_df['master_player_id'] == player_id]
        canonical_name = player_records['canonical_name'].iloc[0]
        position = player_records['position'].iloc[0]
        real_team_code = player_records['real_team_code'].iloc[0]
        
        # Get all aliases for this player
        aliases = player_records['alias'].tolist()
        
        # Create row with canonical name as primary and aliases in additional columns
        row_data = {
            'master_player_id': player_id,
            'canonical_name': canonical_name,
            'position': position,
            'real_team_code': real_team_code
        }
        
        # Add aliases as additional columns (up to 10)
        for i, alias in enumerate(aliases[:10]):
            row_data[f'alias_{i+1}'] = alias
        
        output_df = pd.concat([output_df, pd.DataFrame([row_data])], ignore_index=True)
    
    # Save to file
    output_path = Path("data/aliases/master_player_mapping_clean.csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_df.to_csv(output_path, index=False)
    
    print(f"✅ Saved clean mapping: {output_path}")
    print(f"   📊 {len(output_df)} players")
    print(f"   📊 {len(mapping_data)} total aliases")
    print(f"   📊 {len(mapping_data) / len(output_df):.1f} aliases per player")
    
    # Show sample
    print("\n🔍 Sample mappings:")
    for _, row in output_df.head(5).iterrows():
        aliases = [row[f'alias_{i}'] for i in range(1, 6) if pd.notna(row.get(f'alias_{i}'))]
        print(f"   {row['master_player_id']}: {row['canonical_name']} → {aliases}")
    
    print("\n🎉 CLEAN MAPPING REGENERATION COMPLETE!")
    print("   Ready to replace the old mapping file for better matching!")

if __name__ == "__main__":
    regenerate_clean_mapping()
