# WireGuard GUI

**English** | [Ελληνικά](README.el.md)

An unofficial graphical manager for WireGuard (`wg-quick`) tunnels on Linux.
Written in Python + GTK 3. Runs on **KDE Plasma, GNOME, XFCE**, Cinnamon, MATE, LXQt and
tiling window managers, on both **X11 and Wayland**.

![Screenshot](docs/screenshot.png)

## Features

- Import `.conf` files. You are warned when a file runs `PostUp`/`PreUp`/… commands as root.
- Create tunnels with generated keys; the public key is shown as you type.
- Turn tunnels on and off from the window or the tray icon.
- Live status: peers, endpoint, latest handshake, traffic.
- Warns when an active tunnel stops responding (no handshake with the server for over 3 minutes):
  the tray icon turns orange and a notification appears.
- Show a tunnel as a QR code for the WireGuard app on a phone; import a tunnel from a QR code image.
- Edit, export and delete tunnels; start them at boot (`systemd wg-quick@`).
- Options: only one active tunnel at a time, notifications, start at login (in the tray).
- English and Greek, chosen from the system language.

## Install

Download the package from the [latest release](https://github.com/DeltaSoft-Amiga/wireguard-gui/releases/latest)
and open it with a double-click:

| Distribution | How |
|---|---|
| Ubuntu, Debian, Mint, Pop!_OS, KDE neon | `wireguard-gui_*_all.deb`: opens in App Center / Discover / GDebi |
| Fedora, openSUSE | `wireguard-gui-*.noarch.rpm`: opens in GNOME Software / Discover |
| Any distribution | Download the source, then double-click **Install WireGuard GUI** (or run `./install.sh`) |
| Arch Linux | `makepkg -si` in `packaging/arch` |

To remove it, use your software center or run `./install.sh --uninstall`. Tunnels in `/etc/wireguard` are kept.

## Tray icon

The tray icon is built in. It needs no extra library and uses two protocols, switching between them
at runtime:

| Protocol | Where the icon shows |
|---|---|
| **StatusNotifierItem** (X11 and Wayland) | KDE Plasma, XFCE, Cinnamon, MATE, LXQt, Budgie, Deepin; waybar/sfwbar on sway, Hyprland, river, labwc, Wayfire |
| **XEmbed** (X11, when there is no StatusNotifier host) | i3bar, polybar, tint2 (Openbox), awesome, dwm, bspwm, Fluxbox, IceWM, stalonetray, trayer |

If no icon can be shown, the window explains why and, where it can, fixes it with one click:
- **XFCE panel without a notification area:** an "Add to panel" button.
- **GNOME:** GNOME needs the *AppIndicator* extension. A button enables or installs it.

## Security model

The GUI runs as your user. Root actions go through **polkit/pkexec** and two small helpers:

- `/usr/lib/wireguard-gui/wg-gui-status` is read-only. Local active users can run it **without a password**.
  It never prints private or preshared keys.
- `/usr/lib/wireguard-gui/wg-gui-helper` makes changes (up/down, save, delete). It asks for the **admin password**,
  which polkit remembers for a few minutes.
- Optionally, members of the `wireguard` group can turn existing tunnels on and off **without a password**.
  Editing, importing and deleting still need an admin:
  ```
  sudo usermod -aG wireguard $USER   # then log out and back in
  ```

Configurations are stored as `/etc/wireguard/<name>.conf` (mode `600`), so they stay compatible with `wg-quick` and `systemctl`.

## Building

```
make check        # byte-compile everything
make deb          # dist/wireguard-gui_<version>_all.deb  (needs dpkg-deb)
make rpm          # ~/rpmbuild/RPMS/noarch/…               (needs rpmbuild)
make dist         # source tarball
sudo make install PREFIX=/usr
./bin/wireguard-gui   # run from the source tree
```

To publish a release, push a tag such as `v1.2.0`. GitHub Actions then builds the `.deb`, the `.rpm` and the
source tarball and attaches them to the release.

## Dependencies

`python3`, `python3-gi` (PyGObject), GTK 3, `wireguard-tools`, `iproute2`, `polkit`/`pkexec`, `qrencode`.
Optional: `zbar-tools`/`zbar` (import from QR code images), `systemd-resolved` or `openresolv` (for `DNS =`), `gnome-shell-extension-appindicator` (tray on GNOME).

## License

GPL-3.0-or-later. WireGuard is a registered trademark of Jason A. Donenfeld. This project is not affiliated with
or endorsed by the WireGuard project.
