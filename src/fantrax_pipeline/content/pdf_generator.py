#!/usr/bin/env python3
"""
Fantasy Football League Report PDF Generator
Converts the Fantasy Analyst Master Prompt into a beautifully formatted magazine-style PDF
"""

import re
import csv
import markdown
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Any
from dataclasses import dataclass, field
from io import StringIO
from markdown.extensions import tables

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT, TA_JUSTIFY
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, 
    PageBreak, Image, KeepTogether, NextPageTemplate, PageTemplate
)
from reportlab.platypus.frames import Frame
from reportlab.platypus.doctemplate import BaseDocTemplate
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader


# Fresh sage green & off-white color palette  
class Colors:
    # Primary colors - fresh and professional
    SAGE_PRIMARY = colors.Color(0.37, 0.51, 0.44)  # #5E8370 - muted sage
    SAGE_ACCENT = colors.Color(0.62, 0.72, 0.64)   # #9FB8A4 - light herbal green
    OFF_WHITE = colors.Color(0.98, 0.976, 0.965)   # #FAF9F6 - soft off-white
    CHARCOAL = colors.Color(0.17, 0.17, 0.17)      # #2C2C2C - charcoal gray
    OLIVE_GRAY = colors.Color(0.29, 0.37, 0.34)    # #4B5F56 - deep olive-gray
    WARM_EARTH = colors.Color(0.549, 0.416, 0.263) # #8C6A43 - warm earthy accent
    
    # Secondary colors for variety
    LIGHT_SAGE = colors.Color(0.75, 0.85, 0.78)    # Even lighter sage
    WARM_WHITE = colors.Color(0.99, 0.98, 0.96)    # Slightly warmer white
    SOFT_GRAY = colors.Color(0.92, 0.92, 0.92)     # Light gray
    
    # Legacy aliases for compatibility
    BURGUNDY = SAGE_PRIMARY  # Map old burgundy to sage
    CREAM = OFF_WHITE        # Map old cream to off-white
    GOLD = SAGE_ACCENT       # Map old gold to sage accent


@dataclass
class TeamData:
    """Represents a fantasy football team's data"""
    manager: str
    fpl_value: str
    avg_ownership: float
    promoted_players: int
    injury_flags: int


@dataclass 
class MatchupData:
    """Represents a matchup between two teams"""
    team1: str
    team2: str
    team1_analysis: Dict[str, str] = field(default_factory=dict)
    team2_analysis: Dict[str, str] = field(default_factory=dict)
    prediction: str = ""
    narrative: str = ""


class MagazinePageTemplate:
    """Custom page templates for magazine-style layout"""
    
    @staticmethod
    def create_cover_template():
        """Create a cover page template"""
        def draw_cover(canvas, doc):
            canvas.saveState()
            # Minimal, modern cover: off-white background with slim top bar accent
            canvas.setFillColor(Colors.OFF_WHITE)
            canvas.rect(0, 0, letter[0], letter[1], fill=1, stroke=0)

            # Top accent bar
            canvas.setFillColor(Colors.SAGE_PRIMARY)
            canvas.rect(0, letter[1] - 36, letter[0], 36, fill=1, stroke=0)

            # Secondary thin line
            canvas.setFillColor(Colors.WARM_EARTH)
            canvas.rect(0, letter[1] - 40, letter[0], 2, fill=1, stroke=0)
            
            canvas.restoreState()
        return draw_cover

    @staticmethod
    def create_standard_template():
        """Create standard page template with header/footer"""
        def draw_standard(canvas, doc):
            canvas.saveState()
            
            # Subtle header rule
            canvas.setStrokeColor(Colors.SAGE_ACCENT)
            canvas.setLineWidth(0.75)
            canvas.line(43, letter[1] - 46, letter[0] - 43, letter[1] - 46)
            
            # Footer (Helvetica, light color)
            canvas.setFont('Helvetica', 9)
            canvas.setFillColor(Colors.OLIVE_GRAY)
            canvas.drawRightString(letter[0] - 43, 25, f"Page {doc.page}")
            canvas.drawString(43, 25, "NIT Parithabangal FanTrax Analyst")
            
            # Footer rule
            canvas.setStrokeColor(Colors.SAGE_ACCENT)
            canvas.setLineWidth(0.5)
            canvas.line(43, 38, letter[0] - 43, 38)
            
            canvas.restoreState()
        return draw_standard


class FantasyReportPDFGenerator:
    """Main class for generating the Fantasy Football League Report PDF"""
    
    def __init__(self, input_file_path: str, output_file_path: str = None):
        self.input_file_path = Path(input_file_path)
        self.output_file_path = Path(output_file_path) if output_file_path else Path("fantasy_report.pdf")
        
        # Initialize styles
        self.styles = self._create_custom_styles()
        
        # Parse content
        self.content = self._parse_input_file()
        
    def _create_custom_styles(self) -> Dict[str, ParagraphStyle]:
        """Create custom paragraph styles for magazine layout"""
        base_styles = getSampleStyleSheet()
        custom_styles = {}
        
        # Cover title
        custom_styles['CoverTitle'] = ParagraphStyle(
            'CoverTitle',
            parent=base_styles['Title'],
            fontSize=36,
            textColor=Colors.SAGE_PRIMARY,
            fontName='Helvetica-Bold',
            alignment=TA_CENTER,
            spaceAfter=30
        )
        
        # Cover subtitle
        custom_styles['CoverSubtitle'] = ParagraphStyle(
            'CoverSubtitle',
            parent=base_styles['Normal'],
            fontSize=18,
            textColor=Colors.OLIVE_GRAY,
            fontName='Helvetica-Oblique',
            alignment=TA_CENTER,
            spaceAfter=20
        )
        
        # Section headers
        custom_styles['SectionHeader'] = ParagraphStyle(
            'SectionHeader',
            parent=base_styles['Heading1'],
            fontSize=24,
            textColor=Colors.SAGE_PRIMARY,
            fontName='Helvetica-Bold',
            spaceBefore=20,
            spaceAfter=15,
            alignment=TA_LEFT
        )
        
        # Subsection headers - for main sections like league summary
        custom_styles['SubsectionHeader'] = ParagraphStyle(
            'SubsectionHeader',
            parent=base_styles['Heading2'],
            fontSize=16,
            textColor=Colors.OLIVE_GRAY,
            fontName='Helvetica-Bold',
            spaceBefore=15,
            spaceAfter=10,
            alignment=TA_LEFT
        )
        
        # Analysis section headers - for FPL Value, Fixtures, etc.
        custom_styles['AnalysisSectionHeader'] = ParagraphStyle(
            'AnalysisSectionHeader',
            parent=base_styles['Heading3'],
            fontSize=12,
            textColor=Colors.OLIVE_GRAY,
            fontName='Helvetica-Bold',
            spaceBefore=8,
            spaceAfter=3,
            alignment=TA_LEFT,
            borderWidth=0
        )
        
        # Team name headers - more compact
        custom_styles['TeamHeader'] = ParagraphStyle(
            'TeamHeader',
            parent=base_styles['Heading2'],
            fontSize=16,
            textColor=Colors.SAGE_PRIMARY,
            fontName='Helvetica-Bold',
            spaceBefore=12,
            spaceAfter=6,
            alignment=TA_LEFT,
            borderWidth=0,
            borderColor=None,
            borderPadding=0,
            backColor=None
        )
        
        # Body text - tighter spacing
        custom_styles['BodyText'] = ParagraphStyle(
            'BodyText',
            parent=base_styles['Normal'],
            fontSize=11,
            textColor=Colors.CHARCOAL,
            fontName='Helvetica',
            alignment=TA_JUSTIFY,
            spaceBefore=3,
            spaceAfter=3,
            leftIndent=0,
            rightIndent=0,
            leading=13
        )
        
        # Analysis sections - much tighter
        custom_styles['AnalysisSection'] = ParagraphStyle(
            'AnalysisSection',
            parent=base_styles['Normal'],
            fontSize=10,
            textColor=Colors.CHARCOAL,
            fontName='Helvetica',
            alignment=TA_JUSTIFY,
            spaceBefore=4,
            spaceAfter=4,
            leftIndent=10,
            rightIndent=5,
            leading=12
        )
        
        # Predictions/highlights - more compact
        custom_styles['Prediction'] = ParagraphStyle(
            'Prediction',
            parent=base_styles['Normal'],
            fontSize=11,
            textColor=Colors.OLIVE_GRAY,
            fontName='Helvetica-Oblique',
            alignment=TA_CENTER,
            spaceBefore=8,
            spaceAfter=8,
            leftIndent=15,
            rightIndent=15,
            borderWidth=0,
            borderColor=None,
            borderPadding=0,
            backColor=None,
            leading=13
        )
        
        return custom_styles
    
    def _parse_input_file(self) -> Dict[str, Any]:
        """Parse the input file (markdown preferred, fallback to plain text)."""
        # Decide parsing strategy early to avoid reading DOCX as text
        if self.input_file_path.suffix.lower() == '.docx':
            return self._parse_docx()
        
        with open(self.input_file_path, 'r', encoding='utf-8') as f:
            text = f.read()

        # Decide parsing strategy
        if re.search(r'^\s*#\s', text, re.M) or '## **' in text or '## ' in text:
            return self._parse_markdown(text)
        else:
            return self._parse_plain_text(text)

    def _parse_markdown(self, text: str) -> Dict[str, Any]:
        content = {
            'title': '',
            'league_table': [],
            'storylines': [],
            'matchups': []
        }

        lines = text.split('\n')

        # Extract title from first markdown header
        for line in lines:
            if line.startswith('# '):
                content['title'] = line.replace('# ', '').replace('**', '').strip()
                break

        # Extract sections
        content['league_table'] = self._extract_league_table_md(text)
        content['storylines'] = self._extract_storylines_md(text)
        content['matchups'] = self._extract_matchups_md(text)
        return content

    def _looks_like_title(self, line: str) -> bool:
        """Heuristic to detect a section heading in plain text."""
        if not line:
            return False
        if len(line) > 120:
            return False
        if line.endswith('.'):
            return False
        # Count words starting with uppercase
        words = [w for w in re.split(r'\s+', line) if w]
        if not words:
            return False
        capitalized = sum(1 for w in words if w[0].isupper())
        ratio = capitalized / max(1, len(words))
        # Treat lines ending with ':' or mostly capitalized as titles
        return line.endswith(':') or ratio >= 0.6

    def _parse_plain_text(self, text: str) -> Dict[str, Any]:
        """Fallback parser for narrative .txt: derives a title and section storylines."""
        lines = text.split('\n')
        # Title = first non-empty line
        title = next((ln.strip() for ln in lines if ln.strip()), 'League Report')

        storylines: List[Dict[str, str]] = []
        current_title: str = ''
        current_content: List[str] = []
        started = False

        for i, raw in enumerate(lines):
            line = raw.rstrip()
            if not started:
                # Skip initial blank lines until after title
                if line.strip() == title:
                    started = True
                continue

            # Identify section headers by heuristic
            if line.strip() and self._looks_like_title(line.strip()) and (i + 1 < len(lines) and not lines[i+1].strip()):
                # Flush previous section
                if current_title and current_content:
                    processed = self._process_content_paragraphs(current_content)
                    if processed:
                        storylines.append({'title': current_title.strip(' :'), 'content': processed})
                # Start new section
                current_title = line.strip()
                current_content = []
                continue

            # Accumulate content (allow bullets and regular paragraphs)
            if current_title:
                current_content.append(line)

        # Flush the last collected section
        if current_title and current_content:
            processed = self._process_content_paragraphs(current_content)
            if processed:
                storylines.append({'title': current_title.strip(' :'), 'content': processed})

        # If no sections detected, treat entire body as one narrative
        if not storylines:
            body_lines = [ln for ln in lines if ln.strip()]
            processed = self._process_content_paragraphs(body_lines)
            if processed:
                storylines = [{'title': title, 'content': processed}]

        return {
            'title': title,
            'league_table': [],
            'storylines': storylines,
            'matchups': []
        }

    def _parse_docx(self) -> Dict[str, Any]:
        """Parse a DOCX file by converting headings/paragraphs to markdown-like text and
        extracting recognized tables. Requires python-docx.
        """
        try:
            from docx import Document  # type: ignore
        except Exception as exc:
            # Fallback to plain text if python-docx not available
            with open(self.input_file_path, 'rb') as fb:
                raw_bytes = fb.read()
            text = raw_bytes.decode('utf-8', errors='ignore')
            return self._parse_plain_text(text)

        doc = Document(str(self.input_file_path))

        # Title: first heading or first non-empty paragraph
        title = ''
        for p in doc.paragraphs:
            style = (p.style.name if p.style else '')
            if style in ('Title', 'Heading 1') and p.text.strip():
                title = p.text.strip()
                break
            if not title and p.text.strip():
                title = p.text.strip()

        # Convert content to markdown-like text for our markdown parser
        md_lines: List[str] = []
        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                md_lines.append('')
                continue
            style = (p.style.name if p.style else '')
            if style in ('Title', 'Heading 1'):
                md_lines.append(f"# {text}")
            elif style == 'Heading 2':
                md_lines.append(f"## {text}")
            elif style == 'Heading 3':
                md_lines.append(f"### {text}")
            elif style == 'Heading 4':
                md_lines.append(f"#### {text}")
            elif 'List' in style and 'Bullet' in style:
                md_lines.append(f"- {text}")
            elif 'List' in style and 'Number' in style:
                md_lines.append(f"1. {text}")
            else:
                md_lines.append(text)

        md_text = '\n'.join(md_lines)

        # Start with markdown parsing for storylines and matchups
        content = self._parse_markdown(md_text)
        if not content.get('title'):
            content['title'] = title or 'League Report'

        # Attempt to extract a recognized league table directly from DOCX tables
        league_table = self._extract_league_table_docx(doc)
        if league_table:
            content['league_table'] = league_table

        # If markdown-based extraction failed to find sections, build narrative from DOCX structure
        if not content.get('storylines') and not content.get('matchups'):
            storylines: List[Dict[str, str]] = []
            current_title = None
            current_content: List[str] = []
            for p in doc.paragraphs:
                txt = p.text.strip()
                if not txt:
                    # paragraph break
                    if current_content and (not current_content[-1]):
                        continue
                    current_content.append('')
                    continue
                style = (p.style.name if p.style else '')
                if style in ('Title', 'Heading 1', 'Heading 2', 'Heading 3'):
                    # flush previous
                    if current_title and any(x.strip() for x in current_content):
                        processed = self._process_content_paragraphs(current_content)
                        if processed:
                            storylines.append({'title': current_title, 'content': processed})
                    current_title = txt
                    current_content = []
                else:
                    current_content.append(txt)
            # flush last
            if current_title and any(x.strip() for x in current_content):
                processed = self._process_content_paragraphs(current_content)
                if processed:
                    storylines.append({'title': current_title, 'content': processed})

            # If still nothing, create single narrative from all text
            if not storylines:
                all_lines = [p.text for p in doc.paragraphs]
                processed = self._process_content_paragraphs(all_lines)
                if processed:
                    storylines = [{'title': content['title'], 'content': processed}]
            content['storylines'] = storylines

        # Attempt to extract matchup narratives from free-form DOCX if structured matchups are absent
        if not content.get('matchups'):
            matchups = self._extract_matchups_from_docx_narrative(doc)
            if matchups:
                content['matchups'] = matchups

        # If we have structured matchups, remove any duplicate matchup storylines
        if content.get('matchups') and content.get('storylines'):
            content['storylines'] = self._filter_out_matchup_storylines(content['storylines'])

        return content

    def _filter_out_matchup_storylines(self, storylines: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """Remove storyline entries that are clearly matchup sections to avoid duplication."""
        filtered: List[Dict[str, str]] = []
        for s in storylines:
            title = (s.get('title') or '').strip().lower()
            if not title:
                filtered.append(s)
                continue
            # Heuristics for matchup sections
            is_matchup = (
                'matchup' in title or
                title.startswith('inside the fantrax gauntlet') or
                title.startswith('matchup review') or
                title.startswith('matchup reviews')
            )
            if not is_matchup:
                filtered.append(s)
        return filtered

    def _extract_matchups_from_docx_narrative(self, doc) -> List[MatchupData]:
        """Parse free-form 'Matchup Reviews' style sections from DOCX paragraphs.
        Looks for lines like: Team A (132.5) def. Team B (112.5): Subtitle
        and groups following paragraphs until the next such line or the next major section.
        """
        paragraphs = [p.text.strip() for p in doc.paragraphs]
        # Determine stopping index (before 'The Market Watch' or end)
        stop_idx = len(paragraphs)
        for idx, t in enumerate(paragraphs):
            if t.lower().startswith('the market watch'):
                stop_idx = idx
                break

        # Compile headline regex
        headline_re = re.compile(r"^(.+?)\s*\(([-+]?\d+(?:\.\d+)?)\)\s+(?:def\.?|defeats)\s+(.+?)\s*\(([-+]?\d+(?:\.\d+)?)\)\s*(?::\s*(.*))?$", re.IGNORECASE)

        # Find all headline indices within range
        matches = []
        for i in range(stop_idx):
            line = paragraphs[i]
            if not line:
                continue
            m = headline_re.match(line)
            if m:
                matches.append((i, m))

        if not matches:
            return []

        # Group content per matchup
        results: List[MatchupData] = []
        for mi, (idx, m) in enumerate(matches):
            next_idx = matches[mi + 1][0] if mi + 1 < len(matches) else stop_idx
            team1 = m.group(1).strip()
            team2 = m.group(3).strip()
            subtitle = (m.group(5) or '').strip()

            # Collect body lines between idx+1 and next_idx
            body_lines: List[str] = []
            for j in range(idx + 1, next_idx):
                txt = paragraphs[j]
                body_lines.append(txt)

            narrative = self._process_content_paragraphs(body_lines)

            md = MatchupData(team1=team1, team2=team2)
            md.prediction = subtitle
            md.narrative = narrative
            results.append(md)

        return results

    def _extract_league_table_docx(self, doc) -> List[TeamData]:
        """Extract league overview table directly from DOCX tables when headers match expected fields."""
        teams: List[TeamData] = []
        expected_headers = {
            'manager',
            'total fpl team value',
            'avg. top-10 ownership (%)',
            'promoted players',
            'injury flags'
        }

        for tbl in getattr(doc, 'tables', []):
            if not tbl.rows:
                continue
            header_cells = [c.text.strip() for c in tbl.rows[0].cells]
            header_norm = {h.lower() for h in header_cells}
            if len(header_cells) < 5:
                continue
            # Allow partial header matches (at least 3 of expected)
            match_count = sum(1 for h in expected_headers if any(h in x for x in header_norm))
            if match_count < 3:
                continue

            # Parse rows
            for row in tbl.rows[1:]:
                cells = [c.text.strip() for c in row.cells]
                if len(cells) < 5:
                    continue
                try:
                    manager = cells[0]
                    fpl_value = cells[1]
                    # Extract numeric percentage (strip % if present)
                    own_str = cells[2].replace('%', '').strip()
                    avg_ownership = float(own_str)
                    promoted_players = int(re.sub(r'[^0-9-]', '', cells[3]) or '0')
                    injury_flags = int(re.sub(r'[^0-9-]', '', cells[4]) or '0')
                    teams.append(TeamData(
                        manager=manager,
                        fpl_value=fpl_value,
                        avg_ownership=avg_ownership,
                        promoted_players=promoted_players,
                        injury_flags=injury_flags
                    ))
                except Exception:
                    continue

            if teams:
                break

        return teams
    
    def _extract_league_table_md(self, text: str) -> List[TeamData]:
        """Extract the league overview table from markdown format"""
        teams = []
        
        # Find the markdown table
        lines = text.split('\n')
        table_started = False
        header_found = False
        
        for line in lines:
            # Look for the table header
            if '| Manager |' in line and 'Total FPL Team Value' in line:
                header_found = True
                continue
            
            # Skip the separator line
            if header_found and line.startswith('|') and ':----' in line:
                table_started = True
                continue
                
            # Parse data rows
            if table_started and line.startswith('|') and line.count('|') >= 5:
                parts = [part.strip() for part in line.split('|')[1:-1]]  # Remove empty first/last
                if len(parts) >= 5:
                    try:
                        # Parse the values
                        manager = parts[0].strip()
                        fpl_value = parts[1].strip()  # Already includes £ and M
                        avg_ownership = float(parts[2].strip())
                        promoted_players = int(parts[3].strip())
                        injury_flags = int(parts[4].strip())
                        
                        teams.append(TeamData(
                            manager=manager,
                            fpl_value=fpl_value,
                            avg_ownership=avg_ownership,
                            promoted_players=promoted_players,
                            injury_flags=injury_flags
                        ))
                    except (ValueError, IndexError):
                        continue
            elif table_started and not line.startswith('|'):
                # End of table
                break
        
        return teams
    
    def _extract_storylines_md(self, text: str) -> List[Dict[str, str]]:
        """Extract the main storylines from markdown"""
        storylines = []
        
        # Find the League Snapshot section
        lines = text.split('\n')
        in_storylines = False
        current_title = ""
        current_content = []
        
        for line in lines:
            # Start of storylines section
            if line.strip() == '## **The League Snapshot**':
                in_storylines = True
                continue
            
            # End of storylines section (flexible matching for "Gameweek 1" or "Gameweek ")
            elif line.strip().startswith('## **Gameweek') and 'Matchup Analysis**' in line:
                # Add the last storyline if we have one
                if current_title and current_content:
                    processed_content = self._process_content_paragraphs(current_content)
                    storylines.append({
                        'title': current_title.replace('**', '').replace('### ', ''),
                        'content': processed_content
                    })
                break
            
            elif in_storylines:
                # New subsection header
                if line.startswith('### **'):
                    # Save previous storyline
                    if current_title and current_content:
                        processed_content = self._process_content_paragraphs(current_content)
                        storylines.append({
                            'title': current_title.replace('**', '').replace('### ', ''),
                            'content': processed_content
                        })
                    
                    # Start new storyline
                    current_title = line.strip()
                    current_content = []
                
                elif line.strip() or (current_content and not line.strip()):  # Content line (or empty line within content)
                    current_content.append(line)
        
        return storylines
    
    def _extract_matchups_md(self, text: str) -> List[MatchupData]:
        """Extract matchup analyses from markdown"""
        matchups = []
        
        lines = text.split('\n')
        in_matchups = False
        current_matchup = None
        current_team = None
        current_section = ""
        current_content = []
        
        for line in lines:
            # Start of matchups section (flexible matching)
            if line.strip().startswith('## **Gameweek') and 'Matchup Analysis**' in line:
                in_matchups = True
                continue
            
            elif in_matchups:
                # Matchup header (### **Team1 vs Team2**)
                if line.startswith('### **') and ' vs ' in line:
                    # Save previous matchup
                    if current_matchup:
                        self._finalize_team_analysis(current_matchup, current_team, current_section, current_content)
                        matchups.append(current_matchup)
                    
                    # Start new matchup
                    matchup_title = line.replace('### **', '').replace('**', '').strip()
                    team1, team2 = matchup_title.split(' vs ')
                    current_matchup = MatchupData(team1=team1.strip(), team2=team2.strip())
                    current_team = None
                    current_section = ""
                    current_content = []
                
                # Team header (#### **TeamName**)
                elif line.startswith('#### **'):
                    # Save previous team's section
                    if current_matchup and current_team and current_section:
                        self._finalize_team_analysis(current_matchup, current_team, current_section, current_content)
                    
                    current_team = line.replace('#### **', '').replace('**', '').strip()
                    current_section = ""
                    current_content = []
                
                # Analysis section headers - more flexible matching
                elif current_team and current_team != "prediction" and (
                    'Market Position' in line or 
                    'Squad Balance' in line or 
                    'Transaction Report' in line or 
                    'Role Intelligence' in line or 
                    'Manager Linkage' in line or 
                    'XI Tilt' in line or
                    line.strip() in ['FPL Value & Market Position', 'Upcoming Fixtures & Squad Balance', 
                                   'Injury & Transaction Report', 'Set Piece & Role Intelligence',
                                   'Historical Narrative & Manager Linkage', 'Draft Value, Points, & XI Tilt']
                ):
                    
                    # Save previous section
                    if current_section and current_content:
                        self._add_team_section(current_matchup, current_team, current_section, current_content)
                    
                    # Start new section
                    current_section = line.strip().replace('&amp;', '&')
                    current_content = []
                
                # Handle prediction section
                elif line.startswith('Prediction / Key Battle'):
                    # Save previous section first
                    if current_team and current_section and current_content:
                        self._add_team_section(current_matchup, current_team, current_section, current_content)
                    
                    current_team = "prediction"
                    current_section = "Prediction / Key Battle"
                    current_content = []
                
                elif line.strip() or (current_content and not line.strip()):  # Content line (or empty line within content)
                    current_content.append(line)
        
        # Don't forget the last matchup
        if current_matchup:
            self._finalize_team_analysis(current_matchup, current_team, current_section, current_content)
            matchups.append(current_matchup)
        
        return matchups
    
    def _add_team_section(self, matchup: MatchupData, team_name: str, section: str, content: List[str]):
        """Add a section to the appropriate team's analysis"""
        content_text = self._process_content_paragraphs(content)
        if not content_text:
            return
            
        if team_name == matchup.team1:
            matchup.team1_analysis[section] = content_text
        elif team_name == matchup.team2:
            matchup.team2_analysis[section] = content_text
        elif team_name == "prediction":
            matchup.prediction = content_text
    
    def _process_content_paragraphs(self, content: List[str]) -> str:
        """Process content lines into properly formatted paragraphs"""
        if not content:
            return ""
            
        # Group consecutive non-empty lines into paragraphs
        paragraphs = []
        current_paragraph = []
        
        for line in content:
            line = line.strip()
            if line:  # Non-empty line
                current_paragraph.append(line)
            else:  # Empty line - end current paragraph
                if current_paragraph:
                    paragraphs.append(' '.join(current_paragraph))
                    current_paragraph = []
        
        # Don't forget the last paragraph
        if current_paragraph:
            paragraphs.append(' '.join(current_paragraph))
        
        # Join paragraphs with line breaks for reportlab
        return '<br/><br/>'.join(paragraphs)
    
    def _finalize_team_analysis(self, matchup: MatchupData, team_name: str, section: str, content: List[str]):
        """Finalize the current team analysis section"""
        if team_name and section and content:
            self._add_team_section(matchup, team_name, section, content)
    

    
    def generate_pdf(self):
        """Generate the complete PDF report"""
        # Create document
        doc = BaseDocTemplate(
            str(self.output_file_path),
            pagesize=letter,
            topMargin=0.6*inch,   # Reduced margins for more content
            bottomMargin=0.6*inch,
            leftMargin=0.6*inch,
            rightMargin=0.6*inch
        )
        
        # Define page templates with reduced margins
        cover_template = PageTemplate(
            id='cover',
            frames=[Frame(0.6*inch, 0.6*inch, letter[0] - 1.2*inch, letter[1] - 1.2*inch)],
            onPage=MagazinePageTemplate.create_cover_template()
        )
        
        standard_template = PageTemplate(
            id='standard', 
            frames=[Frame(0.6*inch, 0.6*inch, letter[0] - 1.2*inch, letter[1] - 1.2*inch)],
            onPage=MagazinePageTemplate.create_standard_template()
        )
        
        doc.addPageTemplates([cover_template, standard_template])
        
        # Build content
        story = []
        
        # Cover page
        story.extend(self._create_cover_page())
        story.append(NextPageTemplate('standard'))
        story.append(PageBreak())
        
        # League summary
        story.extend(self._create_league_summary())
        story.append(PageBreak())
        
        # Storylines
        story.extend(self._create_storylines_pages())
        story.append(PageBreak())
        
        # Matchup analyses
        story.extend(self._create_matchup_pages())
        
        # Build PDF
        doc.build(story)
        print(f"PDF generated successfully: {self.output_file_path}")
    
    def _create_cover_page(self) -> List:
        """Create the cover page content"""
        story = []
        
        story.append(Spacer(1, 1.8*inch))
        
        # Main title
        main_title_text = (self.content.get('title') or "Fantasy Football Report").replace('\n', ' ')
        title = Paragraph(main_title_text, self.styles['CoverTitle'])
        story.append(title)
        
        # Subtitle
        subtitle = Paragraph("NIT Parithabangal FanTrax Analyst", self.styles['CoverSubtitle'])
        story.append(subtitle)
        
        story.append(Spacer(1, 0.8*inch))
        
        # Date and details
        date_style = ParagraphStyle(
            'CoverDate',
            parent=self.styles['CoverSubtitle'],
            fontSize=14,
            textColor=Colors.OLIVE_GRAY
        )
        
        date_text = Paragraph(
            f"Generated: {datetime.now().strftime('%B %d, %Y')}<br/>Complete League Analysis",
            date_style
        )
        story.append(date_text)
        
        return story
    
    def _create_league_summary(self) -> List:
        """Create league summary pages"""
        story = []
        
        # Title
        title = Paragraph("League at a Glance", self.styles['SectionHeader'])
        story.append(title)
        
        # Introduction paragraph
        intro = """The draft is complete, and the battle lines for Gameweek 1 are drawn. A league-wide glance reveals a fascinating divergence in strategy. Some managers have anchored their squads to market consensus and high FPL valuations, while others have pursued deeply contrarian builds, betting on under-the-radar assets and promoted clubs."""
        
        story.append(Paragraph(intro, self.styles['BodyText']))
        story.append(Spacer(1, 20))
        
        # League table
        if self.content['league_table']:
            story.extend(self._create_league_table())
        
        return story
    
    def _create_league_table(self) -> List:
        """Create the league overview table"""
        story = []
        
        # Table header
        header = Paragraph("Gameweek 1 League Overview", self.styles['SubsectionHeader'])
        story.append(header)
        
        # Prepare table data
        table_data = [
            ['Manager', 'FPL Value', 'Avg Ownership %', 'Promoted Players', 'Injury Flags']
        ]
        
        for team in self.content['league_table']:
            table_data.append([
                team.manager,
                team.fpl_value,
                f"{team.avg_ownership:.2f}%",
                str(team.promoted_players),
                str(team.injury_flags)
            ])
        
        # Create table
        table = Table(table_data, colWidths=[2.2*inch, 1*inch, 1.2*inch, 1.2*inch, 1*inch])
        
        # Style table
        table_style = TableStyle([
            # Header styling (no background box)
            ('TEXTCOLOR', (0, 0), (-1, 0), Colors.OLIVE_GRAY),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),

            # Underline header
            ('LINEBELOW', (0, 0), (-1, 0), 0.5, Colors.SAGE_ACCENT),

            # Body styling (off-white rows, subtle alternation)
            ('TEXTCOLOR', (0, 1), (-1, -1), Colors.CHARCOAL),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (1, 1), (-1, -1), 'CENTER'),
            ('ALIGN', (0, 1), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [Colors.OFF_WHITE, Colors.WARM_WHITE]),

            # No full grid, just hairlines between rows
            ('LINEBELOW', (0, 1), (-1, -2), 0.25, Colors.SOFT_GRAY)
        ])
        
        table.setStyle(table_style)
        story.append(table)
        
        return story
    
    def _create_storylines_pages(self) -> List:
        """Create the storylines section"""
        story = []
        
        for storyline in self.content['storylines']:
            # Section title
            title = Paragraph(storyline['title'], self.styles['SectionHeader'])
            story.append(title)
            
            # Content
            content = Paragraph(storyline['content'], self.styles['BodyText'])
            story.append(content)
            
            story.append(Spacer(1, 20))
        
        return story
    
    def _create_matchup_pages(self) -> List:
        """Create pages for each matchup"""
        story = []
        if not self.content['matchups']:
            return story
        
        # Matchups section header
        header = Paragraph("Gameweek 1 Matchup Analysis", self.styles['SectionHeader'])
        story.append(header)
        story.append(Spacer(1, 12))
        
        for i, matchup in enumerate(self.content['matchups']):
            # Matchup title - tighter spacing
            title = Paragraph(
                f"{matchup.team1} vs {matchup.team2}",
                self.styles['SectionHeader']
            )
            story.append(title)
            story.append(Spacer(1, 8))
            
            # Narrative-only fallback (no per-team sections)
            if not matchup.team1_analysis and not matchup.team2_analysis and matchup.narrative:
                body = Paragraph(matchup.narrative, self.styles['BodyText'])
                story.append(body)
                if matchup.prediction:
                    story.append(Spacer(1, 8))
                    pred = Paragraph(matchup.prediction, self.styles['Prediction'])
                    story.append(pred)
                # Light spacing between matchups instead of page break
                if i < len(self.content['matchups']) - 1:
                    story.append(Spacer(1, 24))
                continue
            
            # Team 1 analysis
            story.extend(self._create_team_analysis(matchup.team1, matchup.team1_analysis))
            
            # Reduced spacing between teams
            story.append(Spacer(1, 10))
            
            # Team 2 analysis  
            story.extend(self._create_team_analysis(matchup.team2, matchup.team2_analysis))
            
            # Prediction with tighter spacing
            if matchup.prediction:
                story.append(Spacer(1, 8))
                pred = Paragraph(matchup.prediction, self.styles['Prediction'])
                story.append(pred)
            
            # Light spacing between matchups (no page breaks)
            if i < len(self.content['matchups']) - 1:
                story.append(Spacer(1, 24))
        
        return story
    
    def _create_team_analysis(self, team_name: str, analysis: Dict[str, str]) -> List:
        """Create analysis section for a single team"""
        story = []
        
        # Team header
        header = Paragraph(team_name, self.styles['TeamHeader'])
        story.append(header)
        story.append(Spacer(1, 4))  # Small space after team name
        
        # Analysis sections with tighter formatting
        for section_name, section_content in analysis.items():
            if section_content.strip():
                # Section subheader - using the new tighter style
                sub_header = Paragraph(section_name, self.styles['AnalysisSectionHeader'])
                story.append(sub_header)
                
                # Section content - no extra spacer, let paragraph styles handle spacing
                content = Paragraph(section_content, self.styles['AnalysisSection'])
                story.append(content)
        
        # Add some space before next team, but not too much
        story.append(Spacer(1, 8))
        
        return story


def main():
    """Main function to generate the PDF report"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Generate Fantasy Football League Report PDF')
    parser.add_argument('input_file', help='Path to the input text file')
    parser.add_argument('-o', '--output', help='Output PDF file path', default='fantasy_report.pdf')
    
    args = parser.parse_args()
    
    # Generate PDF
    generator = FantasyReportPDFGenerator(args.input_file, args.output)
    generator.generate_pdf()


if __name__ == '__main__':
    main()
