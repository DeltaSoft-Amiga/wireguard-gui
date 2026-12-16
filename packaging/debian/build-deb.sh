#!/bin/sh
# Builds dist/wireguard-gui_VERSION_all.deb (needs only dpkg-deb and make).
set -e
VERSION=${1:-1.3.0}
cd "$(dirname "$0")/../.."
ROOT=build/deb
rm -rf "$ROOT"
make install DESTDIR="$ROOT" PREFIX=/usr >/dev/null
mkdir -p "$ROOT/DEBIAN" dist
SIZE=$(du -sk "$ROOT" | cut -f1)
cat > "$ROOT/DEBIAN/control" <<CTRL
Package: wireguard-gui
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Maintainer: DeltaSoft-Amiga <196760813+DeltaSoft-Amiga@users.noreply.github.com>
Homepage: https://github.com/DeltaSoft-Amiga/wireguard-gui
Installed-Size: $SIZE
Depends: python3 (>= 3.8), python3-gi, gir1.2-gtk-3.0, wireguard-tools, iproute2, pkexec | policykit-1, qrencode
Recommends: systemd-resolved | resolvconf | openresolv, librsvg2-common, zbar-tools
Suggests: gnome-shell-extension-appindicator
Description: Graphical manager for WireGuard VPN tunnels
 Unofficial GTK application to import, create, edit and toggle WireGuard
 (wg-quick) tunnels. Works on KDE Plasma, GNOME, XFCE and other desktops,
 on X11 and Wayland. Tray icon through StatusNotifierItem or XEmbed, so it
 shows in Plasma, XFCE, Cinnamon, MATE, LXQt, waybar, i3bar, polybar, tint2...
CTRL
cat > "$ROOT/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
getent group wireguard >/dev/null 2>&1 || groupadd --system wireguard || true
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
exit 0
POST
cat > "$ROOT/DEBIAN/postrm" <<'POST'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
exit 0
POST
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/postrm"
dpkg-deb --root-owner-group --build "$ROOT" "dist/wireguard-gui_${VERSION}_all.deb"
