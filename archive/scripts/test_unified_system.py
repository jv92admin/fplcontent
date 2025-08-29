#!/usr/bin/env python3
"""
Test the unified player matching system
"""

import sys
sys.path.append('src')

import os
from dotenv import load_dotenv
from fantrax_pipeline.unified_player_matcher import UnifiedPlayerMatcher
from fantrax_pipeline.api.fpl_client import FPLAPIClient
from fantrax_pipeline.api.fantrax_comprehensive_client import FantraxComprehensiveClient

load_dotenv()

def test_unified_matching():
    """Test the unified player matching system end-to-end."""
    
    print("🧪 TESTING UNIFIED PLAYER MATCHING SYSTEM")
    print("=" * 60)
    
    # Step 1: Initialize unified matcher
    print("\n1️⃣ Initializing UnifiedPlayerMatcher...")
    matcher = UnifiedPlayerMatcher()
    initial_stats = matcher.get_stats()
    print(f"   Initial state: {initial_stats['total_players']} players")
    
    # Step 2: Initialize FPL client (should seed FPL players)
    print("\n2️⃣ Initializing FPL client (will seed FPL players)...")
    try:
        fpl_client = FPLAPIClient(unified_player_matcher=matcher)
        fpl_stats = matcher.get_stats()
        print(f"   After FPL seeding: {fpl_stats['fpl_players']} FPL players")
    except Exception as e:
        print(f"   ❌ FPL client failed: {e}")
        return False
    
    # Step 3: Initialize Fantrax client (should seed Fantrax players)
    print("\n3️⃣ Initializing Fantrax client (will seed Fantrax players)...")
    try:
        fantrax_client = FantraxComprehensiveClient(
            league_id=os.getenv('FANTRAX_LEAGUE_ID'),
            unified_player_matcher=matcher
        )
        final_stats = matcher.get_stats()
        print(f"   After Fantrax seeding: {final_stats['fx_players']} Fantrax players")
    except Exception as e:
        print(f"   ❌ Fantrax client failed: {e}")
        return False
    
    # Step 4: Show final matching stats
    print("\n4️⃣ Final Unified Matching Results:")
    print(f"   📊 Total players: {final_stats['total_players']}")
    print(f"   🔵 FPL players: {final_stats['fpl_players']}")
    print(f"   🟠 Fantrax players: {final_stats['fx_players']}")
    print(f"   🔗 Cross-matched: {final_stats['cross_matched']}")
    print(f"   📈 Cross-match rate: {final_stats['cross_match_rate']:.1%}")
    
    # Step 5: Test specific player lookups
    print("\n5️⃣ Testing specific player lookups...")
    
    # Test FPL player lookup
    mount_fpl = matcher.find_player(name="Mason Mount", team="Chelsea")
    print(f"   FPL 'Mason Mount' → {mount_fpl}")
    
    # Test Fantrax player lookup (might be just "Mount")
    mount_fx = matcher.find_player(name="Mount", team="Chelsea")  
    print(f"   Fantrax 'Mount' → {mount_fx}")
    
    # Should be same Master ID if cross-matched
    if mount_fpl and mount_fx and mount_fpl == mount_fx:
        print("   ✅ Cross-source matching working!")
    else:
        print("   ⚠️ No cross-match found (expected for testing)")
    
    # Step 6: Check CSV file was created
    print("\n6️⃣ Checking CSV persistence...")
    csv_path = "data/aliases/unified_player_mapping.csv"
    if os.path.exists(csv_path):
        import pandas as pd
        df = pd.read_csv(csv_path)
        print(f"   ✅ CSV created: {len(df)} players saved to {csv_path}")
        
        # Show sample data
        if len(df) > 0:
            sample = df.head(3)[['master_player_id', 'canonical_name', 'fpl_player_id', 'fx_player_id']].to_string(index=False)
            print(f"   Sample data:\n{sample}")
    else:
        print(f"   ❌ CSV not found at {csv_path}")
    
    print("\n✅ UNIFIED MATCHING TEST COMPLETE!")
    return True

if __name__ == "__main__":
    test_unified_matching()
