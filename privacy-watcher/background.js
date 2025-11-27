/**
 * Background Service Worker
 * Connects to MITM proxy WebSocket and stores privacy flags.
 */

const WS_URL = "ws://localhost:8765";
let ws = null;
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 10;
const RECONNECT_DELAY = 3000;

// Store current flag
let currentFlag = null;

/**
 * Connect to WebSocket server
 */
function connect() {
  try {
    ws = new WebSocket(WS_URL);
    
    ws.onopen = () => {
      console.log("Connected to privacy proxy");
      reconnectAttempts = 0;
      
      // Connection status will be checked by popup on demand
    };
    
    ws.onmessage = (event) => {
      try {
        const flagData = JSON.parse(event.data);
        console.log("Received privacy flag:", flagData);
        
        // Store flag
        currentFlag = flagData;
        chrome.storage.local.set({ privacyFlag: flagData });
        
        // Notify all tabs
        chrome.tabs.query({}, (tabs) => {
          tabs.forEach(tab => {
            chrome.tabs.sendMessage(tab.id, {
              type: "privacy_flag",
              data: flagData
            }).catch(() => {
              // Ignore errors for tabs that don't have content script
            });
          });
        });
      } catch (e) {
        console.error("Error parsing flag data:", e);
      }
    };
    
    ws.onerror = (error) => {
      console.error("WebSocket error:", error);
    };
    
    ws.onclose = () => {
      console.log("WebSocket closed");
      ws = null;
      currentFlag = null;
      chrome.storage.local.remove("privacyFlag");
      
      // Disconnection status will be checked by popup on demand
      
      // Attempt reconnect
      if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
        reconnectAttempts++;
        console.log(`Reconnecting in ${RECONNECT_DELAY}ms (attempt ${reconnectAttempts})...`);
        setTimeout(connect, RECONNECT_DELAY);
      } else {
        console.error("Max reconnect attempts reached");
      }
    };
    
  } catch (e) {
    console.error("Error connecting to WebSocket:", e);
    setTimeout(connect, RECONNECT_DELAY);
  }
}

/**
 * Clear current flag
 */
function clearFlag() {
  currentFlag = null;
  chrome.storage.local.remove("privacyFlag");
  
  // Notify all tabs
  chrome.tabs.query({}, (tabs) => {
    tabs.forEach(tab => {
      chrome.tabs.sendMessage(tab.id, {
        type: "clear_flag"
      }).catch(() => {});
    });
  });
}

// Listen for messages from content script
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "clear_flag") {
    clearFlag();
    sendResponse({ success: true });
  } else if (message.type === "get_flag") {
    sendResponse({ flag: currentFlag });
  } else if (message.type === "check_connection") {
    sendResponse({ connected: ws !== null && ws.readyState === WebSocket.OPEN });
  }
});

// Initialize connection on startup
chrome.runtime.onStartup.addListener(() => {
  connect();
});

chrome.runtime.onInstalled.addListener(() => {
  connect();
});

// Start connection
connect();

