#!/usr/bin/env python3
"""
MITM Proxy - Privacy Alert System
Intercepts requests and flags potential data leaks (invalid email/non-Canadian phone).
"""

import json
import re
import logging
import asyncio
from pathlib import Path
from typing import Optional

from mitmproxy import http, options
from mitmproxy.tools.dump import DumpMaster
import websockets
import threading

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "proxy.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Email regex (basic validation)
EMAIL_REGEX = re.compile(
    r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
)

# Canadian phone number regex (starts with +1 or 1, then area code)
CANADIAN_PHONE_REGEX = re.compile(
    r'^(\+?1[-.\s]?)?\(?([2-9]\d{2})\)?[-.\s]?([2-9]\d{2})[-.\s]?(\d{4})$'
)

# Non-Canadian phone regex (has country code but not +1)
NON_CANADIAN_PHONE_REGEX = re.compile(
    r'^\+([2-9]\d{1,2})'  # Starts with + and country code (not 1)
)

# WebSocket server for extension communication
websocket_clients = set()
websocket_server = None

def is_valid_email(email: str) -> bool:
    """Check if email is valid."""
    if not email or len(email) > 254:
        return False
    return bool(EMAIL_REGEX.match(email.strip()))

def is_canadian_phone(phone: str) -> bool:
    """Check if phone number is Canadian."""
    if not phone:
        return False
    phone_clean = re.sub(r'[\s\-\(\)]', '', phone)
    return bool(CANADIAN_PHONE_REGEX.match(phone_clean))

def is_non_canadian_phone(phone: str) -> bool:
    """Check if phone has non-Canadian country code."""
    if not phone:
        return False
    return bool(NON_CANADIAN_PHONE_REGEX.match(phone.strip()))

def extract_fields_from_json(data: dict, path: str = "") -> list:
    """Recursively extract all string values from JSON."""
    fields = []
    
    for key, value in data.items():
        current_path = f"{path}.{key}" if path else key
        
        if isinstance(value, dict):
            fields.extend(extract_fields_from_json(value, current_path))
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, dict):
                    fields.extend(extract_fields_from_json(item, f"{current_path}[{i}]"))
                elif isinstance(item, str):
                    fields.append((f"{current_path}[{i}]", item))
        elif isinstance(value, str):
            fields.append((current_path, value))
    
    return fields

def extract_fields_from_form(data: bytes) -> list:
    """Extract fields from form-encoded data."""
    fields = []
    try:
        # Parse form data
        pairs = data.decode('utf-8', errors='ignore').split('&')
        for pair in pairs:
            if '=' in pair:
                key, value = pair.split('=', 1)
                key = key.replace('+', ' ').replace('%20', ' ')
                value = value.replace('+', ' ').replace('%20', ' ')
                # URL decode basic characters
                import urllib.parse
                key = urllib.parse.unquote(key)
                value = urllib.parse.unquote(value)
                fields.append((key, value))
    except Exception as e:
        logger.warning(f"Error parsing form data: {e}")
    
    return fields

def check_for_leaks(fields: list) -> Optional[dict]:
    """
    Check fields for potential data leaks.
    
    Returns:
        Dictionary with leak info if found, None otherwise
    """
    leaks = []
    
    for field_name, field_value in fields:
        if not field_value:
            continue
        
        # Check email
        if 'email' in field_name.lower() or '@' in field_value:
            if not is_valid_email(field_value):
                leaks.append({
                    "type": "invalid_email",
                    "field": field_name,
                    "value": field_value[:50]  # Truncate for privacy
                })
        
        # Check phone
        if any(keyword in field_name.lower() for keyword in ['phone', 'tel', 'mobile', 'cell']):
            if is_non_canadian_phone(field_value):
                leaks.append({
                    "type": "non_canadian_phone",
                    "field": field_name,
                    "value": field_value[:50]
                })
    
    if leaks:
        return {
            "leaks": leaks,
            "timestamp": str(Path(__file__).stat().st_mtime)  # Simple timestamp
        }
    
    return None

async def broadcast_flag(flag_data: dict):
    """Broadcast flag to all connected WebSocket clients."""
    if not websocket_clients:
        return
    
    message = json.dumps(flag_data)
    disconnected = set()
    
    for client in websocket_clients:
        try:
            await client.send(message)
        except Exception as e:
            logger.warning(f"Error sending to client: {e}")
            disconnected.add(client)
    
    # Remove disconnected clients
    websocket_clients.difference_update(disconnected)

def send_flag_sync(flag_data: dict):
    """Synchronous wrapper for async broadcast."""
    if websocket_clients:
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(broadcast_flag(flag_data))
            loop.close()
        except Exception as e:
            logger.error(f"Error in WebSocket broadcast: {e}")

class PrivacyInterceptor:
    """MITM proxy addon for intercepting and flagging requests."""
    
    def request(self, flow: http.HTTPFlow) -> None:
        """Intercept outgoing requests."""
        # Only check POST requests
        if flow.request.method != "POST":
            return
        
        # Check content type
        content_type = flow.request.headers.get("content-type", "").lower()
        
        fields = []
        
        # Parse JSON
        if "application/json" in content_type:
            try:
                data = json.loads(flow.request.content)
                fields = extract_fields_from_json(data)
            except json.JSONDecodeError:
                pass
        
        # Parse form data
        elif "application/x-www-form-urlencoded" in content_type:
            fields = extract_fields_from_form(flow.request.content)
        
        # Parse multipart form
        elif "multipart/form-data" in content_type:
            # For multipart, we'd need to parse it properly
            # For now, just check the raw content for email patterns
            content_str = flow.request.content.decode('utf-8', errors='ignore')
            if '@' in content_str:
                # Try to extract email-like strings
                email_matches = re.findall(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', content_str)
                for email in email_matches:
                    fields.append(("email", email))
        
        # Check for leaks
        if fields:
            leak_info = check_for_leaks(fields)
            if leak_info:
                logger.warning(f"Potential data leak detected: {leak_info}")
                
                # Store flag in flow metadata for response handler
                flow.metadata["privacy_flag"] = leak_info
                
                # Broadcast to extension
                send_flag_sync(leak_info)
    
    def response(self, flow: http.HTTPFlow) -> None:
        """Handle response (currently just for logging)."""
        if "privacy_flag" in flow.metadata:
            logger.info(f"Flagged request to {flow.request.pretty_url}")

async def websocket_server_handler(websocket, path):
    """Handle WebSocket connections from extension."""
    logger.info(f"Extension connected: {websocket.remote_address}")
    websocket_clients.add(websocket)
    
    try:
        # Keep connection alive
        await websocket.wait_closed()
    except Exception as e:
        logger.warning(f"WebSocket error: {e}")
    finally:
        websocket_clients.discard(websocket)
        logger.info(f"Extension disconnected: {websocket.remote_address}")

def start_websocket_server():
    """Start WebSocket server in background thread."""
    global websocket_server
    
    async def run_server():
        global websocket_server
        websocket_server = await websockets.serve(
            websocket_server_handler,
            "localhost",
            8765
        )
        logger.info("WebSocket server started on ws://localhost:8765")
        await websocket_server.wait_closed()
    
    def run_in_thread():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_server())
    
    thread = threading.Thread(target=run_in_thread, daemon=True)
    thread.start()
    return thread

def main():
    """Main entry point - start MITM proxy."""
    logger.info("Starting MITM proxy on port 8080...")
    logger.info("Make sure to install the CA certificate in Chrome!")
    logger.info("WebSocket server will be available at ws://localhost:8765")
    
    # Start WebSocket server
    start_websocket_server()
    
    # Configure mitmproxy
    opts = options.Options(listen_port=8080)
    
    # Create addon
    addon = PrivacyInterceptor()
    
    # Start proxy
    master = DumpMaster(opts)
    master.addons.add(addon)
    
    try:
        logger.info("Proxy running. Press Ctrl+C to stop.")
        master.run()
    except KeyboardInterrupt:
        logger.info("Shutting down proxy...")
    finally:
        if websocket_server:
            websocket_server.close()

if __name__ == "__main__":
    main()

