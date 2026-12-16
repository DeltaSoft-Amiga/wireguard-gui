#!/bin/sh
# Graphical installer for WireGuard GUI. Double-click "Install WireGuard GUI"
# or run ./install.sh (add --uninstall to remove it).
# It installs the dependencies with the distribution's package manager
# (apt, dnf, zypper or pacman) and copies the program to /usr.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
ACTION=install
[ "$1" = "--uninstall" ] && ACTION=uninstall

msg() {  # msg info|error|question "text"
    kind=$1; shift
    set -- "$(printf '%b' "$*")"
    if [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && command -v kdialog >/dev/null && [ "$XDG_CURRENT_DESKTOP" = KDE ]; then
        case $kind in info) kdialog --title "WireGuard GUI" --msgbox "$*";;
                      error) kdialog --title "WireGuard GUI" --error "$*";;
                      question) kdialog --title "WireGuard GUI" --yesno "$*";; esac
    elif [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && command -v zenity >/dev/null; then
        case $kind in info) zenity --info --title "WireGuard GUI" --text "$*" 2>/dev/null;;
                      error) zenity --error --title "WireGuard GUI" --text "$*" 2>/dev/null;;
                      question) zenity --question --title "WireGuard GUI" --text "$*" 2>/dev/null;; esac
    elif [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && command -v kdialog >/dev/null; then
        case $kind in info) kdialog --msgbox "$*";; error) kdialog --error "$*";;
                      question) kdialog --yesno "$*";; esac
    else
        echo "$*"
        if [ "$kind" = question ]; then printf "[y/N] "; read -r a; [ "$a" = y ] || [ "$a" = Y ]; fi
    fi
}

as_root() {
    cd "$HERE"
    if [ "$ACTION" = uninstall ]; then
        make uninstall PREFIX=/usr
    else
        if command -v apt-get >/dev/null; then
            export DEBIAN_FRONTEND=noninteractive
            apt-get update -q || true
            apt-get install -y python3 python3-gi gir1.2-gtk-3.0 wireguard-tools iproute2 qrencode make
            apt-get install -y zbar-tools || true  # optional: QR code image import
            apt-get install -y pkexec || apt-get install -y policykit-1 || true
            [ "$GNOME" = 1 ] && { apt-get install -y gnome-shell-extension-appindicator || true; }
        elif command -v dnf >/dev/null; then
            dnf install -y python3 python3-gobject gtk3 wireguard-tools iproute polkit qrencode make
            dnf install -y zbar || true  # optional: QR code image import
            [ "$GNOME" = 1 ] && { dnf install -y gnome-shell-extension-appindicator || true; }
        elif command -v zypper >/dev/null; then
            zypper --non-interactive install python3 python3-gobject python3-gobject-Gdk typelib-1_0-Gtk-3_0 wireguard-tools iproute2 polkit qrencode make
            zypper --non-interactive install zbar || true  # optional: QR code image import
            [ "$GNOME" = 1 ] && { zypper --non-interactive install gnome-shell-extension-appindicator || true; }
        elif command -v pacman >/dev/null; then
            pacman -S --needed --noconfirm python python-gobject gtk3 wireguard-tools iproute2 polkit qrencode make
            pacman -S --needed --noconfirm zbar || true  # optional: QR code image import
            [ "$GNOME" = 1 ] && { pacman -S --needed --noconfirm gnome-shell-extension-appindicator || true; }
        else
            echo "Unknown package manager: install python3-gobject, GTK 3 and wireguard-tools yourself." >&2
        fi
        make install PREFIX=/usr
        getent group wireguard >/dev/null 2>&1 || groupadd --system wireguard 2>/dev/null || true
    fi
    command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
}

if [ "$2" = "--as-root" ] || [ "$1" = "--as-root" ]; then
    as_root
    exit 0
fi

if [ "$ACTION" = uninstall ]; then
    msg question "Remove WireGuard GUI from this computer?\n\nYour tunnels in /etc/wireguard are kept." || exit 0
else
    msg question "Install WireGuard GUI?\n\nMissing dependencies (GTK, wireguard-tools) will be installed too. You will be asked for the administrator password." || exit 0
fi

LOG=$(mktemp)
if [ "$(id -u)" = 0 ]; then
    run() { "$@"; }
elif command -v pkexec >/dev/null && [ -n "$DISPLAY$WAYLAND_DISPLAY" ]; then
    run() { pkexec "$@"; }
else
    run() { sudo "$@"; }
fi
GNOME=0
case "$(echo "$XDG_CURRENT_DESKTOP" | tr a-z A-Z)" in *GNOME*) GNOME=1;; esac
if run env GNOME=$GNOME sh "$HERE/install.sh" "$1" --as-root >"$LOG" 2>&1; then
    if [ "$ACTION" = uninstall ]; then
        msg info "WireGuard GUI was removed."
    else
        EXTRA=""
        if [ "$GNOME" = 1 ] && command -v gnome-extensions >/dev/null; then
            for u in ubuntu-appindicators@ubuntu.com appindicatorsupport@rgcjonas.gmail.com; do
                if gnome-extensions list | grep -qx "$u"; then
                    gnome-extensions enable "$u" 2>/dev/null || true
                    cur=$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null)
                    case "$cur" in *"$u"*) ;; "@as []"|"[]") gsettings set org.gnome.shell enabled-extensions "['$u']";;
                        *) gsettings set org.gnome.shell enabled-extensions "${cur%]}, '$u']";; esac
                    EXTRA="\n\nThe tray icon appears in the GNOME top bar after you log out and back in."
                    break
                fi
            done
        fi
        msg info "WireGuard GUI is installed.\n\nYou can find it in the applications menu.$EXTRA"
    fi
else
    msg error "Something went wrong:\n\n$(tail -n 15 "$LOG")"
    rm -f "$LOG"
    exit 1
fi
rm -f "$LOG"
