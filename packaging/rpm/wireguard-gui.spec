Name:           wireguard-gui
Version:        1.2.0
Release:        1%{?dist}
Summary:        Graphical manager for WireGuard VPN tunnels
License:        GPL-3.0-or-later
URL:            https://github.com/DeltaSoft-Amiga/wireguard-gui
BuildArch:      noarch
Source0:        %{name}-%{version}.tar.gz
BuildRequires:  make
Requires:       python3, python3-gobject, gtk3, wireguard-tools, iproute, polkit
Recommends:     (systemd-resolved or openresolv)
Suggests:       gnome-shell-extension-appindicator

%description
Unofficial GTK application to import, create, edit and toggle WireGuard
(wg-quick) tunnels on KDE Plasma, GNOME, XFCE and other desktops, X11 and Wayland.

%prep
%autosetup

%install
make install DESTDIR=%{buildroot} PREFIX=/usr

%post
getent group wireguard >/dev/null || groupadd -r wireguard || :

%files
/usr/bin/wireguard-gui
/usr/lib/wireguard-gui/
/usr/share/applications/io.github.DeltaSoft_Amiga.WireGuardGUI.desktop
/usr/share/metainfo/io.github.DeltaSoft_Amiga.WireGuardGUI.metainfo.xml
/usr/share/polkit-1/actions/io.github.deltasoft-amiga.wireguardgui.policy
/usr/share/polkit-1/rules.d/50-wireguard-gui.rules
/usr/share/icons/hicolor/scalable/apps/*.svg
