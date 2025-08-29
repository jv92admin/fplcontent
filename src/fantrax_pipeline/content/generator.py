"""
Multi-layer content generation system.

Layer A (Structurer): Converts trigger hits to structured bullet facts
Layer B (Writer): Converts structured facts to narrative prose

Based on the content generation architecture from Draft ideas.txt.
"""

from __future__ import annotations

import json
from datetime import datetime, date
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

import pandas as pd

from ..database import get_database, TriggerHit, BulletFact
from ..triggers.rules import TriggerEvaluator
from ..config import load_config


@dataclass
class ContentSection:
    """A section of generated content."""
    title: str
    bullet_facts: List[BulletFact]
    structured_content: Optional[str] = None
    narrative_content: Optional[str] = None


@dataclass
class WeeklyContent:
    """Complete weekly content package."""
    content_type: str  # 'preview' | 'review'
    platform: str      # 'fantrax' | 'fpl' | 'combined'
    week_or_gw: int
    sections: List[ContentSection]
    metadata: Dict[str, Any]
    created_at: datetime


class ContentGenerator:
    """Generates weekly fantasy content using trigger hits."""
    
    def __init__(self, config_path: Optional[str] = None):
        self.db = get_database()
        
        # Load league configuration
        self.config = load_config(config_path or "config/league_config.yaml")
        self.league_config = self.config.get('league', {})
        self.content_config = self.config.get('content', {})
        self.team_mappings = self._build_team_mappings()
        
        # Content templates (can be overridden in config)
        default_templates = {
            'transfer_roi_win': "**{manager}** struck gold with **{player}** - gained **{value}** points over **{window} weeks** (FAAB: {faab})",
            'transfer_roi_fail': "**{manager}**'s pickup of **{player}** backfired with **{value}** points over **{window} weeks**",
            'captaincy_regret': "**{manager}** left **{delta}** points on the table captaining **{captain}** over **{alt}**",
            'captaincy_nailed': "**{manager}** nailed the captaincy with **{captain}** (+**{delta}** over alternatives)",
            'lineup_efficient': "**{manager}** optimized perfectly with **{efficiency}%** lineup efficiency",
            'lineup_wasteful': "**{manager}** left **{wasted_points}** points on the bench (efficiency: **{efficiency}%**)",
            'nemesis_revenge': "**{team_a}** finally broke their curse against **{team_b}** after **{streak}** losses",
            'nemesis_dominance': "**{team_a}** extended their dominance over **{team_b}** (**{winrate}%** win rate)",
            'value_surge': "**{manager}**'s team value jumped **£{value}**m in one week",
            'bench_pain': "**{manager}** benched **{points}** points - their highest bench total this season",
            'streak_building': "**{manager}** is on fire with **{streak}** straight wins",
            'bad_beat': "**{manager}** scored **{points}** and still lost - unlucky!",
        }
        
        # Use configured templates if available
        config_templates = self.content_config.get('layer_a', {}).get('templates', {})
        self.bullet_templates = {**default_templates, **config_templates}
    
    def _build_team_mappings(self) -> Dict[str, Dict[str, str]]:
        """Build team ID to manager name mappings from config."""
        mappings = {}
        
        teams_config = self.config.get('teams', {})
        
        # FanTrax teams
        fantrax_teams = teams_config.get('fantrax', [])
        fantrax_map = {}
        for team in fantrax_teams:
            team_id = team.get('team_id')
            manager_display = team.get('manager_display', team.get('manager_name', ''))
            if team_id and manager_display:
                fantrax_map[team_id] = manager_display
        mappings['fantrax'] = fantrax_map
        
        # FPL teams
        fpl_teams = teams_config.get('fpl', [])
        fpl_map = {}
        for team in fpl_teams:
            entry_id = str(team.get('entry_id', ''))
            manager_display = team.get('manager_display', team.get('manager_name', ''))
            if entry_id and manager_display:
                fpl_map[f"fpl_{entry_id}"] = manager_display
        mappings['fpl'] = fpl_map
        
        return mappings
    
    def generate_weekly_content(
        self, 
        content_type: str, 
        platform: str, 
        week_or_gw: Optional[int] = None,
        min_facts: int = 12
    ) -> WeeklyContent:
        """Generate complete weekly content package."""
        
        # Use league config for current week/GW if not provided
        if week_or_gw is None:
            current_config = self.league_config.get('current', {})
            if platform == 'fantrax':
                week_or_gw = current_config.get('fantrax_week', 1)
            elif platform == 'fpl':
                week_or_gw = current_config.get('fpl_gameweek', 1)
            else:
                week_or_gw = 1
        
        # Get content configuration
        layer_a_config = self.content_config.get('layer_a', {})
        min_facts = layer_a_config.get('max_bullet_facts', min_facts)
        min_score = 25.0  # Could be configured
        
        # Get qualifying trigger hits
        trigger_hits = self._get_recent_trigger_hits(platform, min_score=min_score, limit=50)
        
        if len(trigger_hits) < min_facts:
            print(f"Warning: Only found {len(trigger_hits)} facts (minimum {min_facts})")
        
        # Convert to bullet facts (Layer A)
        bullet_facts = self._trigger_hits_to_bullet_facts(trigger_hits)
        
        # Group into sections using config
        sections = self._organize_into_sections(bullet_facts, content_type, platform)
        
        # Generate structured content (Layer A)
        for section in sections:
            section.structured_content = self._generate_structured_content(section)
        
        # Generate narrative content (Layer B) - placeholder for now
        for section in sections:
            section.narrative_content = self._generate_narrative_content(section)
        
        content = WeeklyContent(
            content_type=content_type,
            platform=platform,
            week_or_gw=week_or_gw,
            sections=sections,
            metadata={
                'trigger_hits_used': len(trigger_hits),
                'bullet_facts_created': len(bullet_facts),
                'sections_created': len(sections),
                'generation_method': 'config_driven_v1',
                'league_name': self.league_config.get('name', 'Unknown League'),
                'season': self.league_config.get('season', 'Unknown Season')
            },
            created_at=datetime.utcnow()
        )
        
        return content
    
    def _get_recent_trigger_hits(self, platform: str, min_score: float = 25.0, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent trigger hits from database."""
        with self.db.connection() as conn:
            query = """
                SELECT th.*, mf.platform, mf.category, mf.metric, mf.value,
                       mf.subject, mf.evidence, mf.baseline
                FROM trigger_hits th
                JOIN metric_facts mf ON th.fact_ref = mf.id
                WHERE (mf.platform = ? OR ? = 'combined')
                AND th.score >= ?
                AND th.created_at >= date('now', '-7 days')
                ORDER BY th.score DESC
                LIMIT ?
            """
            df = pd.read_sql_query(query, conn, params=(platform, platform, min_score, limit))
        
        return df.to_dict('records')
    
    def _trigger_hits_to_bullet_facts(self, hits: List[Dict[str, Any]]) -> List[BulletFact]:
        """Convert trigger hits to bullet facts (Layer A processing)."""
        bullet_facts = []
        
        for hit in hits:
            try:
                subject = json.loads(hit['subject']) if isinstance(hit['subject'], str) else hit['subject']
                evidence = json.loads(hit['evidence']) if isinstance(hit['evidence'], str) else hit['evidence']
                
                # Determine template based on rule_id and values
                hit_platform = hit.get('platform', 'fantrax')
                template_name, template_args = self._select_bullet_template(hit, subject, evidence, hit_platform)
                
                if template_name:
                    bullet_fact = BulletFact(
                        template=template_name,
                        args=template_args,
                        cite=[hit['fact_ref']]
                    )
                    bullet_facts.append(bullet_fact)
                    
            except (json.JSONDecodeError, KeyError) as e:
                print(f"Error processing hit {hit.get('id', 'unknown')}: {e}")
                continue
        
        return bullet_facts
    
    def _select_bullet_template(
        self, 
        hit: Dict[str, Any], 
        subject: Dict[str, Any], 
        evidence: Dict[str, Any],
        platform: str = 'fantrax'
    ) -> tuple[Optional[str], Dict[str, Any]]:
        """Select appropriate bullet template and fill arguments."""
        
        rule_id = hit['rule_id']
        metric = hit['metric']
        value = hit['value']
        
        # Map rule IDs to templates
        if rule_id in ['roi3_banger', 'roi5_banger']:
            template_name = 'transfer_roi_win' if value > 0 else 'transfer_roi_fail'
            template_args = {
                'manager': self._get_manager_name(subject.get('team_id'), platform),
                'player': self._get_player_name(subject.get('player_id')),
                'value': f"+{value:.1f}" if value > 0 else f"{value:.1f}",
                'window': '3' if rule_id == 'roi3_banger' else '5',
                'faab': evidence.get('faab_cost', 0)
            }
            
        elif rule_id == 'cap_punt_miss':
            template_name = 'captaincy_regret'
            template_args = {
                'manager': self._get_manager_name(subject.get('entry_id'), platform),
                'captain': self._get_player_name(subject.get('captain_id')),
                'alt': evidence.get('best_alternative', 'alternatives'),
                'delta': f"{abs(value):.0f}"
            }
            
        elif rule_id == 'lineup_oops':
            template_name = 'lineup_wasteful'
            wasted = evidence.get('optimal_points', 0) - evidence.get('actual_points', 0)
            template_args = {
                'manager': self._get_manager_name(subject.get('team_id'), platform),
                'efficiency': f"{value*100:.0f}",
                'wasted_points': f"{wasted:.1f}"
            }
            
        elif rule_id == 'nemesis_active':
            template_name = 'nemesis_dominance'
            template_args = {
                'team_a': self._get_team_name(subject.get('team_a')),
                'team_b': self._get_team_name(subject.get('team_b')),
                'winrate': f"{evidence.get('winrate', 0)*100:.0f}"
            }
            
        elif rule_id == 'value_zoom':
            template_name = 'value_surge'
            template_args = {
                'manager': self._get_manager_name(subject.get('entry_id'), platform),
                'value': f"{value:.1f}"
            }
            
        elif rule_id == 'bench_pain':
            template_name = 'bench_pain'
            template_args = {
                'manager': self._get_manager_name(subject.get('entry_id'), platform),
                'points': f"{value:.0f}"
            }
            
        elif rule_id == 'streak_hot':
            template_name = 'streak_building'
            template_args = {
                'manager': self._get_manager_name(subject.get('team_id'), platform),
                'streak': f"{int(value)}"
            }
            
        elif rule_id == 'bad_beat':
            template_name = 'bad_beat'
            template_args = {
                'manager': self._get_manager_name(subject.get('team_id'), platform),
                'points': f"{evidence.get('team_points', 0):.0f}"
            }
            
        else:
            # Generic fallback
            template_name = None
            template_args = {}
        
        return template_name, template_args
    
    def _get_manager_name(self, team_id_or_entry: Optional[str], platform: str = 'fantrax') -> str:
        """Get manager name from team/entry ID using config mappings."""
        if not team_id_or_entry:
            return "Unknown Manager"
        
        # Try config mappings first
        platform_mappings = self.team_mappings.get(platform, {})
        manager_name = platform_mappings.get(str(team_id_or_entry))
        
        if manager_name:
            return manager_name
        
        # Fallback to database lookup
        with self.db.connection() as conn:
            result = conn.execute("""
                SELECT manager, name FROM teams WHERE team_id = ?
            """, (str(team_id_or_entry),)).fetchone()
            
            if result:
                return result['manager'] or result['name']
        
        return f"Team {team_id_or_entry}"
    
    def _get_team_name(self, team_id: Optional[str]) -> str:
        """Get team name from team ID."""
        if not team_id:
            return "Unknown Team"
        
        with self.db.connection() as conn:
            result = conn.execute("""
                SELECT name FROM teams WHERE team_id = ?
            """, (str(team_id),)).fetchone()
            
            if result:
                return result['name']
        
        return f"Team {team_id}"
    
    def _get_player_name(self, player_id: Optional[str]) -> str:
        """Get player name from player ID."""
        if not player_id:
            return "Unknown Player"
        
        with self.db.connection() as conn:
            result = conn.execute("""
                SELECT name FROM players WHERE global_id = ?
            """, (str(player_id),)).fetchone()
            
            if result:
                return result['name']
        
        return f"Player {player_id}"
    
    def _organize_into_sections(self, bullet_facts: List[BulletFact], content_type: str, platform: str    ) -> List[ContentSection]:
        """Organize bullet facts into content sections using config."""
        # Get section configuration
        layer_a_config = self.content_config.get('layer_a', {})
        sections_config = layer_a_config.get('sections', [])
        
        # Build sections map from config
        sections_map = {}
        for section_config in sections_config:
            section_id = section_config['id']
            section_title = section_config['title']
            section_enabled = section_config.get('enabled', True)
            section_platforms = section_config.get('platforms', ['fantrax', 'fpl'])
            
            # Only include section if enabled and platform matches
            if section_enabled and platform in section_platforms:
                sections_map[section_id] = ContentSection(section_title, [])
        
        # Fallback to default sections if config is empty
        if not sections_map:
            sections_map = {
                'transfers': ContentSection("Transfer Moves", []),
                'captaincy': ContentSection("Captaincy Choices", []),
                'lineups': ContentSection("Lineup Decisions", []),
                'rivalries': ContentSection("Head-to-Head Drama", []),
                'streaks': ContentSection("Hot Streaks & Cold Spells", []),
                'luck': ContentSection("Lucky Breaks & Bad Beats", []),
            }
        
        for fact in bullet_facts:
            # Categorize based on template
            categorized = False
            
            if 'transfer' in fact.template and 'transfers' in sections_map:
                sections_map['transfers'].bullet_facts.append(fact)
                categorized = True
            elif 'captaincy' in fact.template and 'captaincy' in sections_map:
                sections_map['captaincy'].bullet_facts.append(fact)
                categorized = True
            elif 'lineup' in fact.template and 'lineups' in sections_map:
                sections_map['lineups'].bullet_facts.append(fact)
                categorized = True
            elif 'nemesis' in fact.template and 'rivalries' in sections_map:
                sections_map['rivalries'].bullet_facts.append(fact)
                categorized = True
            elif 'streak' in fact.template and 'streaks' in sections_map:
                sections_map['streaks'].bullet_facts.append(fact)
                categorized = True
            elif any(x in fact.template for x in ['bad_beat', 'luck']) and 'luck' in sections_map:
                sections_map['luck'].bullet_facts.append(fact)
                categorized = True
            
            # Default to first available section if not categorized
            if not categorized and sections_map:
                first_section = next(iter(sections_map.values()))
                first_section.bullet_facts.append(fact)
        
        # Only include sections with content
        sections = []
        for section in sections_map.values():
            if section.bullet_facts:
                sections.append(section)
        
        return sections
    
    def _generate_structured_content(self, section: ContentSection) -> str:
        """Generate structured bullet-point content (Layer A)."""
        lines = [f"## {section.title}", ""]
        
        for fact in section.bullet_facts:
            if fact.template in self.bullet_templates:
                template = self.bullet_templates[fact.template]
                try:
                    bullet_text = template.format(**fact.args)
                    lines.append(f"- {bullet_text}")
                except KeyError as e:
                    lines.append(f"- {fact.template}: {fact.args}")
        
        return "\n".join(lines)
    
    def _generate_narrative_content(self, section: ContentSection) -> str:
        """Generate narrative prose content (Layer B - placeholder)."""
        # This is where you'd integrate with LLM APIs
        # For now, return structured content
        
        if not section.bullet_facts:
            return ""
        
        intro_map = {
            "Transfer Moves": "This week saw some standout transfer activity across the league:",
            "Captaincy Choices": "The captaincy decisions this week tell an interesting story:",
            "Lineup Decisions": "Lineup management was crucial this gameweek:",
            "Head-to-Head Drama": "The rivalry matchups delivered drama:",
            "Hot Streaks & Cold Spells": "Form is temporary, but class is permanent:",
            "Lucky Breaks & Bad Beats": "Fantasy football can be cruel:"
        }
        
        intro = intro_map.get(section.title, f"Looking at {section.title.lower()}:")
        
        # Convert bullets to narrative style
        bullets = []
        for fact in section.bullet_facts:
            if fact.template in self.bullet_templates:
                template = self.bullet_templates[fact.template]
                try:
                    bullet_text = template.format(**fact.args)
                    # Remove markdown formatting for narrative
                    clean_text = bullet_text.replace("**", "").replace("*", "")
                    bullets.append(clean_text)
                except KeyError:
                    continue
        
        if not bullets:
            return ""
        
        # Simple narrative combination
        narrative_parts = [intro]
        
        if len(bullets) == 1:
            narrative_parts.append(bullets[0] + ".")
        elif len(bullets) == 2:
            narrative_parts.append(f"{bullets[0]}, while {bullets[1].lower()}.")
        else:
            # Multiple bullets - combine with connectors
            narrative_parts.append(f"{bullets[0]}.")
            for bullet in bullets[1:-1]:
                narrative_parts.append(f"Meanwhile, {bullet.lower()}.")
            narrative_parts.append(f"Finally, {bullets[-1].lower()}.")
        
        return " ".join(narrative_parts)
    
    def save_content(self, content: WeeklyContent) -> str:
        """Save generated content to database."""
        content_id = f"{content.platform}_{content.content_type}_{content.week_or_gw}_{date.today().isoformat()}"
        
        # Convert sections to JSON
        sections_data = []
        for section in content.sections:
            section_data = {
                'title': section.title,
                'bullet_facts': [
                    {
                        'template': bf.template,
                        'args': bf.args,
                        'cite': bf.cite
                    } for bf in section.bullet_facts
                ],
                'structured_content': section.structured_content,
                'narrative_content': section.narrative_content
            }
            sections_data.append(section_data)
        
        with self.db.connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO content_history
                (content_id, content_type, platform, week_or_gw, bullet_facts,
                 layer_a_output, layer_b_output, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                content_id, content.content_type, content.platform, content.week_or_gw,
                json.dumps(sections_data), 
                self._combine_structured_content(content),
                self._combine_narrative_content(content),
                content.created_at
            ))
            conn.commit()
        
        return content_id
    
    def _combine_structured_content(self, content: WeeklyContent) -> str:
        """Combine all structured content into single output."""
        parts = []
        for section in content.sections:
            if section.structured_content:
                parts.append(section.structured_content)
        return "\n\n".join(parts)
    
    def _combine_narrative_content(self, content: WeeklyContent) -> str:
        """Combine all narrative content into single output."""
        parts = []
        for section in content.sections:
            if section.narrative_content:
                parts.append(section.narrative_content)
        return "\n\n".join(parts)


# Content generation CLI functions
def generate_preview(platform: str = 'fantrax', config_path: Optional[str] = None) -> WeeklyContent:
    """Generate weekly preview content using league configuration."""
    generator = ContentGenerator(config_path)
    return generator.generate_weekly_content('preview', platform)


def generate_review(platform: str = 'fantrax', config_path: Optional[str] = None) -> WeeklyContent:
    """Generate weekly review content using league configuration."""
    generator = ContentGenerator(config_path)
    return generator.generate_weekly_content('review', platform)
