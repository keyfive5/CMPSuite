/**
 * Content Script
 * Injects privacy alert banner when flag is detected.
 */

const ALERT_ID = "privacy-watcher-alert";
let currentAlert = null;

/**
 * Create alert banner
 */
function createAlert(flagData) {
  // Remove existing alert if any
  removeAlert();
  
  // Create alert element
  const alert = document.createElement("div");
  alert.id = ALERT_ID;
  alert.className = "privacy-watcher-alert";
  
  // Build message
  const leaks = flagData.leaks || [];
  const messages = leaks.map(leak => {
    if (leak.type === "invalid_email") {
      return "Invalid email format detected";
    } else if (leak.type === "non_canadian_phone") {
      return "Non-Canadian phone number detected";
    }
    return "Potential data leak detected";
  });
  
  const message = messages.join("; ");
  
  alert.innerHTML = `
    <div class="privacy-watcher-content">
      <span class="privacy-watcher-message">
        <strong>⚠️ Privacy Alert:</strong> ${message}
      </span>
      <button class="privacy-watcher-dismiss" id="privacy-watcher-dismiss-btn">
        Dismiss
      </button>
    </div>
  `;
  
  // Add styles
  if (!document.getElementById("privacy-watcher-styles")) {
    const style = document.createElement("style");
    style.id = "privacy-watcher-styles";
    style.textContent = `
      .privacy-watcher-alert {
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        background-color: #dc3545;
        color: white;
        padding: 12px 20px;
        z-index: 999999;
        box-shadow: 0 2px 8px rgba(0,0,0,0.3);
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        font-size: 14px;
        line-height: 1.5;
      }
      .privacy-watcher-content {
        display: flex;
        align-items: center;
        justify-content: space-between;
        max-width: 1200px;
        margin: 0 auto;
      }
      .privacy-watcher-message {
        flex: 1;
        font-weight: 500;
      }
      .privacy-watcher-dismiss {
        background-color: rgba(255,255,255,0.2);
        border: 1px solid rgba(255,255,255,0.3);
        color: white;
        padding: 6px 16px;
        border-radius: 4px;
        cursor: pointer;
        font-size: 13px;
        font-weight: 500;
        margin-left: 16px;
        transition: background-color 0.2s;
      }
      .privacy-watcher-dismiss:hover {
        background-color: rgba(255,255,255,0.3);
      }
      .privacy-watcher-dismiss:active {
        background-color: rgba(255,255,255,0.4);
      }
      body.privacy-watcher-alert-active {
        margin-top: 60px;
      }
    `;
    document.head.appendChild(style);
  }
  
  // Insert at top of body
  document.body.insertBefore(alert, document.body.firstChild);
  document.body.classList.add("privacy-watcher-alert-active");
  
  currentAlert = alert;
  
  // Add dismiss handler
  const dismissBtn = alert.querySelector("#privacy-watcher-dismiss-btn");
  dismissBtn.addEventListener("click", () => {
    removeAlert();
    // Notify background to clear flag
    chrome.runtime.sendMessage({ type: "clear_flag" });
  });
  
  // Auto-dismiss after 30 seconds
  setTimeout(() => {
    if (currentAlert === alert) {
      removeAlert();
    }
  }, 30000);
}

/**
 * Remove alert banner
 */
function removeAlert() {
  const alert = document.getElementById(ALERT_ID);
  if (alert) {
    alert.remove();
    document.body.classList.remove("privacy-watcher-alert-active");
    currentAlert = null;
  }
}

/**
 * Check for existing flag on page load
 */
function checkForFlag() {
  chrome.storage.local.get("privacyFlag", (result) => {
    if (result.privacyFlag) {
      createAlert(result.privacyFlag);
    }
  });
}

/**
 * Listen for form submissions
 */
function setupFormListener() {
  document.addEventListener("submit", (e) => {
    // Check for flag when form is submitted
    chrome.storage.local.get("privacyFlag", (result) => {
      if (result.privacyFlag) {
        // Flag already shown, just ensure it's visible
        if (!currentAlert) {
          createAlert(result.privacyFlag);
        }
      }
    });
  }, true); // Use capture phase
}

// Listen for messages from background script
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "privacy_flag") {
    createAlert(message.data);
  } else if (message.type === "clear_flag") {
    removeAlert();
  }
});

// Initialize
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", () => {
    checkForFlag();
    setupFormListener();
  });
} else {
  checkForFlag();
  setupFormListener();
}

// Also check when page becomes visible (in case of SPA navigation)
if (document.visibilityState === "visible") {
  checkForFlag();
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    checkForFlag();
  }
});

