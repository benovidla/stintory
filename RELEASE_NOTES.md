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

### Installation and testing

Quit both apps, back up your full data folder and extract into a permanent writable folder. Run `INSTALL.bat` on Windows or `INSTALL.command` on macOS. Use Python 3.12 with Tk and DaVinci Resolve Studio with local scripting enabled. See the [installation guide](https://github.com/benovidla/stintory/blob/v1.1.0/README.md#installation).

**Windows 10** was manually tested by the maintainer during development (Linked). **Windows 11 and macOS** are provided for testing and have not been manually verified with Resolve by the maintainer. Automated checks do not replace a real editing session. Compare a short session against a stopwatch before relying on totals for billing.
