# CMPSuite - Consent Management Pipeline

A three-stage pipeline that automatically generates Consent-O-Matic rules from pharmacy websites and provides in-browser privacy alerts for potential data leaks.

## Overview

This prototype consists of:

1. **Web UI** - Browser-based dashboard for managing the entire pipeline
2. **Scraper** - Captures full HTML, CSS, and JavaScript from target sites
3. **Banner Detector** - Identifies consent banners and extracts stable CSS selectors
4. **Rule Generator** - Clusters rules by family and validates them
5. **MITM Proxy** - Intercepts requests and flags potential data leaks
6. **Chrome Extension** - Displays privacy alerts in the browser

## Installation

### Prerequisites

- Python 3.8+
- Chrome/Chromium browser
- Node.js (for WebSocket support in proxy)

### Setup

1. Install Python dependencies:
```bash
pip install -r requirements.txt
```

2. Install mitmproxy CA certificate:
```bash
# Start mitmproxy once to generate certificate
python proxy.py

# On Windows, install the certificate from:
# %USERPROFILE%\.mitmproxy\mitmproxy-ca-cert.pem
# 
# Or use mitmproxy's built-in installer:
# mitmdump --set confdir=~/.mitmproxy
# Then follow instructions to install CA cert in Chrome
```

3. Load Chrome extension:
   - Open Chrome and go to `chrome://extensions/`
   - Enable "Developer mode"
   - Click "Load unpacked"
   - Select the `privacy-watcher/` directory

## Usage

### Web UI (Recommended)

Start the web interface:
```bash
python app.py
```

Then open `http://localhost:5000` in your browser. The web UI provides:
- **Site Management**: Add, view, and delete target URLs
- **Pipeline Control**: Run individual stages or the entire pipeline
- **Results Viewer**: Browse scraped sites, rules, and rule families
- **Live Logs**: Real-time log streaming via WebSocket
- **Rule Editor**: View and edit generated rules

### Command Line Usage

### Stage 1: Scraping

1. Add target URLs to `sites.txt` (one per line):
```
https://example-pharmacy.com
https://another-pharmacy.com
```

2. Run the scraper:
```bash
python scrape.py
```

This will:
- Open each URL in Chrome
- Wait for network idle
- Scroll to trigger lazy loading
- Save HTML, CSS, and JS files to `raw/<domain>_<timestamp>/`

### Stage 2: Banner Detection

Run the detector:
```bash
python detect.py
```

This will:
- Scan HTML files for consent banners using keyword matching and DOM heuristics
- Extract stable CSS selectors (preferring IDs, then classes, then element paths)
- Generate Consent-O-Matic rule JSON files in `rules/`

### Stage 3: Rule Clustering & Validation

Run the clusterer:
```bash
python cluster.py
```

This will:
- Group rules by identical detector patterns
- Merge rules into family files (e.g., `OneTrust.json`, `CookieYes.json`)
- Validate rules by loading HTML and checking if banners disappear
- Save results to `families/`

### Stage 4: Privacy Monitoring

1. Start the MITM proxy:
```bash
python proxy.py
```

2. Configure Chrome to use the proxy:
   - Go to Chrome settings → Advanced → System → Open proxy settings
   - Or use a proxy extension like "Proxy SwitchyOmega"
   - Set HTTP/HTTPS proxy to `127.0.0.1:8080`

3. The extension will automatically:
   - Connect to the proxy via WebSocket
   - Display alerts when invalid emails or non-Canadian phone numbers are detected
   - Show a dismissible banner at the top of the page

## Workflow

```
1. Add URLs to sites.txt
2. python scrape.py      → raw/<site>.html
3. python detect.py       → rules/<site>.json
4. python cluster.py      → families/<family>.json
5. Load families/*.json into Consent-O-Matic
6. python proxy.py        → Start monitoring
7. Load privacy-watcher/ extension
```

## Testing Checklist

- [ ] Verify proxy captures HTTPS traffic (check mitmproxy console)
- [ ] Confirm extension receives flag for malformed email
- [ ] Open test pharmacy page in incognito, ensure banner vanishes automatically
- [ ] Reload page after clearing cookies – rule should still fire
- [ ] Test with intentionally invalid email in form submission
- [ ] Test with non-Canadian phone number

## Directory Structure

```
CMPSuite/
├── raw/                  # Scraped HTML files
├── rules/                # Individual site rules
├── families/             # Clustered family rules
├── logs/                 # Log files
├── templates/            # Web UI templates
│   └── dashboard.html    # Main dashboard
├── privacy-watcher/      # Chrome extension
│   ├── manifest.json
│   ├── background.js
│   ├── content.js
│   ├── popup.html
│   └── popup.js
├── app.py                # Web UI server (Flask)
├── scrape.py             # Stage 1: Scraper
├── detect.py             # Stage 2: Banner detector
├── cluster.py            # Stage 3: Rule generator
├── proxy.py              # MITM proxy
├── sites.txt             # Target URLs
├── requirements.txt      # Python dependencies
├── start_ui.bat          # Windows startup script
├── start_ui.sh           # Linux/Mac startup script
└── README.md
```

## Configuration

### Scraper Options

- User agent rotation: Edit `USER_AGENTS` list in `scrape.py`
- Wait times: Adjust `random.uniform()` calls for network idle
- Headless mode: Set `headless=True` in `setup_driver()` (may trigger bot detection)

### Detector Options

- Keyword sensitivity: Modify `CONSENT_KEYWORDS` and `BUTTON_KEYWORDS` in `detect.py`
- Selector scoring: Adjust thresholds in `score_selector()` function
- Banner candidate threshold: Change `score >= 15` in `find_banner_candidates()`

### Proxy Options

- Port: Change `listen_port=8080` in `proxy.py`
- WebSocket port: Change `8765` in `proxy.py` and `background.js`
- Email/phone regex: Modify regex patterns in `proxy.py`

## Troubleshooting

### Scraper fails to load page
- Site may be detecting bots → scraper automatically retries with visible browser
- Check `logs/scrape_*.log` for detailed errors
- Try increasing wait times

### Detector finds no banners
- Banner may be loaded via JavaScript after page load
- Check if banner appears in saved HTML
- Manually inspect `raw/<site>/index.html`

### Rule validation fails
- Selector may be too specific or too generic
- Check browser console in validation test
- Manually test selector in browser DevTools

### Extension doesn't show alerts
- Verify WebSocket connection: check extension popup
- Check proxy is running: `python proxy.py`
- Verify Chrome is using proxy: check network requests in DevTools
- Check `logs/proxy.log` for errors

### MITM proxy certificate errors
- Install CA certificate in Chrome trusted store
- On Windows: Import `mitmproxy-ca-cert.pem` into "Trusted Root Certification Authorities"
- Restart Chrome after installing certificate

## Notes

- Icon files (`icon16.png`, `icon48.png`, `icon128.png`) are placeholders. Replace with actual icons.
- The system is designed to be modular – failures in one stage don't break others
- All scripts log to `logs/` directory for debugging
- Rules are saved with timestamps for replay capability

## License

This is a prototype system for research and development purposes.

