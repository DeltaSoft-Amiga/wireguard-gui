"""WireGuard GUI: main window and application."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

from . import backend  # noqa: E402
from .backend import NAME_RE, PKEXEC_DISMISSED, PKEXEC_NOT_AUTHORIZED  # noqa: E402
from .i18n import _  # noqa: E402
from .tray import ICON_ACTIVE, ICON_WARNING, Tray, is_gnome, xfce_add_tray_to_panel  # noqa: E402

APP_ID = "io.github.DeltaSoft_Amiga.WireGuardGUI"
VERSION = "1.3.0"
PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "wireguard-gui")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")
AUTOSTART_FILE = os.path.join(GLib.get_user_config_dir(), "autostart", APP_ID + ".desktop")
OLD_AUTOSTART_FILE = os.path.join(GLib.get_user_config_dir(), "autostart",
                                  "io.github.wireguard_gui.WireGuardGUI.desktop")  # before 1.2.0
SCRIPT_KEYS = ("PreUp", "PostUp", "PreDown", "PostDown")
GNOME_EXT_UUIDS = ("ubuntu-appindicators@ubuntu.com", "appindicatorsupport@rgcjonas.gmail.com")
GNOME_EXT_PACKAGE = "gnome-shell-extension-appindicator"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
# A tunnel is "not responding" when no handshake has succeeded for STALE_AFTER seconds
# while it keeps trying: persistent keepalive is on, or it sent something in the last
# TRYING_WINDOW seconds. (A working session is renewed every 2 minutes and expires
# after 3; an idle tunnel without keepalive is left alone.)
STALE_AFTER = 200
TRYING_WINDOW = 60

CSS = b"""
.status-dot { font-size: 14px; color: #9a9a9a; }
.status-dot.active { color: #2ec27e; }
.status-dot.busy { color: #e5a50a; }
.status-dot.stale { color: #e66100; }
.status-stale { color: #c64600; font-weight: bold; }
.tunnel-name { font-weight: bold; }
.dim { opacity: 0.65; }
.details-title { font-size: 1.5em; font-weight: bold; }
.section-title { font-weight: bold; margin-top: 12px; }
.status-active { color: #26a269; font-weight: bold; }
.mono { font-family: monospace; }
"""

DEFAULT_SETTINGS = {"close_to_tray": True, "exclusive": True, "notifications": True}


def human_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.2f %s" % (n, unit))
        n /= 1024


def ago(ts):
    if not ts:
        return _("Never")
    d = max(0, int(time.time() - ts))
    if d < 60:
        return _("%d s ago") % d
    if d < 3600:
        return _("%d min %d s ago") % (d // 60, d % 60)
    return _("%d h %d min ago") % (d // 3600, (d % 3600) // 60)


def duration(d):
    d = max(0, int(d))
    if d < 60:
        return _("%d s") % d
    if d < 3600:
        return _("%d min") % (d // 60)
    return _("%d h %d min") % (d // 3600, (d % 3600) // 60)


def sanitize_name(stem):
    name = re.sub(r"[^a-zA-Z0-9_=+.-]", "_", stem)[:15]
    return name if NAME_RE.match(name) else ""


def gnome_extension_state():
    """(uuid or None, enabled) of the GNOME AppIndicator extension."""
    def run(*args):
        try:
            return subprocess.run(["gnome-extensions"] + list(args), capture_output=True,
                                  text=True, timeout=10).stdout.split()
        except (OSError, subprocess.SubprocessError):
            return []
    installed, enabled = run("list"), run("list", "--enabled")
    for uuid in GNOME_EXT_UUIDS:
        if uuid in installed:
            return uuid, uuid in enabled
    return None, False


def gnome_enable_extension(uuid):
    try:
        subprocess.run(["gnome-extensions", "enable", uuid], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass
    # also record it in the settings so it loads at the next login
    src = Gio.SettingsSchemaSource.get_default()
    if src and src.lookup("org.gnome.shell", True):
        st = Gio.Settings.new("org.gnome.shell")
        cur = list(st.get_strv("enabled-extensions"))
        if uuid not in cur:
            st.set_strv("enabled-extensions", cur + [uuid])
        if "disabled-extensions" in st.list_keys():
            st.set_strv("disabled-extensions",
                        [u for u in st.get_strv("disabled-extensions") if u != uuid])
        if "disable-user-extensions" in st.list_keys():
            st.set_boolean("disable-user-extensions", False)
        Gio.Settings.sync()


def themed_icon(*names):
    return Gtk.Image.new_from_gicon(Gio.ThemedIcon.new_from_names(list(names)),
                                    Gtk.IconSize.BUTTON)


def config_scripts(text):
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*(%s)\s*=\s*(.+)" % "|".join(SCRIPT_KEYS), line, re.I)
        if m:
            out.append("%s = %s" % (m.group(1), m.group(2).strip()))
    return out


def config_problem(text):
    if not re.search(r"^\s*\[Interface\]\s*$", text, re.M | re.I):
        return _("The configuration needs an [Interface] section.")
    m = re.search(r"^\s*PrivateKey\s*=\s*(\S+)", text, re.M | re.I)
    if not m or not re.match(r"^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw480]=$", m.group(1)):
        return _("The configuration needs a valid PrivateKey.")
    return None


# --------------------------------------------------------------------------- rows

class TunnelRow(Gtk.ListBoxRow):
    def __init__(self, name, app):
        super().__init__()
        self.name = name
        self.app = app
        self.updating = False
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_border_width(8)
        self.dot = Gtk.Label(label="●")
        self.dot.get_style_context().add_class("status-dot")
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(label=name, xalign=0)
        title.get_style_context().add_class("tunnel-name")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        self.sub = Gtk.Label(xalign=0)
        self.sub.get_style_context().add_class("dim")
        self.sub.set_ellipsize(Pango.EllipsizeMode.END)
        texts.pack_start(title, False, False, 0)
        texts.pack_start(self.sub, False, False, 0)
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.connect("state-set", self._on_state_set)
        box.pack_start(self.dot, False, False, 0)
        box.pack_start(texts, True, True, 0)
        box.pack_end(self.switch, False, False, 0)
        self.add(box)

    def _on_state_set(self, switch, state):
        if not self.updating:
            self.app.set_tunnel(self.name, state)
        return True  # the real state follows the next snapshot

    def update(self, active, busy, managed=True, stale=False):
        self.updating = True
        self.switch.set_active(active)
        self.switch.set_state(active)
        self.switch.set_sensitive(managed and not busy)
        self.updating = False
        ctx = self.dot.get_style_context()
        for c, on in (("active", active and not busy and not stale), ("busy", busy),
                      ("stale", stale and not busy)):
            (ctx.add_class if on else ctx.remove_class)(c)
        if busy:
            self.sub.set_text(_("Working…"))
        elif stale:
            self.sub.set_text(_("Active, not responding"))
        elif not managed:
            self.sub.set_text(_("Active (not managed here)"))
        else:
            self.sub.set_text(_("Active") if active else _("Inactive"))


# --------------------------------------------------------------------------- editor

class EditorDialog(Gtk.Dialog):
    def __init__(self, parent, name=None, text="", existing=()):
        super().__init__(title=_("Edit tunnel “%s”") % name if name else _("New tunnel"),
                         transient_for=parent, modal=True, use_header_bar=False)
        self.existing = set(existing)
        self.fixed_name = name
        self.set_default_size(620, 560)
        self.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        self.save_btn = self.add_button(_("Save"), Gtk.ResponseType.OK)
        self.save_btn.get_style_context().add_class("suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)

        area = self.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)

        row = Gtk.Box(spacing=8)
        row.pack_start(Gtk.Label(label=_("Name")), False, False, 0)
        self.name_entry = Gtk.Entry(text=name or "", max_length=15,
                                    placeholder_text="wg0")
        self.name_entry.set_tooltip_text(_("Up to 15 characters: letters, digits and _ = + . -"))
        self.name_entry.set_sensitive(name is None)
        self.name_entry.connect("changed", lambda *_a: self._validate())
        row.pack_start(self.name_entry, True, True, 0)
        area.pack_start(row, False, False, 0)

        keyrow = Gtk.Box(spacing=8)
        self.pub_label = Gtk.Label(xalign=0, selectable=True)
        self.pub_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        copy = Gtk.Button(label=_("Copy"))
        copy.connect("clicked", self._copy_pub)
        keyrow.pack_start(self.pub_label, True, True, 0)
        keyrow.pack_end(copy, False, False, 0)
        area.pack_start(keyrow, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_shadow_type(Gtk.ShadowType.IN)
        self.view = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.view.set_left_margin(6)
        self.view.set_top_margin(6)
        self.view.get_buffer().set_text(text)
        self.view.get_buffer().connect("changed", lambda *_a: self._schedule())
        sw.add(self.view)
        area.pack_start(sw, True, True, 0)

        self.error = Gtk.Label(xalign=0)
        self.error.set_line_wrap(True)
        area.pack_start(self.error, False, False, 0)

        self.pub = ""
        self._pending = None
        self._update_pub()
        self._validate()
        self.show_all()

    @property
    def text(self):
        b = self.view.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

    @property
    def name(self):
        return self.fixed_name or self.name_entry.get_text().strip()

    def _schedule(self):
        if self._pending:
            GLib.source_remove(self._pending)
        self._pending = GLib.timeout_add(300, self._update_pub)
        self._validate()

    def _update_pub(self):
        self._pending = None
        m = re.search(r"^\s*PrivateKey\s*=\s*(\S+)", self.text, re.M | re.I)
        self.pub = backend.pubkey(m.group(1)) if m else ""
        self.pub_label.set_text(_("Public key: %s") % (self.pub or "—"))
        return False

    def _copy_pub(self, *_a):
        if self.pub:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.pub, -1)

    def _validate(self):
        msg = None
        if self.fixed_name is None:
            n = self.name
            if not NAME_RE.match(n):
                msg = _("Invalid name.") + " " + _("Up to 15 characters: letters, digits and _ = + . -")
            elif n in self.existing:
                msg = _("A tunnel named “%s” already exists.") % n
        msg = msg or config_problem(self.text)
        self.error.set_markup('<span foreground="#c01c28">%s</span>' %
                              GLib.markup_escape_text(msg) if msg else "")
        self.save_btn.set_sensitive(msg is None)
        return msg is None


# --------------------------------------------------------------------------- window

class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="WireGuard GUI")
        self.app = app
        self.set_default_size(860, 540)
        self.set_icon_name(APP_ID)
        self.rows = {}
        self.detail_sig = None
        self.detail_values = []
        self.updating = False

        btn_import = Gtk.Button()
        btn_import.set_tooltip_text(_("Import tunnel from file"))
        btn_import.connect("clicked", lambda *_a: app.import_dialog())
        btn_new = Gtk.Button()
        btn_new.set_tooltip_text(_("Create a new tunnel"))
        btn_new.connect("clicked", lambda *_a: app.new_tunnel())
        menu_btn = Gtk.MenuButton()
        menu_btn.set_tooltip_text(_("Menu"))
        menu_btn.set_image(themed_icon("open-menu-symbolic", "open-menu", "application-menu"))
        menu_btn.set_popup(self._build_menu())

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(vbox)

        use_csd = "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper() \
            or os.environ.get("GTK_CSD") == "1"
        if use_csd:
            btn_import.set_image(themed_icon("document-open-symbolic", "document-open"))
            btn_new.set_image(themed_icon("list-add-symbolic", "list-add"))
            hb = Gtk.HeaderBar(show_close_button=True, title="WireGuard GUI")
            hb.pack_start(btn_import)
            hb.pack_start(btn_new)
            hb.pack_end(menu_btn)
            self.set_titlebar(hb)
        else:
            # Plain toolbar under the native title bar: fits KDE, XFCE, MATE, etc.
            for btn, label, icons in (
                    (btn_import, _("Import"), ("document-import", "document-open")),
                    (btn_new, _("New"), ("list-add", "document-new"))):
                btn.set_label(label)
                btn.set_image(themed_icon(*icons))
                btn.set_always_show_image(True)
                btn.set_relief(Gtk.ReliefStyle.NONE)
            menu_btn.set_relief(Gtk.ReliefStyle.NONE)
            bar = Gtk.Box(spacing=4)
            bar.set_border_width(4)
            bar.pack_start(btn_import, False, False, 0)
            bar.pack_start(btn_new, False, False, 0)
            bar.pack_end(menu_btn, False, False, 0)
            vbox.pack_start(bar, False, False, 0)
            vbox.pack_start(Gtk.Separator(), False, False, 0)

        self.infobar = Gtk.InfoBar(message_type=Gtk.MessageType.WARNING)
        self.infobar.set_no_show_all(True)
        self.info_label = Gtk.Label(xalign=0)
        self.info_label.set_line_wrap(True)
        self.info_label.show()
        self.infobar.get_content_area().add(self.info_label)
        self.infobar.add_button(_("Retry"), 1)
        self.infobar.connect("response", lambda *_a: app.monitor.retry())
        vbox.pack_start(self.infobar, False, False, 0)

        self.tray_bar = Gtk.InfoBar(message_type=Gtk.MessageType.INFO, show_close_button=True)
        self.tray_bar.set_no_show_all(True)
        self.tray_label = Gtk.Label(xalign=0)
        self.tray_label.set_line_wrap(True)
        self.tray_label.show()
        self.tray_bar.get_content_area().add(self.tray_label)
        self.tray_action = self.tray_bar.add_button("", 1)
        self.tray_bar.connect("response", self._on_tray_bar)
        vbox.pack_start(self.tray_bar, False, False, 0)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(290)
        vbox.pack_start(paned, True, True, 0)

        # left: tunnel list
        left = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        left.set_size_request(240, -1)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.listbox.set_sort_func(lambda a, b: (a.name > b.name) - (a.name < b.name))
        self.listbox.connect("row-selected", lambda *_a: self.refresh_details())
        ph = Gtk.Label(label=_("No tunnels yet.\nImport a .conf file or create a new tunnel."),
                       justify=Gtk.Justification.CENTER, wrap=True)
        ph.get_style_context().add_class("dim")
        ph.set_margin_start(12)
        ph.set_margin_end(12)
        ph.show()
        self.listbox.set_placeholder(ph)
        left.add(self.listbox)
        paned.pack1(left, False, False)

        # right: details + actions
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.details.set_border_width(18)
        sw.add(self.details)
        right.pack_start(sw, True, True, 0)

        actions = Gtk.Box(spacing=6)
        actions.set_border_width(10)
        self.btn_toggle = Gtk.Button(label=_("Activate"))
        self.btn_toggle.connect("clicked", self._on_toggle)
        self.btn_edit = Gtk.Button(label=_("Edit"))
        self.btn_edit.connect("clicked", lambda *_a: self._with_selected(app.edit_tunnel))
        self.btn_export = Gtk.Button(label=_("Export"))
        self.btn_export.connect("clicked", lambda *_a: self._with_selected(app.export_tunnel))
        self.btn_qr = Gtk.Button(label=_("QR code"))
        self.btn_qr.set_tooltip_text(_("Show the tunnel as a QR code for the WireGuard app on a phone"))
        self.btn_qr.connect("clicked", lambda *_a: self._with_selected(app.show_qr))
        self.btn_delete = Gtk.Button(label=_("Delete"))
        self.btn_delete.get_style_context().add_class("destructive-action")
        self.btn_delete.connect("clicked", lambda *_a: self._with_selected(app.delete_tunnel))
        self.chk_boot = Gtk.CheckButton(label=_("Start at boot"))
        self.chk_boot.connect("toggled", self._on_boot_toggled)
        for b in (self.btn_toggle, self.btn_edit, self.btn_export, self.btn_qr):
            actions.pack_start(b, False, False, 0)
        actions.pack_start(self.chk_boot, False, False, 6)
        actions.pack_end(self.btn_delete, False, False, 0)
        right.pack_start(Gtk.Separator(), False, False, 0)
        right.pack_start(actions, False, False, 0)
        paned.pack2(right, True, False)

        self.connect("delete-event", self._on_delete)
        vbox.show_all()

    # -- menu
    def _build_menu(self):
        menu = Gtk.Menu()
        self.menu_checks = {}
        items = [("login", _("Start at login")),
                 ("exclusive", _("Only one active tunnel at a time")),
                 ("notifications", _("Show notifications"))]
        if self.app.tray.possible:
            items.insert(1, ("close_to_tray", _("Keep running in the tray when closed")))
        for key, label in items:
            item = Gtk.CheckMenuItem.new_with_label(label)
            if key == "login":
                item.set_active(os.path.exists(AUTOSTART_FILE))
            else:
                item.set_active(self.app.settings.get(key, True))
            item.connect("toggled", self._on_setting, key)
            menu.append(item)
        menu.append(Gtk.SeparatorMenuItem())
        for label, cb in ((_("About"), self.app.about), (_("Quit"), self.app.quit)):
            item = Gtk.MenuItem.new_with_label(label)
            item.connect("activate", lambda *_a, cb=cb: cb())
            menu.append(item)
        menu.show_all()
        return menu

    def _on_setting(self, item, key):
        if key == "login":
            self.app.set_login_autostart(item.get_active())
        else:
            self.app.settings[key] = item.get_active()
            self.app.save_settings()

    def _on_delete(self, *_a):
        if self.app.tray.available and self.app.settings.get("close_to_tray", True):
            self.hide()
            return True
        self.app.quit()
        return True

    def set_tray_hint(self, text, action_label=None):
        if not text:
            self.tray_bar.hide()
            return
        self.tray_label.set_text(text)
        self.tray_action.set_label(action_label or "")
        self.tray_action.set_visible(bool(action_label))
        self.tray_bar.show()

    def _on_tray_bar(self, bar, resp):
        if resp == 1:
            self.app.tray_hint_action()
        else:  # closed: don't show again
            self.app.settings["hide_tray_hint"] = True
            self.app.save_settings()
            bar.hide()

    # -- selection helpers
    def selected(self):
        row = self.listbox.get_selected_row()
        return row.name if row else None

    def select(self, name):
        row = self.rows.get(name)
        if row:
            self.listbox.select_row(row)

    def _with_selected(self, fn):
        name = self.selected()
        if name:
            fn(name)

    def _on_toggle(self, *_a):
        name = self.selected()
        if name:
            self.app.set_tunnel(name, name not in self.app.active_names())

    def _on_boot_toggled(self, chk):
        if self.updating:
            return
        name = self.selected()
        if name:
            self.app.set_boot(name, chk.get_active())

    # -- updates
    def update(self):
        snap = self.app.snapshot
        managed = self.app.config_names()
        ifaces = snap.get("interfaces", {})
        names = list(managed) + [n for n in ifaces if n not in managed]
        for name in list(self.rows):
            if name not in names:
                self.listbox.remove(self.rows.pop(name))
        for name in names:
            row = self.rows.get(name)
            if row is None:
                row = self.rows[name] = TunnelRow(name, self.app)
                row.show_all()
                self.listbox.add(row)
            row.update(name in ifaces, name in self.app.pending, name in managed,
                       name in self.app.stale)
        if self.listbox.get_selected_row() is None and self.rows:
            self.listbox.select_row(self.listbox.get_row_at_index(0))
        if snap.get("limited"):
            self.info_label.set_text(
                _("Limited view: the tunnel configurations in /etc/wireguard could not be read."))
            self.infobar.show()
        else:
            self.infobar.hide()
        self.refresh_details()

    def refresh_details(self):
        name = self.selected()
        managed = name in self.app.config_names() if name else False
        iface = self.app.snapshot.get("interfaces", {}).get(name) if name else None
        busy = name in self.app.pending if name else False
        limited = bool(self.app.snapshot.get("limited"))

        for b in (self.btn_edit, self.btn_export, self.btn_qr, self.btn_delete, self.chk_boot):
            b.set_sensitive(managed and not busy)
        self.btn_toggle.set_sensitive(managed and not busy)
        self.btn_toggle.set_label(_("Deactivate") if iface else _("Activate"))
        self.updating = True
        self.chk_boot.set_active(self.app.boot_enabled(name) if name else False)
        self.updating = False

        rows = []  # (kind, key, value)
        if name is None:
            rows.append(("title", "", _("Select a tunnel")))
        else:
            rows.append(("title", "", name))
            if busy:
                rows.append(("status", "", _("Working…")))
            elif name in self.app.stale:
                rows.append(("status-stale", "", _("Active, not responding")))
                rows.append(("text", "", _(
                    "No handshake with the server for %s. Check your internet connection, "
                    "and that the server is running and reachable.")
                    % duration(time.time() - self.app.stale[name])))
            elif iface is not None:
                rows.append(("status-active", "", _("Active")))
            else:
                rows.append(("status", "", _("Inactive")))
            if iface is None:
                rows.append(("text", "", _("The tunnel is inactive.")))
                if managed and not limited:
                    rows.append(("text", "", _("Started at boot") if self.app.boot_enabled(name)
                                 else _("Not started at boot")))
            else:
                rows.append(("section", "", _("Interface")))
                if iface.get("public_key"):
                    rows.append(("kv", _("Public key"), iface["public_key"]))
                if iface.get("listen_port"):
                    rows.append(("kv", _("Listen port"), str(iface["listen_port"])))
                if iface.get("addresses"):
                    rows.append(("kv", _("Addresses"), ", ".join(iface["addresses"])))
                rows.append(("kv", _("Transfer"), _("received %s, sent %s") % (
                    human_bytes(iface.get("rx")), human_bytes(iface.get("tx")))))
                for peer in iface.get("peers") or []:
                    rows.append(("section", "", _("Peer")))
                    rows.append(("kv", _("Public key"), peer["public_key"]))
                    if peer.get("endpoint"):
                        rows.append(("kv", _("Endpoint"), peer["endpoint"]))
                    rows.append(("kv", _("Allowed IPs"), ", ".join(peer.get("allowed_ips") or [])))
                    rows.append(("kv", _("Latest handshake"), ago(peer.get("latest_handshake"))))
                    rows.append(("kv", _("Transfer"), _("received %s, sent %s") % (
                        human_bytes(peer.get("rx")), human_bytes(peer.get("tx")))))
                    if peer.get("keepalive"):
                        rows.append(("kv", _("Persistent keepalive"),
                                     _("every %d s") % peer["keepalive"]))
        self._render(rows)

    def _render(self, rows):
        sig = tuple((k, key) for k, key, _v in rows)
        if sig == self.detail_sig:
            # same layout: update the texts in place (keeps text selections alive)
            for label, (_k, _key, value) in zip(self.detail_values, rows):
                if label.get_text() != value:
                    label.set_text(value)
            return
        self.detail_sig = sig
        self.detail_values = []
        for child in self.details.get_children():
            self.details.remove(child)
        grid = None
        for kind, key, value in rows:
            if kind == "kv":
                if grid is None:
                    grid = Gtk.Grid(column_spacing=16, row_spacing=4)
                    self.details.pack_start(grid, False, False, 0)
                k = Gtk.Label(label=key, xalign=1, yalign=0)
                k.get_style_context().add_class("dim")
                v = Gtk.Label(label=value, xalign=0, selectable=True, wrap=True,
                              hexpand=True)
                v.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                v.set_can_focus(False)
                n = len(grid.get_children()) // 2
                grid.attach(k, 0, n, 1, 1)
                grid.attach(v, 1, n, 1, 1)
            else:
                grid = None
                v = Gtk.Label(label=value, xalign=0, wrap=True)
                cls = {"title": "details-title", "section": "section-title",
                       "status-active": "status-active", "status-stale": "status-stale",
                       "status": "dim"}.get(kind)
                if cls:
                    v.get_style_context().add_class(cls)
                self.details.pack_start(v, False, False, 0)
            self.detail_values.append(v)
        self.details.show_all()


# --------------------------------------------------------------------------- app

class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.tray = None
        self.monitor = None
        self.snapshot = {"configs": [], "interfaces": {}, "limited": False}
        self.pending = set()
        self.stale = {}      # tunnel name -> time of its last handshake (or of going up)
        self.up_since = {}   # tunnel name -> when we first saw it active
        self.peer_tx = {}    # (tunnel, peer key) -> (tx bytes, when tx last changed)
        self.settings = dict(DEFAULT_SETTINGS)
        self.last_active = None
        self.tray_settled = False
        self.tray_busy = False
        self.tray_hint_kind = None

    # -- lifecycle
    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_application_name("WireGuard GUI")
        GLib.set_prgname(APP_ID)
        self.load_settings()
        if os.path.exists(OLD_AUTOSTART_FILE):  # migrate from the old app ID
            os.unlink(OLD_AUTOSTART_FILE)
            self.set_login_autostart(True)

        icon_dir = None
        dev_icons = os.path.join(PKG_ROOT, "data", "icons", "hicolor", "scalable", "apps")
        if os.path.isdir(dev_icons):  # running from the source tree
            icon_dir = dev_icons
            Gtk.IconTheme.get_default().append_search_path(dev_icons)

        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_a: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])

        self.tray = Tray(self, icon_dir)
        self.tray.listeners.append(self._on_tray_changed)
        self.hold()  # keep running while the window is hidden; quit() is explicit

        self.monitor = backend.StatusMonitor(self.on_snapshot)
        self.monitor.start()

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        first = self.window is None
        if first:
            self.window = MainWindow(self)
            self.window.update()
        if first and "--minimized" in args and self.tray.possible:
            # the panel answers asynchronously: show the window if no icon appears
            GLib.timeout_add_seconds(5, self._show_if_no_tray)
        else:
            self.show_window()
        if first:
            GLib.timeout_add_seconds(3, self._tray_settled)
        return 0

    def _show_if_no_tray(self):
        if not self.tray.available:
            self.show_window()
        return False

    def _tray_settled(self):
        self.tray_settled = True
        self.update_tray_hint()
        return False

    def _on_tray_changed(self):
        if not self.tray_settled:
            return
        self.update_tray_hint()
        if not self.tray.available and self.window and not self.window.is_visible():
            # the panel went away (e.g. restarted); don't leave the user without a way back
            GLib.timeout_add_seconds(5, self._show_if_no_tray)

    def update_tray_hint(self):
        if not self.window:
            return
        if self.tray.available or self.settings.get("hide_tray_hint") or self.tray_busy:
            if not self.tray_busy:
                self.window.set_tray_hint(None)
            return
        self.tray_hint_kind = None
        if self.tray.panel_has_tray is False:
            self.tray_hint_kind = ("xfce-add", None)
            self.window.set_tray_hint(
                _("Your panel has no notification area, so no tray icons can be shown."),
                _("Add to panel"))
        elif is_gnome():
            uuid, enabled = gnome_extension_state()
            if uuid and not enabled:
                self.tray_hint_kind = ("enable", uuid)
                self.window.set_tray_hint(
                    _("To show the icon in the GNOME top bar, the AppIndicator extension must be enabled."),
                    _("Enable"))
            elif uuid:
                self.window.set_tray_hint(
                    _("The AppIndicator extension is enabled. Log out and back in to see the icon in the top bar."))
            elif shutil.which("pkcon"):
                self.tray_hint_kind = ("install", None)
                self.window.set_tray_hint(
                    _("GNOME shows icons in the top bar only with the AppIndicator extension."),
                    _("Install"))
            else:
                self.window.set_tray_hint(
                    _("GNOME shows icons in the top bar only with the AppIndicator extension. Install the package “%s” and log out and back in.")
                    % GNOME_EXT_PACKAGE)
        else:
            self.window.set_tray_hint(
                _("No system tray was found. Add a notification area (system tray) to your panel; on sway/Hyprland enable the “tray” module of waybar."))

    def tray_hint_action(self):
        kind = self.tray_hint_kind
        if not kind:
            return
        if kind[0] == "xfce-add":
            xfce_add_tray_to_panel()
            GLib.timeout_add_seconds(3, lambda: self.tray.reconcile() and False)
            return
        if kind[0] == "enable":
            gnome_enable_extension(kind[1])
            GLib.timeout_add_seconds(3, lambda: self.update_tray_hint() and False)
            return
        self.tray_busy = True
        self.window.set_tray_hint(_("Installing the AppIndicator extension…"))

        def worker():
            try:
                p = subprocess.run(["pkcon", "-y", "-p", "install", GNOME_EXT_PACKAGE],
                                   capture_output=True, text=True)
                ok, err = p.returncode in (0, 4), (p.stderr or p.stdout)  # 4 = already installed
            except OSError as e:
                ok, err = False, str(e)
            GLib.idle_add(lambda: done(ok, err) and False)

        def done(ok, err):
            self.tray_busy = False
            if not ok:
                self.window.set_tray_hint(None)
                self.error(_("Operation failed"), err[-2000:])
                self.update_tray_hint()
                return
            uuid = gnome_extension_state()[0] or GNOME_EXT_UUIDS[1]
            gnome_enable_extension(uuid)
            if not self.tray.available:
                self.window.set_tray_hint(
                    _("The AppIndicator extension is installed. Log out and back in to see the icon in the top bar."))
        threading.Thread(target=worker, daemon=True).start()

    def do_shutdown(self):
        if self.monitor:
            self.monitor.stop()
        Gtk.Application.do_shutdown(self)

    def show_window(self):
        if self.window:
            self.window.show()
            self.window.present()

    def toggle_window(self):
        if self.window.is_visible() and self.window.is_active():
            self.window.hide()
        else:
            self.show_window()

    # -- settings
    def load_settings(self):
        try:
            with open(SETTINGS_FILE) as f:
                self.settings.update(json.load(f))
        except (OSError, ValueError):
            pass

    def save_settings(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w") as f:
            json.dump(self.settings, f, indent=2)

    def set_login_autostart(self, on):
        if on:
            os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
            exe = shutil.which("wireguard-gui") or os.path.abspath(sys.argv[0])
            with open(AUTOSTART_FILE, "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=WireGuard GUI\n"
                        "Exec=%s --minimized\nIcon=%s\nX-GNOME-Autostart-enabled=true\n"
                        "X-GNOME-Autostart-Delay=5\nNoDisplay=false\n" % (exe, APP_ID))
        elif os.path.exists(AUTOSTART_FILE):
            os.unlink(AUTOSTART_FILE)

    # -- state
    def config_names(self):
        cfgs = self.snapshot.get("configs")
        return [c["name"] for c in cfgs] if cfgs else []

    def active_names(self):
        return set(self.snapshot.get("interfaces", {}))

    def boot_enabled(self, name):
        for c in self.snapshot.get("configs") or []:
            if c["name"] == name:
                return c.get("autostart", False)
        return False

    def find_stale(self, ifaces):
        """Active tunnels whose every peer with an endpoint is not responding.

        Returns {name: time of the most recent handshake, or of going up}.
        """
        now = time.time()
        for n in list(self.up_since):
            if n not in ifaces:
                del self.up_since[n]
        self.peer_tx = {k: v for k, v in self.peer_tx.items() if k[0] in ifaces}
        stale = {}
        for name, iface in ifaces.items():
            self.up_since.setdefault(name, now)
            refs = []
            for p in iface.get("peers") or []:  # None in the limited view
                if not p.get("endpoint"):
                    continue  # never reached (e.g. a road-warrior client of a server)
                key = (name, p.get("public_key"))
                tx = p.get("tx", 0)
                last_tx, changed = self.peer_tx.get(key, (tx, 0))
                if tx != last_tx:
                    changed = now
                self.peer_tx[key] = (tx, changed)
                ref = p.get("latest_handshake") or self.up_since[name]
                trying = p.get("keepalive") or now - changed < TRYING_WINDOW
                refs.append(ref if trying and now - ref > STALE_AFTER else None)
            if refs and all(refs):
                stale[name] = max(refs)
        return stale

    def on_snapshot(self, snap):
        self.snapshot = snap
        active = self.active_names()
        stale = self.find_stale(snap.get("interfaces", {}))
        if self.last_active is not None and self.settings.get("notifications", True):
            for n in sorted(active - self.last_active):
                self.notify(_("Tunnel “%s” is active") % n)
            for n in sorted(self.last_active - active):
                self.notify(_("Tunnel “%s” is inactive") % n)
            for n in sorted(stale.keys() - self.stale.keys()):
                self.notify(_("Tunnel “%s” is not responding") % n,
                            _("No handshake with the server for %s.")
                            % duration(time.time() - stale[n]),
                            "wg-stale-" + n, ICON_WARNING)
            for n in sorted(self.stale.keys() - stale.keys()):
                if n in active:
                    self.notify(_("Tunnel “%s” is responding again") % n, nid="wg-stale-" + n)
                else:
                    self.withdraw_notification("wg-stale-" + n)
        self.stale = stale
        self.last_active = active
        if self.window:
            self.window.update()
        names = self.config_names() or sorted(active)
        self.tray.update(names, active, stale)

    def notify(self, title, body=None, nid="wg-state", icon=ICON_ACTIVE):
        n = Gio.Notification.new(title)
        if body:
            n.set_body(body)
        n.set_icon(Gio.ThemedIcon.new(icon))
        self.send_notification(nid, n)

    # -- messages
    def error(self, title, text=""):
        dlg = Gtk.MessageDialog(transient_for=self.window if self.window and
                                self.window.is_visible() else None,
                                modal=True, message_type=Gtk.MessageType.ERROR,
                                buttons=Gtk.ButtonsType.CLOSE, text=title)
        if text:
            dlg.format_secondary_text(text.strip()[:3000])
        dlg.run()
        dlg.destroy()

    def helper_done(self, title, rc, err):
        if rc == 0:
            return True
        if rc == PKEXEC_DISMISSED:
            return False
        if rc == PKEXEC_NOT_AUTHORIZED:
            err = _("You are not authorized to do this.")
        self.error(title, err)
        return False

    def _set_busy(self, name, busy):
        (self.pending.add if busy else self.pending.discard)(name)
        if self.window:
            self.window.update()

    # -- tunnel actions
    def set_tunnel(self, name, up):
        if name in self.pending or name not in self.config_names():
            if self.window:
                self.window.update()
            return
        self._set_busy(name, True)
        args = ["up", name] if up else ["down", name]
        if up and self.settings.get("exclusive", True):
            args.append("--exclusive")
        title = (_("Could not activate “%s”") if up else _("Could not deactivate “%s”")) % name

        def done(rc, out, err):
            self._set_busy(name, False)
            self.helper_done(title, rc, err)
            self.monitor.refresh()
        backend.run_privileged(args, done)

    def set_boot(self, name, on):
        def done(rc, out, err):
            self.helper_done(_("Could not change boot start for “%s”") % name, rc, err)
            self.monitor.refresh()
            if self.window:
                self.window.refresh_details()
        backend.run_privileged(["enable" if on else "disable", name], done)

    def save_config(self, name, text, new, on_ok=None):
        args = ["write", name] + (["--no-overwrite"] if new else ["--reload"])

        def done(rc, out, err):
            if self.helper_done(_("Could not save “%s”") % name, rc, err):
                self.monitor.refresh()
                if on_ok:
                    on_ok()
                GLib.timeout_add(400, lambda: self.window.select(name) and False)
        backend.run_privileged(args, done, input_data=text)

    def read_config(self, name, cb):
        def done(rc, out, err):
            if self.helper_done(_("Could not read “%s”") % name, rc, err):
                cb(out)
        backend.run_privileged(["read", name], done)

    def open_editor(self, name=None, text=""):
        dlg = EditorDialog(self.window, name, text, self.config_names())
        while True:
            if dlg.run() != Gtk.ResponseType.OK or not dlg._validate():
                break
            if name is None and dlg.name in self.config_names():
                continue
            self.save_config(dlg.name, dlg.text, new=name is None)
            break
        dlg.destroy()

    def new_tunnel(self):
        if not shutil.which("wg"):
            self.error(_("Operation failed"), _("The “wg” program was not found. Install wireguard-tools."))
            return
        key = backend.genkey()
        n = 0
        while True:
            name = "wg%d" % n
            if name not in self.config_names():
                break
            n += 1
        tmpl = ("[Interface]\nPrivateKey = %s\nAddress = 10.0.0.2/32\nDNS = 1.1.1.1\n\n"
                "[Peer]\nPublicKey = \nEndpoint = vpn.example.com:51820\n"
                "AllowedIPs = 0.0.0.0/0, ::/0\nPersistentKeepalive = 25\n" % key)
        dlg = EditorDialog(self.window, None, tmpl, self.config_names())
        dlg.name_entry.set_text(name)
        while True:
            if dlg.run() != Gtk.ResponseType.OK or not dlg._validate():
                break
            self.save_config(dlg.name, dlg.text, new=True)
            break
        dlg.destroy()

    def edit_tunnel(self, name):
        self.read_config(name, lambda text: self.open_editor(name, text))

    def delete_tunnel(self, name):
        dlg = Gtk.MessageDialog(transient_for=self.window, modal=True,
                                message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.NONE,
                                text=_("Delete tunnel “%s”?") % name)
        dlg.format_secondary_text(_("Its configuration file will be removed. This cannot be undone."))
        dlg.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        b = dlg.add_button(_("Delete"), Gtk.ResponseType.OK)
        b.get_style_context().add_class("destructive-action")
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return
        self._set_busy(name, True)

        def done(rc, out, err):
            self._set_busy(name, False)
            self.helper_done(_("Could not delete “%s”") % name, rc, err)
            self.monitor.refresh()
        backend.run_privileged(["delete", name], done)

    def export_tunnel(self, name):
        def got(text):
            dlg = Gtk.FileChooserNative.new(_("Export tunnel"), self.window,
                                            Gtk.FileChooserAction.SAVE, _("_Save"), _("_Cancel"))
            dlg.set_do_overwrite_confirmation(True)
            dlg.set_current_name(name + ".conf")
            if dlg.run() == Gtk.ResponseType.ACCEPT:
                path = dlg.get_filename()
                try:
                    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                    with os.fdopen(fd, "w") as f:
                        f.write(text)
                except OSError as e:
                    self.error(_("Could not write the file"), str(e))
            dlg.destroy()
        self.read_config(name, got)

    def show_qr(self, name):
        title = _("Could not create the QR code")
        if not shutil.which("qrencode"):
            self.error(title, _("The “qrencode” program was not found. Install the package “qrencode”."))
            return

        def got(text):
            try:
                loader = GdkPixbuf.PixbufLoader.new_with_type("png")
                loader.write(backend.qr_png(backend.qr_text(text)))
                loader.close()
            except (RuntimeError, GLib.Error) as e:
                self.error(title, str(e))
                return
            dlg = Gtk.Dialog(title=_("QR code for “%s”") % name, transient_for=self.window,
                             modal=True)
            dlg.add_button(_("Close"), Gtk.ResponseType.CLOSE)
            box = dlg.get_content_area()
            box.set_spacing(10)
            box.set_border_width(14)
            box.add(Gtk.Label(label=_(
                "In the WireGuard app on your phone, tap “+” and choose to scan a QR code."),
                xalign=0, wrap=True, max_width_chars=52))
            box.add(Gtk.Image.new_from_pixbuf(loader.get_pixbuf()))
            warn = Gtk.Label(xalign=0, wrap=True, max_width_chars=52)
            warn.set_markup('<span foreground="#c01c28">%s</span>' % GLib.markup_escape_text(_(
                "The QR code contains the tunnel's private key: show it only to the device "
                "that will use the tunnel. Two devices cannot use the same key at the same "
                "time; give each device its own tunnel.")))
            box.add(warn)
            dlg.show_all()
            dlg.run()
            dlg.destroy()
        self.read_config(name, got)

    def import_dialog(self):
        dlg = Gtk.FileChooserNative.new(_("Import tunnel from file"), self.window,
                                        Gtk.FileChooserAction.OPEN, _("_Open"), _("_Cancel"))
        dlg.set_select_multiple(True)
        f = Gtk.FileFilter()
        f.set_name(_("WireGuard configuration or QR code image"))
        for ext in (".conf",) + IMAGE_EXTS:
            f.add_pattern("*" + ext)
            f.add_pattern("*" + ext.upper())
        dlg.add_filter(f)
        fa = Gtk.FileFilter()
        fa.set_name(_("All files"))
        fa.add_pattern("*")
        dlg.add_filter(fa)
        paths = dlg.get_filenames() if dlg.run() == Gtk.ResponseType.ACCEPT else []
        dlg.destroy()
        for p in paths:
            self.import_file(p)

    def ask_name(self, suggestion, taken):
        dlg = Gtk.Dialog(title=_("Tunnel name"), transient_for=self.window, modal=True)
        dlg.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        ok = dlg.add_button(_("Save"), Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        box.add(Gtk.Label(label=_("Choose a name for the tunnel"), xalign=0))
        entry = Gtk.Entry(text=suggestion, max_length=15, activates_default=True)
        box.add(entry)
        hint = Gtk.Label(xalign=0, wrap=True)
        box.add(hint)

        def check(*_a):
            n = entry.get_text().strip()
            msg = None if NAME_RE.match(n) else \
                _("Up to 15 characters: letters, digits and _ = + . -")
            if not msg and n in taken:
                msg = _("A tunnel named “%s” already exists.") % n
            hint.set_text(msg or "")
            ok.set_sensitive(msg is None)
        entry.connect("changed", check)
        check()
        dlg.show_all()
        resp = dlg.run()
        name = entry.get_text().strip()
        dlg.destroy()
        return name if resp == Gtk.ResponseType.OK else None

    def read_qr_image(self, path):
        base = os.path.basename(path)
        try:
            text = backend.qr_decode(path)
        except RuntimeError:
            self.error(_("Could not read “%s”.") % base, _(
                "Reading QR codes needs the “zbarimg” program. Install the package "
                "“zbar-tools” (Debian, Ubuntu) or “zbar” (Fedora, Arch)."))
            return None
        if not text:
            self.error(_("No QR code was found in “%s”.") % base)
        return text

    def import_file(self, path):
        base = os.path.basename(path)
        root, ext = os.path.splitext(base)
        if ext.lower() in IMAGE_EXTS:
            text = self.read_qr_image(path)
            if not text:
                return
        else:
            try:
                if os.path.getsize(path) > 256 * 1024:
                    raise ValueError
                with open(path, encoding="utf-8", errors="strict") as f:
                    text = f.read()
            except (OSError, ValueError):
                self.error(_("Could not read “%s”.") % base)
                return
        problem = config_problem(text)
        if problem:
            self.error(_("“%s” is not a WireGuard configuration.") % base, problem)
            return
        scripts = config_scripts(text)
        if scripts:
            dlg = Gtk.MessageDialog(transient_for=self.window, modal=True,
                                    message_type=Gtk.MessageType.WARNING,
                                    buttons=Gtk.ButtonsType.NONE,
                                    text=_("Run commands as root?"))
            dlg.format_secondary_text(
                _("The configuration “%s” runs these commands as root when the tunnel starts or stops:\n\n%s\n\nImport it only if you trust its source.")
                % (base, "\n".join(scripts)))
            dlg.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
            dlg.add_button(_("Import anyway"), Gtk.ResponseType.OK)
            resp = dlg.run()
            dlg.destroy()
            if resp != Gtk.ResponseType.OK:
                return
        stem = root if ext.lower() in (".conf",) + IMAGE_EXTS else base
        name = sanitize_name(stem)
        taken = set(self.config_names())
        if not name or name in taken or name != stem:
            name = self.ask_name(name or "wg0", taken)
            if not name:
                return
        self.save_config(name, text, new=True)

    def about(self):
        dlg = Gtk.AboutDialog(transient_for=self.window, modal=True)
        dlg.set_program_name("WireGuard GUI")
        dlg.set_version(VERSION)
        dlg.set_logo_icon_name(APP_ID)
        dlg.set_comments(_("Graphical manager for WireGuard VPN tunnels") + "\n\n" +
                         _("Unofficial. WireGuard is a registered trademark of Jason A. Donenfeld."))
        dlg.set_license_type(Gtk.License.GPL_3_0)
        dlg.set_website("https://github.com/DeltaSoft-Amiga/wireguard-gui")
        dlg.set_authors(["DeltaSoft-Amiga"])
        dlg.run()
        dlg.destroy()


def main():
    app = App()
    return app.run(sys.argv)
