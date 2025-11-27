#!/usr/bin/env python3
"""
Scraper - Stage 1: HTML Capture
Captures full DOM, CSS files, and script tags from target URLs.
"""

import os
import time
import random
import logging
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
import json

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import requests

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / f"scrape_{datetime.now().strftime('%Y%m%d')}.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# User agents for rotation
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15"
]

def setup_driver(headless=False):
    """Create a Chrome WebDriver with fresh profile."""
    options = Options()
    
    if not headless:
        # Disable headless to avoid bot detection
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
    
    # Randomize user agent
    options.add_argument(f"--user-agent={random.choice(USER_AGENTS)}")
    
    # Additional options for stability
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    
    # Create fresh profile
    profile_path = Path("chrome_profiles") / f"profile_{random.randint(1000, 9999)}"
    profile_path.mkdir(parents=True, exist_ok=True)
    options.add_argument(f"--user-data-dir={profile_path.absolute()}")
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    
    return driver

def wait_for_network_idle(driver, timeout=30):
    """Wait for network to be idle."""
    try:
        # Wait for document ready
        WebDriverWait(driver, timeout).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        
        # Additional wait for network idle
        time.sleep(random.uniform(2, 4))
        
        # Check for jQuery/ajax if present
        try:
            driver.execute_script("""
                if (typeof jQuery !== 'undefined') {
                    return jQuery.active === 0;
                }
                return true;
            """)
        except:
            pass
            
    except Exception as e:
        logger.warning(f"Network idle check failed: {e}")

def download_resource(url, base_url, output_dir):
    """Download a CSS or JS file."""
    try:
        full_url = urljoin(base_url, url)
        response = requests.get(full_url, timeout=10, headers={
            "User-Agent": random.choice(USER_AGENTS)
        })
        response.raise_for_status()
        
        # Determine file extension
        parsed = urlparse(full_url)
        path = parsed.path
        if not path.endswith(('.css', '.js')):
            ext = '.css' if 'css' in response.headers.get('content-type', '') else '.js'
            path += ext
        
        # Save file
        filename = os.path.basename(path) or "resource"
        filepath = output_dir / filename
        filepath.write_bytes(response.content)
        return filename
    except Exception as e:
        logger.warning(f"Failed to download {url}: {e}")
        return None

def scrape_site(url, output_dir=None):
    """
    Scrape a site and save HTML, CSS, and scripts.
    
    Returns:
        Path to saved HTML file, or None if failed
    """
    if output_dir is None:
        output_dir = Path("raw")
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)
    
    # Create site-specific directory
    domain = urlparse(url).netloc.replace(".", "_")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    site_dir = output_dir / f"{domain}_{timestamp}"
    site_dir.mkdir(exist_ok=True)
    
    logger.info(f"Scraping {url} -> {site_dir}")
    
    driver = None
    try:
        # Try headless first, fall back to visible if needed
        headless = True
        for attempt in range(2):
            try:
                driver = setup_driver(headless=headless)
                driver.get(url)
                
                # Wait for page load
                wait_for_network_idle(driver)
                
                # Scroll to bottom to trigger lazy loading
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(random.uniform(1, 2))
                driver.execute_script("window.scrollTo(0, 0);")
                time.sleep(random.uniform(0.5, 1))
                
                # Get page source
                html = driver.page_source
                break
                
            except Exception as e:
                logger.warning(f"Attempt {attempt + 1} failed: {e}")
                if driver:
                    driver.quit()
                if attempt == 0:
                    headless = False
                    logger.info("Retrying with visible browser...")
                else:
                    raise
        
        # Parse HTML
        soup = BeautifulSoup(html, 'lxml')
        
        # Download CSS files
        css_dir = site_dir / "css"
        css_dir.mkdir(exist_ok=True)
        css_files = []
        for link in soup.find_all('link', rel='stylesheet'):
            href = link.get('href')
            if href:
                filename = download_resource(href, url, css_dir)
                if filename:
                    css_files.append(f"css/{filename}")
                    link['href'] = f"css/{filename}"
        
        # Download JS files
        js_dir = site_dir / "js"
        js_dir.mkdir(exist_ok=True)
        js_files = []
        for script in soup.find_all('script', src=True):
            src = script.get('src')
            if src:
                filename = download_resource(src, url, js_dir)
                if filename:
                    js_files.append(f"js/{filename}")
                    script['src'] = f"js/{filename}"
        
        # Save HTML
        html_file = site_dir / "index.html"
        html_file.write_text(str(soup), encoding='utf-8')
        
        # Save metadata
        metadata = {
            "url": url,
            "timestamp": timestamp,
            "user_agent": driver.execute_script("return navigator.userAgent"),
            "css_files": css_files,
            "js_files": js_files
        }
        (site_dir / "metadata.json").write_text(json.dumps(metadata, indent=2))
        
        logger.info(f"Successfully scraped {url}")
        return html_file
        
    except Exception as e:
        logger.error(f"Failed to scrape {url}: {e}", exc_info=True)
        return None
        
    finally:
        if driver:
            driver.quit()

def main():
    """Main entry point - read sites.txt and scrape each URL."""
    sites_file = Path("sites.txt")
    if not sites_file.exists():
        logger.error("sites.txt not found. Please create it with one URL per line.")
        return
    
    urls = []
    with open(sites_file, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                urls.append(line)
    
    if not urls:
        logger.warning("No URLs found in sites.txt")
        return
    
    logger.info(f"Found {len(urls)} URLs to scrape")
    
    for url in urls:
        result = scrape_site(url)
        if result:
            logger.info(f"SUCCESS: {url} -> {result}")
        else:
            logger.error(f"FAILED: {url}")
        
        # Random delay between sites
        if url != urls[-1]:
            delay = random.uniform(3, 6)
            logger.info(f"Waiting {delay:.1f}s before next site...")
            time.sleep(delay)

if __name__ == "__main__":
    main()

