from __future__ import annotations

import argparse
import asyncio
import json
from typing import Optional

from .pipeline import run as run_pipeline
from .weekly_pipeline import WeeklyPipeline


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Fantrax Pipeline - Draft Analysis & Weekly Operations")
    
    # Create subparsers for different command types
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Original draft analysis command
    draft_parser = subparsers.add_parser("draft", help="Run original draft analysis")
    draft_parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    
    # Legacy "run" command (maps to draft for backward compatibility)
    run_parser = subparsers.add_parser("run", help="Run draft analysis (legacy)")
    run_parser.add_argument("--config", dest="config", default="config.yaml", help="Path to config.yaml")
    
    # Weekly operations
    preview_parser = subparsers.add_parser("preview", help="Generate weekly preview")
    preview_parser.add_argument("--config", default="config.yaml", help="Path to config file")
    preview_parser.add_argument("--platforms", nargs="+", choices=["fantrax", "fpl"], 
                               default=["fantrax"], help="Platforms to process")
    preview_parser.add_argument("--week", type=int, help="Current FanTrax week")
    preview_parser.add_argument("--gw", type=int, help="Current FPL gameweek")
    
    review_parser = subparsers.add_parser("review", help="Generate weekly review")
    review_parser.add_argument("--config", default="config.yaml", help="Path to config file")
    review_parser.add_argument("--platforms", nargs="+", choices=["fantrax", "fpl"],
                              default=["fantrax"], help="Platforms to process")
    review_parser.add_argument("--week", type=int, help="Current FanTrax week")
    review_parser.add_argument("--gw", type=int, help="Current FPL gameweek")
    
    # Individual pipeline components
    metrics_parser = subparsers.add_parser("metrics", help="Calculate advanced metrics")
    metrics_parser.add_argument("--platforms", nargs="+", choices=["fantrax", "fpl"],
                               default=["fantrax"], help="Platforms to process")
    metrics_parser.add_argument("--config", default="config.yaml", help="Path to config file")
    
    triggers_parser = subparsers.add_parser("triggers", help="Evaluate trigger rules")
    triggers_parser.add_argument("--config", default="config.yaml", help="Path to config file")
    
    content_parser = subparsers.add_parser("content", help="Generate content from triggers")
    content_parser.add_argument("type", choices=["preview", "review"], help="Content type")
    content_parser.add_argument("--platform", choices=["fantrax", "fpl"], default="fantrax")
    content_parser.add_argument("--week", type=int, help="Week/GW number")
    content_parser.add_argument("--config", default="config.yaml", help="Path to config file")

    args = parser.parse_args(argv)
    
    if not args.command:
        parser.print_help()
        return

    # Handle commands
    if args.command in ["run", "draft"]:
        # Original draft analysis pipeline
        outputs = run_pipeline(args.config)
        for name, path in outputs.items():
            print(f"{name}: {path}")
            
    elif args.command in ["preview", "review", "metrics", "triggers"]:
        # Enhanced weekly pipeline operations
        pipeline = WeeklyPipeline(args.config)
        
        if args.command == "preview":
            result = asyncio.run(pipeline.run_full_pipeline(
                'preview', args.platforms, 
                args.week or 1, args.gw or 1
            ))
        elif args.command == "review":
            result = asyncio.run(pipeline.run_full_pipeline(
                'review', args.platforms,
                args.week or 1, args.gw or 1
            ))
        elif args.command == "metrics":
            result = pipeline.calculate_metrics(args.platforms)
        elif args.command == "triggers":
            result = pipeline.evaluate_triggers()
            
        print(json.dumps(result, indent=2, default=str))
        
    elif args.command == "content":
        # Individual content generation
        pipeline = WeeklyPipeline(args.config)
        result = pipeline.generate_content(
            args.type, 
            args.platform, 
            args.week or 1
        )
        print(json.dumps(result, indent=2, default=str))
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()


