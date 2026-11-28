.pragma library

function validId(id) {
  return typeof id === "string" && /^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$/.test(id)
}

function meaningfulName(label) {
  if (typeof label !== "string") return ""
  var name = label.trim()
  if (/^(gmail|[0-9]+|[a-f0-9-]{8,})$/i.test(name)) return ""
  return name
}

function choices(detected, imported, copied, accounts) {
  var services = new Map()
  for (var item of detected.concat(imported, copied)) {
    if (!item || !validId(item.id)) continue
    var known = services.get(item.id)
    if (!known) {
      known = {id: item.id, label: "", isGmail: true, wasActive: false, linkedAccounts: []}
      services.set(item.id, known)
    }
    if (!known.label) known.label = meaningfulName(item.label)
    if (item.active === true) known.wasActive = true
  }
  for (var account of accounts) {
    var saved = account.open_destination
    if (!saved || saved.app !== "ferdium" || !validId(saved.id)) continue
    var service = services.get(saved.id)
    if (!service) {
      service = {id: saved.id, label: "", isGmail: false, wasActive: false, linkedAccounts: []}
      services.set(saved.id, service)
    }
    service.linkedAccounts.push(account.email)
  }

  var results = Array.from(services.values())
  var counts = new Map()
  for (var row of results) {
    var key = row.isGmail ? row.label.toLowerCase() : null
    counts.set(key, (counts.get(key) || 0) + 1)
  }
  var numbered = new Map()
  for (var option of results) {
    var group = option.isGmail ? option.label.toLowerCase() : null
    if (!group || counts.get(group) > 1) {
      var number = (numbered.get(group) || 0) + 1
      numbered.set(group, number)
      option.number = number
    }
  }
  return results
}

// Ferdium exposes this report from its Help menu in both local and server mode.
function fromDebugInfo(text) {
  if (typeof text !== "string" || text.length > 1024 * 1024)
    return {valid: false, services: []}
  var report
  try {
    report = JSON.parse(text)
  } catch (error) {
    return {valid: false, services: []}
  }
  if (!report || !report.ferdium || !Array.isArray(report.ferdium.services))
    return {valid: false, services: []}

  var services = []
  var seen = new Set()
  for (var row of report.ferdium.services) {
    if (!row || row.recipe !== "gmail" || !validId(row.id) || seen.has(row.id))
      continue
    seen.add(row.id)
    services.push({id: row.id, active: row.isActive === true})
    if (services.length === 100) break
  }
  return {valid: true, services: services}
}
