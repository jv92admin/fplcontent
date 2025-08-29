"""
Data Validation Utilities

Provides validation functions for standardized data objects
with comprehensive error reporting and quality assessment.
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, date
import re

from .core_entities import StandardizedPlayer, StandardizedManager, StandardizedTeam
from .performance_data import PlayerPerformance, ManagerPerformance, TeamPerformance
from .transaction_data import Transaction, Ownership, TransferHistory
from .metadata import DataQuality, QualityLevel, DataSource


class ValidationError(Exception):
    """Custom exception for validation errors."""
    pass


class DataValidator:
    """
    Comprehensive data validation for standardized objects.
    
    Provides validation rules, quality assessment, and error reporting.
    """
    
    def __init__(self):
        self.validation_errors: List[str] = []
        self.warnings: List[str] = []
    
    def validate_player(self, player: StandardizedPlayer) -> DataQuality:
        """Validate a StandardizedPlayer object."""
        self.validation_errors.clear()
        self.warnings.clear()
        
        # Core validation
        self._validate_master_id(player.master_player_id, "player")
        self._validate_required_string(player.canonical_name, "canonical_name")
        self._validate_team_code(player.real_team_code)
        
        # Optional field validation
        if player.current_price is not None:
            self._validate_price(player.current_price)
        
        if player.total_points is not None:
            self._validate_points(player.total_points)
        
        if player.form is not None:
            self._validate_form(player.form)
        
        # Source data validation
        self._validate_source_data(player.source_data, player.data_sources)
        
        return self._create_quality_assessment()
    
    def validate_manager(self, manager: StandardizedManager) -> DataQuality:
        """Validate a StandardizedManager object."""
        self.validation_errors.clear()
        self.warnings.clear()
        
        # Core validation
        self._validate_master_id(manager.master_manager_id, "manager")
        self._validate_required_string(manager.canonical_name, "canonical_name")
        
        # Optional field validation
        if manager.total_points is not None:
            self._validate_points(manager.total_points)
        
        if manager.current_rank is not None:
            self._validate_rank(manager.current_rank)
        
        # League validation
        self._validate_leagues(manager.leagues)
        
        # Source data validation
        self._validate_source_data(manager.source_data, manager.data_sources)
        
        return self._create_quality_assessment()
    
    def validate_team(self, team: StandardizedTeam) -> DataQuality:
        """Validate a StandardizedTeam object."""
        self.validation_errors.clear()
        self.warnings.clear()
        
        # Core validation
        self._validate_master_id(team.master_team_id, "team")
        self._validate_required_string(team.canonical_name, "canonical_name")
        self._validate_team_code(team.canonical_code)
        self._validate_required_string(team.league, "league")
        
        # Optional field validation
        if team.current_position is not None:
            self._validate_league_position(team.current_position)
        
        if team.points is not None:
            self._validate_league_points(team.points)
        
        # Source data validation
        self._validate_source_data(team.source_data, team.data_sources)
        
        return self._create_quality_assessment()
    
    def validate_player_performance(self, performance: PlayerPerformance) -> DataQuality:
        """Validate a PlayerPerformance object."""
        self.validation_errors.clear()
        self.warnings.clear()
        
        # Core validation
        self._validate_master_id(performance.master_player_id, "player")
        self._validate_season(performance.season)
        
        if performance.gameweek is not None:
            self._validate_gameweek(performance.gameweek)
        
        # Performance metrics validation
        if performance.points is not None:
            self._validate_points(performance.points)
        
        if performance.minutes_played is not None:
            self._validate_minutes(performance.minutes_played)
        
        if performance.goals is not None:
            self._validate_non_negative_int(performance.goals, "goals")
        
        if performance.assists is not None:
            self._validate_non_negative_int(performance.assists, "assists")
        
        if performance.ownership_percentage is not None:
            self._validate_percentage(performance.ownership_percentage, "ownership_percentage")
        
        if performance.price is not None:
            self._validate_price(performance.price)
        
        return self._create_quality_assessment()
    
    def validate_transaction(self, transaction: Transaction) -> DataQuality:
        """Validate a Transaction object."""
        self.validation_errors.clear()
        self.warnings.clear()
        
        # Core validation
        self._validate_required_string(transaction.transaction_id, "transaction_id")
        self._validate_required_string(transaction.league, "league")
        self._validate_season(transaction.season)
        
        # Manager validation
        if transaction.from_manager_id:
            self._validate_master_id(transaction.from_manager_id, "manager")
        
        if transaction.to_manager_id:
            self._validate_master_id(transaction.to_manager_id, "manager")
        
        # Player validation
        for player_id in transaction.players_in + transaction.players_out:
            self._validate_master_id(player_id, "player")
        
        # Business logic validation
        if transaction.transaction_type.value == "trade":
            if not (transaction.from_manager_id and transaction.to_manager_id):
                self.validation_errors.append("Trade transactions must have both from and to managers")
        
        if transaction.gameweek is not None:
            self._validate_gameweek(transaction.gameweek)
        
        return self._create_quality_assessment()
    
    def _validate_master_id(self, master_id: str, entity_type: str) -> None:
        """Validate Master ID format."""
        if not master_id:
            self.validation_errors.append(f"Master ID cannot be empty")
            return
        
        expected_prefix = f"{entity_type}_"
        if not master_id.startswith(expected_prefix):
            self.validation_errors.append(
                f"Master ID must start with '{expected_prefix}': {master_id}"
            )
        
        # Check format: entity_XXX where XXX is 3 digits
        pattern = f"^{entity_type}_\\d{{3}}$"
        if not re.match(pattern, master_id):
            self.validation_errors.append(
                f"Master ID must follow format '{entity_type}_XXX': {master_id}"
            )
    
    def _validate_required_string(self, value: str, field_name: str) -> None:
        """Validate required string field."""
        if not value or not value.strip():
            self.validation_errors.append(f"{field_name} is required and cannot be empty")
    
    def _validate_team_code(self, code: str) -> None:
        """Validate 3-letter team code."""
        if not code:
            self.validation_errors.append("Team code is required")
            return
        
        if len(code) != 3:
            self.validation_errors.append(f"Team code must be 3 characters: {code}")
        
        if not code.isupper():
            self.warnings.append(f"Team code should be uppercase: {code}")
    
    def _validate_price(self, price: float) -> None:
        """Validate player price."""
        if price < 0:
            self.validation_errors.append(f"Price cannot be negative: {price}")
        
        if price > 20:  # Reasonable upper bound for FPL
            self.warnings.append(f"Price seems unusually high: {price}")
    
    def _validate_points(self, points: int) -> None:
        """Validate fantasy points."""
        if points < -10:  # Reasonable lower bound
            self.warnings.append(f"Points seem unusually low: {points}")
        
        if points > 50:  # Reasonable upper bound for single gameweek
            self.warnings.append(f"Points seem unusually high: {points}")
    
    def _validate_form(self, form: float) -> None:
        """Validate form score."""
        if form < 0:
            self.validation_errors.append(f"Form cannot be negative: {form}")
        
        if form > 20:  # Reasonable upper bound
            self.warnings.append(f"Form seems unusually high: {form}")
    
    def _validate_rank(self, rank: int) -> None:
        """Validate ranking."""
        if rank < 1:
            self.validation_errors.append(f"Rank must be positive: {rank}")
    
    def _validate_leagues(self, leagues: List[str]) -> None:
        """Validate league list."""
        valid_leagues = {"fpl", "fantrax", "draft", "historical"}
        
        for league in leagues:
            if league not in valid_leagues:
                self.warnings.append(f"Unknown league: {league}")
    
    def _validate_gameweek(self, gameweek: int) -> None:
        """Validate gameweek number."""
        if gameweek < 1 or gameweek > 38:
            self.validation_errors.append(f"Gameweek must be between 1 and 38: {gameweek}")
    
    def _validate_season(self, season: str) -> None:
        """Validate season format."""
        pattern = r"^\d{4}-\d{2}$"
        if not re.match(pattern, season):
            self.validation_errors.append(f"Season must be in format YYYY-YY: {season}")
    
    def _validate_minutes(self, minutes: int) -> None:
        """Validate minutes played."""
        if minutes < 0:
            self.validation_errors.append(f"Minutes cannot be negative: {minutes}")
        
        if minutes > 120:  # Including extra time
            self.warnings.append(f"Minutes seem unusually high: {minutes}")
    
    def _validate_non_negative_int(self, value: int, field_name: str) -> None:
        """Validate non-negative integer."""
        if value < 0:
            self.validation_errors.append(f"{field_name} cannot be negative: {value}")
    
    def _validate_percentage(self, percentage: float, field_name: str) -> None:
        """Validate percentage value."""
        if percentage < 0 or percentage > 100:
            self.validation_errors.append(
                f"{field_name} must be between 0 and 100: {percentage}"
            )
    
    def _validate_league_position(self, position: int) -> None:
        """Validate league position."""
        if position < 1 or position > 20:  # Premier League has 20 teams
            self.validation_errors.append(f"League position must be between 1 and 20: {position}")
    
    def _validate_league_points(self, points: int) -> None:
        """Validate league points."""
        if points < 0:
            self.validation_errors.append(f"League points cannot be negative: {points}")
        
        if points > 114:  # Theoretical maximum (38 wins)
            self.warnings.append(f"League points seem unusually high: {points}")
    
    def _validate_source_data(self, source_data: Dict[str, Dict[str, Any]], 
                            data_sources: List[DataSource]) -> None:
        """Validate source data consistency."""
        # Check that all source_data entries have corresponding DataSource objects
        source_names = {ds.name for ds in data_sources}
        
        for source_key in source_data.keys():
            if source_key not in source_names:
                self.warnings.append(f"Source data '{source_key}' has no corresponding DataSource")
        
        # Check for empty source data
        for source_key, data in source_data.items():
            if not data:
                self.warnings.append(f"Source data for '{source_key}' is empty")
    
    def _create_quality_assessment(self) -> DataQuality:
        """Create data quality assessment based on validation results."""
        # Calculate scores
        completeness_score = 1.0  # Would be calculated based on missing optional fields
        accuracy_score = 1.0 if len(self.validation_errors) == 0 else 0.5
        freshness_score = 1.0  # Would be calculated based on data age
        consistency_score = 1.0 if len(self.warnings) == 0 else 0.8
        
        # Determine overall quality
        if len(self.validation_errors) > 0:
            overall_quality = QualityLevel.LOW
        elif len(self.warnings) > 2:
            overall_quality = QualityLevel.MEDIUM
        else:
            overall_quality = QualityLevel.HIGH
        
        quality = DataQuality(
            overall_quality=overall_quality,
            completeness_score=completeness_score,
            accuracy_score=accuracy_score,
            freshness_score=freshness_score,
            consistency_score=consistency_score,
            validation_errors=self.validation_errors.copy(),
            data_conflicts=self.warnings.copy()
        )
        
        return quality


def validate_data_object(obj: Any) -> DataQuality:
    """
    Validate any standardized data object.
    
    Args:
        obj: The data object to validate
        
    Returns:
        DataQuality assessment
        
    Raises:
        ValidationError: If object type is not supported
    """
    validator = DataValidator()
    
    if isinstance(obj, StandardizedPlayer):
        return validator.validate_player(obj)
    elif isinstance(obj, StandardizedManager):
        return validator.validate_manager(obj)
    elif isinstance(obj, StandardizedTeam):
        return validator.validate_team(obj)
    elif isinstance(obj, PlayerPerformance):
        return validator.validate_player_performance(obj)
    elif isinstance(obj, Transaction):
        return validator.validate_transaction(obj)
    else:
        raise ValidationError(f"Unsupported object type for validation: {type(obj)}")


def validate_data_objects(objects: List[Any]) -> List[Tuple[Any, DataQuality]]:
    """
    Validate a list of data objects.
    
    Args:
        objects: List of data objects to validate
        
    Returns:
        List of (object, quality) tuples
    """
    results = []
    
    for obj in objects:
        try:
            quality = validate_data_object(obj)
            results.append((obj, quality))
        except ValidationError as e:
            # Create a low-quality assessment for validation failures
            quality = DataQuality(
                overall_quality=QualityLevel.LOW,
                validation_errors=[str(e)]
            )
            results.append((obj, quality))
    
    return results