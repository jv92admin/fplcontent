"""
Safe FanTrax API wrapper that handles pre-season incomplete data.

This module provides patched versions of FanTrax API classes that gracefully 
handle missing data during pre-season (like incomplete statusTotals arrays).
"""

from fantraxapi.objs import Roster, RosterRow, Transaction, Standings, Record, ScoringPeriod
from typing import Dict, Any, Optional, List
from datetime import datetime


class SafeRoster:
    """
    Safe version of fantraxapi.Roster that handles incomplete pre-season data.
    
    This class provides the same interface as the original Roster but with 
    defensive programming to handle missing statusTotals elements.
    """
    
    def __init__(self, api, data: Dict[str, Any], team_id: str):
        """
        Initialize SafeRoster with defensive data parsing.
        
        Args:
            api: FanTrax API instance
            data: Raw roster data from API
            team_id: Team ID
        """
        self._api = api
        self.team = self._api.team(team_id)
        
        # Safely parse statusTotals with defaults for missing data
        status_totals = data.get("miscData", {}).get("statusTotals", [])
        
        # Provide safe defaults for missing statusTotals elements
        self.active = self._safe_get_total(status_totals, 0, "active")
        self.reserve = self._safe_get_total(status_totals, 1, "reserve") 
        self.max = self._safe_get_max(status_totals, 1)
        self.injured = self._safe_get_total(status_totals, 2, "injured")  # This was causing the error
        
        # Parse roster rows safely
        self.rows = []
        tables = data.get("tables", [])
        
        for group in tables:
            rows = group.get("rows", [])
            for row in rows:
                try:
                    # Only process rows that have player data or are position slots
                    if "scorer" in row or row.get("statusId") == "1":
                        self.rows.append(SafeRosterRow(self._api, row))
                except Exception as e:
                    # Skip malformed rows but continue processing
                    print(f"⚠️  Skipping malformed roster row: {e}")
                    continue
    
    def _safe_get_total(self, status_totals: list, index: int, description: str) -> int:
        """
        Safely get total from statusTotals array with fallback.
        
        Args:
            status_totals: The statusTotals array
            index: Index to access
            description: Description for debugging
            
        Returns:
            int: The total value or 0 if not available
        """
        try:
            if index < len(status_totals):
                return int(status_totals[index].get("total", 0))
            else:
                print(f"⚠️  Missing {description} data (index {index}) - using default 0")
                return 0
        except (KeyError, ValueError, TypeError):
            print(f"⚠️  Invalid {description} data - using default 0")
            return 0
    
    def _safe_get_max(self, status_totals: list, index: int) -> int:
        """
        Safely get max from statusTotals array with fallback.
        
        Args:
            status_totals: The statusTotals array  
            index: Index to access
            
        Returns:
            int: The max value or 0 if not available
        """
        try:
            if index < len(status_totals):
                return int(status_totals[index].get("max", 0))
            else:
                return 0
        except (KeyError, ValueError, TypeError):
            return 0
    
    def __repr__(self):
        return self.__str__()
        
    def __str__(self):
        rows_str = "\n".join([str(r) for r in self.rows])
        return f"{self.team} Roster (Safe)\n{rows_str}"


class SafeRosterRow:
    """
    Safe version of fantraxapi.RosterRow that handles incomplete data.
    """
    
    def __init__(self, api, data: Dict[str, Any]):
        """Initialize SafeRosterRow with defensive parsing."""
        self._api = api
        
        # Safely determine position
        status_id = data.get("statusId", "0")
        
        if status_id == "1":
            # Active position
            pos_id = data.get("posId", "0")
            self.pos_id = pos_id
            self.pos = self._api.positions.get(pos_id, self._default_position("Active", "Act"))
        elif status_id == "3":
            # Injured
            self.pos_id = "-1"
            self.pos = self._default_position("Injured", "IR")
        else:
            # Reserve
            self.pos_id = "0"  
            self.pos = self._default_position("Reserve", "Res")
        
        # Safely parse player data
        self.player = None
        self.fppg = None
        
        if "scorer" in data:
            try:
                # Import Player here to avoid circular imports
                from fantraxapi.objs import Player
                self.player = Player(self._api, data["scorer"])
                
                # Safely parse FPPG
                cells = data.get("cells", [])
                if len(cells) > 3:
                    try:
                        self.fppg = float(cells[3].get("content", 0))
                    except (ValueError, TypeError):
                        self.fppg = 0.0
                        
            except Exception as e:
                print(f"⚠️  Error parsing player data: {e}")
                self.player = None
        
        # Safely parse opponent and time
        self.opponent = None
        self.time = None
        
        cells = data.get("cells", [])
        if len(cells) > 1:
            content = cells[1].get("content", "")
            if content and content.endswith(("AM", "PM")):
                try:
                    parts = content.split("\\u003cbr/\\u003e")
                    if len(parts) == 2:
                        self.opponent = parts[0]
                        time_str = parts[1].split(" ")[1] if " " in parts[1] else parts[1]
                        from datetime import datetime
                        self.time = datetime.strptime(time_str, "%I:%M%p")
                except Exception:
                    # If parsing fails, leave as None
                    pass
    
    def _default_position(self, name: str, short_name: str):
        """Create a default position object."""
        class DefaultPosition:
            def __init__(self, name: str, short_name: str):
                self.name = name
                self.short_name = short_name
                
        return DefaultPosition(name, short_name)
    
    def __repr__(self):
        return self.__str__()
        
    def __str__(self):
        if self.player:
            return f"{self.pos.short_name}: {self.player}{f' vs {self.opponent}' if self.opponent else ''}"
        else:
            return f"{self.pos.short_name}: Empty"


def create_safe_fantrax_integration():
    """
    Create a FanTrax integration with safe roster handling.
    
    This patches the roster_info method to use our SafeRoster class.
    """
    from .fantrax import create_fantrax_integration
    
    # Create the standard integration
    integration = create_fantrax_integration()
    
    if integration:
        # Monkey patch the roster_info method to use our safe version
        original_roster_info = integration.api.roster_info
        
        def safe_roster_info(team_id):
            """Safe roster_info that handles incomplete data."""
            try:
                # Get the raw data using the internal _request method
                raw_data = integration.api._request("getTeamRosterInfo", teamId=team_id)
                # Use our safe Roster class
                return SafeRoster(integration.api, raw_data, team_id)
            except Exception as e:
                print(f"⚠️  Safe roster_info failed for team {team_id}: {e}")
                return None
        
        # Replace the method
        integration.api.roster_info = safe_roster_info
        print("✅ FanTrax integration patched with safe roster handling")
        
        # Apply patches for other classes too
        _patch_other_classes(integration)
    
    return integration


class SafeTransaction:
    """Safe version of fantraxapi.Transaction that handles empty dates."""
    
    def __init__(self, api, data: Dict[str, Any]):
        """Initialize SafeTransaction with defensive date parsing."""
        self._api = api
        self.id = data.get("txSetId", "")
        
        # Safely get team
        try:
            cells = data.get("cells", [])
            if cells and len(cells) > 0:
                team_id = cells[0].get("teamId")
                self.team = self._api.team(team_id) if team_id else None
            else:
                self.team = None
        except Exception:
            self.team = None
        
        # Safely parse date - this was the main issue
        try:
            cells = data.get("cells", [])
            if len(cells) > 1:
                date_content = cells[1].get("content", "")
                if date_content and date_content.strip():
                    self.date = datetime.strptime(date_content, "%a %b %d, %Y, %I:%M%p")
                else:
                    print(f"⚠️  Transaction {self.id}: Empty date, using current time")
                    self.date = datetime.utcnow()
            else:
                self.date = datetime.utcnow()
        except Exception as e:
            print(f"⚠️  Transaction {self.id}: Date parsing failed, using current time")
            self.date = datetime.utcnow()
        
        self.count = data.get("numInGroup", 1)
        
        # Safely parse players
        try:
            if "scorer" in data:
                from fantraxapi.objs import Player
                transaction_type = data.get("claimType", data.get("transactionCode", "UNKNOWN"))
                self.players = [Player(self._api, data["scorer"], transaction_type)]
            else:
                self.players = []
        except Exception:
            self.players = []
            
        self.finalized = self.count == 1
    
    def update(self, data):
        """Update transaction with additional data."""
        if data.get("txSetId") == self.id:
            try:
                if "scorer" in data:
                    from fantraxapi.objs import Player
                    transaction_type = data.get("claimType", data.get("transactionCode", "UNKNOWN"))
                    self.players.append(Player(self._api, data["scorer"], transaction_type))
                self.finalized = True
            except Exception:
                pass
    
    def __repr__(self):
        return self.__str__()
        
    def __str__(self):
        return str(self.players)


class SafeRecord:
    """Safe version of fantraxapi.Record that handles invalid float values."""
    
    def __init__(self, api, team_id: str, rank: int, fields: Dict, data: List[Dict]):
        """Initialize SafeRecord with defensive float parsing."""
        self._api = api
        self.team = self._api.team(team_id)
        self.rank = rank
        
        # Safely parse numeric fields with defaults for invalid values
        self.win = self._safe_int(data, fields, "win", 0)
        self.loss = self._safe_int(data, fields, "loss", 0) 
        self.tie = self._safe_int(data, fields, "tie", 0)
        self.points = self._safe_int(data, fields, "points", 0)
        
        # This was the problematic field - win percentage with '-' values
        self.win_percentage = self._safe_float(data, fields, "winpc", 0.0)
        
        self.games_back = self._safe_float(data, fields, "gb", 0.0)
        self.wavier_wire_order = self._safe_int(data, fields, "waiverWireOrder", rank)
        self.points_for = self._safe_float(data, fields, "pf", 0.0)
        self.streak = self._safe_string(data, fields, "streak", "")
    
    def _safe_int(self, data: List[Dict], fields: Dict, field_name: str, default: int) -> int:
        """Safely extract integer from data."""
        try:
            if field_name in fields:
                content = data[fields[field_name]].get("content", "")
                if content and content != "-":
                    return int(content)
            return default
        except (ValueError, KeyError, IndexError):
            return default
    
    def _safe_float(self, data: List[Dict], fields: Dict, field_name: str, default: float) -> float:
        """Safely extract float from data."""
        try:
            if field_name in fields:
                content = data[fields[field_name]].get("content", "")
                if content and content != "-":
                    return float(content)
            return default
        except (ValueError, KeyError, IndexError):
            return default
    
    def _safe_string(self, data: List[Dict], fields: Dict, field_name: str, default: str) -> str:
        """Safely extract string from data."""
        try:
            if field_name in fields:
                return data[fields[field_name]].get("content", default)
            return default
        except (KeyError, IndexError):
            return default


class SafeStandings:
    """Safe version of fantraxapi.Standings that handles invalid data."""
    
    def __init__(self, api, data: Dict[str, Any], week: Optional[int] = None):
        """Initialize SafeStandings with defensive parsing."""
        self._api = api
        self.week = week
        self.ranks = {}
        
        try:
            # Parse field mappings
            header = data.get("header", [])
            fields = {}
            for i, field in enumerate(header):
                field_key = field.get("key")
                if field_key:
                    fields[field_key] = i
            
            # Parse rows safely
            rows = data.get("rows", [])
            for row in rows:
                try:
                    # Get team info from fixed cells
                    fixed_cells = row.get("fixedCells", [])
                    if len(fixed_cells) >= 2:
                        rank_str = fixed_cells[0].get("content", "1")
                        team_id = fixed_cells[1].get("teamId")
                        
                        if team_id:
                            rank = int(rank_str)
                            # Use our safe Record class
                            self.ranks[rank] = SafeRecord(api, team_id, rank, fields, row.get("cells", []))
                except Exception as e:
                    print(f"⚠️  Skipping invalid standings row: {e}")
                    continue
                    
        except Exception as e:
            print(f"⚠️  Standings parsing failed: {e}")
    
    def __iter__(self):
        """Make SafeStandings iterable for compatibility."""
        # Return empty list if no ranks parsed
        return iter([])


class SafeScoringPeriod:
    """Safe version of fantraxapi.ScoringPeriod that handles missing attributes."""
    
    def __init__(self, api, data: Dict[str, Any]):
        """Initialize SafeScoringPeriod with defensive parsing."""
        self._api = api
        
        # Extract week number from caption
        caption = data.get("caption", "")
        try:
            if "Gameweek" in caption:
                self.week = int(caption.split()[-1])
            elif "Week" in caption:
                self.week = int(caption.split()[-1])
            else:
                self.week = 1  # Default week
        except (ValueError, IndexError):
            self.week = 1
            
        self.name = caption
        
        # Set safe defaults for missing attributes
        self.start = None
        self.end = None  
        self.next = None
        self.complete = False
        self.current = False
        self.future = True
        self.matchups = []


def _patch_other_classes(integration):
    """Patch other problematic classes."""
    try:
        # Patch transactions
        original_transactions = integration.api.transactions
        
        def safe_transactions(count=100):
            """Safe transactions that handles empty dates."""
            try:
                response = integration.api._request("getTransactionDetailsHistory", maxResultsPerPage=str(count))
                transactions = []
                update = False
                
                for row in response.get("table", {}).get("rows", []):
                    try:
                        if update:
                            transaction.update(row)  # noqa
                            update = False
                        else:
                            transaction = SafeTransaction(integration.api, row)
                        
                        if transaction.count > 1 and not transaction.finalized:
                            update = True
                        else:
                            transactions.append(transaction)
                    except Exception as e:
                        print(f"⚠️  Skipping invalid transaction: {e}")
                        continue
                        
                return transactions
            except Exception as e:
                print(f"⚠️  Transactions failed: {e}")
                return []
        
        integration.api.transactions = safe_transactions
        
        # Patch standings
        original_standings = integration.api.standings
        
        def safe_standings(week=None):
            """Safe standings that handles invalid float values."""
            try:
                if week is None:
                    response = integration.api._request("getStandings")
                else:
                    response = integration.api._request("getStandings", period=week, timeframeType="BY_PERIOD", timeStartType="FROM_SEASON_START")
                
                # Update teams info
                integration.api._teams = []
                for team_id, data in response.get("fantasyTeamInfo", {}).items():
                    from fantraxapi.objs import Team
                    integration.api._teams.append(Team(integration.api, team_id, data["name"], data["shortName"], data["logoUrl512"]))
                
                return SafeStandings(integration.api, response["tableList"][0], week=week)
            except Exception as e:
                print(f"⚠️  Standings failed: {e}")
                return None
        
        integration.api.standings = safe_standings
        
        # Patch scoring periods
        original_scoring_periods = integration.api.scoring_periods
        
        def safe_scoring_periods():
            """Safe scoring periods that handles missing week attribute."""
            try:
                periods = {}
                response = integration.api._request("getStandings", view="SCHEDULE")
                
                # Update teams
                integration.api._teams = []
                for team_id, data in response.get("fantasyTeamInfo", {}).items():
                    from fantraxapi.objs import Team
                    integration.api._teams.append(Team(integration.api, team_id, data["name"], data["shortName"], data["logoUrl512"]))
                
                for period_data in response.get("tableList", []):
                    try:
                        period = SafeScoringPeriod(integration.api, period_data)
                        periods[period.week] = period
                    except Exception as e:
                        print(f"⚠️  Skipping invalid period: {e}")
                        continue
                        
                return periods
            except Exception as e:
                print(f"⚠️  Scoring periods failed: {e}")
                return {}
        
        integration.api.scoring_periods = safe_scoring_periods
        
        print("✅ Applied safe patches for transactions, standings, and scoring periods")
        
    except Exception as e:
        print(f"⚠️  Failed to apply additional patches: {e}")
