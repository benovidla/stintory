<div align="center">
  <img src="docs/brand-banner.svg" alt="Stintory" width="760">
  <p>Automatic time tracking for DaVinci Resolve Studio. Track projects and timelines, analyze your workflow, and create professional invoices. Free, open source, and privacy-friendly.</p>
  <p><strong>Windows · macOS · MIT · v1.1.0</strong></p>
</div>


## Stintory 1.1.0 — Tracking, project pricing and backups

[Download for Windows](https://github.com/benovidla/stintory/releases/download/v1.1.0/Stintory-1.1.0-Windows.zip) · [Download for macOS](https://github.com/benovidla/stintory/releases/download/v1.1.0/Stintory-1.1.0-macOS.zip)

**One app per platform.** The four Linked and Resident downloads from 1.0.0 Beta have been replaced by two ZIPs. Both modes are included in each ZIP.

[All releases](https://github.com/benovidla/stintory/releases) · [SHA-256 checksums](https://github.com/benovidla/stintory/releases/download/v1.1.0/Stintory-1.1.0-SHA256.txt) · [What's new](RELEASE_NOTES.md)

**Windows 10** was manually tested by the maintainer during development (Linked). **Windows 11 and macOS** are provided for testing and have not been manually verified with Resolve by the maintainer. Automated checks do not replace a real editing session. Compare a short session against a stopwatch before relying on totals for billing.

## Installation

1. Install Python 3.12 with pip and Tk from [python.org](https://www.python.org/downloads/). On Windows enable Add Python to PATH. The source installers require internet access to install dependencies. They are unsigned.
2. In DaVinci Resolve Studio → Preferences → System → General, set External scripting using to Local. Restart Resolve after changing it. The Free edition is not a supported target.
3. Quit Resolve and Stintory, including the tray icon. Back up the entire data folder before upgrading. Extract the full ZIP into a permanent, writable folder. Do not run it inside the archive.
4. Follow the platform steps below. Before editing, verify your project, tracking status, history and rates.

### Windows

[**Windows quick start guide**](docs/WINDOWS.md) · Installation, startup modes, billing and backups

<details>
<summary>Other languages</summary>

[Slovenčina – návod pre Windows](QUICKSTART-SK.txt)

</details>

Run `INSTALL.bat` for Linked. Open Resolve with the linked desktop shortcut. The original taskbar and Start menu icons rely on a short scheduled check every minute. If tracking does not start, quit both apps and run `REPAIR-LINKED.bat`. To remove the check, run `DISABLE-LINKED-CHECK.bat`.

Switch to Resident in Overview to run at login. Switching back disables login startup. Linked has independent start and close switches, both on by default. Turn off Close with Resolve to keep the panel open. Open `run.bat` to review past sessions.

### macOS (experimental)

Run `bash INSTALL.command` in the extracted Stintory directory (or `bash setup_mac.command` from source). Select Linked or Resident. To change mode, quit both apps and rerun setup.

Linked mode creates `~/Applications/DaVinci Resolve + Stintory.app`. Open this launcher (drag it into the Dock if desired), not the original Resolve icon. The signed Resolve bundle is never altered. Resident mode starts a user LaunchAgent and creates `~/Applications/Stintory.app` to open the panel.

`disable_login.command` unloads the LaunchAgent. `review_history.command` opens the dashboard even without Resolve. If macOS blocks an unsigned launcher, inspect the source and use Apple's approved per-app Open flow if you trust it; do not disable Gatekeeper globally.

Mac native idle/foreground detection uses Quartz and NSWorkspace; installed menu-bar integration uses pystray. If the icon is unavailable the app opens its panel; reopening the launcher opens the existing instance. Some native interactions are not yet verified. See `docs/TESTING.md`.

## Tracking and billing

- **Startup and shutdown.** On Windows, switch modes in Overview. Linked starts and closes with Resolve by default. Turn off automatic closing to keep reviewing your work. The desktop shortcut starts Stintory immediately. The scheduled check for taskbar and Start menu launches can take up to a minute. Resident starts at login. On macOS, choose the mode in the installer and use the combined Dock launcher for Linked.
- **Tracking interruptions.** Windows can use the active Resolve window and matching project title during scripting outages. Review uncertain intervals before assigning them to a project. A local activity log and tracking audit help identify gaps. Some time may still be missed.
- **Privacy and notifications.** Pause tracking, ignore individual projects, silence notification sounds from Overview and reopen the dashboard from the tray. Ignoring a project disables the Windows fallback to protect excluded work.
- **Rendering.** See render time separately and import completed jobs when the Deliver API supplies durations. Imported durations are informational. Choose full, half, custom or unpaid rates for tracked rendering within sessions.
- **Pricing and reports.** Hourly billing remains the default. Set an optional fixed fee for a whole project, track budgets and alerts, filter by project status and review earnings, history and activity by date. Fresh installs start at zero. Set your hourly rate before tracking.
- **History.** Existing session history migrates to SQLite on first use. The installer backs up existing data before upgrading. Daily snapshots, manual backups and restore are available for saved sessions.


Set a rate before your first session. Use distinct project names across libraries. Project totals are grouped by name. Check Review time for gaps and overlaps before invoicing. Render queue time may overlap tracked activity. Never add the two totals together. Some newer controls use English outside Slovak.

## Local data and upgrades

- Windows uses `%APPDATA%\ResolveEditTracker` and macOS uses `~/Library/Application Support/Stintory`.
- Once migrated, `history.sqlite3` is authoritative. The JSON mirror alone is not a complete backup. Copy the full folder with Stintory closed. Do not alternate between old and new builds.
- Archives exclude personal settings, history, rates and invoices. Demo mode uses temporary data. Diagnostics are stored locally. Review exports before sharing them.
- [Compatibility](docs/COMPATIBILITY.md) · [Testing](docs/TESTING.md)

## Build & test

Source installers are the supported distribution format of this release. The tracker uses capability-based API checks, source publication safeguards, tray hiding, on-demand review, Project Manager pause, Linked launch, multi-currency billing, and atomic history saves. Unreadable history is not overwritten. Back up your data before upgrading. A corrupt checkpoint is quarantined for inspection. To build standalone native bundles on your own OS, use `build_exe.bat` or `bash build_mac.command`. The Windows build includes a separate `StintoryProbe.exe`; keep the whole `dist/Stintory` directory intact. Mac builds create an unsigned/not notarized `.app` for local testing. Use explicit `--resident` or `--with-resolve --wait-resolve` flags for built executables; source installers handle login and shortcut integration automatically. GitHub Actions includes test and optional native-build workflows. Native builds must be tested and signed/notarized before being advertised as stable downloads.

```sh
python -m pip install -r requirements.txt
python run_tracker.py --simulate --no-tray
python scripts/test_all.py
```

Linux CI requires Xvfb, Tk and suitable system fonts; Linux itself is not a supported Resolve tracking platform. Read the [release notes](RELEASE_NOTES.md) and [test results](docs/TEST-RESULTS.md). See [contributing](CONTRIBUTING.md), [architecture](docs/ARCHITECTURE.md), [testing](docs/TESTING.md) and [credits](CREDITS.md).

## License

MIT for project code, subject to third-party terms. See [LICENSE](LICENSE), [CREDITS.md](CREDITS.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Stintory is an independent community project, not affiliated with or endorsed by Blackmagic Design. DaVinci Resolve is a trademark of Blackmagic Design. The project does not bundle DaVinci Resolve, its scripting libraries, or commercial tracker assets.

Source ZIPs do not include the proprietary Resolve SDK, Python runtime or dependency wheels. Native binaries are for private development only until dependency notices, redistribution obligations and signing are reviewed. See [brand assets](docs/BRAND.md) for design and typography details.

