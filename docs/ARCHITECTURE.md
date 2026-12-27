# Architecture

`run_tracker.py` parses the launch profile; `__main__.py` manages single-instance and the application lifecycle. `app.py` coordinates one Tk application thread, a tray adapter, and the monitor. `monitor.py` supervises the isolated Resolve probe process, consumes JSON, and restarts failed helpers. `probe.py` discovers locally installed Resolve scripting modules and polls active project, timeline, page, timecode and renders. Capability-aware read calls fail closed on essential API errors and treat timecode/render checks as optional. Detected version and unknown pages are logged locally. `winapi.py` provides Windows and macOS adapters for foreground application, idle, appearance and process detection. It intentionally retains that module name for compatibility.

`state.py` contains the tracking state machine, inactive periods, checkpoint recovery and statistics; `models.py` describes sessions and settings; `store.py` persists committed sessions in SQLite with a compatibility JSON mirror. `dashboard.py` renders aggregated project/timeline information and updates changing rows, not an embedded browser. `i18n.py` loads static catalogs, `invoice.py` supports an independent export locale. `history_window.py`, `settings_window.py`, `csvio.py` and `timesheet.py` provide editing and export.

On Windows, the linked desktop launcher starts Stintory when enabled. A one-minute scheduled check covers other launch paths in Linked mode. Close with Resolve is independent. Resident uses the Windows login entry.

## Known limitations

Project/timeline identification is currently name-based. Renaming creates a new entry; two timelines with the same name can be combined. Cross-project/session times are estimated from periodic sampling, not a per-frame event log. Activity tracking can be imperfect during Resolve modal dialogs or unavailable OS APIs. Local checkpoints do not guarantee durability against disk corruption/power loss. Language catalog does not translate data fields or all diagnostics. Native macOS menu bar and launcher need manual validation. There are no production-signed binaries in this source preview.

Language changes rebuild existing localized dashboard, mini, preferences and history widgets on the Tk thread. Session state and the helper process remain intact. The tray menu resolves labels dynamically.
