# Stintory for Windows

Use this guide to set up Stintory 1.1.0 with DaVinci Resolve Studio, check your first session and protect your history.

**Upgrading?** Quit Resolve and select **Quit** from the Stintory tray icon. Press **Win + R**, open `%APPDATA%\ResolveEditTracker` and copy the entire folder to a safe location. Leave the original in place so Stintory can migrate your history.

## Install and start tracking

1. Install [Python 3.12](https://www.python.org/downloads/windows/) with pip and Tk. Select **Add Python to PATH**. The installer needs internet access to download dependencies.
2. In Resolve Studio, open **Preferences → System → General**. Set **External scripting using** to **Local**, then quit Resolve. The free edition of Resolve is unsupported.
3. Extract the full [Windows ZIP](https://github.com/benovidla/stintory/releases/download/v1.1.0/Stintory-1.1.0-Windows.zip) into a new, permanent folder you can write to. Run `INSTALL.bat`. Moving the folder later can break the shortcuts.
4. Launch Resolve using the linked desktop shortcut. Open a project and check the project name, tracking status and timer in **Overview**. After an upgrade, also check your history, rates and pause setting.

**New installations start at a zero hourly rate.** Set your rate or project fee before recording billable work.

## Choose a startup mode in Overview

**Linked** is the default. Both switches start enabled.

- **Start with Resolve** launches Stintory immediately through the linked desktop shortcut. The original taskbar and Start menu shortcuts rely on a scheduled check that runs once a minute. Check the timer before editing, as tracking can miss the first minute. Turn this switch off to prevent automatic startup.
- **Close with Resolve** closes Stintory after Resolve exits. Allow about nine seconds. Open dialogs can delay closing, as can recent input in the active dashboard for up to 90 seconds. Turn this switch off to review your day after editing. Closing Resolve still stops project tracking.

**Resident** starts Stintory when you sign in to Windows. Switching back to Linked disables login startup and can close Stintory if Resolve is already closed.

The dashboard’s **X** usually hides the window. To exit completely, choose **Quit** from the tray icon.

If automatic startup fails, quit both apps and run `REPAIR-LINKED.bat`. To remove the scheduled check, run `DISABLE-LINKED-CHECK.bat`.

## Set prices and budgets

Select a project in **Projects → Pricing**. Use distinct project names across clients and libraries because Stintory groups sessions by name.

- **Hourly billing** is the default. Hourly and render rates apply to new sessions. To change rates mid-session, pause tracking, save the new rates and resume.
- **Fixed fees** apply once to the entire project. In a filtered period, **FIX** means the fee is not split across days. See the total on the project or in **Reports → All time**. For a fixed-fee invoice, clear the date filters and rate override. Check previous invoices before exporting again, as Stintory does not track payments.
- **Budgets** use hours worked and the value of work in the budget currency. Set a limit to zero to disable it. Use **Completed** and **Archived** to filter projects. To stop tracking private work, use **Ignore this project** or **Pause tracking**.

## Review time before invoicing

Pause tracking and open **Review time**. Confirm only intervals that belong to the selected project. Check for overlaps with manual entries. Confirmed intervals use the current hourly editing rate.

On Windows, the fallback cannot reliably distinguish rendering from editing during a scripting outage. Review those intervals if the rates differ. Excluding even one project disables fallback tracking for privacy. A missing project title, switching windows, 30 seconds of inactivity during an outage, a long freeze or computer sleep can leave gaps.

**Render queue durations are for reference only.** Tracked rendering replaces the corresponding portion of editing time. Avoid adding queue totals to session totals. If you change currency, set a custom render rate in the new currency. An unset custom rate defaults to zero.

## Back up and restore

**Backups** keeps 14 daily snapshots of saved sessions plus manual copies. Pause tracking before restoring. Confirming a restore replaces your session history.

For a complete backup, quit Stintory and copy the entire data folder as described above. Include `history.sqlite3`, `settings.json`, `current.json`, `render_jobs.json` and `foreground-review` when present. After migration, Stintory reads the SQLite database. The `sessions.json` compatibility copy alone is incomplete. Avoid alternating between old and new versions.

## Check your first session

Compare a 20-minute session with a stopwatch. Switch between two projects, pause and resume, render a clip and try both **Close with Resolve** settings. Save your work before running `CHECK-TRACKING.bat`. Keep a separate time record until you have verified your totals.

[Compatibility](COMPATIBILITY.md) · [Testing](TESTING.md) · [Back to installation](../README.md#installation)
