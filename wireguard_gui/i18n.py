"""Tiny translation table (English source strings, Greek translation)."""
import locale
import os

EL = {
    "WireGuard tunnels": "Σήραγγες WireGuard",
    "Import": "Εισαγωγή",
    "Import tunnel from file": "Εισαγωγή σήραγγας από αρχείο",
    "New": "Νέα",
    "Create a new tunnel": "Δημιουργία νέας σήραγγας",
    "Menu": "Μενού",
    "Activate": "Ενεργοποίηση",
    "Deactivate": "Απενεργοποίηση",
    "Edit": "Επεξεργασία",
    "Export": "Εξαγωγή",
    "Delete": "Διαγραφή",
    "Start at boot": "Εκκίνηση με το σύστημα",
    "Active": "Ενεργή",
    "Inactive": "Ανενεργή",
    "Working…": "Σε εξέλιξη…",
    "No tunnels yet.\nImport a .conf file or create a new tunnel.":
        "Δεν υπάρχουν σήραγγες.\nΕισαγάγετε ένα αρχείο .conf ή δημιουργήστε νέα σήραγγα.",
    "Select a tunnel": "Επιλέξτε μια σήραγγα",
    "Interface": "Διεπαφή",
    "Peer": "Ομότιμος",
    "Public key": "Δημόσιο κλειδί",
    "Listen port": "Θύρα ακρόασης",
    "Addresses": "Διευθύνσεις",
    "Transfer": "Μεταφορά",
    "Endpoint": "Endpoint",
    "Allowed IPs": "Επιτρεπόμενες IP",
    "Latest handshake": "Τελευταία χειραψία",
    "Persistent keepalive": "Μόνιμο keepalive",
    "every %d s": "κάθε %d δ",
    "Never": "Ποτέ",
    "%d s ago": "πριν από %d δ",
    "%d min %d s ago": "πριν από %d λ %d δ",
    "%d h %d min ago": "πριν από %d ώ %d λ",
    "received %s, sent %s": "λήψη %s, αποστολή %s",
    "The tunnel is inactive.": "Η σήραγγα είναι ανενεργή.",
    "Started at boot": "Ξεκινά με το σύστημα",
    "Not started at boot": "Δεν ξεκινά με το σύστημα",
    "Active (not managed here)": "Ενεργή (εκτός διαχείρισης)",
    "Limited view: the tunnel configurations in /etc/wireguard could not be read.":
        "Περιορισμένη προβολή: δεν ήταν δυνατή η ανάγνωση των ρυθμίσεων στο /etc/wireguard.",
    "Retry": "Επανάληψη",
    "Start at login": "Εκκίνηση κατά τη σύνδεση",
    "Keep running in the tray when closed": "Παραμονή στο tray κατά το κλείσιμο",
    "Only one active tunnel at a time": "Μόνο μία ενεργή σήραγγα κάθε φορά",
    "Show notifications": "Εμφάνιση ειδοποιήσεων",
    "About": "Σχετικά",
    "Quit": "Έξοδος",
    "Show window": "Εμφάνιση παραθύρου",
    "_Open": "_Άνοιγμα",
    "_Cancel": "_Ακύρωση",
    "_Save": "Αποθήκευ_ση",
    "Cancel": "Ακύρωση",
    "Save": "Αποθήκευση",
    "WireGuard configuration": "Ρυθμίσεις WireGuard",
    "All files": "Όλα τα αρχεία",
    "Name": "Όνομα",
    "Tunnel name": "Όνομα σήραγγας",
    "Up to 15 characters: letters, digits and _ = + . -":
        "Έως 15 χαρακτήρες: γράμματα, ψηφία και _ = + . -",
    "Choose a name for the tunnel": "Επιλέξτε όνομα για τη σήραγγα",
    "A tunnel named “%s” already exists.": "Υπάρχει ήδη σήραγγα με το όνομα «%s».",
    "Invalid name.": "Μη έγκυρο όνομα.",
    "New tunnel": "Νέα σήραγγα",
    "Edit tunnel “%s”": "Επεξεργασία σήραγγας «%s»",
    "Public key: %s": "Δημόσιο κλειδί: %s",
    "Copy": "Αντιγραφή",
    "The configuration needs an [Interface] section.":
        "Οι ρυθμίσεις χρειάζονται ενότητα [Interface].",
    "The configuration needs a valid PrivateKey.":
        "Οι ρυθμίσεις χρειάζονται έγκυρο PrivateKey.",
    "Could not read “%s”.": "Δεν ήταν δυνατή η ανάγνωση του «%s».",
    "“%s” is not a WireGuard configuration.": "Το «%s» δεν είναι ρύθμιση WireGuard.",
    "Run commands as root?": "Εκτέλεση εντολών ως root;",
    "The configuration “%s” runs these commands as root when the tunnel starts or stops:\n\n%s\n\nImport it only if you trust its source.":
        "Η ρύθμιση «%s» εκτελεί αυτές τις εντολές ως root όταν η σήραγγα ξεκινά ή σταματά:\n\n%s\n\nΕισαγάγετέ τη μόνο αν εμπιστεύεστε την πηγή της.",
    "Import anyway": "Εισαγωγή παρ' όλα αυτά",
    "Delete tunnel “%s”?": "Διαγραφή σήραγγας «%s»;",
    "Its configuration file will be removed. This cannot be undone.":
        "Το αρχείο ρυθμίσεών της θα αφαιρεθεί. Η ενέργεια δεν αναιρείται.",
    "Export tunnel": "Εξαγωγή σήραγγας",
    "Operation failed": "Η ενέργεια απέτυχε",
    "Could not activate “%s”": "Αδυναμία ενεργοποίησης «%s»",
    "Could not deactivate “%s”": "Αδυναμία απενεργοποίησης «%s»",
    "Could not save “%s”": "Αδυναμία αποθήκευσης «%s»",
    "Could not delete “%s”": "Αδυναμία διαγραφής «%s»",
    "Could not read “%s”": "Αδυναμία ανάγνωσης «%s»",
    "Could not change boot start for “%s”": "Αδυναμία αλλαγής εκκίνησης για «%s»",
    "Could not write the file": "Αδυναμία εγγραφής του αρχείου",
    "You are not authorized to do this.": "Δεν έχετε εξουσιοδότηση για αυτή την ενέργεια.",
    "Tunnel “%s” is active": "Η σήραγγα «%s» είναι ενεργή",
    "Tunnel “%s” is inactive": "Η σήραγγα «%s» είναι ανενεργή",
    "Graphical manager for WireGuard VPN tunnels":
        "Γραφικός διαχειριστής για σήραγγες VPN WireGuard",
    "Unofficial. WireGuard is a registered trademark of Jason A. Donenfeld.":
        "Ανεπίσημο. Το WireGuard είναι σήμα κατατεθέν του Jason A. Donenfeld.",
    "The changes take effect now; the tunnel was restarted.":
        "Οι αλλαγές εφαρμόστηκαν· η σήραγγα επανεκκινήθηκε.",
    "The “wg” program was not found. Install wireguard-tools.":
        "Δεν βρέθηκε το πρόγραμμα «wg». Εγκαταστήστε το wireguard-tools.",
    "Enable": "Ενεργοποίηση",
    "Add to panel": "Προσθήκη στον πίνακα",
    "Your panel has no notification area, so no tray icons can be shown.":
        "Ο πίνακάς σας δεν έχει περιοχή ειδοποιήσεων, γι' αυτό δεν εμφανίζονται εικονίδια tray.",
    "Install": "Εγκατάσταση",
    "To show the icon in the GNOME top bar, the AppIndicator extension must be enabled.":
        "Για να εμφανίζεται το εικονίδιο στην πάνω μπάρα του GNOME, πρέπει να ενεργοποιηθεί η επέκταση AppIndicator.",
    "The AppIndicator extension is enabled. Log out and back in to see the icon in the top bar.":
        "Η επέκταση AppIndicator είναι ενεργή. Αποσυνδεθείτε και συνδεθείτε ξανά για να δείτε το εικονίδιο στην πάνω μπάρα.",
    "GNOME shows icons in the top bar only with the AppIndicator extension.":
        "Το GNOME εμφανίζει εικονίδια στην πάνω μπάρα μόνο με την επέκταση AppIndicator.",
    "GNOME shows icons in the top bar only with the AppIndicator extension. Install the package “%s” and log out and back in.":
        "Το GNOME εμφανίζει εικονίδια στην πάνω μπάρα μόνο με την επέκταση AppIndicator. Εγκαταστήστε το πακέτο «%s» και αποσυνδεθείτε/συνδεθείτε ξανά.",
    "No system tray was found. Add a notification area (system tray) to your panel; on sway/Hyprland enable the “tray” module of waybar.":
        "Δεν βρέθηκε περιοχή ειδοποιήσεων (tray). Προσθέστε την στον πίνακά σας· σε sway/Hyprland ενεργοποιήστε το module «tray» του waybar.",
    "Installing the AppIndicator extension…": "Εγκατάσταση της επέκτασης AppIndicator…",
    "The AppIndicator extension is installed. Log out and back in to see the icon in the top bar.":
        "Η επέκταση AppIndicator εγκαταστάθηκε. Αποσυνδεθείτε και συνδεθείτε ξανά για να δείτε το εικονίδιο στην πάνω μπάρα.",
    "%s (not responding)": "%s (δεν αποκρίνεται)",
    "%d s": "%d δευτ.",
    "%d min": "%d λεπ.",
    "%d h %d min": "%d ώρ. %d λεπ.",
    "Active, not responding": "Ενεργή, δεν αποκρίνεται",
    "No handshake with the server for %s. Check your internet connection, and that the server is running and reachable.":
        "Καμία χειραψία με τον διακομιστή εδώ και %s. Ελέγξτε τη σύνδεσή σας στο διαδίκτυο και ότι ο διακομιστής λειτουργεί και είναι προσβάσιμος.",
    "Tunnel “%s” is not responding": "Η σήραγγα «%s» δεν αποκρίνεται",
    "No handshake with the server for %s.": "Καμία χειραψία με τον διακομιστή εδώ και %s.",
    "Tunnel “%s” is responding again": "Η σήραγγα «%s» αποκρίνεται ξανά",
    "QR code": "Κωδικός QR",
    "Show the tunnel as a QR code for the WireGuard app on a phone":
        "Εμφάνιση της σήραγγας ως κωδικού QR για την εφαρμογή WireGuard του κινητού",
    "Could not create the QR code": "Δεν ήταν δυνατή η δημιουργία του κωδικού QR",
    "The “qrencode” program was not found. Install the package “qrencode”.":
        "Το πρόγραμμα «qrencode» δεν βρέθηκε. Εγκαταστήστε το πακέτο «qrencode».",
    "QR code for “%s”": "Κωδικός QR για «%s»",
    "Close": "Κλείσιμο",
    "In the WireGuard app on your phone, tap “+” and choose to scan a QR code.":
        "Στην εφαρμογή WireGuard του κινητού σας, πατήστε «+» και επιλέξτε σάρωση κωδικού QR.",
    "The QR code contains the tunnel's private key: show it only to the device that will use the tunnel. Two devices cannot use the same key at the same time; give each device its own tunnel.":
        "Ο κωδικός QR περιέχει το ιδιωτικό κλειδί της σήραγγας: δείξτε τον μόνο στη συσκευή που θα τη χρησιμοποιήσει. Δύο συσκευές δεν μπορούν να χρησιμοποιούν το ίδιο κλειδί ταυτόχρονα· δώστε σε κάθε συσκευή τη δική της σήραγγα.",
    "WireGuard configuration or QR code image": "Ρυθμίσεις WireGuard ή εικόνα κωδικού QR",
    "Reading QR codes needs the “zbarimg” program. Install the package “zbar-tools” (Debian, Ubuntu) or “zbar” (Fedora, Arch).":
        "Για την ανάγνωση κωδικών QR χρειάζεται το πρόγραμμα «zbarimg». Εγκαταστήστε το πακέτο «zbar-tools» (Debian, Ubuntu) ή «zbar» (Fedora, Arch).",
    "No QR code was found in “%s”.": "Δεν βρέθηκε κωδικός QR στο «%s».",

}


def _lang():
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var)
        if v:
            return v.split(":")[0].lower()
    try:
        return (locale.getlocale()[0] or "").lower()
    except Exception:
        return ""


_TABLE = EL if _lang().startswith("el") else {}


def _(s):
    return _TABLE.get(s, s)
