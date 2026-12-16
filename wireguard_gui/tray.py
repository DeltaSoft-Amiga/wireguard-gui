"""System tray icon that works with every panel/window manager we know of.

* StatusNotifierItem + com.canonical.dbusmenu, implemented directly on D-Bus
  (no libappindicator needed): KDE Plasma, XFCE, Cinnamon, MATE, LXQt, Budgie,
  Deepin, GNOME with the AppIndicator extension, waybar/sfwbar/yambar on
  sway, Hyprland, river, labwc, Wayfire... on X11 and Wayland.
* XEmbed (Gtk.StatusIcon) on X11 when no StatusNotifier host is running:
  i3bar, polybar, tint2 (Openbox), awesome, dwm, bspwm, Fluxbox, IceWM,
  stalonetray, trayer, older panels.

The tray switches between the two at runtime if panels start or stop.
"""
import os
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .i18n import _  # noqa: E402

ICON_ACTIVE = "wireguard-gui-active"
ICON_INACTIVE = "wireguard-gui-inactive"
ICON_WARNING = "wireguard-gui-warning"

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/StatusNotifierItem/Menu"

SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <method name="ContextMenu"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
    <method name="Activate"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
    <method name="SecondaryActivate"><arg name="x" type="i" direction="in"/><arg name="y" type="i" direction="in"/></method>
    <method name="Scroll"><arg name="delta" type="i" direction="in"/><arg name="orientation" type="s" direction="in"/></method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewAttentionIcon"/>
    <signal name="NewOverlayIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus"><arg name="status" type="s"/></signal>
  </interface>
</node>
"""

MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" name="parentId" direction="in"/>
      <arg type="i" name="recursionDepth" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="u" name="revision" direction="out"/>
      <arg type="(ia{sv}av)" name="layout" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="a(ia{sv})" name="properties" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="name" direction="in"/>
      <arg type="v" name="value" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="eventId" direction="in"/>
      <arg type="v" name="data" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" name="events" direction="in"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" name="id" direction="in"/>
      <arg type="b" name="needUpdate" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="ai" name="updatesNeeded" direction="out"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{sv})" name="updatedProps"/>
      <arg type="a(ias)" name="removedProps"/>
    </signal>
    <signal name="LayoutUpdated">
      <arg type="u" name="revision"/>
      <arg type="i" name="parent"/>
    </signal>
    <signal name="ItemActivationRequested">
      <arg type="i" name="id"/>
      <arg type="u" name="timestamp"/>
    </signal>
  </interface>
</node>
"""


def is_x11():
    d = Gdk.Display.get_default()
    return d is not None and "X11" in type(d).__name__


def is_gnome():
    return "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def is_xfce():
    return "XFCE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


XFCE_TRAY_PLUGINS = ("systray", "statusnotifier", "indicator", "notification-area")


def xfce_panel_has_tray():
    """XFCE: is there a notification area plugin in any panel? None if unknown."""
    if not is_xfce() or not shutil.which("xfconf-query"):
        return None
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-panel", "-p", "/plugins", "-lv"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    plugins = [line.split()[-1] for line in out.splitlines()
               if line.split() and line.split()[0].count("/") == 2 and len(line.split()) > 1]
    if not plugins:
        return None
    return any(p in XFCE_TRAY_PLUGINS for p in plugins)


def xfce_add_tray_to_panel():
    subprocess.Popen(["xfce4-panel", "--add=systray"])


def icon_pixmaps(name, sizes=(16, 22, 24, 32, 48)):
    """ARGB32 (network byte order) pixmaps for hosts that cannot look icons up by name."""
    theme = Gtk.IconTheme.get_default()
    out = []
    for size in sizes:
        try:
            info = theme.lookup_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
            pb = info.load_icon() if info else None
        except GLib.Error:
            pb = None
        if pb is None:
            continue
        if not pb.get_has_alpha():
            pb = pb.add_alpha(False, 0, 0, 0)
        w, h, stride = pb.get_width(), pb.get_height(), pb.get_rowstride()
        src = pb.get_pixels()
        argb = bytearray(w * h * 4)
        i = 0
        for y in range(h):
            row = y * stride
            for x in range(w):
                p = row + x * 4
                argb[i] = src[p + 3]
                argb[i + 1] = src[p]
                argb[i + 2] = src[p + 1]
                argb[i + 3] = src[p + 2]
                i += 4
        out.append((w, h, bytes(argb)))
    return out


class MenuModel:
    """Flat menu shared by the D-Bus menu and the Gtk.Menu of the XEmbed icon."""

    def __init__(self):
        self.items = []  # dicts: id, type, label, toggle, checked, callback
        self.revision = 1

    def set(self, items):
        self.items = []
        for n, it in enumerate(items, start=1):
            it = dict(it)
            it["id"] = n
            self.items.append(it)
        self.revision += 1

    def get(self, item_id):
        for it in self.items:
            if it["id"] == item_id:
                return it
        return None

    def props(self, it):
        if it.get("type") == "separator":
            return {"type": GLib.Variant("s", "separator")}
        p = {"label": GLib.Variant("s", it.get("label", "")),
             "enabled": GLib.Variant("b", True),
             "visible": GLib.Variant("b", True)}
        if it.get("toggle"):
            p["toggle-type"] = GLib.Variant("s", "checkmark")
            p["toggle-state"] = GLib.Variant("i", 1 if it.get("checked") else 0)
        return p


class SNIItem:
    """org.kde.StatusNotifierItem exported on the session bus."""

    def __init__(self, tray, icon_dir):
        self.tray = tray
        self.icon_dir = icon_dir or ""
        self.icon = ICON_INACTIVE
        self.tooltip = "WireGuard GUI"
        self.pixmap_cache = {}
        self.conn = None
        self.bus_name = "org.kde.StatusNotifierItem-%d-1" % os.getpid()
        self.name_owned = False
        self.watcher_present = False
        self.host_registered = False
        self.registered = False
        self.ids = []
        try:
            self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        sni_info = Gio.DBusNodeInfo.new_for_xml(SNI_XML).interfaces[0]
        menu_info = Gio.DBusNodeInfo.new_for_xml(MENU_XML).interfaces[0]
        self.ids.append(self.conn.register_object(
            ITEM_PATH, sni_info, self._sni_call, self._sni_prop, None))
        self.ids.append(self.conn.register_object(
            MENU_PATH, menu_info, self._menu_call, self._menu_prop, None))
        Gio.bus_own_name_on_connection(self.conn, self.bus_name,
                                       Gio.BusNameOwnerFlags.NONE,
                                       self._name_acquired, None)
        Gio.bus_watch_name_on_connection(self.conn, WATCHER_NAME,
                                         Gio.BusNameWatcherFlags.NONE,
                                         self._watcher_appeared, self._watcher_vanished)
        for sig in ("StatusNotifierHostRegistered", "StatusNotifierHostUnregistered"):
            self.conn.signal_subscribe(WATCHER_NAME, WATCHER_NAME, sig, WATCHER_PATH,
                                       None, Gio.DBusSignalFlags.NONE,
                                       lambda *_a: self._check_host())

    @property
    def visible(self):
        return self.registered and self.host_registered

    # -- registration
    def _name_acquired(self, *_a):
        self.name_owned = True
        self._register()

    def _watcher_appeared(self, *_a):
        self.watcher_present = True
        self._register()

    def _watcher_vanished(self, *_a):
        self.watcher_present = self.registered = self.host_registered = False
        self.tray.reconcile()

    def _register(self):
        if not (self.name_owned and self.watcher_present):
            return

        def done(conn, res):
            try:
                conn.call_finish(res)
                self.registered = True
            except GLib.Error:
                self.registered = False
            self._check_host()
        self.conn.call(WATCHER_NAME, WATCHER_PATH, WATCHER_NAME,
                       "RegisterStatusNotifierItem", GLib.Variant("(s)", (self.bus_name,)),
                       None, Gio.DBusCallFlags.NONE, 3000, None, done)

    def _check_host(self):
        def done(conn, res):
            try:
                v = conn.call_finish(res).unpack()[0]
                self.host_registered = bool(v)
            except GLib.Error:
                # some watchers lack the property: assume a host if we registered
                self.host_registered = self.registered
            self.tray.reconcile()
        self.conn.call(WATCHER_NAME, WATCHER_PATH, "org.freedesktop.DBus.Properties", "Get",
                       GLib.Variant("(ss)", (WATCHER_NAME, "IsStatusNotifierHostRegistered")),
                       None, Gio.DBusCallFlags.NONE, 3000, None, done)

    # -- StatusNotifierItem
    def _pixmaps(self, name):
        if name not in self.pixmap_cache:
            self.pixmap_cache[name] = icon_pixmaps(name)
        return self.pixmap_cache[name]

    def _sni_prop(self, conn, sender, path, iface, prop):
        empty = GLib.Variant("a(iiay)", [])
        return {
            "Category": lambda: GLib.Variant("s", "ApplicationStatus"),
            "Id": lambda: GLib.Variant("s", "wireguard-gui"),
            "Title": lambda: GLib.Variant("s", self.tooltip),
            "Status": lambda: GLib.Variant("s", "Active"),
            "WindowId": lambda: GLib.Variant("i", 0),
            "IconName": lambda: GLib.Variant("s", self.icon),
            "IconThemePath": lambda: GLib.Variant("s", self.icon_dir),
            "IconPixmap": lambda: GLib.Variant("a(iiay)", self._pixmaps(self.icon)),
            "OverlayIconName": lambda: GLib.Variant("s", ""),
            "OverlayIconPixmap": lambda: empty,
            "AttentionIconName": lambda: GLib.Variant("s", ""),
            "AttentionIconPixmap": lambda: empty,
            "AttentionMovieName": lambda: GLib.Variant("s", ""),
            "ToolTip": lambda: GLib.Variant("(sa(iiay)ss)", (self.icon, [], "WireGuard GUI", self.tooltip)),
            "ItemIsMenu": lambda: GLib.Variant("b", False),
            "Menu": lambda: GLib.Variant("o", MENU_PATH),
        }.get(prop, lambda: None)()

    def _sni_call(self, conn, sender, path, iface, method, params, invocation):
        if method in ("Activate", "SecondaryActivate"):
            GLib.idle_add(lambda: self.tray.app.toggle_window() and False)
        elif method == "ContextMenu":
            # hosts without dbusmenu support: pop up our own menu
            GLib.idle_add(lambda: self.tray.popup_gtk_menu() and False)
        invocation.return_value(None)

    def _emit(self, path, iface, signal, params=None):
        if self.conn:
            try:
                self.conn.emit_signal(None, path, iface, signal, params)
            except GLib.Error:
                pass

    def set_icon(self, icon, tooltip):
        changed_icon = icon != self.icon
        changed_tip = tooltip != self.tooltip
        self.icon, self.tooltip = icon, tooltip
        if changed_icon:
            self._emit(ITEM_PATH, "org.kde.StatusNotifierItem", "NewIcon")
        if changed_tip:
            self._emit(ITEM_PATH, "org.kde.StatusNotifierItem", "NewToolTip")
            self._emit(ITEM_PATH, "org.kde.StatusNotifierItem", "NewTitle")

    # -- dbusmenu
    def _layout_item(self, it):
        return GLib.Variant("(ia{sv}av)", (it["id"], self.tray.model.props(it), []))

    def _menu_call(self, conn, sender, path, iface, method, params, invocation):
        model = self.tray.model
        if method == "GetLayout":
            parent = params.unpack()[0]
            if parent == 0:
                children = [self._layout_item(it) for it in model.items]
                root = (0, {"children-display": GLib.Variant("s", "submenu")}, children)
            else:
                it = model.get(parent)
                root = (parent, model.props(it) if it else {}, [])
            invocation.return_value(GLib.Variant("(u(ia{sv}av))", (model.revision, root)))
        elif method == "GetGroupProperties":
            ids = params.unpack()[0]
            res = []
            for it in model.items:
                if not ids or it["id"] in ids:
                    res.append((it["id"], model.props(it)))
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (res,)))
        elif method == "GetProperty":
            item_id, name = params.unpack()
            it = model.get(item_id)
            val = model.props(it).get(name) if it else None
            invocation.return_value(GLib.Variant("(v)", (val or GLib.Variant("s", ""),)))
        elif method == "Event":
            item_id, event = params.unpack()[:2]
            if event == "clicked":
                self.tray.activate(item_id)
            invocation.return_value(None)
        elif method == "EventGroup":
            for item_id, event, _data, _ts in params.unpack()[0]:
                if event == "clicked":
                    self.tray.activate(item_id)
            invocation.return_value(GLib.Variant("(ai)", ([],)))
        elif method == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
        elif method == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def _menu_prop(self, conn, sender, path, iface, prop):
        return {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", [self.icon_dir] if self.icon_dir else []),
        }.get(prop)

    def menu_changed(self):
        self._emit(MENU_PATH, "com.canonical.dbusmenu", "LayoutUpdated",
                   GLib.Variant("(ui)", (self.tray.model.revision, 0)))


class Tray:
    def __init__(self, app, icon_dir=None):
        self.app = app
        self.model = MenuModel()
        self.names = None
        self.active = set()
        self.status_icon = None
        self.gtk_menu = Gtk.Menu()
        self.listeners = []
        self._syncing = False
        self.panel_has_tray = None
        self._rebuild([], set())
        self.sni = SNIItem(self, icon_dir)
        if is_x11():
            # Created hidden; shown only when no StatusNotifier host is around.
            self.status_icon = Gtk.StatusIcon.new_from_icon_name(ICON_INACTIVE)
            self.status_icon.set_title("WireGuard GUI")
            self.status_icon.set_tooltip_text("WireGuard GUI")
            self.status_icon.set_visible(False)
            self.status_icon.connect("activate", lambda *_a: self.app.toggle_window())
            self.status_icon.connect("popup-menu", self._on_popup)
            self.status_icon.connect("notify::embedded", lambda *_a: self._changed())
        # give panels a moment to answer before deciding
        GLib.timeout_add(1500, lambda: self.reconcile() and False)

    # -- visibility
    def reconcile(self):
        # Some watchers (e.g. Ubuntu's ayatana-indicator-application) claim a host
        # even when no panel shows icons; on XFCE we can check the panel itself.
        self.panel_has_tray = xfce_panel_has_tray()
        if self.status_icon is not None:
            self.status_icon.set_visible(not self.sni.visible)
        self._changed()

    def _changed(self):
        for cb in self.listeners:
            cb()

    @property
    def possible(self):
        """True when an icon could ever be shown in this session."""
        return self.sni.conn is not None or self.status_icon is not None

    @property
    def available(self):
        """True when the icon is shown in a panel right now."""
        if self.panel_has_tray is False:
            return False
        if self.sni.visible:
            return True
        return bool(self.status_icon and self.status_icon.get_visible()
                    and self.status_icon.is_embedded())

    # -- menu
    def _rebuild(self, names, active):
        items = []
        for name in names:
            items.append({"label": name, "toggle": True, "checked": name in active,
                          "callback": lambda n=name: self.app.set_tunnel(n, n not in self.active)})
        if names:
            items.append({"type": "separator"})
        items.append({"label": _("Show window"), "callback": self.app.show_window})
        items.append({"type": "separator"})
        items.append({"label": _("Quit"), "callback": self.app.quit})
        self.model.set(items)

        for child in self.gtk_menu.get_children():
            self.gtk_menu.remove(child)
        for it in self.model.items:
            if it.get("type") == "separator":
                mi = Gtk.SeparatorMenuItem()
            elif it.get("toggle"):
                mi = Gtk.CheckMenuItem.new_with_label(it["label"])
                mi.set_active(it.get("checked", False))
                mi.connect("activate", self._on_check_activate, it)
            else:
                mi = Gtk.MenuItem.new_with_label(it["label"])
                mi.connect("activate", lambda *_a, i=it["id"]: self.activate(i))
            self.gtk_menu.append(mi)
        self.gtk_menu.show_all()

    def _on_check_activate(self, item, it):
        if self._syncing:
            return
        # GTK already flipped the mark; put it back, the next snapshot sets the real state
        self._syncing = True
        item.set_active(it.get("checked", False))
        self._syncing = False
        self.activate(it["id"])

    def activate(self, item_id):
        it = self.model.get(item_id)
        if it and it.get("callback"):
            GLib.idle_add(lambda: it["callback"]() and False)

    def _on_popup(self, icon, button, time):
        self.gtk_menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, time)

    def popup_gtk_menu(self):
        self.gtk_menu.popup_at_pointer(None)

    def update(self, names, active, stale=()):
        names, active, stale = list(names), set(active), set(stale) & set(active)
        if names != self.names or active != self.active:
            self.names, self.active = names, active
            self._rebuild(names, active)
            self.sni.menu_changed()
        icon = ICON_WARNING if stale else ICON_ACTIVE if active else ICON_INACTIVE
        tip = "WireGuard: " + (", ".join(
            (_("%s (not responding)") % n) if n in stale else n for n in sorted(active))
            if active else _("Inactive"))
        self.sni.set_icon(icon, tip)
        if self.status_icon is not None:
            self.status_icon.set_from_icon_name(icon)
            self.status_icon.set_tooltip_text(tip)
