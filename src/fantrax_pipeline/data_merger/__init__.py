"""
Data Merger Module

This module provides functionality for merging data from multiple fantasy
football platforms into a unified flat file format.
"""

from .data_merger import (
    DataMerger,
    MergeConflict,
    MergeStatistics,
    ConflictResolutionStrategy
)

__all__ = [
    'DataMerger',
    'MergeConflict', 
    'MergeStatistics',
    'ConflictResolutionStrategy'
]