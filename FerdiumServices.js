.pragma library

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
    if (!row || row.recipe !== "gmail" || typeof row.id !== "string" ||
        !/^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$/.test(row.id) || seen.has(row.id))
      continue
    seen.add(row.id)
    services.push({id: row.id, active: row.isActive === true})
    if (services.length === 100) break
  }
  return {valid: true, services: services}
}
