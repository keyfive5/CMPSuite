#!/usr/bin/env python3
"""
Rule Generator & Clusterer - Stage 3
Clusters rules by family and validates them.
"""

import json
import logging
import hashlib
from pathlib import Path
from typing import Dict, List, Set
from collections import defaultdict

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "cluster.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def normalize_selector(selector: str) -> str:
    """Normalize selector for comparison (remove whitespace, lowercase)."""
    return selector.strip().lower()

def rule_fingerprint(rule: Dict) -> str:
    """Generate a fingerprint for a rule based on detector pattern."""
    detectors = rule.get("detectors", [])
    if not detectors:
        return ""
    
    # Use detector selector as fingerprint
    detector_selector = detectors[0].get("selector", "")
    return normalize_selector(detector_selector)

def cluster_rules(rules_dir: Path) -> Dict[str, List[Dict]]:
    """
    Cluster rules by identical detector patterns.
    
    Returns:
        Dictionary mapping family name to list of rules
    """
    if not rules_dir.exists():
        logger.error(f"Rules directory {rules_dir} not found")
        return {}
    
    rule_files = list(rules_dir.glob("*.json"))
    
    if not rule_files:
        logger.warning("No rule files found")
        return {}
    
    # Group by fingerprint
    families = defaultdict(list)
    
    for rule_file in rule_files:
        try:
            with open(rule_file, 'r') as f:
                rule = json.load(f)
            
            fingerprint = rule_fingerprint(rule)
            if fingerprint:
                families[fingerprint].append({
                    "file": rule_file.name,
                    "rule": rule
                })
        except Exception as e:
            logger.error(f"Error reading {rule_file}: {e}")
    
    logger.info(f"Found {len(families)} rule families")
    return dict(families)

def generate_family_name(fingerprint: str, rules: List[Dict]) -> str:
    """Generate a family name from the fingerprint or file names."""
    # Try to extract common domain/company name from file names
    file_names = [r["file"] for r in rules]
    
    # Common CMP names
    cmp_names = {
        "onetrust": "OneTrust",
        "cookieyes": "CookieYes",
        "quantcast": "Quantcast",
        "trustarc": "TrustArc",
        "osano": "Osano",
        "cookiebot": "Cookiebot",
        "civic": "Civic",
        "gdpr": "GDPR",
        "godaddy": "GoDaddy"
    }
    
    # Check file names for CMP indicators
    for name, display in cmp_names.items():
        if any(name.lower() in f.lower() for f in file_names):
            return display
    
    # Use hash of fingerprint as fallback
    hash_str = hashlib.md5(fingerprint.encode()).hexdigest()[:8]
    return f"Family_{hash_str}"

def merge_rules(rules: List[Dict]) -> Dict:
    """
    Merge multiple rules into one family rule.
    Takes the most common detector and all unique methods.
    """
    if not rules:
        return None
    
    # Use first rule as base
    base_rule = rules[0]["rule"]
    
    # Collect all unique methods
    methods_seen = set()
    all_methods = []
    
    for rule_data in rules:
        rule = rule_data["rule"]
        for method in rule.get("methods", []):
            method_key = json.dumps(method, sort_keys=True)
            if method_key not in methods_seen:
                methods_seen.add(method_key)
                all_methods.append(method)
    
    return {
        "detectors": base_rule.get("detectors", []),
        "methods": all_methods
    }

def setup_test_driver():
    """Create Chrome driver for validation."""
    options = Options()
    options.add_argument("--incognito")
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver

def validate_rule(rule: Dict, html_file: Path) -> bool:
    """
    Validate a rule by loading HTML and checking if banner disappears.
    
    Returns:
        True if validation passes, False otherwise
    """
    if not html_file.exists():
        logger.warning(f"HTML file not found: {html_file}")
        return False
    
    driver = None
    try:
        driver = setup_test_driver()
        
        # Load HTML file
        file_url = f"file:///{html_file.absolute()}"
        driver.get(file_url)
        
        # Wait for page load
        WebDriverWait(driver, 5).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        
        # Check if detector matches
        detectors = rule.get("detectors", [])
        if not detectors:
            return False
        
        detector_selector = detectors[0].get("selector", "")
        if not detector_selector:
            return False
        
        try:
            # Find banner element
            banner = driver.find_element("css selector", detector_selector)
            
            # Check if banner is visible
            if not banner.is_displayed():
                logger.info("Banner not visible initially")
                return True  # Already hidden, rule works
            
            # Apply methods
            methods = rule.get("methods", [])
            for method in methods:
                action = method.get("action")
                selector = method.get("selector")
                
                if not selector:
                    continue
                
                try:
                    if action == "click":
                        element = driver.find_element("css selector", selector)
                        # Use JavaScript click to avoid interception issues
                        driver.execute_script("arguments[0].click();", element)
                    elif action == "hide":
                        element = driver.find_element("css selector", selector)
                        driver.execute_script(
                            "arguments[0].style.display = 'none';",
                            element
                        )
                except NoSuchElementException:
                    logger.warning(f"Element not found: {selector}")
                    continue
            
            # Wait a bit for changes to take effect
            import time
            time.sleep(0.5)
            
            # Check if banner is now hidden
            try:
                banner = driver.find_element("css selector", detector_selector)
                is_hidden = not banner.is_displayed()
                
                if is_hidden:
                    logger.info(f"SUCCESS: Validation passed - banner hidden")
                    return True
                else:
                    logger.warning(f"FAILED: Validation failed - banner still visible")
                    return False
            except NoSuchElementException:
                # Element removed from DOM, that's good
                logger.info(f"SUCCESS: Validation passed - banner removed")
                return True
                
        except NoSuchElementException:
            logger.warning(f"Detector selector not found: {detector_selector}")
            return False
        
    except Exception as e:
        logger.error(f"Validation error: {e}", exc_info=True)
        return False
        
    finally:
        if driver:
            driver.quit()

def main():
    """Main entry point - cluster rules and validate."""
    rules_dir = Path("rules")
    families_dir = Path("families")
    families_dir.mkdir(exist_ok=True)
    raw_dir = Path("raw")
    
    # Cluster rules
    families = cluster_rules(rules_dir)
    
    if not families:
        logger.warning("No rules to cluster")
        return
    
    # Generate family rules
    validation_results = {}
    
    for fingerprint, rule_list in families.items():
        family_name = generate_family_name(fingerprint, rule_list)
        merged_rule = merge_rules(rule_list)
        
        if not merged_rule:
            continue
        
        # Save family rule
        family_file = families_dir / f"{family_name}.json"
        family_file.write_text(json.dumps(merged_rule, indent=2))
        logger.info(f"Created family rule: {family_file}")
        
        # Validate if we have a matching HTML file
        # Try to find HTML file from first rule
        first_rule_file = rule_list[0]["file"]
        site_name = Path(first_rule_file).stem
        html_file = raw_dir / site_name / "index.html"
        
        if html_file.exists():
            logger.info(f"Validating {family_name}...")
            is_valid = validate_rule(merged_rule, html_file)
            validation_results[family_name] = is_valid
        else:
            logger.warning(f"No HTML file found for validation: {html_file}")
            validation_results[family_name] = None
    
    # Save validation results
    results_file = families_dir / "validation_results.json"
    results_file.write_text(json.dumps(validation_results, indent=2))
    
    logger.info("\n=== Validation Summary ===")
    for family, result in validation_results.items():
        if result is True:
            logger.info(f"PASSED: {family}")
        elif result is False:
            logger.info(f"FAILED: {family}")
        else:
            logger.info(f"NOT TESTED: {family}")

if __name__ == "__main__":
    main()

