# Quick Start Guide

## Initial Setup (One-time)

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Set up Chrome extension icons:**
   - See `setup_icons.md` for instructions
   - Or skip for now (extension will work with default icon)

3. **Load Chrome extension:**
   - Open `chrome://extensions/`
   - Enable "Developer mode"
   - Click "Load unpacked"
   - Select the `privacy-watcher/` folder

## Daily Workflow

### Option 1: Web UI (Recommended)

1. **Start the web UI:**
   ```bash
   python app.py
   # Or use: start_ui.bat (Windows) or start_ui.sh (Linux/Mac)
   ```

2. **Open http://localhost:5000** in your browser

3. **Use the dashboard to:**
   - Add sites via the "Site Management" panel
   - Run pipeline stages with one click
   - View results, rules, and validation status
   - Monitor live logs in real-time
   - Edit and preview rules

### Option 2: Command Line

### Step 1: Add Sites to Scrape
Edit `sites.txt` and add URLs (one per line):
```
https://pharmacy1.com
https://pharmacy2.com
```

### Step 2: Scrape Sites
```bash
python scrape.py
```
Output: `raw/<domain>_<timestamp>/index.html`

### Step 3: Detect Banners
```bash
python detect.py
```
Output: `rules/<site>.json`

### Step 4: Cluster & Validate Rules
```bash
python cluster.py
```
Output: `families/<family>.json`

### Step 5: Use Rules in Consent-O-Matic
1. Copy `families/*.json` files
2. Load into Consent-O-Matic's custom rules
3. Test on target sites

## Privacy Monitoring (Optional)

### Start Proxy
```bash
python proxy.py
```

### Configure Chrome Proxy
- Install mitmproxy CA certificate (see README.md)
- Set Chrome to use proxy: `127.0.0.1:8080`
- Or use Proxy SwitchyOmega extension

### Test Privacy Alerts
1. Submit a form with invalid email
2. Extension should show red alert banner
3. Click "Dismiss" to clear alert

## Troubleshooting

**Scraper fails?**
- Check `logs/scrape_*.log`
- Try increasing wait times in `scrape.py`

**No banners detected?**
- Check `raw/<site>/index.html` manually
- Banner may load via JavaScript (not in HTML)

**Extension not connecting?**
- Check proxy is running: `python proxy.py`
- Check extension popup for connection status
- Verify WebSocket port 8765 is not blocked

**Proxy certificate errors?**
- Install mitmproxy CA cert in Chrome
- Location: `%USERPROFILE%\.mitmproxy\mitmproxy-ca-cert.pem`

## Example Test Site

Add a test site to `sites.txt`:
```
https://cookiepedia.co.uk
```

This site has a known consent banner that should be detected.

