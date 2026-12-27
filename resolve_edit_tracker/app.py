"""Glue: tk root (UI thread), tray icon (pystray thread), Resolve monitor (worker thread)."""

from .i18n import tr
from . import models
import os
import queue
import sys
import threading
import time
import tkinter as tk
import traceback

from . import winapi
from .history_window import HistoryWindow
from .monitor import ResolveMonitor
from .dashboard import Dashboard
from .settings_window import SettingsWindow
from .state import AppState
from .toast import Toast
from .ui_common import Scale, apply_ttk_theme, make_icon_image, set_window_icon
from .util import Log, signal_dir
from .tracking_trace import TrackingTrace


def launch_command():
    return ""  # startup at Windows login is intentionally disabled


class TrackerApp:
    GONE_GRACE_SEC = 9          # require a sustained native process exit (not a startup blink)
    NEVER_STARTED_SEC = 120      # --with-resolve: give up if Resolve never shows up

    def __init__(self, simulate=False, use_tray=True, with_resolve=False, background=False, offline=False, manual=False):
        winapi.set_app_identity()
        winapi.set_dpi_aware()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Stintory")
        Scale.init(self.root)
        apply_ttk_theme(self.root)
        set_window_icon(self.root)
        self.root.report_callback_exception = self._tk_error
        self.q = queue.Queue()
        self.icon = None
        self._last_kind = None
        self._last_title = None
        self._last_pause_label = None
        self.with_resolve = with_resolve
        self.background = background
        self.offline = offline
        self.manual = manual
        self._monitor_started = False
        self.simulate = simulate
        self.started_at = time.time()
        self.resolve_seen = False
        self.resolve_gone_since = None
        self._os_resolve_missing = False
        self._native_active=None
        self._quitting = False
        self._pending_hide_to_tray = False
        self.open_flag = os.path.join(signal_dir(), "open.panel")

        self.toast = Toast(self.root)
        self.state = AppState(toast_fn=self._show_toast, launch_command=launch_command(), **({"autostart_get": lambda: False, "autostart_set": lambda enabled, command: False} if simulate else {}))
        self.trace = None if simulate or offline else TrackingTrace(self.state.store_directory)
        self.state.render_probe_enabled = not os.path.isfile(os.path.join(self.state.store_directory, "tracking-only.flag"))
        if self.trace is not None:
            self.trace.write("launch", render_probe_enabled=self.state.render_probe_enabled, linked=with_resolve, manual=manual)
        if simulate:
            from .models import Session
            now = time.time()
            self.state.settings.trackOnlyWhenFrontmost = False
            self.state.settings.playSoundOnStart = False
            self.state.idle_fn = lambda: 0
            if not self.state.sessions:
                for project, timelines in [('Demo Project', {'Main Edit': 7320, 'Social Cutdowns': 2940, 'Teaser': 1380}), ('Studio Campaign', {'Hero Film': 14760, 'Vertical 01': 5220}), ('Wedding Film', {'Highlights': 9180, 'Ceremony': 4380})]:
                    total = sum(timelines.values())
                    self.state.store.append(Session(project, now-86400-total, now-86400, total, 35, '€', page_seconds={'edit':total*.57,'color':total*.25,'fairlight':total*.12,'deliver':total*.06},timeline_seconds=timelines))
                self.state._rebuild_stats(force=True)
        from .i18n import set_language
        set_language(self.state.settings.language)
        from .journal import Journal
        self.state.events=Journal(self.state.store.db_path)
        self.state.allow_launch=not (simulate or offline) and sys.platform=="win32"
        self.state.resident=not self.with_resolve
        self.state.mode_change=self._mode_change
        self._last_control=0
        self.root.bind_all('<ButtonPress>',self._touch,add='+')
        self.root.bind_all('<KeyPress>',self._touch,add='+')
        self._day=time.localtime().tm_yday
        self.popup = Dashboard(self.root, self.state, self.open_history, self.open_settings, self.quit, hide_request=self.hide_window)
        self.settings_win = SettingsWindow(self.root, self.state, self._preview_sound, self.popup.apply_theme, self._schedule_language_refresh)
        self._language_job = None
        self.history_win = HistoryWindow(self.root, self.state)

        if sys.platform == "darwin":
            self.root.createcommand("::tk::mac::ReopenApplication", lambda: self.popup.show())
            self.root.createcommand("::tk::mac::Quit", self.quit)
        queue_callback = None
        if not (simulate or offline) and self.state.render_probe_enabled:
            queue_callback = lambda status, conn: self.q.put(lambda: self._receive_render_queue(status, conn))
        self.monitor = ResolveMonitor(
            lambda status, conn: self.q.put(lambda: self._receive_status(status, conn)),
            python_path=self.state.settings.pythonPath, simulate=simulate, on_queue=queue_callback)

        if use_tray and not self.offline:
            self._start_tray()

    # ------------------------------------------------------------------ notifications

    def _show_toast(self, **kw):
        if self.state.settings.silentMode:
            kw["play_sound"] = False
        self.toast.show(animate=self.state.settings.animations, **kw)

    def _preview_sound(self, sound_name):
        # Preview must respect the same global mute as real notifications.
        if not self.state.settings.silentMode:
            winapi.play_sound(sound_name)

    def _toggle_silent(self):
        self.state.update_settings(silentMode=not self.state.settings.silentMode)
        self.popup.refresh()
        self._refresh_tray()

    # ------------------------------------------------------------------ plumbing

    def ui(self, fn):
        """Run fn on the tk thread (safe to call from any thread)."""
        self.q.put(fn)

    def _tk_error(self, exc, val, tb):
        Log.write("UI error: " + "".join(traceback.format_exception(exc, val, tb)).strip())

    def _receive_status(self, status, conn):
        # Ignore stale helper reports only during a confirmed native process exit.
        if not self._os_resolve_missing:
            # If Resolve still reports the previous editing page behind its project
            # dialog, use a conservative, same-process native window check as well.
            if not self.simulate and status.in_project and winapi.project_manager_frontmost():
                from dataclasses import replace
                status=replace(status,busy=True)
            if getattr(self,'_native_active',None) and conn.kind=="resolveNotRunning" and winapi.resolve_process_running() is True:
                conn=models.api_unavailable("Waiting for Resolve")
            self.state.handle(status, conn)
            if getattr(self, "trace", None) is not None:
                self.trace.sample(status, self.state.connection, "editing_sample", self.state.clock())

    def _receive_render_queue(self, status, conn):
        if not self._os_resolve_missing and not self._quitting:
            self.state.handle_render_queue(status, conn)
            if getattr(self, "trace", None) is not None:
                self.trace.sample(status, conn, "render_sample", self.state.clock())

    def _pump(self):
        try:
            for _ in range(64):
                fn = self.q.get_nowait()
                try:
                    fn()
                except Exception:
                    Log.write("queued call failed: " + traceback.format_exc().strip())
                    if getattr(self, "trace", None) is not None: self.trace.write("queued_call_error")
        except queue.Empty:
            pass
        self.root.after(200, self._pump)

    def _tick(self):
        try:
            if self.with_resolve and self._watch_resolve(): return
            if not self.with_resolve and not self.simulate and not self.offline:
                running = winapi.resolve_process_running()
                self._native_active=running
                self._os_resolve_missing = running is False
                if self._os_resolve_missing and (self.state.status.running or self.state.current is not None):
                    # Do not attribute stale helper data after the OS reports exit.
                    self.state.resolve_exited()
            self.state.native_active=self._native_active
            self.state.tick()
            from .business import thresholds
            self.state.events.tick(self.state)
            thresholds(self.state)
            if self._day!=time.localtime().tm_yday:
                self._day=time.localtime().tm_yday
                self.state.store.daily()
            if getattr(self, "trace", None) is not None:
                self.trace.tick(self.state, not self.popup.visible, self._os_resolve_missing)
        except Exception:
            Log.write("tick failed: " + traceback.format_exc().strip())
            if getattr(self, "trace", None) is not None: self.trace.write("tick_error")
        try:
            if os.path.exists(self.open_flag):
                try:
                    os.remove(self.open_flag)
                except OSError:
                    pass
                self.popup.show()
            self._refresh_tray()
            if self.popup.visible:
                self.popup.refresh()
        except Exception:
            Log.write("refresh failed: " + traceback.format_exc().strip())
        self.root.after(1000, self._tick)

    def _mode_change(self,resident):
        self.with_resolve=not resident
        self.state.resident=resident
        self.manual=True
        self.resolve_seen=winapi.resolve_process_running() is True
        self.resolve_gone_since=None
        if resident:self._start_monitor()
        elif not self.resolve_seen:
            self.resolve_seen=True
            self.resolve_gone_since=time.time()-self.GONE_GRACE_SEC
            self._last_control=0

    def _touch(self,event):
        self._last_control=time.monotonic()

    def _busy(self,ignore_focus=False):
        def walk(parent):
            for w in parent.winfo_children():
                if isinstance(w,tk.Toplevel) and w.state()!="withdrawn" and w not in (self.popup.win,self.popup.mini,self.toast.win):
                    return True
                if isinstance(w,tk.Toplevel) and walk(w):return True
            return False
        return bool(self.root.grab_current() or walk(self.root) or
            (not ignore_focus and self.popup.visible and self.root.focus_displayof() is not None and time.monotonic()-self._last_control<90))

    def _watch_resolve(self):
        """--with-resolve: live and die with DaVinci Resolve."""
        now = time.time()
        st = self.state
        running = winapi.resolve_process_running() if not self.simulate else None
        self._native_active=running
        self._os_resolve_missing = running is False
        if running is None:
            self._start_monitor()
            if st.status.running and st.connection.kind != "resolveNotRunning": running = True
            elif st.probe_reported and st.connection.kind == "resolveNotRunning": running = False
        if running is True:
            self.resolve_seen = True
            self._start_monitor()
            self.resolve_gone_since = None
            return False
        if running is not False: return False
        # Freeze billing immediately. Only quit after a sustained absence:
        # Resolve startup/updates can briefly replace Resolve.exe.
        if st.status.running or st.current is not None:
            st.handle(models.OFFLINE, models.RESOLVE_NOT_RUNNING)
        if self.resolve_seen:
            if self.resolve_gone_since is None: self.resolve_gone_since = now
            elif now - self.resolve_gone_since >= self.GONE_GRACE_SEC:
                if self.resolve_gone_since!=float("-inf"):
                    st.resolve_exited()
                    self.resolve_gone_since=float("-inf")
                if not st.settings.closeWithResolve or self._busy():
                    return False
                Log.write("Resolve exited, saving and quitting")
                self.quit(); return self._quitting
        elif not self.manual and st.settings.closeWithResolve and now - self.started_at >= self.NEVER_STARTED_SEC:
            self.quit(); return self._quitting
        return False

    # ------------------------------------------------------------------ tray

    def _start_tray(self):
        try:
            import pystray
        except Exception as e:
            Log.write("pystray unavailable: %r" % e)
            self.open_settings_hint = True
            return

        def click(fn):
            return lambda icon, item: self.ui(fn)

        def open_popup(icon, item):
            self.ui(self.popup.show)

        menu = pystray.Menu(
            pystray.MenuItem(lambda item: tr("Open tracker"), open_popup, default=True),
            pystray.MenuItem(lambda item: self._pause_label(), click(self.state.toggle_pause)),
            pystray.MenuItem(lambda item: tr("Silent mode"), click(self._toggle_silent),
                             checked=lambda item: self.state.settings.silentMode),
            pystray.MenuItem(lambda item: self._ignored_label(), click(self._toggle_current_ignored),
                             enabled=lambda item: self.state.fresh_project()),
            pystray.MenuItem(lambda item: tr("History…"), click(self.open_history)),
            pystray.MenuItem(lambda item: tr("Settings…"), click(self.open_settings)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda item: tr("Quit"), click(self.quit)),
        )
        self.icon = pystray.Icon("ResolveEditTracker", make_icon_image("idle"), "Stintory", menu)

        def tray_main():
            try:
                self.icon.run()
            except Exception:
                Log.write("tray crashed: " + traceback.format_exc().strip())
                self.ui(self._tray_fallback)

        if sys.platform == "darwin":
            try: self.icon.run_detached()
            except Exception:
                self.icon = None
                self._tray_fallback()
        else:
            threading.Thread(target=tray_main, name="tray", daemon=True).start()
        self.root.after(5000, self._check_tray_alive)
        Log.write("tray started")

    def _check_tray_alive(self):
        if self.icon is not None and not getattr(self.icon, "visible", False):
            Log.write("tray icon is not visible after 5 s")
            self._tray_fallback()

    def _tray_fallback(self):
        """No tray icon: keep the minimized taskbar fallback accessible."""
        Log.write("tray unavailable; keeping dashboard accessible from taskbar")
        self._pending_hide_to_tray = False
        # The user may have clicked Hide before the icon was ready. Do not
        # abruptly reopen the dashboard over Resolve while they are editing.
        if not (self.popup.win and self.popup.win.winfo_exists()):
            self.popup.show()
        elif self.popup.win.state() == "withdrawn":
            self.popup.minimize()

    def _pause_label(self):
        return tr("Resume tracking") if self.state.settings.trackingPaused else tr("Pause tracking")

    def _ignored_label(self):
        return tr("Track this project") if getattr(self.state, "current_project_ignored", False) else tr("Ignore this project")

    def _toggle_current_ignored(self):
        # The explicit tray command works without a visible dashboard.
        status = self.state.status
        if not self.state.fresh_project():
            return
        self.state.set_project_ignored(status.project,
                                        not self.state.is_ignored(status.project))
        self._refresh_tray()

    def _refresh_tray(self):
        if self.icon is None:
            return
        # Windows title-bar Minimize does not call WM_DELETE_WINDOW.
        # Check the final Tk window state, including the compact dashboard.
        if (getattr(self.icon, "visible", False) and
                (getattr(self, "_pending_hide_to_tray", False)
                 or (winapi.IS_WIN and self.popup.is_minimized()))):
            self._pending_hide_to_tray = False
            self.popup.hide()
            Log.write("dashboard minimized to tray while tracking continues")
        kind = self.state.icon_kind
        if kind != self._last_kind:
            self.icon.icon = make_icon_image(kind)
            self._last_kind = kind
        title = self.state.tray_tooltip
        if title != self._last_title:
            self.icon.title = title
            self._last_title = title
        # The tooltip includes the live timer. Rebuilding the native menu every
        # second can interrupt interaction with an open tray menu.
        label = (self._pause_label(), self._ignored_label(),
                 self.state.fresh_project() if hasattr(self.state, "fresh_project") else False,
                 getattr(getattr(self.state, "settings", None), "silentMode", False))
        if label != self._last_pause_label:
            self._last_pause_label = label
            try:
                self.icon.update_menu()
            except Exception:
                pass

    # ------------------------------------------------------------------ windows

    def hide_window(self):
        """Never stop the tracker when the user hides its dashboard.

        Until the tray icon has actually appeared, use a reversible taskbar
        minimization. An early click during Resolve startup must never quit.
        """
        if (getattr(self,'with_resolve',False) and self.manual and not self.resolve_seen
                and getattr(self,'_os_resolve_missing',False) and self.state.settings.closeWithResolve
                and not self._busy(ignore_focus=True)):
            self.quit()
            return
        if self.icon is not None and getattr(self.icon, "visible", False):
            self._pending_hide_to_tray = False
            self.popup.hide()
            Log.write("dashboard hidden to tray; monitor still running")
        else:
            self._pending_hide_to_tray = self.icon is not None
            self.popup.minimize()
            Log.write("tray not ready; dashboard minimized to taskbar (tracking continues)")

    def _start_monitor(self):
        if not self.offline and not self._monitor_started:
            self.monitor.start()
            self._monitor_started = True

    def _schedule_language_refresh(self):
        # Defer destruction of the active combobox until its event returns.
        if self._language_job is None:
            self._language_job = self.root.after_idle(self._refresh_language)

    def _refresh_language(self):
        self._language_job = None
        if self._quitting: return
        self.popup.relocalize()
        # Reopen only existing non-modal windows. Billing/session state and the
        # monitor are never recreated. Modal editors cannot change preferences.
        for window in (self.history_win, self.settings_win):
            if window.win is not None:
                geometry = window.win.geometry()
                visibility = window.win.state()
                window._close(); window.show()
                window.win.geometry(geometry)
                if visibility == "withdrawn": window.win.withdraw()
                elif visibility == "iconic": window.win.iconify()
        self._last_pause_label = None
        self._last_title = None
        self._refresh_tray()

    def open_history(self):
        self.history_win.show()

    def open_settings(self):
        self.settings_win.show()

    # ------------------------------------------------------------------ lifecycle

    def quit(self):
        if self._quitting: return
        self._quitting = True
        try:
            self.state.events.flush()
            self.state.flush_for_quit()
            if self.state.review.dirty or self.state.settings_unsaved:
                raise OSError("Unwritten changes")
        except (ValueError,OSError) as exc:
            self._quitting=False
            self.manual=True
            self.resolve_seen=False
            Log.write("Quit prevented: "+str(exc))
            from tkinter import messagebox
            messagebox.showerror("Stintory",str(exc),parent=self.root)
            return
        else:
            self.monitor.stop()
            if self.icon is not None:
                try:
                    self.icon.stop()
                except Exception:
                    pass
            for job in self.root.tk.call("after", "info"):
                try: self.root.tk.call("after", "cancel", job)
                except tk.TclError: pass
            self.root.quit()

    def run(self):
        # A manually opened Linked review window does not start the Resolve
        # helper until the native process is detected (unknown platforms fall back).
        if not (self.manual and self.with_resolve and winapi.resolve_process_running() is False):
            self._start_monitor()
        self.root.after(200, self._pump)
        self.root.after(1000, self._tick)
        if not self.background or self.icon is None:
            # Explicit launch opens the dashboard; login stays in the background. open the popup so the app isn't invisible.
            self.root.after(300, lambda: self.popup.show())
        try:
            self.root.mainloop()
        finally:
            try:
                self.root.destroy()
            except tk.TclError:
                pass
