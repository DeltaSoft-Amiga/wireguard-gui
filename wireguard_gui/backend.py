"""Talks to the root helpers through pkexec and reads tunnel status."""
import json
import os
import re
import subprocess
import threading

from gi.repository import GLib

NAME_RE = re.compile(r"^[a-zA-Z0-9_=+.-]{1,15}$")
LIBDIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYSTEM_LIBDIR = "/usr/lib/wireguard-gui"

# pkexec exit codes
PKEXEC_DISMISSED = 126
PKEXEC_NOT_AUTHORIZED = 127


def helper_path(name):
    for p in (os.path.join(LIBDIR, name), os.path.join(LIBDIR, "helpers", name),
              os.path.join(SYSTEM_LIBDIR, name)):
        if os.path.isfile(p):
            return p
    return os.path.join(SYSTEM_LIBDIR, name)


def run_privileged(args, callback, input_data=None):
    """Run the root helper in a thread; call callback(rc, stdout, stderr) in the main loop."""
    def worker():
        try:
            p = subprocess.run(["pkexec", helper_path("wg-gui-helper")] + list(args),
                               input=input_data or "", capture_output=True, text=True)
            res = (p.returncode, p.stdout, p.stderr)
        except Exception as e:  # pkexec missing, etc.
            res = (-1, "", str(e))
        GLib.idle_add(lambda: callback(*res) and False)
    threading.Thread(target=worker, daemon=True).start()


def genkey():
    return subprocess.run(["wg", "genkey"], capture_output=True, text=True,
                          check=True).stdout.strip()


def pubkey(private_key):
    try:
        p = subprocess.run(["wg", "pubkey"], input=private_key + "\n",
                           capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else ""
    except Exception:
        return ""


# Keys only wg-quick understands; phone apps don't run them, so leave them out of QR codes.
QR_DROP_KEYS = ("PreUp", "PostUp", "PreDown", "PostDown", "Table", "SaveConfig")


def qr_text(conf):
    """The configuration as it goes into a QR code: no comments, no wg-quick-only keys."""
    out = []
    for line in conf.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        key = line.split("=", 1)[0].strip().lower()
        if key in (k.lower() for k in QR_DROP_KEYS):
            continue
        if line.startswith("[") and out:
            out.append("")
        out.append(line)
    return "\n".join(out) + "\n"


def qr_png(text):
    """PNG bytes of a QR code for text (needs qrencode). Raises RuntimeError."""
    try:
        p = subprocess.run(["qrencode", "-t", "PNG", "-o", "-", "-l", "M", "-m", "2", "-s", "6"],
                           input=text.encode(), capture_output=True, timeout=10)
    except OSError:
        raise RuntimeError("qrencode-missing")
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(p.stderr.decode(errors="replace").strip() or "qrencode failed")
    return p.stdout


def qr_decode(path):
    """Text of the first QR code in an image file (needs zbarimg). Raises RuntimeError."""
    try:
        p = subprocess.run(["zbarimg", "--raw", "-q", "-Sdisable", "-Sqrcode.enable", path],
                           capture_output=True, timeout=30)
    except OSError:
        raise RuntimeError("zbarimg-missing")
    if p.returncode != 0 or not p.stdout.strip():
        return None
    return p.stdout.decode("utf-8", errors="replace").rstrip("\n") + "\n"


def _read_int(path):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except Exception:
        return 0


def sysfs_snapshot():
    """Status that needs no privileges: active interfaces, traffic, addresses."""
    ifaces = {}
    try:
        names = os.listdir("/sys/class/net")
    except OSError:
        names = []
    for n in names:
        try:
            with open("/sys/class/net/%s/uevent" % n) as f:
                if "DEVTYPE=wireguard" not in f.read():
                    continue
        except OSError:
            continue
        ifaces[n] = {
            "public_key": "", "listen_port": 0, "peers": None, "addresses": [],
            "rx": _read_int("/sys/class/net/%s/statistics/rx_bytes" % n),
            "tx": _read_int("/sys/class/net/%s/statistics/tx_bytes" % n),
        }
    if ifaces:
        try:
            out = subprocess.run(["ip", "-j", "addr", "show"], capture_output=True,
                                 text=True, timeout=5).stdout
            for link in json.loads(out or "[]"):
                if link.get("ifname") in ifaces:
                    ifaces[link["ifname"]]["addresses"] = [
                        "%s/%s" % (a["local"], a["prefixlen"])
                        for a in link.get("addr_info", []) if "local" in a]
        except Exception:
            pass
    return {"configs": None, "interfaces": ifaces, "limited": True}


class StatusMonitor:
    """Keeps one pkexec'd status helper running and feeds its snapshots to on_snapshot.

    Falls back to unprivileged sysfs polling when the helper cannot run.
    """

    def __init__(self, on_snapshot):
        self.on_snapshot = on_snapshot
        self.proc = None
        self.buf = b""
        self.got_data = False
        self.failures = 0
        self.poll_id = None
        self.watch_id = None

    def start(self):
        try:
            self.proc = subprocess.Popen(
                ["pkexec", helper_path("wg-gui-status"), "--stream"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            self._fallback()
            return
        self.buf = b""
        self.got_data = False
        self.watch_id = GLib.io_add_watch(
            self.proc.stdout.fileno(), GLib.PRIORITY_DEFAULT,
            GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._on_data)

    def _on_data(self, fd, cond):
        data = b""
        if cond & GLib.IO_IN:
            try:
                data = os.read(fd, 1 << 16)
            except OSError:
                data = b""
        if not data:
            self._on_exit()
            return False
        self.buf += data
        *lines, self.buf = self.buf.split(b"\n")
        if lines:
            try:
                snap = json.loads(lines[-1])
            except ValueError:
                return True
            self.got_data = True
            self.failures = 0
            self.on_snapshot(snap)
        return True

    def _on_exit(self):
        proc, self.proc, self.watch_id = self.proc, None, None
        if proc:
            try:
                proc.stdout.close()
                proc.stdin.close()
            except Exception:
                pass
            proc.wait()
        self.failures += 1
        if self.got_data and self.failures < 5:
            GLib.timeout_add_seconds(2, lambda: self.start() and False)
        else:
            self._fallback()

    def _fallback(self):
        if self.poll_id is None:
            self.on_snapshot(sysfs_snapshot())
            self.poll_id = GLib.timeout_add_seconds(2, self._poll)

    def _poll(self):
        self.on_snapshot(sysfs_snapshot())
        return True

    @property
    def limited(self):
        return self.poll_id is not None

    def retry(self):
        """Leave the sysfs fallback and ask polkit again."""
        if self.poll_id is not None:
            GLib.source_remove(self.poll_id)
            self.poll_id = None
        self.failures = 0
        if self.proc is None:
            self.start()

    def refresh(self):
        if self.proc and self.proc.stdin:
            try:
                self.proc.stdin.write(b"refresh\n")
                self.proc.stdin.flush()
                return
            except OSError:
                pass
        if self.poll_id is not None:
            self.on_snapshot(sysfs_snapshot())

    def stop(self):
        if self.watch_id:
            GLib.source_remove(self.watch_id)
            self.watch_id = None
        if self.proc:
            try:
                self.proc.stdin.close()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=3)
            except Exception:
                pass
            self.proc = None
