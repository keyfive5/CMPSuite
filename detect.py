#!/usr/bin/env python3
"""
Banner Detector & Selector Extractor - Stage 2
Detects consent banners and extracts stable CSS selectors.
"""

import os
import json
import logging
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

from bs4 import BeautifulSoup, Tag, NavigableString

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "detect.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Keywords for banner detection
CONSENT_KEYWORDS = [
    "cookie", "cookies", "consent", "privacy", "gdpr", "ccpa",
    "accept", "reject", "decline", "manage", "preferences",
    "necessary", "essential", "tracking", "analytics", "advertising"
]

BUTTON_KEYWORDS = {
    "accept": ["accept", "agree", "allow", "ok", "yes", "continue", "got it", "i accept"],
    "reject": ["reject", "decline", "deny", "no thanks", "refuse", "opt out"],
    "manage": ["manage", "preferences", "settings", "customize", "options", "configure"]
}

def keyword_score(text: str, keywords: List[str]) -> int:
    """Count how many keywords appear in text (case-insensitive)."""
    text_lower = text.lower()
    return sum(1 for keyword in keywords if keyword in text_lower)

def has_consent_keywords(element: Tag) -> bool:
    """Check if element or its children contain consent-related keywords."""
    text = element.get_text(separator=" ", strip=True).lower()
    return any(keyword in text for keyword in CONSENT_KEYWORDS)

def get_computed_style_score(element: Tag) -> int:
    """Score element based on visual properties that suggest a banner."""
    score = 0
    
    # Check inline styles
    style = element.get('style', '')
    style_lower = style.lower()
    
    # High z-index suggests overlay
    if re.search(r'z-index\s*:\s*\d+', style_lower):
        z_match = re.search(r'z-index\s*:\s*(\d+)', style_lower)
        if z_match:
            z_val = int(z_match.group(1))
            if z_val > 100:
                score += 10
            elif z_val > 10:
                score += 5
    
    # Fixed or sticky position
    if 'position: fixed' in style_lower or 'position: sticky' in style_lower:
        score += 10
    
    # Semi-transparent background
    if re.search(r'background.*rgba\([^)]+,\s*0\.\d+\)', style_lower):
        score += 5
    if 'opacity' in style_lower:
        score += 3
    
    # Check classes for common banner patterns
    classes = element.get('class', [])
    class_str = ' '.join(classes).lower()
    
    banner_patterns = ['banner', 'cookie', 'consent', 'popup', 'modal', 'overlay', 'notice']
    if any(pattern in class_str for pattern in banner_patterns):
        score += 5
    
    # Check ID
    elem_id = element.get('id', '').lower()
    if any(pattern in elem_id for pattern in banner_patterns):
        score += 5
    
    return score

def find_banner_candidates(soup: BeautifulSoup) -> List[Tag]:
    """Find potential consent banner containers."""
    candidates = []
    
    # Search all divs and sections
    for element in soup.find_all(['div', 'section', 'aside', 'dialog']):
        if not isinstance(element, Tag):
            continue
        
        # Skip if too small (likely not a banner)
        text = element.get_text(strip=True)
        if len(text) < 10:
            continue
        
        score = 0
        
        # Keyword presence
        if has_consent_keywords(element):
            score += 20
        
        # Visual heuristics
        score += get_computed_style_score(element)
        
        if score >= 15:  # Threshold for candidate
            candidates.append((element, score))
    
    # Sort by score, return top candidates
    candidates.sort(key=lambda x: x[1], reverse=True)
    return [elem for elem, score in candidates[:10]]

def find_buttons_in_container(container: Tag) -> Dict[str, List[Tag]]:
    """Find accept/reject/manage buttons within a container."""
    buttons = {
        "accept": [],
        "reject": [],
        "manage": []
    }
    
    # Find all button-like elements
    button_elements = container.find_all(['button', 'a', 'div', 'span'], 
                                         recursive=True)
    
    for elem in button_elements:
        if not isinstance(elem, Tag):
            continue
        
        text = elem.get_text(separator=" ", strip=True).lower()
        if len(text) < 2:
            continue
        
        # Check against button keywords
        for btn_type, keywords in BUTTON_KEYWORDS.items():
            if any(keyword in text for keyword in keywords):
                buttons[btn_type].append(elem)
                break
    
    return buttons

def generate_selector(element: Tag, prefer_id: bool = True) -> Optional[str]:
    """
    Generate a stable CSS selector for an element.
    Prefers ID > unique class > element order.
    """
    if not isinstance(element, Tag):
        return None
    
    # Strategy 1: Use ID if available and unique
    elem_id = element.get('id')
    if elem_id and prefer_id:
        # Check if ID is likely unique (not auto-generated)
        if not re.match(r'^[a-z]+-\d+$', elem_id):  # Avoid IDs like "div-123"
            selector = f"#{elem_id}"
            return selector
    
    # Strategy 2: Use unique class combination
    classes = element.get('class', [])
    if classes:
        # Filter out generic classes
        meaningful_classes = [c for c in classes 
                            if not re.match(r'^(col|row|container|wrapper|item)-\d+$', c)]
        if meaningful_classes:
            class_selector = '.'.join(meaningful_classes[:2])  # Limit to 2 classes
            selector = f"{element.name}.{class_selector}"
            return selector
    
    # Strategy 3: Use element name with attributes
    attrs = []
    for attr in ['data-testid', 'data-id', 'aria-label', 'role']:
        value = element.get(attr)
        if value:
            attrs.append(f'[{attr}="{value}"]')
            break
    
    if attrs:
        return f"{element.name}{attrs[0]}"
    
    # Strategy 4: Use path with nth-child as last resort
    path = []
    current = element
    while current and current.name:
        parent = current.parent
        if not parent or not isinstance(parent, Tag):
            break
        
        siblings = [s for s in parent.children if isinstance(s, Tag) and s.name == current.name]
        if len(siblings) > 1:
            index = siblings.index(current) + 1
            path.insert(0, f"{current.name}:nth-child({index})")
        else:
            path.insert(0, current.name)
        
        current = parent
        if len(path) >= 5:  # Limit path depth
            break
    
    return ' > '.join(path) if path else element.name

def score_selector(selector: str) -> int:
    """Score selector stability (lower is better)."""
    penalty = 0
    
    # Prefer IDs
    if selector.startswith('#'):
        return 0
    
    # Penalize nth-child
    if ':nth-child' in selector:
        penalty += 10
    
    # Penalize long paths
    if selector.count('>') > 3:
        penalty += 5
    
    # Penalize generic classes
    if re.search(r'\.(col|row|container)-\d+', selector):
        penalty += 3
    
    return penalty

def extract_rule(html_file: Path) -> Optional[Dict]:
    """
    Extract Consent-O-Matic rule from HTML file.
    
    Returns:
        Dictionary with detector and method selectors, or None if failed
    """
    logger.info(f"Processing {html_file}")
    
    try:
        with open(html_file, 'r', encoding='utf-8') as f:
            html = f.read()
        
        soup = BeautifulSoup(html, 'lxml')
        
        # Find banner candidates
        candidates = find_banner_candidates(soup)
        
        if not candidates:
            logger.warning(f"No banner candidates found in {html_file}")
            return None
        
        # Try each candidate
        best_rule = None
        best_score = -1
        
        for container in candidates:
            buttons = find_buttons_in_container(container)
            
            # Need at least an accept or reject button
            if not buttons["accept"] and not buttons["reject"]:
                continue
            
            # Generate selectors
            container_selector = generate_selector(container)
            if not container_selector:
                continue
            
            methods = []
            
            # Add accept button if found
            if buttons["accept"]:
                accept_btn = buttons["accept"][0]
                accept_selector = generate_selector(accept_btn)
                if accept_selector:
                    methods.append({
                        "action": "click",
                        "selector": accept_selector
                    })
            
            # Add reject button if found
            if buttons["reject"]:
                reject_btn = buttons["reject"][0]
                reject_selector = generate_selector(reject_btn)
                if reject_selector:
                    methods.append({
                        "action": "click",
                        "selector": reject_selector
                    })
            
            # Add hide container
            methods.append({
                "action": "hide",
                "selector": container_selector
            })
            
            # Score this rule
            score = len(methods) * 10
            score -= score_selector(container_selector)
            for method in methods:
                if method["action"] == "click":
                    score -= score_selector(method["selector"])
            
            if score > best_score:
                best_score = score
                best_rule = {
                    "detectors": [{"selector": container_selector}],
                    "methods": methods
                }
        
        if best_rule:
            logger.info(f"SUCCESS: Extracted rule from {html_file}")
            return best_rule
        else:
            logger.warning(f"FAILED: Could not extract rule from {html_file}")
            return None
            
    except Exception as e:
        logger.error(f"Error processing {html_file}: {e}", exc_info=True)
        return None

def main():
    """Main entry point - process all HTML files in raw/."""
    raw_dir = Path("raw")
    rules_dir = Path("rules")
    rules_dir.mkdir(exist_ok=True)
    
    if not raw_dir.exists():
        logger.error("raw/ directory not found. Run scrape.py first.")
        return
    
    # Find all HTML files
    html_files = list(raw_dir.rglob("**/index.html"))
    
    if not html_files:
        logger.warning("No HTML files found in raw/")
        return
    
    logger.info(f"Found {len(html_files)} HTML files to process")
    
    for html_file in html_files:
        rule = extract_rule(html_file)
        
        if rule:
            # Save rule
            site_name = html_file.parent.name
            rule_file = rules_dir / f"{site_name}.json"
            rule_file.write_text(json.dumps(rule, indent=2))
            logger.info(f"Saved rule: {rule_file}")

if __name__ == "__main__":
    main()

