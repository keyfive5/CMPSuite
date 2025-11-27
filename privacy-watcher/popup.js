/**
 * Popup Script
 * Shows connection status and allows manual connection check.
 */

document.addEventListener("DOMContentLoaded", () => {
  const statusDiv = document.getElementById("status");
  const checkBtn = document.getElementById("checkBtn");
  
  function updateStatus(connected) {
    if (connected) {
      statusDiv.textContent = "Connected to proxy";
      statusDiv.className = "status connected";
    } else {
      statusDiv.textContent = "Disconnected from proxy";
      statusDiv.className = "status disconnected";
    }
  }
  
  // Check connection status
  function checkConnection() {
    chrome.runtime.sendMessage({ type: "check_connection" }, (response) => {
      if (chrome.runtime.lastError) {
        updateStatus(false);
      } else {
        updateStatus(response.connected);
      }
    });
  }
  
  // Initial check
  checkConnection();
  
  // Button handler
  checkBtn.addEventListener("click", checkConnection);
  
  // Listen for connection status changes
  chrome.runtime.onMessage.addListener((message) => {
    if (message.type === "proxy_connected") {
      updateStatus(message.status);
    }
  });
});

