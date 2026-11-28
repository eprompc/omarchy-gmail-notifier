.pragma library

function visibleAccounts(accounts) {
  if (!Array.isArray(accounts)) return []
  return accounts.filter(function(account) {
    return account.enabled !== false && messageCount(account) > 0
  })
}

function enabledAccounts(accounts) {
  if (!Array.isArray(accounts)) return []
  return accounts.filter(function(account) { return account.enabled !== false })
}

function accountById(accounts, id) {
  if (!Array.isArray(accounts)) return null
  for (var i = 0; i < accounts.length; i++) {
    if (accounts[i].id === id) return accounts[i]
  }
  return null
}

function destinationAppName(account) {
  var app = account && account.open_destination && account.open_destination.app
  if (typeof app !== "string") return ""
  switch (app.replace(/-flatpak$/, "")) {
  case "chrome": return "Chrome"
  case "chromium": return "Chromium"
  case "firefox": return "Firefox"
  case "zen": return "Zen"
  case "brave": return "Brave"
  case "vivaldi": return "Vivaldi"
  case "ferdium": return "Ferdium"
  default: return ""
  }
}

function messageCount(account) {
  if (!account) return 0
  if (Number.isFinite(Number(account.unread_count))) return Number(account.unread_count)
  if (!Array.isArray(account.messages)) return 0
  return account.messages.length
}

function normalizedInitial(value, email) {
  var candidate = String(value || "").trim()
  if (candidate.length > 0) return candidate.toLocaleUpperCase()
  var local = String(email || "").split("@")[0]
  return local.length > 0 ? local.substring(0, 1).toLocaleUpperCase() : "?"
}

// WidgetButton owns its tooltip Text item, so escape network-derived values
// before handing them to Omarchy components that may use AutoText.
function escapeMarkup(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
}


// Shared timestamps keep all monitor instances on the same flash phase.
function isAlertActive(alert, now) {
  return !!alert && !!alert.event_id && alert.acknowledged !== true
    && (Number(alert.expires_at) === 0 || Number(alert.expires_at) > now)
}

function alertPhase(alert, now) {
  return Math.floor((now - Number((alert || {}).started_at || 0)) / 500) % 2 === 0
}
