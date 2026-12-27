# Changelog

## Stintory 1.1.0 — Tracking, project pricing and backups

[Download for Windows](https://github.com/benovidla/stintory/releases/download/v1.1.0/Stintory-1.1.0-Windows.zip) · [Download for macOS](https://github.com/benovidla/stintory/releases/download/v1.1.0/Stintory-1.1.0-macOS.zip)

**One app per platform.** The four Linked and Resident downloads from 1.0.0 Beta have been replaced by two ZIPs. Both modes are included in each ZIP.

### What changed since 1.0.0 Beta

- **Startup and shutdown.** On Windows, switch modes in Overview. Linked starts and closes with Resolve by default. Turn off automatic closing to keep reviewing your work. The desktop shortcut starts Stintory immediately. The scheduled check for taskbar and Start menu launches can take up to a minute. Resident starts at login. On macOS, choose the mode in the installer and use the combined Dock launcher for Linked.
- **Tracking interruptions.** Windows can use the active Resolve window and matching project title during scripting outages. Review uncertain intervals before assigning them to a project. A local activity log and tracking audit help identify gaps. Some time may still be missed.
- **Privacy and notifications.** Pause tracking, ignore individual projects, silence notification sounds from Overview and reopen the dashboard from the tray. Ignoring a project disables the Windows fallback to protect excluded work.
- **Rendering.** See render time separately and import completed jobs when the Deliver API supplies durations. Imported durations are informational. Choose full, half, custom or unpaid rates for tracked rendering within sessions.
- **Pricing and reports.** Hourly billing remains the default. Set an optional fixed fee for a whole project, track budgets and alerts, filter by project status and review earnings, history and activity by date. Fresh installs start at zero. Set your hourly rate before tracking.
- **History.** Existing session history migrates to SQLite on first use. The installer backs up existing data before upgrading. Daily snapshots, manual backups and restore are available for saved sessions.



## 1.0.0 — First public beta

- Automatic project and timeline tracking, project manager pause, idle and foreground detection, crash checkpoints and compatibility checks.
- Linked and Resident launch profiles for Windows and macOS; manual history review, mini timer and hide to tray.
- Retry stale startup connections and restart the isolated probe after repeated API failures. Resume after returning to Resolve without requiring a new input event if still within the idle limit.
- Switch UI language immediately without resetting the current session. Independent invoice languages, 20 UI locales, 53 currencies and historical rates.
- Nine themes, Steel as default, vector Stintory branding and multi-resolution icons.
- PDF invoices, CSV/HTML reports, source installers, license notices and English documentation.

Windows Linked was tested by the maintainer during private development; this public beta still needs native retesting. Other profiles are experimental.

