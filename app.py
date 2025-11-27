#!/usr/bin/env python3
"""
CMPSuite Web UI - Flask Dashboard
Provides web interface for managing the consent management pipeline.
"""

import os
import json
import subprocess
import threading
import time
from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_from_directory, Response
from flask_socketio import SocketIO, emit
import logging

app = Flask(__name__)
app.config['SECRET_KEY'] = 'cmpsuite-secret-key-change-in-production'
socketio = SocketIO(app, cors_allowed_origins="*")

# Directories
BASE_DIR = Path(__file__).parent
RAW_DIR = BASE_DIR / "raw"
RULES_DIR = BASE_DIR / "rules"
FAMILIES_DIR = BASE_DIR / "families"
LOGS_DIR = BASE_DIR / "logs"
SITES_FILE = BASE_DIR / "sites.txt"

# Pipeline status
pipeline_status = {
    "running": False,
    "stage": None,
    "progress": 0,
    "current_site": None,
    "start_time": None,
    "logs": []
}

# Log file watchers
log_watchers = {}

def read_sites():
    """Read sites from sites.txt."""
    if not SITES_FILE.exists():
        return []
    
    sites = []
    with open(SITES_FILE, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                sites.append(line)
    return sites

def write_sites(sites):
    """Write sites to sites.txt."""
    with open(SITES_FILE, 'w') as f:
        f.write("# Add pharmacy site URLs here, one per line\n")
        f.write("# Example:\n")
        f.write("# https://example-pharmacy.com\n\n")
        for site in sites:
            f.write(f"{site}\n")

def get_scraped_sites():
    """Get list of scraped sites."""
    sites = []
    if RAW_DIR.exists():
        for site_dir in RAW_DIR.iterdir():
            if site_dir.is_dir():
                html_file = site_dir / "index.html"
                metadata_file = site_dir / "metadata.json"
                
                metadata = {}
                if metadata_file.exists():
                    try:
                        with open(metadata_file, 'r') as f:
                            metadata = json.load(f)
                    except:
                        pass
                
                sites.append({
                    "name": site_dir.name,
                    "path": str(site_dir),
                    "html": str(html_file) if html_file.exists() else None,
                    "timestamp": site_dir.name.split('_')[-2] + '_' + site_dir.name.split('_')[-1] if '_' in site_dir.name else "",
                    "metadata": metadata
                })
    return sorted(sites, key=lambda x: x["timestamp"], reverse=True)

def get_rules():
    """Get list of generated rules."""
    rules = []
    if RULES_DIR.exists():
        for rule_file in RULES_DIR.glob("*.json"):
            try:
                with open(rule_file, 'r') as f:
                    rule_data = json.load(f)
                rules.append({
                    "name": rule_file.stem,
                    "path": str(rule_file),
                    "data": rule_data
                })
            except:
                pass
    return sorted(rules, key=lambda x: x["name"], reverse=True)

def get_families():
    """Get list of rule families."""
    families = []
    if FAMILIES_DIR.exists():
        for family_file in FAMILIES_DIR.glob("*.json"):
            if family_file.name == "validation_results.json":
                continue
            try:
                with open(family_file, 'r') as f:
                    family_data = json.load(f)
                families.append({
                    "name": family_file.stem,
                    "path": str(family_file),
                    "data": family_data
                })
            except:
                pass
        
        # Load validation results
        validation_file = FAMILIES_DIR / "validation_results.json"
        if validation_file.exists():
            try:
                with open(validation_file, 'r') as f:
                    validation_results = json.load(f)
                for family in families:
                    family["validation"] = validation_results.get(family["name"])
            except:
                pass
    
    return sorted(families, key=lambda x: x["name"])

def run_pipeline_stage(stage, socketio_instance):
    """Run a pipeline stage and emit logs via WebSocket."""
    global pipeline_status
    
    scripts = {
        "scrape": "scrape.py",
        "detect": "detect.py",
        "cluster": "cluster.py"
    }
    
    script = scripts.get(stage)
    if not script:
        return
    
    pipeline_status["running"] = True
    pipeline_status["stage"] = stage
    pipeline_status["start_time"] = datetime.now().isoformat()
    pipeline_status["logs"] = []  # Clear previous logs
    
    try:
        # Run script and capture output
        process = subprocess.Popen(
            ["python", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True,
            cwd=str(BASE_DIR),
            encoding='utf-8',
            errors='replace'
        )
        
        # Stream output
        for line in iter(process.stdout.readline, ''):
            if line:
                line = line.strip()
                if line:
                    log_entry = {
                        "time": datetime.now().isoformat(),
                        "message": line
                    }
                    pipeline_status["logs"].append(log_entry)
                    # Keep only last 1000 log entries
                    if len(pipeline_status["logs"]) > 1000:
                        pipeline_status["logs"] = pipeline_status["logs"][-1000:]
                    
                    socketio_instance.emit('log', {
                        "stage": stage,
                        "message": line,
                        "time": datetime.now().isoformat()
                    })
        
        process.wait()
        success = process.returncode == 0
        
        pipeline_status["running"] = False
        pipeline_status["stage"] = None
        
        socketio_instance.emit('pipeline_complete', {
            "stage": stage,
            "success": success
        })
        
    except Exception as e:
        pipeline_status["running"] = False
        pipeline_status["stage"] = None
        error_msg = str(e)
        socketio_instance.emit('pipeline_error', {
            "stage": stage,
            "error": error_msg
        })

@app.route('/')
def index():
    """Main dashboard."""
    return render_template('dashboard.html')

@app.route('/api/sites', methods=['GET'])
def api_get_sites():
    """Get list of sites."""
    return jsonify({"sites": read_sites()})

@app.route('/api/sites', methods=['POST'])
def api_add_site():
    """Add a new site."""
    data = request.json
    url = data.get('url', '').strip()
    
    if not url:
        return jsonify({"error": "URL is required"}), 400
    
    sites = read_sites()
    if url not in sites:
        sites.append(url)
        write_sites(sites)
    
    return jsonify({"sites": sites})

@app.route('/api/sites/<int:index>', methods=['DELETE'])
def api_delete_site(index):
    """Delete a site by index."""
    sites = read_sites()
    if 0 <= index < len(sites):
        sites.pop(index)
        write_sites(sites)
        return jsonify({"sites": sites})
    return jsonify({"error": "Invalid index"}), 400

@app.route('/api/scraped', methods=['GET'])
def api_get_scraped():
    """Get list of scraped sites."""
    return jsonify({"sites": get_scraped_sites()})

@app.route('/api/rules', methods=['GET'])
def api_get_rules():
    """Get list of rules."""
    return jsonify({"rules": get_rules()})

@app.route('/api/families', methods=['GET'])
def api_get_families():
    """Get list of rule families."""
    return jsonify({"families": get_families()})

@app.route('/api/pipeline/status', methods=['GET'])
def api_pipeline_status():
    """Get pipeline status."""
    return jsonify(pipeline_status)

@app.route('/api/pipeline/run', methods=['POST'])
def api_run_pipeline():
    """Run a pipeline stage."""
    global pipeline_status
    
    if pipeline_status["running"]:
        return jsonify({"error": "Pipeline is already running"}), 400
    
    data = request.json
    stage = data.get('stage', 'all')
    
    if stage == 'all':
        # Run all stages in sequence
        def run_all():
            for s in ['scrape', 'detect', 'cluster']:
                run_pipeline_stage(s, socketio)
        
        thread = threading.Thread(target=run_all, daemon=True)
        thread.start()
    else:
        thread = threading.Thread(
            target=run_pipeline_stage,
            args=(stage, socketio),
            daemon=True
        )
        thread.start()
    
    return jsonify({"status": "started", "stage": stage})

@app.route('/api/pipeline/stop', methods=['POST'])
def api_stop_pipeline():
    """Stop pipeline (placeholder - would need process management)."""
    # TODO: Implement process termination
    return jsonify({"status": "stopped"})

@app.route('/api/rule/<path:rule_name>', methods=['GET'])
def api_get_rule(rule_name):
    """Get a specific rule."""
    rule_file = RULES_DIR / f"{rule_name}.json"
    if rule_file.exists():
        with open(rule_file, 'r') as f:
            return jsonify(json.load(f))
    return jsonify({"error": "Rule not found"}), 404

@app.route('/api/family/<path:family_name>', methods=['GET'])
def api_get_family(family_name):
    """Get a specific family rule."""
    family_file = FAMILIES_DIR / f"{family_name}.json"
    if family_file.exists():
        with open(family_file, 'r') as f:
            return jsonify(json.load(f))
    return jsonify({"error": "Family not found"}), 404

@app.route('/api/family/<path:family_name>', methods=['PUT'])
def api_update_family(family_name):
    """Update a family rule."""
    family_file = FAMILIES_DIR / f"{family_name}.json"
    if family_file.exists():
        data = request.json
        with open(family_file, 'w') as f:
            json.dump(data, f, indent=2)
        return jsonify({"status": "updated"})
    return jsonify({"error": "Family not found"}), 404

@app.route('/view/<path:site_name>')
def view_site(site_name):
    """View a scraped site."""
    site_dir = RAW_DIR / site_name
    html_file = site_dir / "index.html"
    if html_file.exists():
        return send_from_directory(str(site_dir), "index.html")
    return "Site not found", 404

@socketio.on('connect')
def handle_connect():
    """Handle WebSocket connection."""
    emit('connected', {'data': 'Connected to CMPSuite'})

@socketio.on('disconnect')
def handle_disconnect():
    """Handle WebSocket disconnection."""
    pass

if __name__ == '__main__':
    # Ensure directories exist
    for dir_path in [RAW_DIR, RULES_DIR, FAMILIES_DIR, LOGS_DIR]:
        dir_path.mkdir(exist_ok=True)
    
    # Create templates directory if needed
    templates_dir = BASE_DIR / "templates"
    templates_dir.mkdir(exist_ok=True)
    
    print("Starting CMPSuite Web UI...")
    print("Open http://localhost:5000 in your browser")
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)

