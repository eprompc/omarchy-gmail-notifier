# Changelog

## 0.3.6 — candidate

- Refresh all active accounts when opening the widget. Clicks during an active sweep share that sweep, and clicks during other mail operations request one follow-up refresh.
- Qualify Omarchy theme colors for Qt 6.12 and stack Gmail badges in vertical bars. Preserve the shell button's theme-aware foreground on transparent bars.
- Follow Omarchy's panel handoff when switching with the keyboard. Open from the envelope if no account is selected and keep the panel anchored when an unread badge disappears.
- Load each monitor's panel on first use and encode each shared state update once. A newly connected monitor receives the current revision without triggering a redundant broadcast.
- Reuse polling settings until configuration changes. Keep the existing refresh rules, account settings and Gmail authorizations.

## 0.3.5 — candidate

- Name the selected app on each account’s launch button.
- Keep copied Ferdium service IDs available while editing multiple accounts in the same panel.
- Label Gmail services with their Ferdium names and existing account associations. Mark the service that was active when copied, and show raw IDs only in the manual field.
- Show when a link was sent to Ferdium and document the stable Linux release’s service activation limitation.

## 0.3.4 — candidate

- Scan local Ferdium services in native and Flatpak profile directories, including changes in the active SQLite database.
- Detect custom Gmail websites and use Ferdium’s copied service list when automatic discovery is unavailable. The plugin imports only Gmail service IDs and selects the active Gmail service when available.

## 0.3.3 — candidate

- Choose where each account opens. Supported destinations include Chrome, Chromium, Firefox, Zen, Brave and Vivaldi profiles, Ferdium Gmail services and the default browser.
- Discover browser profiles and local Ferdium services, import Gmail service IDs from a local Ferdium export, or enter a service UUID. Test a destination before saving.
- Open Gmail from the account panel or settings and preserve all accounts, OAuth credentials and existing settings.
- Update the plugin description so the Omarchy listing can show the new feature when published.

## 0.3.2 — candidate, OAuth setup help

- Show a prominent HELP / AYUDA button when the Google client is missing, invalid or unreadable; explain that the plugin itself is installed.
- Add an eight-step English/Spanish Google setup guide with official links, selectable paths/commands, navigation, setup checks and troubleshooting. Follow system language with an English fallback.
- Give saved accounts a separate recovery guide that restores the original client instead of creating a replacement or repeating authorization.
- Detect a saved/restored client without restarting the plugin. Setup checks read local state only and never open OAuth, write the client or modify saved tokens/settings.
- Keep the stable plugin ID, storage schema/paths, Secret Service attributes and Google scope. Add update/recovery regressions and Qt guide rendering checks.

This focused help change builds on the 0.3.1 refresh candidate, so both can be tested together. Release integration must include and validate both changes in order; this document does not mark either candidate accepted on the desktop.

## 0.3.1 — candidate, desktop acceptance pending

- Share network busy state across monitors, disable refresh/load controls during queries, and reject overlapping network requests without building a queue.
- Isolate each account query in a supervised process with a hard deadline; continue to other accounts after a timeout and publish completed accounts incrementally.
- Recover the network worker after unexpected exceptions, give overdue polls priority over details, and schedule the next interval after each completed sweep.
- Keep slow monitor connections outside the service lock; bound snapshot bookkeeping waits and retain account rate-limit backoff.
- Preserve configuration paths, OAuth scope and saved Secret Service authorizations. Private worker requests/results use pipes; desktop IPC remains in process.
- Add refresh burst, multi-monitor busy/idle, stalled process, periodic recovery, state preservation and UI regressions. Desktop acceptance for this candidate is recorded separately in REFRESH_TESTING.md.

## 0.3.0 — 2026-11-06

- Deliver notifications through Gio D-Bus inside the helper process; access credentials with libsecret in process; preserve and synchronize legacy entries for updates and rollback.
- Preserve account initials, sender and subject in transient desktop notifications without placing them in child-process arguments.
- Share an owner-only local service across monitors, with persistent clients, ordered revisions and an action queue.
- Protect configuration edits with short transactions and a private backup; reject invalid state without silently deleting configuration.
- Paginate header details in groups of 50 and reuse cached headers, including inboxes above 500 unread messages.
- Bound network operations and pagination; keep counters when desktop notification delivery fails; recover from rate limits and temporary errors.
- Follow Omarchy's live locale, preserve explicit English/Spanish preferences, update theme handling and stop idle flash clocks.
- Add isolated D-Bus and private-socket integration tests, widget state/queue regressions and Qt 6 syntax checks.
