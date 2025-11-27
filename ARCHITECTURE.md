# Architecture Overview

## System Design

The CMPSuite prototype is built as a **modular three-stage pipeline** where each stage is isolated. This design ensures that failures in one component don't break the entire system.

## Stage 1: Scraper (`scrape.py`)

### Purpose
Capture complete page state including HTML, CSS, and JavaScript files for offline analysis.

### Components
- **Selenium WebDriver**: Controls Chrome browser
- **User Agent Rotation**: Randomizes browser fingerprint
- **Network Idle Detection**: Waits for all resources to load
- **Resource Downloader**: Saves linked CSS and JS files locally
- **Metadata Storage**: Saves timestamp, user agent, and file list

### Output
```
raw/
  └── <domain>_<timestamp>/
      ├── index.html
      ├── css/
      │   └── <downloaded-css-files>
      ├── js/
      │   └── <downloaded-js-files>
      └── metadata.json
```

### Resilience Features
- Automatic retry with visible browser if headless fails
- Randomized wait times to avoid detection
- Fresh Chrome profile per scrape
- Timestamped outputs for replay capability

## Stage 2: Banner Detector (`detect.py`)

### Purpose
Identify consent banners and extract stable CSS selectors for automation.

### Detection Strategy

#### 1. Keyword Scanning
- Searches for consent-related terms: "cookie", "consent", "privacy", "accept", "reject"
- Case-insensitive matching across element text

#### 2. DOM Heuristics
- **Z-index analysis**: High z-index suggests overlay
- **Position detection**: Fixed/sticky positioning indicates banner
- **Background opacity**: Semi-transparent backgrounds suggest modal
- **Class/ID patterns**: Common banner naming conventions

#### 3. Button Identification
- Scans container for button-like elements
- Matches text against accept/reject/manage keywords
- Prioritizes buttons within detected container

#### 4. Selector Generation
Priority order:
1. **ID selector** (if unique and not auto-generated)
2. **Class combination** (meaningful classes, max 2)
3. **Attribute selector** (data-testid, aria-label, etc.)
4. **Path with nth-child** (last resort, penalized in scoring)

### Output
```json
{
  "detectors": [{"selector": "#cookie-banner"}],
  "methods": [
    {"action": "click", "selector": "#accept-btn"},
    {"action": "hide", "selector": "#cookie-banner"}
  ]
}
```

## Stage 3: Rule Generator (`cluster.py`)

### Purpose
Group similar rules into families and validate their effectiveness.

### Clustering Algorithm
1. **Fingerprinting**: Generate hash from detector selector pattern
2. **Grouping**: Rules with identical fingerprints → same family
3. **Naming**: Extract CMP name from file names or use hash
4. **Merging**: Combine all unique methods from family members

### Validation Process
1. Load HTML file in fresh incognito Chrome
2. Find banner using detector selector
3. Apply all methods (click buttons, hide container)
4. Verify banner disappears within 2 seconds
5. Log success/failure

### Output
```
families/
  ├── OneTrust.json
  ├── CookieYes.json
  ├── Family_abc123.json
  └── validation_results.json
```

## Stage 4: Privacy Monitoring

### MITM Proxy (`proxy.py`)

#### Interception
- Listens on port 8080
- Intercepts all POST requests
- Parses JSON, form-encoded, and multipart data

#### Detection Logic
- **Email validation**: Regex pattern matching
- **Phone validation**: Canadian format vs. international
- **Field name matching**: Looks for "email", "phone", "tel" in field names

#### Communication
- WebSocket server on port 8765
- Broadcasts flags to all connected clients
- Stores flags in request metadata

### Chrome Extension (`privacy-watcher/`)

#### Background Service Worker
- Maintains WebSocket connection to proxy
- Stores current privacy flag in chrome.storage
- Broadcasts flags to all tabs
- Auto-reconnects on disconnect

#### Content Script
- Listens for privacy flags from background
- Injects alert banner at top of page
- Monitors form submissions
- Provides dismiss functionality

#### Alert Banner
- Red background (#dc3545)
- Fixed position, high z-index
- Shows leak type and field name
- Auto-dismisses after 30 seconds
- Manual dismiss button

## Data Flow

```
┌─────────────┐
│  sites.txt  │
└──────┬──────┘
       │
       ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  scrape.py    │───▶│  detect.py │───▶│ cluster.py   │
└─────────────┘     └─────────────┘     └──────┬───────┘
       │                                          │
       ▼                                          ▼
┌─────────────┐                           ┌─────────────┐
│  raw/       │                           │  families/  │
└─────────────┘                           └─────────────┘
                                                 │
                                                 ▼
                                          Consent-O-Matic
                                                 │
                                                 ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  proxy.py   │◀───▶│  Extension   │◀───▶│   Chrome    │
└─────────────┘     └─────────────┘     └─────────────┘
```

## Isolation & Resilience

### Stage Isolation
- Each stage reads from previous stage's output
- No shared state between stages
- Failures are logged but don't propagate

### Error Handling
- **Scraper**: Retries with different browser mode
- **Detector**: Returns None if no banner found (doesn't crash)
- **Clusterer**: Skips validation if HTML missing
- **Proxy**: Continues even if WebSocket fails

### Logging
All stages write to `logs/`:
- `scrape_YYYYMMDD.log` - Scraping operations
- `detect.log` - Banner detection
- `cluster.log` - Clustering and validation
- `proxy.log` - MITM proxy operations

## Extension Points

### Adding New Detection Heuristics
Edit `detect.py`:
- Add keywords to `CONSENT_KEYWORDS`
- Modify `get_computed_style_score()` for new visual patterns
- Adjust `score_selector()` for selector preferences

### Adding New Leak Types
Edit `proxy.py`:
- Add detection function (e.g., `is_ssn()`)
- Update `check_for_leaks()` to call new function
- Add message type in extension `content.js`

### Supporting New CMP Families
- Add family name to `generate_family_name()` in `cluster.py`
- Or let automatic clustering handle it via fingerprinting

## Performance Considerations

- **Scraper**: ~10-30 seconds per site (network dependent)
- **Detector**: <1 second per HTML file
- **Clusterer**: ~5-10 seconds per validation (browser startup)
- **Proxy**: Minimal overhead (<1ms per request)

## Security Notes

- MITM proxy requires CA certificate installation
- Extension only reads flags, doesn't modify requests
- All sensitive data is truncated in logs (first 50 chars)
- WebSocket connection is localhost-only

