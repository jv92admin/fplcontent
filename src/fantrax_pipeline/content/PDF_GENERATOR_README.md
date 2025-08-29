# Fantasy Football League PDF Report Generator

A sophisticated PDF generator that transforms Fantasy Football league analysis into beautifully formatted magazine-style reports.

## Overview

This tool converts the Fantasy Analyst Master Prompt text file into a professional, magazine-quality PDF report featuring:

- **Magazine-style layout** with warm colors and elegant typography
- **Cover page** with title and branding
- **League summary** with overview table and key statistics  
- **Detailed storylines** about league trends and strategies
- **Individual matchup analysis** with team-by-team breakdowns
- **Professional formatting** with headers, footers, and page numbering

## Features

### Design Elements
- **Warm Color Palette**: Burgundy, cream, gold, and sage green for a premium feel
- **Typography**: Times Roman font family for readability and elegance
- **Layout**: Magazine-style columns with proper spacing and visual hierarchy
- **Tables**: Beautifully formatted data tables with alternating row colors
- **Sections**: Clear separation between different content areas

### Content Structure
1. **Cover Page**: Title, subtitle, and generation date
2. **League at a Glance**: Overview table and introduction
3. **The Storylines**: Main league narratives and trends
4. **Matchup Analysis**: Detailed head-to-head breakdowns for each pairing

## Usage

### Quick Start (PowerShell)

```powershell
# Generate PDF with default settings (uses markdown file)
.\scripts\generate_pdf_report.ps1

# Specify custom input/output files
.\scripts\generate_pdf_report.ps1 -InputFile "custom_input.md" -OutputFile "my_report.pdf"

# Run in test mode
.\scripts\generate_pdf_report.ps1 -Test
```

### Python Command Line

```bash
# Basic usage (markdown format preferred)
python scripts/pdf_generator.py "data/raw/NIT Parithabangal FanTrax Analyst_ Gameweek 1 Report.md"

# Custom output file
python scripts/pdf_generator.py "input.md" -o "output.pdf"
```

### Programmatic Usage

```python
from scripts.pdf_generator import FantasyReportPDFGenerator

# Create generator (markdown format preferred)
generator = FantasyReportPDFGenerator(
    input_file_path="data/raw/NIT Parithabangal FanTrax Analyst_ Gameweek 1 Report.md",
    output_file_path="my_report.pdf"
)

# Generate PDF
generator.generate_pdf()

# Access parsed content
print(f"Found {len(generator.content['matchups'])} matchups")
print(f"League has {len(generator.content['league_table'])} teams")
```

## Dependencies

The PDF generator requires:

```
reportlab>=4.0.0
markdown>=3.5.0
```

These are automatically added to `requirements.txt` and will be installed when you set up the project environment.

## File Structure

```
scripts/
├── pdf_generator.py           # Main PDF generation class
├── test_pdf_generator.py      # Test script
├── generate_pdf_report.ps1    # PowerShell wrapper
└── PDF_GENERATOR_README.md    # This documentation
```

## Input Format

The generator expects a **markdown file** following this structure:

1. **Title**: Main header (`# **Title**`)
2. **League Table**: Markdown table with manager data
3. **Storylines**: Section starting with `## **The League Snapshot**`
4. **Matchup Analysis**: Section starting with `## **Gameweek 1 Matchup Analysis**`

### Markdown Structure Example:
```markdown
# **NIT Parithabangal FanTrax Analyst: Gameweek 1 Report**

## **League-at-a-Glance**

| Manager | Total FPL Team Value | Avg. Top-10 Ownership (%) | Promoted Players | Injury Flags |
| :---- | :---- | :---- | :---- | :---- |
| TeamName | £150.0M | 5.44 | 0 | 5 |

## **The League Snapshot**

### **Storyline Title**
Content here...

## **Gameweek 1 Matchup Analysis**

### **Team1 vs Team2**

#### **Team1**
Analysis content...

#### **Team2**
Analysis content...

Prediction / Key Battle
Prediction content...
```

## Customization

### Colors
Modify the `Colors` class in `pdf_generator.py`:

```python
class Colors:
    BURGUNDY = colors.Color(0.4, 0.1, 0.1)  # Primary color
    CREAM = colors.Color(0.98, 0.96, 0.9)   # Background
    GOLD = colors.Color(0.8, 0.6, 0.2)      # Accents
    # ... etc
```

### Typography
Adjust styles in the `_create_custom_styles()` method:

```python
custom_styles['SectionHeader'] = ParagraphStyle(
    'SectionHeader',
    fontSize=24,
    textColor=Colors.BURGUNDY,
    fontName='Times-Bold',
    # ... etc
)
```

### Layout
Modify page templates and spacing in the respective methods.

## Output Examples

The generated PDF includes:

- **Professional cover page** with league branding
- **Data-rich overview table** showing all teams and key metrics
- **Narrative sections** with proper typography and spacing
- **Team analysis pages** with structured information
- **Consistent formatting** throughout with headers and page numbers

## Troubleshooting

### Common Issues

1. **Missing dependencies**: Run `pip install reportlab>=4.0.0`
2. **File not found**: Ensure input file path is correct
3. **Permission errors**: Check write permissions for output directory
4. **Parsing errors**: Verify input file follows expected format

### Debug Mode

Run the test script for debugging:

```powershell
.\scripts\generate_pdf_report.ps1 -Test
```

This will show parsing statistics and highlight any issues.

## Performance

- **Generation time**: ~2-5 seconds for typical reports
- **File size**: 200-500 KB depending on content length
- **Memory usage**: Minimal, suitable for large reports

## Future Enhancements

Potential improvements:
- [ ] Custom team logos and images
- [ ] Interactive elements (hyperlinks)
- [ ] Multiple color themes
- [ ] Chart and graph generation
- [ ] Export to other formats (HTML, Word)

## Support

For issues or feature requests, check the main project documentation or create an issue in the project repository.
