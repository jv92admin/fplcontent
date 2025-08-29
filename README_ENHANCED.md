# Enhanced FanTrax Pipeline

This enhanced pipeline implements the comprehensive fantasy football content automation system outlined in the Draft ideas document. It combines your existing draft analysis with weekly operations, API integrations, advanced metrics, and automated content generation.

## Features

### 🚀 **Core Enhancements**
- **Live API Integration**: FanTrax and FPL API data pulls
- **Weekly Operations**: Automated preview/review cycles
- **Advanced Metrics**: Transfer ROI, nemesis scores, lineup efficiency, and 15+ more
- **Smart Triggers**: Deterministic rules to identify interesting stats
- **Multi-Layer Content**: AI-powered narrative generation
- **Time Series Data**: Full historical tracking and analysis

### 📊 **Advanced Metrics**
- **Transfer Analysis**: 3/5-week ROI windows, FAAB efficiency
- **Lineup Optimization**: Efficiency scores, bench pain analysis
- **Rivalry Tracking**: Nemesis scores, head-to-head trends
- **Luck Indicators**: Bad beats, opponent strength analysis
- **FPL Specific**: Captaincy deltas, value velocity, chip impact
- **Streamer Impact**: Short-term pickup success rates

### 🎯 **Intelligent Content**
- **Trigger System**: 15+ rules to identify noteworthy performances
- **Novelty Scoring**: Prevents repetitive content
- **Diversity Boost**: Ensures all managers get featured
- **Template Engine**: Consistent formatting across platforms
- **Layer A**: Structured bullet points from data
- **Layer B**: AI narrative generation (ready for LLM integration)

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Set Up Configuration
```bash
cp .env.example .env
# Edit .env with your API credentials
```

### 3. Initialize Database
```bash
python -m src.fantrax_pipeline.weekly_pipeline metrics --platforms fantrax fpl
```

### 4. Run Weekly Pipeline
```bash
# Generate preview
python -m src.fantrax_pipeline.weekly_pipeline preview --week 5 --gw 10

# Generate review  
python -m src.fantrax_pipeline.weekly_pipeline review --week 5 --gw 10
```

## Configuration

### API Credentials (.env)
```env
# FanTrax
FANTRAX_USERNAME=your_email@example.com
FANTRAX_PASSWORD=your_password
FANTRAX_LEAGUE_ID=your_league_id

# FPL
FPL_LEAGUE_ID=your_fpl_league_id
```

### Trigger Rules (config/trigger_rules.yaml)
Customize which stats get featured:
- ROI thresholds
- Captaincy miss penalties
- Lineup efficiency standards
- Streak requirements
- Value change alerts

## Pipeline Architecture

```
Weekly Pipeline Flow:
┌─────────────┐    ┌──────────────┐    ┌─────────────┐
│ API Pulls   │ -> │ Metrics Calc │ -> │ Triggers    │
│ FanTrax+FPL │    │ 15+ Advanced │    │ Smart Rules │
└─────────────┘    └──────────────┘    └─────────────┘
       │                   │                   │
       v                   v                   v
┌─────────────┐    ┌──────────────┐    ┌─────────────┐
│ Database    │ <- │ Layer A      │ <- │ Facts Filter│
│ Time Series │    │ Bullet Facts │    │ Score+Throttle│
└─────────────┘    └──────────────┘    └─────────────┘
       │                   │
       v                   v
┌─────────────┐    ┌──────────────┐
│ Layer B     │    │ Content Out  │
│ Narrative   │ -> │ Preview/Review│
└─────────────┘    └──────────────┘
```

## Usage Examples

### Calculate Specific Metrics
```python
from src.fantrax_pipeline.metrics.advanced import AdvancedMetricsCalculator
from src.fantrax_pipeline.database import get_database

calc = AdvancedMetricsCalculator()
roi_facts = calc.calculate_transfer_roi('fantrax', window_weeks=3)
calc.save_all_facts(roi_facts)
```

### Evaluate Custom Triggers
```python
from src.fantrax_pipeline.triggers.rules import TriggerEvaluator

evaluator = TriggerEvaluator('config/trigger_rules.yaml')
hits = evaluator.process_metric_facts(recent_facts)
```

### Generate Content
```python
from src.fantrax_pipeline.content.generator import ContentGenerator

generator = ContentGenerator()
content = generator.generate_weekly_content('review', 'fantrax', week=5)
generator.save_content(content)
```

## Database Schema

The enhanced pipeline uses SQLite with these key tables:
- `metric_facts`: Raw metric calculations
- `trigger_hits`: Facts that passed trigger rules  
- `fantrax_week_snapshots`: Weekly roster/lineup data
- `fpl_gw_snapshots`: Gameweek data for FPL
- `content_history`: Generated content archive
- `feature_history`: For novelty calculations

## Weekly Automation

Ready for cron scheduling:
```bash
# Preview (Friday 9 AM)
0 9 * * 5 cd /path/to/fantrax && python -m src.fantrax_pipeline.weekly_pipeline preview

# Review (Monday 9 AM)  
0 9 * * 1 cd /path/to/fantrax && python -m src.fantrax_pipeline.weekly_pipeline review
```

## Migration from Original

Your existing draft analysis is preserved:
- All original functionality remains
- New enhanced pipeline runs alongside
- Same config.yaml format supported
- CSV outputs still generated

## Next Steps

1. **LLM Integration**: Add OpenAI/Anthropic API for Layer B
2. **Publishing**: Auto-post to Discord/Slack
3. **Web Dashboard**: Visualize metrics and trends  
4. **Mobile Alerts**: Push notifications for big moments
5. **Multi-League**: Support multiple leagues per account

## Support

The enhanced pipeline maintains backward compatibility with your existing workflow while adding powerful new capabilities. Your draft analysis CSVs and reports will continue to work exactly as before.

For questions about the enhanced features, check the source code comments or create an issue.
