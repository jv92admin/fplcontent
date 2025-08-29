Project Plan: Fantasy Football Content Generation Engine
1.0 Vision & Executive Summary

Our vision is to create a premier, automated content engine for fantasy football leagues. This engine will transform raw league data from multiple platforms (FPL, Fantrax) into insightful, engaging, and personalized content for league members.

This project will refactor our existing MVP scripts into a robust, three-tiered application architecture. This modularity will allow us to easily add new fantasy platforms, develop new analysis modules, and generate content in various formats (PDFs, infographics, podcasts) in the future. We are building the factory, not just a single car.

2.0 Current State Analysis & Challenges

Having reviewed the codebase, it's clear we have several powerful, functioning prototypes that have proven the value of our core ideas.

File Structure Overview: The codebase is a collection of individual scripts, likely including:

fpl_api_scraper.py and fantrax_api_scraper.py for data ingestion.

Various CSV files (player_map.csv, manager_names.csv) and hardcoded dictionaries for entity mapping.

Analysis scripts like draft_analyzer.py, preseason_module.py, and gameweek_review.py.

A content script such as generate_preseason_pdf.py.

Key Challenges to Address:

Data Silos: The FPL and Fantrax data ingestion pipelines are separate and inconsistent. Data is not stored in a standardized format, making cross-platform analysis difficult and repetitive.

Brittle Identity Management: Player and manager identity is handled via fragmented CSV files and in-script logic. This is prone to errors, difficult to maintain, and does not scale as players change teams or new data sources are added.

Monolithic Logic: Analysis logic is tightly coupled with data fetching and content generation. For example, the preseason preview script likely handles its own data joins, analysis, and PDF creation, making it impossible to reuse the analysis for a different content format.

Inflexible Content Generation: The current PDF generation is a one-off process tied directly to a specific analysis script.

3.0 Proposed System Architecture

We will implement a modular, layered architecture. This is the blueprint for our engine.

Layer 1: Data Ingestion & Unification

Responsibility: To abstract away the complexities of external APIs. This layer will contain dedicated modules for each platform (FPL, Fantrax).

Output: Standardized data objects (e.g., Player, Team, Manager, GameWeek) that are passed to the next layer. This is where our new, consistent ID system will be enforced.

Layer 2: Core Analysis Engine

Responsibility: To perform all analytical tasks. This layer will consist of independent modules that operate on the standardized data objects from Layer 1.

Modules: DraftAnalysis, PreseasonPreview, GameWeekReview, etc.

Key Principle: These modules know nothing about APIs or PDFs. They take in structured data and output structured analysis results (e.g., a JSON file with VoE scores, player rankings, or luck metrics).

Layer 3: Content Generation

Responsibility: To transform the structured analysis results from Layer 2 into user-facing content.

Modules: PDFGenerator, InfographicGenerator (future), PodcastScriptWriter (future).

Key Principle: This layer is completely decoupled. It can mix and match analysis results from different modules to create rich, composite content pieces.

4.0 Project Execution Plan: Phases & Tasks

This plan is sequenced to build a strong foundation first, ensuring each subsequent phase is built upon a stable and reliable system.

Phase 1: The Foundation - Unified Data & Identity
Goal: Create a single, reliable source of truth for all fantasy data. By the end of this phase, we will have a robust pipeline that can ingest data from FPL and Fantrax, assign permanent, unique IDs to all entities, and store it in a consistent format.

Task 1.1: Design Master ID Schema.

Define the structure for our unique IDs for Players, Managers, and Teams (e.g., player_fpl_12345, player_fx_67890, player_master_001).

Establish the primary mapping table/file structure that links platform-specific IDs to our master ID.

Task 1.2: Build Centralized Mapping Configuration.

Consolidate all mapping CSVs into a single, well-defined config/ directory.

Create a data class or utility function to load and manage these mappings for easy access across the application.

Task 1.3: Refactor API Clients.

Create a connectors module with a base API client class.

Implement FplApiClient and FantraxApiClient that inherit from the base class.

Crucially, the output of these clients should be standardized data objects that include our new master IDs, performing the mapping lookup during data ingestion.

Task 1.4: Implement Data Storage Layer.

Define a clean, simple storage structure (e.g., a data/ directory with parquet or feather files) for the standardized API outputs. This will serve as our "data lake" for the analysis engine to read from.

⭐ Milestone 1: A script can be run to successfully pull data from both FPL and Fantrax, apply consistent master IDs to all players and managers, and save the output in a standardized, queryable format. Manual inspection of the data shows consistency and correctness.

Phase 2: Modularizing the Analysis Engine
Goal: Decouple all analysis logic from data ingestion and content generation. We will refactor our existing analysis scripts into standalone modules that operate exclusively on the new data layer created in Phase 1.

Task 2.1: Create the DraftAnalysis Module.

Isolate the VoE, reach%, and risk% logic from the old script.

The new module will read the standardized data from the storage layer.

It will output a structured JSON or CSV file containing the draft analysis results, keyed by master IDs.

Task 2.2: Create the PreseasonPreview Module.

Isolate the logic for joining FPL and FX data, comparing ownership, and integrating injury/set-piece info.

This module will now be dramatically simpler as it operates on already-unified data.

It will output a structured file with preseason metrics and insights.

Task 2.3: Create the GameWeekReview Module.

Refactor the luck, matchup, and bench analysis logic.

This module will take a specific game week as input and produce a structured file of post-game analysis.

⭐ Milestone 2: Each analysis module can be run independently. They correctly read from the standardized data layer and produce predictable, structured output files. The core business logic of our product is now modular, reusable, and easy to test.

Phase 3: Building the Content Generation Layer
Goal: Create a flexible content generation service that is completely separate from the analysis engine.

Task 3.1: Design a Standard Analysis Input Format.

Define a clear, consistent data structure (likely JSON) that the Content Generation layer expects as input. The analysis modules from Phase 2 will be updated to produce this exact format.

Task 3.2: Implement a PDFGenerator Module.

Create a new, clean service responsible only for creating PDFs.

This module will read the standardized analysis JSON files as input.

It will contain templates (e.g., for a draft review page, a preseason player profile page) and populate them with the provided data.

Task 3.3: End-to-End Test for Preseason PDF.

Run the PreseasonPreview module to generate its analysis file.

Feed this output file directly into the new PDFGenerator to create the final PDF.

⭐ Milestone 3: We can successfully generate the entire Preseason Preview PDF through the new, fully decoupled, three-layer architecture. We can modify the PDF template without touching any analysis code.

Phase 4: Pipeline Orchestration & Finalization
Goal: Tie all the modular components together into a cohesive, configurable pipeline that can be run on demand.

Task 4.1: Create a Master main.py Orchestrator.

Develop a main script that controls the end-to-end workflow.

It should accept arguments to specify the league and the desired content to be generated (e.g., python main.py --league my_fpl_league --content preseason_preview).

Task 4.2: Implement League Configuration.

Create a simple configuration system (e.g., YAML or JSON files) to manage different league IDs, API keys, and other settings. The orchestrator will load the correct configuration for each run.

Task 4.3: Full Pipeline Integration and Testing.

Test the full, end-to-end generation for all existing content types (Draft Review, Preseason Preview, etc.) for both a test FPL league and a test Fantrax league.

⭐ Final Milestone: The project is complete. The team can now generate all existing content for any configured league with a single command. The codebase is modular, scalable, and well-documented, ready for future feature development.
