%global srcname wireguard-gui

Name:           wireguard-gui-gtk
Version:        1.3.0
Release:        1%{?dist}
Summary:        GTK manager for WireGuard tunnels with a tray icon
License:        GPL-3.0-or-later
URL:            https://github.com/DeltaSoft-Amiga/wireguard-gui
Source0:        %{url}/archive/v%{version}/%{srcname}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  make
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib
Requires:       python3
Requires:       python3-gobject
Requires:       gtk3
Requires:       wireguard-tools
Requires:       iproute
Requires:       polkit
Requires:       qrencode
Recommends:     (systemd-resolved or openresolv)
Suggests:       gnome-shell-extension-appindicator
Recommends:     zbar
Conflicts:      wireguard-gui
Requires(post): shadow-utils

%description
Unofficial GTK application to import, create, edit and toggle WireGuard
(wg-quick) tunnels on KDE Plasma, GNOME, XFCE and tiling window managers,
on X11 and Wayland, with a tray icon (StatusNotifierItem or XEmbed).

%prep
%autosetup -n %{srcname}-%{version}

%build
# nothing to build: pure Python

%install
make install DESTDIR=%{buildroot} PREFIX=/usr

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/*.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/*.metainfo.xml

%post
getent group wireguard >/dev/null || groupadd -r wireguard || :

%files
%license LICENSE
%doc README.md README.el.md
%{_bindir}/wireguard-gui
/usr/lib/wireguard-gui/
%{_datadir}/applications/io.github.DeltaSoft_Amiga.WireGuardGUI.desktop
%{_metainfodir}/io.github.DeltaSoft_Amiga.WireGuardGUI.metainfo.xml
%{_datadir}/polkit-1/actions/io.github.deltasoft-amiga.wireguardgui.policy
%{_datadir}/polkit-1/rules.d/50-wireguard-gui.rules
%{_datadir}/icons/hicolor/scalable/apps/*.svg

%changelog
* Wed Dec 16 2026 DeltaSoft-Amiga <196760813+DeltaSoft-Amiga@users.noreply.github.com> - 1.3.0-1
- QR code export and import
- Warn when an active tunnel stops responding

* Tue Dec 15 2026 DeltaSoft-Amiga <196760813+DeltaSoft-Amiga@users.noreply.github.com> - 1.2.0-1
- First public release
