#!/usr/bin/env python3
"""
CS9711 Fingerprint Manager — GUI for Chipsailing CS9711 fingerprint scanner.

Controls: retry delay, PAM attempts/timeout, auth locations, enrollment,
driver maintenance. Uses GTK4 + libadwaita for native GNOME look.
"""

import gi
import glob
import logging
import shutil
import os
import re
import shlex
import signal
import subprocess
import tempfile
import threading
import time

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk

APP_ID = "com.github.mmhfarooque.cs9711-manager"
APP_AUTHOR = "Mahmud Farooque"
APP_AUTHOR_EMAIL = "farooque7@gmail.com"
AUTHOR_URL = "https://github.com/mmhfarooque"
CONTRIBUTORS = ["Gavin Graham"]
PROJECT_URL = "https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux"
USB_IDS = {"2541:0236", "2541:9711"}
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DRIVER_DIR = os.path.join(SCRIPT_DIR, "libfprint-CS9711")
CS9711_SRC = os.path.join(DRIVER_DIR, "libfprint", "drivers", "cs9711", "cs9711.c")

# ============================================================================
# Logging — all events written to ~/.local/share/cs9711-manager/cs9711.log
# ============================================================================

LOG_DIR = os.path.join(os.path.expanduser("~"), ".local", "share", "cs9711-manager")
LOG_FILE = os.path.join(LOG_DIR, "cs9711.log")
os.makedirs(LOG_DIR, exist_ok=True)

log = logging.getLogger("cs9711")
log.setLevel(logging.DEBUG)

# File handler — keeps last 3 logs, 1MB each
from logging.handlers import RotatingFileHandler
_fh = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3)
_fh.setFormatter(logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
))
log.addHandler(_fh)

# Also log to stderr for terminal debugging
_sh = logging.StreamHandler()
_sh.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
_sh.setLevel(logging.INFO)
log.addHandler(_sh)

def get_app_version():
    """Read version from VERSION file."""
    try:
        with open(os.path.join(SCRIPT_DIR, "VERSION")) as f:
            return f.read().strip()
    except FileNotFoundError:
        return "dev"

APP_VERSION = get_app_version()

PAM_DIR = "/etc/pam.d"
# Vendor PAM dir: on modern openSUSE/Fedora, service files (sddm, sudo, polkit-1,
# kde-fingerprint, ...) ship here and /etc/pam.d holds only admin overrides.
# PAM searches /etc/pam.d first, then this. We mirror that so detection and the
# per-service toggles see the real files, not just the (often empty) /etc copies.
VENDOR_PAM_DIR = "/usr/lib/pam.d"

# Marker stamped into any /etc/pam.d override the GUI creates, so we can safely
# identify and revert our own files without clobbering admin-authored ones.
PAM_MARK = "# cs9711-managed"


# Debian/Ubuntu GDM: greeter-wide settings, compiled into the login screen's
# dconf database by GENERATE. See /usr/share/doc/gdm3/README.Debian.
GDM_GREETER_DEFAULTS = "/etc/gdm3/greeter.dconf-defaults"
GDM_GENERATE_CONFIG = "/usr/share/gdm/generate-config"
GNOME_LOGIN_SCHEMA = "org.gnome.login-screen"
GNOME_FP_KEY = "enable-fingerprint-authentication"

# Marks the pair of lines that _gdm_login_cmd() puts in gdm-password.
GDM_LOGIN_MARK = f"{PAM_MARK} login-only"

# Cinnamon 6.8+ hides the lock screen's password field until PAM asks for a
# password, i.e. until pam_fprintd gives up, and closes the unlock dialog after
# 30 idle seconds. Our default 30 s timeout could keep the field from ever
# appearing, so the "cinnamon" service gets at most this many seconds.
CINNAMON_MAX_TIMEOUT = 10


def _pam_path(name):
    """Resolve a PAM service name to its active file: /etc/pam.d wins, else vendor."""
    if name.startswith("/"):
        return name
    etc = os.path.join(PAM_DIR, name)
    if os.path.exists(etc):
        return etc
    vendor = os.path.join(VENDOR_PAM_DIR, name)
    return vendor if os.path.exists(vendor) else etc

# Distro-wide common authentication stack files. Used by get_pam_settings() to
# locate the file holding the active pam_fprintd.so line, and by the auth-
# location heuristic to detect services that fall back to PAM defaults.
PAM_FILES = [
    "/etc/pam.d/common-auth",       # Debian, Ubuntu, Mint, Pop!_OS
    "/etc/pam.d/system-auth",       # Fedora, RHEL, CentOS, Arch, Manjaro
    "/etc/pam.d/fingerprint-auth",  # Fedora alternative
    "/etc/pam.d/password-auth",     # Fedora alternative
    "/etc/pam.d/common-auth-pc",    # openSUSE
]

# Bare filenames (relative to /etc/pam.d/) of the same set, for include-resolution.
DISTRO_COMMON_AUTH_FILES = [os.path.basename(p) for p in PAM_FILES]

# PAM service files to check per auth context, covering the major
# desktop environments and login managers across popular distros.
SERVICE_PAM_FILES = {
    "Login screen": [
        "plasmalogin",           # KDE Plasma 6.7+ — replaced sddm (Fedora 44, CachyOS)
        "sddm",                  # KDE (Plasma 6.6 and earlier)
#        "gdm-password",          # GNOME
        "gdm-fingerprint",       # GNOME (fingerprint-specific)
        "greetd",                # greetd default service (tuigreet / regreet)
        "cosmic-greeter",        # COSMIC, when it names its own service
        "lightdm",               # XFCE / Cinnamon / Mint default
        "lxdm",                  # LXDE
        "login",                 # TTY login, and COSMIC's greetd service = login
    ],
    "Lock screen": [
        "omarchy-lock-fingerprint",  # Omarchy Shell dedicated fingerprint flow
        "kde-fingerprint",       # KDE Plasma 6 — dedicated fingerprint stack (native)
        "kscreenlocker",         # KDE Plasma 6
        "kscreenlocker_greet",   # KDE Plasma 6 (alt)
        "kde",                   # KDE generic
        "gdm-fingerprint",       # GNOME (also handles unlock)
        "cinnamon",              # Cinnamon 6.8+ (Mint 27), lock screen built in
        "cinnamon-screensaver",  # Cinnamon 6.6 and earlier
        "mate-screensaver",      # MATE
        "xfce4-screensaver",     # XFCE
        "light-locker",          # LightDM lock helper
    ],
    "sudo": ["sudo"],
    "polkit": ["polkit-1", "polkit-1-kde-1"],
}

# Order of the tiles in the enrollment grid: one row of five per hand.
FINGERS = [
    ("right-index-finger", "Right index finger"),
    ("right-middle-finger", "Right middle finger"),
    ("right-ring-finger", "Right ring finger"),
    ("right-little-finger", "Right little finger"),
    ("right-thumb", "Right thumb"),
    ("left-index-finger", "Left index finger"),
    ("left-middle-finger", "Left middle finger"),
    ("left-ring-finger", "Left ring finger"),
    ("left-little-finger", "Left little finger"),
    ("left-thumb", "Left thumb"),
]
FINGERS_PER_ROW = 5

FINGER_NAMES = {fid: fname for fid, fname in FINGERS}

# ============================================================================
# Styling
# ============================================================================
# Deliberately theme-agnostic: no hardcoded colours, only alpha over
# currentColor and libadwaita's own success colour, so the same sheet reads correctly under GNOME's Adwaita, KDE
# Plasma's Breeze, Cinnamon, XFCE and in both light and dark variants.
_CSS = b"""
.cs-pill {
  padding: 2px 10px;
  border-radius: 999px;
  background: alpha(currentColor, .10);
}
.cs-hero {
  padding: 6px 2px;
}
.cs-hero-icon {
  min-width: 52px;
  min-height: 52px;
}
.cs-finger {
  padding: 6px 2px;
}
.cs-finger-icon {
  padding: 8px;
  border-radius: 10px;
  border: 2px solid alpha(currentColor, .20);
}
.cs-enrolled .cs-finger-icon,
.cs-finger-icon.cs-enrolled {
  border-color: @success_color;
}
"""


def install_css():
    """Attach the stylesheet once per display."""
    display = Gdk.Display.get_default()
    if display is None or getattr(install_css, "_done", False):
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(_CSS)
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    # The app's own icon is not installed into the icon theme by any script.
    Gtk.IconTheme.get_for_display(display).add_search_path(
        os.path.join(SCRIPT_DIR, "assets")
    )
    install_css._done = True


def pick_icon(*names):
    """First icon name that the running icon theme actually has.

    Symbolic names are NOT portable: `auth-fingerprint-symbolic` exists in
    Adwaita but not in KDE Breeze, where it renders as the broken-image glyph
    (the same trap documented in cs9711-manager.desktop). Callers pass a
    preference list ending in something universally present.
    """
    display = Gdk.Display.get_default()
    if display is not None:
        theme = Gtk.IconTheme.get_for_display(display)
        for n in names:
            if theme.has_icon(n):
                return n
    return names[-1]


def max_content_height():
    """Cap for the scrolled content's natural height: most of the primary
    monitor's work area.

    Paired with propagate-natural-height on the scroller, this lets the
    window size itself to whatever the active theme and font actually
    render (so the dashboard never needs to scroll on an ordinary screen)
    while still degrading to scrolling instead of requesting a window
    taller than the display when fonts are large or the screen is small.
    """
    display = Gdk.Display.get_default()
    if display is None:
        return 900
    monitors = display.get_monitors()
    if monitors.get_n_items() == 0:
        return 900
    geometry = monitors.get_item(0).get_geometry()
    return max(480, int(geometry.height * 0.85))


# Resolved once: the app's own identity icon, and the state icons.
def icon_fingerprint():
    return pick_icon("auth-fingerprint-symbolic", "fingerprint-symbolic",
                     "fingerprint", "dialog-password-symbolic", "dialog-password")


def icon_warning():
    return pick_icon("dialog-warning-symbolic", "dialog-warning")


# The ridges of assets/cs9711-manager.svg, centre outward: the order in which
# they turn green while enrolling.
RIDGES = [
    Gsk.Path.parse(d) for d in (
        "M 32 52 v -18",
        "M 24 48 c 0 3 1 5 2 8",
        "M 24 34 a 8 8 0 0 1 16 0 v 16",
        "M 16 46 c 0 5 2 9 4 13",
        "M 16 34 a 16 16 0 0 1 32 0 v 8",
        "M 8 42 c 0 6 1 12 4 18",
        "M 8 34 a 24 24 0 0 1 48 0 v 6 a 4 4 0 0 1 -2 3.5",
    )
]
RIDGE_WIDTH = 3
# Centre and height of the drawing in the SVG's coordinates, strokes included.
RIDGES_CENTRE = (32, 35)
RIDGES_SIZE = 53


class FingerprintLines(Gtk.Widget):
    """A fingerprint drawn in the widget's text colour, up to `fraction`.

    Theme icons are one filled shape, so they cannot be coloured line by line.
    """

    def __init__(self, size, fraction=1.0, **kwargs):
        super().__init__(accessible_role=Gtk.AccessibleRole.PRESENTATION, **kwargs)
        self._size = size
        self._fraction = fraction
        self._lengths = [Gsk.PathMeasure.new(path).get_length() for path in RIDGES]

    def set_fraction(self, fraction):
        self._fraction = fraction
        self.queue_draw()

    def do_measure(self, orientation, for_size):
        return self._size, self._size, -1, -1

    def do_snapshot(self, snapshot):
        width, height = self.get_width(), self.get_height()
        scale = min(width, height) / RIDGES_SIZE
        snapshot.save()
        snapshot.translate(Graphene.Point().init(width / 2, height / 2))
        snapshot.scale(scale, scale)
        snapshot.translate(Graphene.Point().init(-RIDGES_CENTRE[0], -RIDGES_CENTRE[1]))

        stroke = Gsk.Stroke.new(RIDGE_WIDTH)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        stroke.set_line_join(Gsk.LineJoin.ROUND)
        colour = self.get_color()
        left = sum(self._lengths) * self._fraction
        for path, length in zip(RIDGES, self._lengths):
            if left <= 0:
                break
            if left < length:
                # One dash, then a gap longer than the rest of the line. (Cutting
                # the path needs Gsk.PathPoint, which PyGObject cannot create.)
                stroke.set_dash([left, 2 * length])
            snapshot.append_stroke(path, stroke, colour)
            left -= length
        snapshot.restore()


class FingerprintProgress(Gtk.Overlay):
    """A grey fingerprint whose lines turn green as `fraction` goes to 1."""

    DURATION_MS = 400

    def __init__(self, size, **kwargs):
        super().__init__(**kwargs)
        self.set_child(FingerprintLines(size, css_classes=["dim-label"]))
        self._green = FingerprintLines(size, fraction=0.0, css_classes=["success"])
        self.add_overlay(self._green)
        self._target = 0.0
        # Adw animations jump to the end when the system disables animations.
        self._animation = Adw.TimedAnimation.new(
            self, 0.0, 0.0, self.DURATION_MS,
            Adw.CallbackAnimationTarget.new(self._green.set_fraction),
        )

    def set_fraction(self, fraction, animate=True):
        if fraction == self._target and animate:
            return
        self._target = fraction
        # From wherever the green is now, also in the middle of an animation.
        self._animation.set_value_from(self._animation.get_value())
        self._animation.set_value_to(fraction)
        self._animation.reset()
        self._animation.play()
        if not animate:
            self._animation.skip()


def status_pill(label):
    """Small rounded status chip. Colour is carried by a libadwaita style
    class (.success/.warning/.error/.dim-label) set at refresh time."""
    lbl = Gtk.Label(label=label, css_classes=["cs-pill", "caption", "dim-label"])
    lbl.set_valign(Gtk.Align.CENTER)
    return lbl


def set_pill(lbl, text, level):
    """level: ok | warn | bad | idle"""
    lbl.set_label(text)
    for c in ("success", "warning", "error", "dim-label"):
        lbl.remove_css_class(c)
    lbl.add_css_class(
        {"ok": "success", "warn": "warning", "bad": "error"}.get(level, "dim-label")
    )


# ============================================================================
# Helper functions — read system state
# ============================================================================


def run_cmd(cmd, timeout=10):
    """Run a command and return (returncode, stdout, stderr)."""
    cmd_str = " ".join(cmd) if isinstance(cmd, list) else cmd
    log.debug(f"CMD: {cmd_str} (timeout={timeout}s)")
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        if r.returncode != 0:
            log.warning(f"CMD FAILED (rc={r.returncode}): {cmd_str} | stdout={r.stdout.strip()!r} | stderr={r.stderr.strip()!r}")
        else:
            log.debug(f"CMD OK: {cmd_str}")
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except subprocess.TimeoutExpired:
        log.error(f"CMD TIMEOUT ({timeout}s): {cmd_str}")
        return 1, "", f"Command timed out after {timeout}s"
    except FileNotFoundError:
        log.error(f"CMD NOT FOUND: {cmd_str}")
        return 1, "", f"Command not found: {cmd[0]}"


def is_scanner_connected():
    # sysfs first: Arch and other minimal installs have no usbutils, so lsusb
    # is absent and its failure looked exactly like an unplugged scanner.
    try:
        for path in glob.glob("/sys/bus/usb/devices/*/idVendor"):
            try:
                with open(path) as fh:
                    vendor = fh.read().strip().lower()
                with open(path.replace("idVendor", "idProduct")) as fh:
                    if f"{vendor}:{fh.read().strip().lower()}" in USB_IDS:
                        log.debug("Scanner connected: True (sysfs)")
                        return True
            except OSError:
                continue
    except Exception as exc:  # never let detection crash the GUI
        log.debug(f"sysfs scan failed: {exc}")
    rc, out, _ = run_cmd(["lsusb"])
    connected = any(usb_id in out.lower() for usb_id in USB_IDS) if rc == 0 else False
    log.debug(f"Scanner connected: {connected} (lsusb fallback)")
    return connected


def is_driver_installed():
    rc, out, err = run_cmd(["fprintd-list", os.environ.get("USER", "nobody")])
    combined = f"{out} {err}".lower()
    installed = "cs9711" in combined or "9711" in combined or "chipsailing" in combined
    log.debug(f"Driver installed: {installed}")
    return installed


def driver_health():
    """Loadability check on the active libfprint: ('ok'|'broken'|'absent', detail).

    'broken' means the resolved library exists but carries unresolvable
    dependencies — the classic cause is a distro OpenCV major upgrade (4 -> 5)
    removing the sonames the driver was built against (issue #2). fprintd then
    reports no device while lsusb still sees the scanner, which used to read
    as a USB problem. detail = the missing library names.
    """
    rc, out, _ = run_cmd(
        ["sh", "-c", "ldconfig -p 2>/dev/null | awk '/libfprint-2\\.so\\.2 /{print $NF; exit}'"]
    )
    path = out.strip()
    if not path or not os.path.exists(path):
        return "absent", ""
    rc, out, err = run_cmd(["ldd", path], timeout=15)
    missing = sorted({ln.split()[0] for ln in out.splitlines() if "not found" in ln})
    if missing:
        log.warning(f"driver_health: {path} unloadable — missing {missing}")
        return "broken", ", ".join(missing)
    return "ok", path


def get_enrolled_fingers():
    rc, out, err = run_cmd(["fprintd-list", os.environ.get("USER", "nobody")])
    fingers = []
    for line in (out + "\n" + err).splitlines():
        line = line.strip()
        if line.startswith("- #"):
            # Format: " - #0: right-index-finger"
            match = re.search(r":\s*(.+)", line)
            if match:
                fingers.append(match.group(1).strip())
        elif "finger" in line.lower() and ":" in line and "enrolled" not in line.lower():
            match = re.search(r"(\w+-\w+-finger|\w+-thumb)", line)
            if match:
                fingers.append(match.group(1))
    return fingers


def delete_enrolled_finger(finger_id):
    """Delete ONE enrolled finger of the current user. Returns (ok, message).

    Talks to fprintd over D-Bus instead of running fprintd-delete, which takes
    a list of usernames: `fprintd-delete USER FINGER` deletes every finger of
    USER, and so would `-f FINGER` on a version that lacks that option. A
    daemon too old for DeleteEnrolledFinger just returns an error here.
    """
    service = "net.reactivated.Fprint"
    timeout_ms = 120_000  # may be waiting for the user to type a password

    def call(path, interface, method, params=None):
        return bus.call_sync(
            service, path, f"{service}.{interface}", method, params, None,
            Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, timeout_ms, None,
        )

    log.info(f"Deleting one finger: {finger_id}")
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        device = call("/net/reactivated/Fprint/Manager", "Manager",
                      "GetDefaultDevice").unpack()[0]
        for attempt in range(3):
            try:
                # An empty username means the calling user.
                call(device, "Device", "Claim", GLib.Variant("(s)", ("",)))
                break
            except GLib.Error as e:
                if "AlreadyInUse" not in e.message or attempt == 2:
                    raise
                log.warning(f"Claim attempt {attempt + 1}/3 got AlreadyInUse — retrying in 2s")
                time.sleep(2)
        try:
            call(device, "Device", "DeleteEnrolledFinger",
                 GLib.Variant("(s)", (finger_id,)))
        finally:
            try:
                call(device, "Device", "Release")
            except GLib.Error as e:
                log.warning(f"Could not release the scanner: {e.message}")
    except GLib.Error as e:
        log.error(f"Deleting {finger_id} failed: {e.message}")
        # "GDBus.Error:net.reactivated.Fprint.Error.X: text" -> "text"
        return False, re.sub(r"^GDBus\.Error:\S+: ", "", e.message)
    return True, ""


def get_retry_delay():
    """Read CS9711_DEFAULT_RESET_SLEEP from source."""
    try:
        with open(CS9711_SRC) as f:
            for line in f:
                m = re.search(
                    r"#define\s+CS9711_DEFAULT_RESET_SLEEP\s+(\d+)", line
                )
                if m:
                    return int(m.group(1))
    except FileNotFoundError:
        pass
    return 1500


def _managed_pam_files():
    """Per-service override files we created (tagged with PAM_MARK)."""
    out = []
    try:
        for fn in os.listdir(PAM_DIR):
            p = os.path.join(PAM_DIR, fn)
            try:
                with open(p) as f:
                    if PAM_MARK in f.read():
                        out.append(p)
            except (OSError, UnicodeDecodeError):
                continue
    except OSError:
        pass
    return out


def get_pam_settings():
    """Read max-tries/timeout from the fprintd line. Prefer our per-service
    overrides; fall back to the distro common-auth files."""
    max_tries = 7
    timeout = 30
    # These carry their own capped timeout, so they are not representative.
    managed = [p for p in _managed_pam_files()
               if os.path.basename(p) not in ("gdm-password", "cinnamon")]
    for pam_file in managed + PAM_FILES:
        try:
            with open(pam_file) as f:
                for line in f:
                    if "pam_fprintd.so" in line:
                        m = re.search(r"max-tries=(\d+)", line)
                        if m:
                            max_tries = int(m.group(1))
                        m = re.search(r"timeout=(\d+)", line)
                        if m:
                            timeout = int(m.group(1))
                        return max_tries, timeout, pam_file
        except (FileNotFoundError, UnicodeDecodeError):
            continue
    return max_tries, timeout, None


def _read_pam_resolved(name, seen=None):
    """Read a PAM file and recursively resolve all @include / include / substack
    directives, returning the concatenated effective content (or '' if missing).

    Handles both Debian/Ubuntu syntax (@include common-auth) and Fedora/Arch
    syntax (auth include system-auth, auth substack password-auth). Cycle-safe
    via the `seen` set.
    """
    if seen is None:
        seen = set()
    if name in seen:
        return ""
    seen.add(name)

    path = _pam_path(name)
    try:
        with open(path) as f:
            raw = f.read()
    except (FileNotFoundError, PermissionError, IsADirectoryError):
        return ""

    chunks = [raw]
    for line in raw.splitlines():
        line = line.split("#", 1)[0].strip()  # strip comments
        if not line:
            continue
        # @include FILE  (Debian/Ubuntu/openSUSE)
        m = re.match(r"^@include\s+(\S+)$", line)
        # auth/account/password/session  include|substack  FILE  (Fedora/Arch)
        if not m:
            m = re.match(r"^\S+\s+(?:include|substack)\s+(\S+)$", line)
        if m:
            chunks.append(_read_pam_resolved(m.group(1), seen))
    return "\n".join(chunks)


def _has_fprintd_in_stack(name):
    """True iff pam_fprintd.so appears in the effective PAM stack of `name`."""
    return "pam_fprintd.so" in _read_pam_resolved(name)


def get_pam_auth_locations():
    """Check which PAM services have fingerprint enabled.

    Walks each candidate service file's @include / include / substack chain so
    that on Debian/Ubuntu (where /etc/pam.d/sudo etc. just @include common-auth)
    we correctly report enabled. If a service has *no* PAM file at all (e.g.
    /etc/pam.d/polkit-1 missing on Kubuntu — polkitd falls back to PAM
    defaults), report enabled iff the distro common stack carries fprintd.
    """
    common_enabled = any(
        _has_fprintd_in_stack(f) for f in DISTRO_COMMON_AUTH_FILES
    )

    locations = {}
    for name, files in SERVICE_PAM_FILES.items():
        if name == "Lock screen" and _is_omarchy_lock():
            locations[name] = _has_fprintd_in_stack("omarchy-lock-fingerprint")
            continue
        if name == "Login screen" and _is_debian_gdm():
            locations[name] = _gdm_login_active()
            continue
        if name == "Lock screen" and _is_debian_gnome_lock():
            locations[name] = _gdm_fp_active(_user_fp_setting())
            continue
        enabled = False
        any_file_present = False
        for f in files:
            if os.path.exists(_pam_path(f)):
                any_file_present = True
                if _has_fprintd_in_stack(f):
                    enabled = True
                    break
        # No service-specific PAM file => service inherits PAM defaults,
        # which on every major distro route through the common-auth equivalent.
        if not enabled and not any_file_present and common_enabled:
            enabled = True
        locations[name] = enabled
    return locations


def run_as_root(cmd_str):
    """Run a shell command as root via pkexec."""
    return run_cmd(["pkexec", "bash", "-c", cmd_str], timeout=60)


# --- GNOME on Debian/Ubuntu -------------------------------------------------
# The login screen and the lock screen share one PAM service, gdm-fingerprint,
# so editing it can never switch them independently (and it has no pristine
# vendor copy to restore from). GNOME Shell only starts that service when its
# own enable-fingerprint-authentication setting is true, and the two screens
# read that setting from different places: the greeter from GDM's defaults, the
# lock screen from the logged-in user's settings. So use the setting.
#
# GNOME 51 stopped offering fingerprint at login altogether (authServicesLegacy
# connects to fprintd only when reauthenticating). There the login switch adds
# pam_fprintd to gdm-password instead; see _gdm_login_cmd().

def _is_debian_gdm():
    """GDM with Debian's greeter-defaults mechanism is the display manager."""
    if not (os.path.exists(GDM_GREETER_DEFAULTS)
            and os.path.exists(GDM_GENERATE_CONFIG)
            and os.path.exists(os.path.join(PAM_DIR, "gdm-fingerprint"))):
        return False
    try:
        with open("/etc/X11/default-display-manager") as f:
            return os.path.basename(f.read().strip()) in ("gdm3", "gdm")
    except OSError:
        return True


def _is_debian_gnome_lock():
    desktops = os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")
    return "GNOME" in desktops and _is_debian_gdm()


def _greeter_fp_setting():
    """Fingerprint setting in GDM's greeter defaults (GNOME's default is on)."""
    value, section = True, ""
    try:
        with open(GDM_GREETER_DEFAULTS) as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    section = line
                elif section == "[org/gnome/login-screen]":
                    key, sep, val = line.partition("=")
                    if sep and key.strip() == GNOME_FP_KEY:
                        value = val.strip() != "false"
    except (OSError, UnicodeDecodeError):
        pass
    return value


def _user_fp_setting():
    rc, out, _ = run_cmd(["gsettings", "get", GNOME_LOGIN_SCHEMA, GNOME_FP_KEY])
    return rc != 0 or out != "false"


_gnome_major = None


def _login_needs_pam_line():
    """GNOME Shell 51+ never starts gdm-fingerprint on the login screen."""
    global _gnome_major
    if _gnome_major is None:
        m = re.search(r"(\d+)", run_cmd(["gnome-shell", "--version"])[1])
        _gnome_major = int(m.group(1)) if m else 0
    return _gnome_major >= 51


def _gdm_password_fp():
    """fprintd in gdm-password: '' (none), 'login' (ours) or 'both' (old line)."""
    if not _has_fprintd_in_stack("gdm-password"):
        return ""
    return "login" if GDM_LOGIN_MARK in _read_pam_resolved("gdm-password") else "both"


def _gdm_login_active():
    if _login_needs_pam_line():
        return bool(_gdm_password_fp())
    return _gdm_fp_active(_greeter_fp_setting()) or bool(_gdm_password_fp())


def _gdm_fp_active(setting):
    # An old unguarded line in the password stack works whatever the setting says.
    return ((setting and _has_fprintd_in_stack("gdm-fingerprint"))
            or _gdm_password_fp() == "both")


def _gdm_login_cmd(enable, max_tries, timeout):
    """Root script: fingerprint in gdm-password for the login screen only.

    PAM asks one module at a time, so a typed password waits for this one; the
    timeout is capped to keep that short. The lock screen uses gdm-password as
    well and has gdm-fingerprint running alongside, so the first line skips the
    second when the user already has a GNOME session, i.e. when unlocking.
    """
    guard = ("auth\t[success=1 default=ignore]\tpam_exec.so quiet /bin/sh -c "
             "[exec /usr/bin/pgrep -x -u \"$PAM_USER\" gnome-shell >/dev/null]"
             f"\t{GDM_LOGIN_MARK}")
    line = (f"auth\tsufficient\tpam_fprintd.so\tmax-tries={int(max_tries)} "
            f"timeout={min(int(timeout), 5)}\t{GDM_LOGIN_MARK}")
    return r'''
F=@DIR@/gdm-password; T=$(mktemp) || exit 1
awk -v on=@ON@ -v m='@MARK@' -v a='@GUARD@' -v b='@LINE@' '
  index($0, m) { next }
  on && !done && (($1=="@include" && $2 ~ /auth/) ||
                  ($1=="auth" && ($2=="include" || $2=="substack"))) { print a; print b; done=1 }
  { print }
  END { exit (on && !done) }' "$F" > "$T" && cat "$T" > "$F"
rc=$?; rm -f "$T"
[ "$rc" -eq 0 ] || { echo "Could not update gdm-password" >&2; exit "$rc"; }
'''.replace("@DIR@", PAM_DIR).replace("@ON@", str(int(bool(enable)))) \
    .replace("@MARK@", PAM_MARK).replace("@GUARD@", guard).replace("@LINE@", line)


def _greeter_fp_cmd(enable):
    """Root script: set the greeter's fingerprint setting and recompile it."""
    return r'''
F=@FILE@; T=$(mktemp) && B=$(mktemp) && cp "$F" "$B" || exit 1
awk -v on=@ON@ -v m="@MARK@" -v key=@KEY@ '
  function put() { if (!on && !done) { print m; print key "=false" } done=1 }
  $0==m { next }
  /^[[:space:]]*\[/ { sec=$0; gsub(/[[:space:]]/, "", sec); print
                      if (sec=="[org/gnome/login-screen]") put(); next }
  sec=="[org/gnome/login-screen]" && $0 ~ ("^[[:space:]]*" key "[[:space:]]*=") { next }
  { print }
  END { if (!on && !done) { print "[org/gnome/login-screen]"; put() } }' "$B" > "$T" \
  && cat "$T" > "$F" && @GENERATE@
rc=$?
if [ "$rc" -ne 0 ]; then
  cat "$B" > "$F"; echo "Could not update the GDM login screen settings" >&2
fi
rm -f "$T" "$B"
[ "$rc" -eq 0 ] || exit "$rc"
'''.replace("@FILE@", GDM_GREETER_DEFAULTS).replace("@ON@", str(int(bool(enable)))) \
    .replace("@MARK@", PAM_MARK).replace("@KEY@", GNOME_FP_KEY) \
    .replace("@GENERATE@", GDM_GENERATE_CONFIG)


def apply_auth_toggle(location, enable, max_tries=7, timeout=30):
    """Switch one location on or off. Returns (rc, stdout, stderr)."""
    cmd = pam_toggle_cmd(location, enable, max_tries, timeout)
    if location == "Lock screen" and _is_debian_gnome_lock():
        # Per-user setting, so no root — unless an old line has to go first.
        if _gdm_password_fp() == "both":
            result = run_as_root(cmd)
            if result[0] != 0:
                return result
        return run_cmd(["gsettings", "set", GNOME_LOGIN_SCHEMA, GNOME_FP_KEY,
                        "true" if enable else "false"])
    return run_as_root(cmd)


def _is_omarchy_lock():
    """Omarchy Shell uses its own password and fingerprint PAM services."""
    return (os.path.exists(_pam_path("omarchy-lock-password"))
            or shutil.which("omarchy-shell") is not None)


def _omarchy_lock_cmd(enable, max_tries, timeout):
    # Remove the whole managed service on disable: the shell checks file
    # existence, so leaving an empty PAM stack would still arm authentication.
    return f'''set -eu
FILE={PAM_DIR}/omarchy-lock-fingerprint
MARK="{PAM_MARK}"
if [ -e "$FILE" ] && ! grep -qF "$MARK" "$FILE"; then
  # Adopt only the standard fingerprint-only stack. Preserve custom PAM
  # modules/control flags rather than silently changing their security policy.
  if ! awk '
    /^[[:space:]]*(#|$)/ {{ next }}
    $1=="auth" && $2=="required" && $3=="pam_fprintd.so" {{
      for (i=4; i<=NF; i++)
        if ($i !~ /^(max-tries|timeout)=[0-9]+$/) bad=1
      auth++; next
    }}
    $1=="account" && $2=="include" && $3=="system-local-login" && NF==3 {{ account++; next }}
    {{ bad=1 }}
    END {{ exit (bad || auth!=1 || account!=1) }}' "$FILE"; then
    echo "Custom Omarchy fingerprint PAM detected; refusing to change it." >&2
    exit 1
  fi
  if [ ! -e "$FILE.cs9711-backup" ]; then
    cp -p "$FILE" "$FILE.cs9711-backup"
  fi
fi
if [ "{int(bool(enable))}" = 1 ]; then
  umask 022
  printf '%s\\n' '#%PAM-1.0' "$MARK" \\
    'auth required pam_fprintd.so max-tries={int(max_tries)} timeout={int(timeout)}' \\
    'account include system-local-login' > "$FILE"
  chmod 644 "$FILE"
else
  rm -f "$FILE"
fi'''


def pam_toggle_cmd(location, enable, max_tries=7, timeout=30):
    """Build a root bash script that enables/disables fingerprint for one auth
    location by managing that service's own PAM file — independently of the others.

    Reversible and cross-distro:
      * Services whose file lives in the vendor dir (openSUSE/Fedora) get an
        /etc/pam.d override created (and removed again on revert).
      * Services whose file already lives in /etc (Debian/Ubuntu) are edited in
        place; on disable our marked line is stripped (file kept).
      * Services whose vendor file already carries fprintd (KDE's kde-fingerprint)
        are toggled by disabling the line via a shadow override instead of adding.
      * GNOME on Debian/Ubuntu is switched through GNOME's own setting instead;
        see _is_debian_gdm() and apply_auth_toggle().
    The full vendor stack (incl. the password path) is always preserved, and the
    fprintd line is only ever 'sufficient', so password auth never breaks.
    """
    if location == "Lock screen" and _is_omarchy_lock():
        return _omarchy_lock_cmd(enable, max_tries, timeout)
    services = SERVICE_PAM_FILES.get(location, [])
    svc_list = " ".join(s for s in services if re.match(r"^[A-Za-z0-9._-]+$", s))
    fp_opts = f"max-tries={int(max_tries)} timeout={int(timeout)}"
    en = "1" if enable else "0"
    # INS keeps literal \t; awk -v converts them to tabs when writing the line.
    greeter = ""
    if location == "Login screen" and _is_debian_gdm():
        greeter = (_gdm_login_cmd(enable, max_tries, timeout)
                   if _login_needs_pam_line() else _greeter_fp_cmd(enable))
    ins = f"auth\\tsufficient\\tpam_fprintd.so\\t{fp_opts}\\t{PAM_MARK}"
    cinnamon_ins = ins.replace(
        f"timeout={int(timeout)}",
        f"timeout={min(int(timeout), CINNAMON_MAX_TIMEOUT)}")
    return f'''set -u
ETC={PAM_DIR}; VENDOR={VENDOR_PAM_DIR}; MARK="{PAM_MARK}"; ENABLE={en}
INS="{ins}"
INS_CINNAMON="{cinnamon_ins}"  # see CINNAMON_MAX_TIMEOUT
# Native = a distro-shipped fprintd line (never one of ours, which carry MARK),
# reachable through include/substack. Fedora puts kde-fingerprint in /etc and
# exposes sudo's fingerprint only via system-auth, so checking the vendor dir
# alone missed both. Mirrors install.sh.
has_vendor_fp(){{ _hvf "$1" 0; }}
_hvf(){{ s="$1"; depth="$2"; [ "$depth" -ge 3 ] && return 1
  for f in "$ETC/$s" "$VENDOR/$s"; do
    [ -f "$f" ] || continue
    grep -E '^[^#]*pam_fprintd\\.so' "$f" 2>/dev/null | grep -qv "$MARK" && return 0
    for t in $(awk '$1=="auth" && ($2=="include"||$2=="substack"){{print $3}}' "$f"); do
      _hvf "$t" $((depth+1)) && return 0
    done
  done
  return 1; }}
ensure_copy(){{ [ -f "$ETC/$1" ] || {{ [ -f "$VENDOR/$1" ] && cp -a "$VENDOR/$1" "$ETC/$1"; }}; }}
strip_ours(){{ [ -f "$ETC/$1" ] && {{ grep -v "$MARK" "$ETC/$1" > "$ETC/$1.tmp" && mv "$ETC/$1.tmp" "$ETC/$1"; }}; true; }}
# Placement is a safety property: 'sufficient' short-circuits everything below,
# so the line must sit AFTER required/requisite pre-checks (pam_securetty,
# pam_nologin) and immediately BEFORE the include of the common stack. The old
# code fell back to line 1, which on Arch put fingerprint ahead of pam_nologin
# and let a touch bypass a login lockout. Mirrors install.sh.
add_fp(){{ ensure_copy "$1"; [ -f "$ETC/$1" ] || return 0; strip_ours "$1"
  extra=""
  # plasmalogin has no dedicated fingerprint service, so it also gets the
  # instant-password line (pam_unix first) that install.sh writes there.
  [ "$1" = "plasmalogin" ] && extra="auth\\tsufficient\\tpam_unix.so\\ttry_first_pass likeauth nullok\\t$MARK"
  line="$INS"; [ "$1" = "cinnamon" ] && line="$INS_CINNAMON"
  awk -v ins="$line" -v extra="$extra" '
    {{ lines[NR]=$0
       if (!anchor && (($1=="@include" && $2 ~ /auth/) ||
                       ($1=="auth" && ($2=="include" || $2=="substack")))) anchor=NR
       if ($1=="auth" && ($2=="required" || $2=="requisite" || $2 ~ /^\\[/)) lastreq=NR }}
    END{{ if (anchor) pos=anchor-1; else if (lastreq) pos=lastreq;
          else pos=(lines[1] ~ /^#/) ? 1 : 0
          for (i=1;i<=NR;i++) {{ if (i==pos+1) {{ if (extra!="") print extra; print ins }} print lines[i] }}
          if (pos>=NR) {{ if (extra!="") print extra; print ins }} }}' \\
    "$ETC/$1" > "$ETC/$1.tmp" || return 0
  mv "$ETC/$1.tmp" "$ETC/$1"; chmod 644 "$ETC/$1"; }}
revert_vendor(){{ [ -f "$ETC/$1" ] && grep -q "$MARK" "$ETC/$1" && rm -f "$ETC/$1"; true; }}
remove_fp(){{ [ -f "$ETC/$1" ] || return 0; grep -q "$MARK" "$ETC/$1" || return 0; strip_ours "$1"
  [ -f "$VENDOR/$1" ] && cmp -s "$ETC/$1" "$VENDOR/$1" && rm -f "$ETC/$1"; true; }}
# A required/requisite fprintd line becomes pam_deny, never just disappears: in a
# fingerprint-only stack (gdm-fingerprint, kde-fingerprint) what remains would
# succeed without any credential.
shadow_nofp(){{ [ -f "$VENDOR/$1" ] || return 0
  {{ awk '/^[^#]*pam_fprintd\\.so/ {{
         if ($1 ~ /^-?auth$/ && ($2=="required" || $2=="requisite")) print "auth\\trequired\\tpam_deny.so"
         next }} {{ print }}' "$VENDOR/$1"; echo "$MARK"; }} > "$ETC/$1.tmp"
  mv "$ETC/$1.tmp" "$ETC/$1"; chmod 644 "$ETC/$1"; }}
# Overrides written before 2.2.8 dropped that line outright; rewrite them.
for s in gdm-fingerprint kde-fingerprint; do
  grep -qxF "$MARK" "$ETC/$s" 2>/dev/null && ! grep -qE '^-?auth.*pam_deny' "$ETC/$s" && shadow_nofp "$s"
done
# Self-heal: per-service files are the source of truth, so any leftover *global*
# fprintd in common-auth (from an older global setup) must go, or "off" wouldn't
# actually disable. Safe: only the fprintd line is removed; pam_unix (password) stays.
for cf in common-auth common-auth-pc; do
  [ -f "$ETC/$cf" ] && grep -q "pam_fprintd" "$ETC/$cf" && sed -i '/pam_fprintd/d' "$ETC/$cf"
done
# Older versions wrote our line into gdm-password, which blocks typed passwords
# until the fingerprint timeout, on the lock screen too. Remove it, but keep the
# login-only pair the GUI's Login screen switch adds for GNOME 51+.
if [ -f "$ETC/gdm-password" ] && {{ [ -f "$ETC/gdm-fingerprint" ] || [ -f "$VENDOR/gdm-fingerprint" ]; }}; then
  grep -q "$MARK login-only" "$ETC/gdm-password" || sed -i "/$MARK/d" "$ETC/gdm-password"
fi
# Prefer a "native" fingerprint service (vendor file already ships fprintd, e.g.
# kde-fingerprint / gdm-fingerprint). If one exists, that alone controls this
# location; otherwise we manage every existing generic service file.
NATIVE=""
for svc in {svc_list}; do has_vendor_fp "$svc" && NATIVE="$NATIVE $svc"; done
if [ -n "$NATIVE" ]; then TARGETS="$NATIVE"; else TARGETS="{svc_list}"; fi
for svc in $TARGETS; do
  [ -f "$ETC/$svc" ] || [ -f "$VENDOR/$svc" ] || continue
  if [ "$ENABLE" = 1 ]; then
    if has_vendor_fp "$svc"; then revert_vendor "$svc"; else add_fp "$svc"; fi
  else
    if has_vendor_fp "$svc"; then shadow_nofp "$svc"; else remove_fp "$svc"; fi
  fi
done
{greeter}'''


# ============================================================================
# Main Application
# ============================================================================


class CS9711ManagerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.connect("activate", self.on_activate)
        self.win = None

    def on_activate(self, app):
        # Single instance — if window exists, just bring it to front
        if self.win is not None:
            log.info("Window already open — bringing to front")
            self.win.present()
            return
        log.info(f"=== CS9711 Fingerprint Manager v{APP_VERSION} starting ===")
        log.info(f"User: {os.environ.get('USER', 'unknown')} | PID: {os.getpid()}")
        log.info(f"Script dir: {SCRIPT_DIR}")
        log.info(f"Log file: {LOG_FILE}")
        self.win = CS9711Window(application=app)
        self.win.present()


class CS9711Window(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title(f"CS9711 Fingerprint Manager v{APP_VERSION}")
        # No hardcoded default size: a fixed pixel guess drifts wrong under a
        # different theme, font size, or icon set, since those all change how
        # tall/wide the real widgets end up. Leaving default size unset makes
        # GTK size the window from the actual built content's natural size
        # instead (see the scroller's propagate-natural-* below) — correct by
        # construction under any theme/font, not just the one this was tuned on.
        #
        # Floor must clear the single-column layout's real minimum width (measured
        # ~380px for a column's own content, +32px for the page's side margins) or
        # a tiling WM / half-tile snap / manual shrink clips controls: horizontal
        # scrolling is off by design, so anything narrower than the content can't
        # fall back to a scrollbar.
        self.set_size_request(440, 600)

        # Enroll process tracking
        self._enroll_process = None
        self._enroll_cancel = False

        install_css()

        # Main layout
        self.toolbar_view = Adw.ToolbarView()
        self.set_content(self.toolbar_view)

        # Header bar
        header = Adw.HeaderBar()
        refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh status")
        refresh_btn.connect("clicked", lambda _: self.refresh_all())
        header.pack_end(refresh_btn)

        # About — author credit and project links. Standard for a desktop app
        # (every GNOME/KDE app carries one) and where users expect to find the
        # issue tracker.
        about_btn = Gtk.Button(icon_name=pick_icon("help-about-symbolic", "help-about"),
                               tooltip_text="About this app")
        about_btn.connect("clicked", self.on_about)
        header.pack_end(about_btn)
        self.toolbar_view.add_top_bar(header)

        # Driver-health banner. A driver stranded by an OpenCV upgrade used to
        # be a subtitle halfway down the page; as a banner it is unmissable and
        # carries the fix as a button.
        self.health_banner = Adw.Banner(revealed=False, button_label="Rebuild Driver")
        self.health_banner.connect(
            "button-clicked", lambda *_: self.on_rebuild_driver(self._maintenance_rebuild_btn)
        )
        self.toolbar_view.add_top_bar(self.health_banner)

        # Scrollable content. Horizontal scrolling is off: the breakpoint
        # guarantees the content reflows instead of overflowing sideways.
        #
        # propagate-natural-* makes the scroller report the real content's
        # measured size (theme/font-correct) instead of a small fixed one, so
        # the window sizes itself to fit on present() — max-content-height
        # caps that growth to the screen's work area so it still scrolls
        # rather than opening taller than the display.
        scroll = Gtk.ScrolledWindow(vexpand=True,
                                    hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_propagate_natural_width(True)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(max_content_height())
        # That sizing happens once, on present(). Rows shown later (progress
        # bar, rebuild notice, driver banner) are handled by _fit_height().
        self._scroll = scroll
        self._fit_timer = 0
        self._fit_size = None      # window size at the last check
        self._fit_wanted = None    # size _fit_height() last asked for
        self._fits = False         # content fitted, so keep it that way
        scroll.get_vadjustment().connect("changed", self._queue_fit_height)
        self.toolbar_view.set_content(scroll)

        # Clamp keeps the dashboard readable on ultrawide screens rather than
        # stretching two columns across 3840px.
        clamp = Adw.Clamp(maximum_size=1500, tightening_threshold=1100)
        scroll.set_child(clamp)

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0,
                       margin_start=16, margin_end=16, margin_top=10, margin_bottom=14)
        clamp.set_child(page)

        self.columns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        page.append(self.columns)

        self.col_left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16,
                                hexpand=True, valign=Gtk.Align.START)
        self.col_right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16,
                                 hexpand=True, valign=Gtk.Align.START)
        self.columns.append(self.col_left)
        self.columns.append(self.col_right)
        self.build_footer(page)

        # Left column is the workflow you came for: does it work → enrol a
        # finger → tune how hard it tries. Right column is configuration and
        # upkeep: where it applies → maintenance → diagnostics, i.e. importance
        # decreasing toward the bottom-right.
        #
        # The split is also chosen so the two columns finish at roughly the same
        # height. Putting all four config groups on the right left the bottom
        # half of the left column empty, which looks broken rather than airy.
        self.build_status_section(self.col_left)
        self.build_enrollment_section(self.col_left)
        self.build_settings_section(self.col_left)
        self.build_auth_section(self.col_right)
        self.build_maintenance_section(self.col_right)

        # Below this width two columns stop being readable — stack them. This is
        # what keeps the app correct in a narrow/mobile GNOME context, in a
        # half-tiled window, and on small laptop screens, without giving up the
        # dashboard when there IS room for it.
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 880sp"))
        bp.add_setter(self.columns, "orientation", Gtk.Orientation.VERTICAL)
        self.add_breakpoint(bp)

        # Toast overlay for notifications
        self.toast_overlay = Adw.ToastOverlay()
        content = self.toolbar_view.get_content()
        self.toolbar_view.set_content(self.toast_overlay)
        self.toast_overlay.set_child(content)

        # Track first refresh for enrollment prompt
        self._first_refresh_done = False

        # Initial data load — enrollment prompt triggers after refresh completes
        self.refresh_all()

    def _queue_fit_height(self, _adj):
        # Emitted during layout and on every frame of an animation. Wait until
        # it settles: resizing on each frame races with the window manager.
        if self._fit_timer:
            GLib.source_remove(self._fit_timer)
        self._fit_timer = GLib.timeout_add(100, self._fit_height)

    def _fit_height(self):
        """Grow the window when new content would otherwise need a scrollbar.

        Only if everything fitted before at this same window size. A window the
        user made too small to fit, or that is maximized or tiled, is left alone.
        """
        self._fit_timer = 0
        adj = self._scroll.get_vadjustment()
        overflow = int(adj.get_upper() - adj.get_page_size())
        size = (self.get_width(), self.get_height())
        if size not in (self._fit_size, self._fit_wanted):  # opened or resized
            self._fits = overflow <= 0
        self._fit_size = size

        surface = self.get_surface()
        fixed = surface is None or surface.get_state() & (
            Gdk.ToplevelState.MAXIMIZED | Gdk.ToplevelState.FULLSCREEN
            | Gdk.ToplevelState.TILED
        )
        if overflow > 0 and self._fits and not fixed:
            room = self._scroll.get_max_content_height() - int(adj.get_page_size())
            if room > 0:
                self._fit_wanted = (size[0], size[1] + min(overflow, room))
                self.set_default_size(*self._fit_wanted)
        return False

    def _check_first_launch(self):
        """Show enrollment prompt if no fingers enrolled."""
        log.info("First launch check: no fingers enrolled, scanner connected — showing welcome dialog")
        if not self._enrolled_fingers and is_scanner_connected():
            dialog = Adw.AlertDialog(
                heading="Welcome! Let's set up your fingerprint",
                body=(
                    "Your CS9711 scanner is connected and the driver is installed.\n\n"
                    "To start using fingerprint login, you need to enroll a finger. "
                    "This takes 15 touches on the scanner.\n\n"
                    "'Start Enrollment' enrolls your RIGHT INDEX FINGER: place it on the scanner when prompted.\n\n"
                    "To use a different finger, choose 'Later' and click that finger under Fingerprint Enrollment."
                ),
            )
            dialog.add_response("later", "Later")
            dialog.add_response("enroll", "Start Enrollment")
            dialog.set_response_appearance("enroll", Adw.ResponseAppearance.SUGGESTED)
            dialog.connect("response", self._on_first_launch_response)
            dialog.present(self)
        return False  # don't repeat

    def _on_first_launch_response(self, dialog, response):
        log.info(f"Welcome dialog response: {response}")
        if response == "enroll":
            self._select_finger("right-index-finger")
            self._start_enroll()

    def show_toast(self, message):
        toast = Adw.Toast(title=message, timeout=3)
        self.toast_overlay.add_toast(toast)

    # ========================================================================
    # Status Section
    # ========================================================================

    def build_footer(self, parent):
        """Full-width credit line under both columns.

        Pango markup links; GTK opens them via the default handler, so no
        signal wiring is needed. Ampersands are spelled out — markup would
        need them escaped and it reads better as a word here anyway.
        """
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL,
                            margin_top=14, margin_bottom=10)
        sep.add_css_class("dim-label")
        parent.append(sep)

        credit = Gtk.Label(use_markup=True, justify=Gtk.Justification.CENTER,
                           wrap=True, css_classes=["dim-label", "caption"])
        credit.set_markup(
            f'Developed by <a href="{AUTHOR_URL}">{APP_AUTHOR}</a>'
            f'  ·  <a href="mailto:{APP_AUTHOR_EMAIL}">{APP_AUTHOR_EMAIL}</a>'
            f'  ·  <a href="{PROJECT_URL}">Source and issues on GitHub</a>'
        )
        parent.append(credit)

        licence = Gtk.Label(
            label=(f"CS9711 Fingerprint Manager v{APP_VERSION} — MIT licensed. "
                   "Driver: archeYR/libfprint-CS9711, LGPL-2.1-or-later."),
            justify=Gtk.Justification.CENTER, wrap=True,
            css_classes=["dim-label", "caption"], margin_top=2,
        )
        parent.append(licence)

    def build_status_section(self, parent):
        """Hero card: one glance answers whether fingerprint works right now.

        This replaces three stacked rows (scanner / driver / fingers) that cost
        ~200px to say what a headline plus three chips now says in ~120px —
        and says it better, because the three facts are only ever read together.
        """
        group = Adw.PreferencesGroup()
        parent.append(group)

        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                       css_classes=["card", "cs-hero"])
        group.add(card)

        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16, hexpand=True,
                        margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        card.append(inner)

        self.hero_icon = Gtk.Image.new_from_icon_name(icon_fingerprint())
        self.hero_icon.set_pixel_size(48)
        self.hero_icon.add_css_class("cs-hero-icon")
        self.hero_icon.set_valign(Gtk.Align.CENTER)
        inner.append(self.hero_icon)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3,
                       valign=Gtk.Align.CENTER, hexpand=True)
        inner.append(text)

        self.hero_title = Gtk.Label(xalign=0, label="Checking…", css_classes=["title-2"])
        self.hero_title.set_wrap(True)
        text.append(self.hero_title)

        self.hero_sub = Gtk.Label(xalign=0, label="", css_classes=["dim-label"], wrap=True)
        text.append(self.hero_sub)

        chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=8)
        text.append(chips)
        self.pill_scanner = status_pill("Scanner")
        self.pill_driver = status_pill("Driver")
        self.pill_fingers = status_pill("Fingers")
        for p in (self.pill_scanner, self.pill_driver, self.pill_fingers):
            chips.append(p)

    # ========================================================================
    # Enrollment Section
    # ========================================================================

    def build_enrollment_section(self, parent):
        """All ten fingers as tiles; clicking one opens it to add or delete.

        The layout follows fingwit (https://github.com/xapp-project/fingwit).
        """
        # What the widgets show is derived from these by _sync_enroll_ui().
        self._enrolled_fingers = set()
        self._selected_finger = None
        self._last_enrolled_finger = None
        self._driver_ready = False   # unknown until the first refresh
        self._enrolling = False
        self._verifying = False
        self._deleting = False

        group = Adw.PreferencesGroup(
            title="Fingerprint Enrollment",
            description="Choose a finger to add or remove it. "
                        "Enrolled fingers are highlighted in green.",
        )
        parent.append(group)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"])
        group.add(card)
        self.enroll_stack = Gtk.Stack(
            transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True,
            margin_top=12, margin_bottom=12, margin_start=8, margin_end=8,
        )
        card.append(self.enroll_stack)
        self.enroll_stack.add_named(self._build_finger_grid(), "grid")
        self.enroll_stack.add_named(self._build_finger_page(), "finger")

        # Progress, shared by enrolling and verifying
        self.enroll_progress = Gtk.ProgressBar(show_text=True, margin_bottom=12,
                                               margin_start=12, margin_end=12)
        self.enroll_progress.set_visible(False)
        card.append(self.enroll_progress)

        self._sync_enroll_ui()

    def _build_finger_grid(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

        # Plain rows, not Gtk.Grid: with wrapping labels a grid reports a minimum
        # height above its natural one, which leaves a gap at the window's bottom.
        self.finger_grid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        page.append(self.finger_grid)

        self._finger_tiles = {}
        for i, (finger_id, name) in enumerate(FINGERS):
            if i % FINGERS_PER_ROW == 0:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2,
                              homogeneous=True)
                self.finger_grid.append(row)
            icon = FingerprintLines(32, halign=Gtk.Align.CENTER,
                                    css_classes=["cs-finger-icon"])
            # Wrapping lets five tiles fit the narrowest window.
            label = Gtk.Label(label=name, wrap=True, max_width_chars=8,
                              justify=Gtk.Justification.CENTER)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                          valign=Gtk.Align.START)
            box.append(icon)
            box.append(label)
            tile = Gtk.Button(child=box, hexpand=True, css_classes=["flat", "cs-finger"])
            tile.connect("clicked", lambda _b, fid=finger_id: self._select_finger(fid))
            row.append(tile)
            self._finger_tiles[finger_id] = (tile, box, label)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                          halign=Gtk.Align.CENTER)
        page.append(btn_box)

        self.verify_btn = Gtk.Button(label="Test Verify")
        self.verify_btn.connect("clicked", self.on_verify)
        btn_box.append(self.verify_btn)

        self.delete_btn = Gtk.Button(label="Delete All", css_classes=["destructive-action"])
        self.delete_btn.connect("clicked", self.on_delete_fingers)
        btn_box.append(self.delete_btn)
        return page

    def _build_finger_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                       valign=Gtk.Align.CENTER)

        self.finger_icon = FingerprintProgress(64, halign=Gtk.Align.CENTER,
                                               css_classes=["cs-finger-icon"])
        page.append(self.finger_icon)
        self.finger_title = Gtk.Label(css_classes=["title-3"], wrap=True)
        page.append(self.finger_title)
        self.finger_state = Gtk.Label(css_classes=["dim-label"], wrap=True,
                                      justify=Gtk.Justification.CENTER)
        page.append(self.finger_state)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                          halign=Gtk.Align.CENTER, margin_top=8)
        page.append(btn_box)

        self.finger_back_btn = Gtk.Button(label="Back")
        self.finger_back_btn.connect("clicked", lambda _b: self._show_finger_grid())
        btn_box.append(self.finger_back_btn)

        self.finger_add_btn = Gtk.Button(label="Add Fingerprint",
                                         css_classes=["suggested-action"])
        self.finger_add_btn.connect("clicked", lambda _b: self._start_enroll())
        btn_box.append(self.finger_add_btn)

        self.finger_delete_btn = Gtk.Button(label="Delete This Fingerprint",
                                            css_classes=["destructive-action"])
        self.finger_delete_btn.connect("clicked", self.on_delete_one_finger)
        btn_box.append(self.finger_delete_btn)

        self.cancel_enroll_btn = Gtk.Button(label="Cancel")
        self.cancel_enroll_btn.connect("clicked", self.on_cancel_enroll)
        btn_box.append(self.cancel_enroll_btn)
        return page

    def _sync_enroll_ui(self):
        """Make the tiles and buttons match the current state.

        Never changes which page is shown, so a refresh can run at any time.
        """
        busy = self._enrolling or self._verifying or self._deleting

        self.finger_grid.set_sensitive(self._driver_ready and not busy)
        for finger_id, (tile, box, label) in self._finger_tiles.items():
            enrolled = finger_id in self._enrolled_fingers
            name = FINGER_NAMES[finger_id]
            state = f"{name}: {'enrolled' if enrolled else 'not enrolled'}"
            box.set_css_classes(["cs-enrolled"] if enrolled else ["dim-label"])
            label.set_css_classes(["caption-heading" if enrolled else "caption"])
            tile.set_tooltip_text(state)
            tile.update_property([Gtk.AccessibleProperty.LABEL], [state])

        self.verify_btn.set_sensitive(bool(self._enrolled_fingers) and not busy)
        # Stays available during a verify: Delete All stops it first.
        self.delete_btn.set_sensitive(
            bool(self._enrolled_fingers) and not self._enrolling and not self._deleting
        )

        enrolled = self._selected_finger in self._enrolled_fingers
        self.finger_title.set_label(FINGER_NAMES.get(self._selected_finger, ""))
        self.finger_state.set_label(
            "Enrolled" if enrolled else "Not enrolled. Adding it takes 15 touches."
        )
        self.finger_icon.set_css_classes(
            ["cs-finger-icon", "cs-enrolled"] if enrolled else ["cs-finger-icon"]
        )
        if not self._enrolling:  # otherwise it shows the touches so far
            self.finger_icon.set_fraction(1.0 if enrolled else 0.0)
        self.finger_back_btn.set_visible(not self._enrolling)
        self.cancel_enroll_btn.set_visible(self._enrolling)
        self.finger_add_btn.set_visible(not enrolled and not self._enrolling)
        self.finger_delete_btn.set_visible(enrolled and not self._enrolling)
        self.finger_add_btn.set_sensitive(self._driver_ready and not busy)
        self.finger_delete_btn.set_sensitive(self._driver_ready and not busy)

    def _select_finger(self, finger_id):
        self._selected_finger = finger_id
        self.finger_icon.set_fraction(
            1.0 if finger_id in self._enrolled_fingers else 0.0, animate=False
        )
        self.enroll_progress.set_visible(False)
        self._sync_enroll_ui()
        self.enroll_stack.set_visible_child_name("finger")
        self.finger_back_btn.grab_focus()

    def _show_finger_grid(self):
        self.enroll_progress.set_visible(False)
        self.enroll_stack.set_visible_child_name("grid")
        if self._selected_finger:
            self._finger_tiles[self._selected_finger][0].grab_focus()

    def _start_enroll(self):
        finger_id = self._selected_finger
        finger_name = FINGER_NAMES[finger_id]

        log.info(f"Starting enrollment: finger={finger_id} ({finger_name})")
        self.enroll_progress.set_visible(True)
        self.enroll_progress.set_fraction(0)
        self.enroll_progress.set_text(f"Preparing {finger_name}...")
        self._enroll_cancel = False
        self._last_enrolled_finger = finger_id
        self._enrolling = True
        self.cancel_enroll_btn.set_sensitive(True)
        self._sync_enroll_ui()

        def do_enroll():
            try:
                self._enroll_progress_text = f"Enrolling {finger_name}... Touch the scanner NOW"
                GLib.idle_add(lambda: (self.enroll_progress.set_text(self._enroll_progress_text), False)[-1])

                log.info(f"Launching fprintd-enroll -f {finger_id} (polkit auth expected)")
                self._enroll_process = subprocess.Popen(
                    ["fprintd-enroll", "-f", finger_id],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
                )
                if self._enroll_cancel:  # cancelled before the process existed
                    self._enroll_process.terminate()
                touch_count = 0
                for line in self._enroll_process.stdout:
                    if self._enroll_cancel:
                        self._enroll_process.terminate()
                        GLib.idle_add(self._enroll_done, "Cancelled", False)
                        return
                    line = line.strip()
                    low = line.lower()
                    if "enroll-stage-passed" in low or "stage passed" in low:
                        touch_count += 1
                        log.info(f"Enroll touch {touch_count}/15 accepted")
                        frac = min(touch_count / 15.0, 1.0)
                        GLib.idle_add(
                            self._enroll_update,
                            frac,
                            f"Touch {touch_count}/15 — good, keep going!",
                        )
                    elif "enroll-completed" in low:
                        GLib.idle_add(self._enroll_done, "Enrollment complete!", True)
                        return
                    elif "enroll-retry-scan" in low or "retry" in low:
                        GLib.idle_add(
                            self._enroll_update,
                            touch_count / 15.0,
                            f"Touch {touch_count}/15 — bad read, try again",
                        )
                    elif "enroll-swipe-too-short" in low or "too short" in low:
                        GLib.idle_add(
                            self._enroll_update,
                            touch_count / 15.0,
                            f"Touch {touch_count}/15 — too short, hold longer",
                        )
                    elif "enroll-finger-not-centered" in low or "not centered" in low:
                        GLib.idle_add(
                            self._enroll_update,
                            touch_count / 15.0,
                            f"Touch {touch_count}/15 — center your finger",
                        )
                    elif "enroll-remove-and-retry" in low or "remove" in low:
                        GLib.idle_add(
                            self._enroll_update,
                            touch_count / 15.0,
                            f"Touch {touch_count}/15 — lift and touch again",
                        )
                    elif "enroll-failed" in low or "enroll-unknown-error" in low:
                        GLib.idle_add(self._enroll_done, "Enrollment failed — try again", False)
                        return
                    elif "enroll-duplicate" in low:
                        GLib.idle_add(
                            self._enroll_done,
                            "This fingerprint is already saved — use a different finger", False,
                        )
                        return
                    elif "enroll-data-full" in low:
                        GLib.idle_add(self._enroll_done, "Storage full — delete old prints first", False)
                        return
                    # Ignore noise: fprintd debug lines like "ListEnrolledFingers failed"

                self._enroll_process.wait()
                if self._enroll_cancel:
                    GLib.idle_add(self._enroll_done, "Cancelled", False)
                elif self._enroll_process.returncode == 0:
                    GLib.idle_add(self._enroll_done, "Enrollment complete!", True)
                else:
                    GLib.idle_add(self._enroll_done, "Enrollment failed", False)

            except Exception as e:
                GLib.idle_add(self._enroll_done, f"Error: {e}", False)

        threading.Thread(target=do_enroll, daemon=True).start()

    def _enroll_update(self, fraction, text):
        self.enroll_progress.set_fraction(fraction)
        self.enroll_progress.set_text(text)
        self.finger_icon.set_fraction(fraction)
        return False

    def _enroll_done(self, message, success):
        log.info(f"Enrollment finished: success={success} message={message!r}")
        self._enroll_process = None
        if success:
            self.enroll_progress.set_fraction(1.0)
            self.enroll_progress.set_text("All 15 touches done! Enrollment saved.")
            self.cancel_enroll_btn.set_sensitive(False)
            # Let the last lines turn green before leaving the page.
            self.finger_icon.set_fraction(1.0)
            GLib.timeout_add(FingerprintProgress.DURATION_MS + 250, self._enroll_saved)
        else:
            self._enrolling = False
            self._sync_enroll_ui()  # turns the lines back to grey
            self.enroll_progress.set_fraction(0)
            self.enroll_progress.set_text(message)
            self.show_toast(message)
        return False

    def _enroll_saved(self):
        self._enrolling = False
        # Shown right away; the refresh below confirms it with fprintd.
        self._enrolled_fingers.add(self._last_enrolled_finger)
        self._sync_enroll_ui()
        self._show_finger_grid()
        self.enroll_progress.set_visible(True)
        self.refresh_all()
        # Ask user if they want to verify
        finger = FINGER_NAMES[self._last_enrolled_finger].lower()
        dialog = Adw.AlertDialog(
            heading="Enrollment complete!",
            body="All 15 touches recorded successfully.\n\n"
                 "Would you like to do a quick verification touch to confirm "
                 f"your {finger} is working?",
        )
        dialog.add_response("skip", "Skip")
        dialog.add_response("verify", "Verify Now")
        dialog.set_response_appearance("verify", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", self._on_post_enroll_verify_response)
        dialog.present(self)
        return False

    def _on_post_enroll_verify_response(self, dialog, response):
        log.info(f"Post-enroll verify dialog response: {response}")
        if response == "verify":
            finger = FINGER_NAMES[self._last_enrolled_finger].lower()
            self.show_toast(f"Touch the scanner once with your {finger}...")
            self.enroll_progress.set_text(f"Verification — touch once with your {finger}...")
            self._auto_verify_after_enroll()
        else:
            self.show_toast("Enrollment saved — you're all set!")
            self.enroll_progress.set_text("Enrollment saved.")

    def _auto_verify_after_enroll(self):
        """Auto-verify after enrollment to confirm the new fingerprint works."""
        self._verifying = True
        self._sync_enroll_ui()
        finger_id = self._last_enrolled_finger

        def do_verify():
            rc, out, err = run_cmd(["fprintd-verify", "-f", finger_id], timeout=30)
            combined = f"{out}\n{err}".lower()
            if "verify-match" in combined:
                GLib.idle_add(self._post_enroll_verify_done, True)
            else:
                GLib.idle_add(self._post_enroll_verify_done, False)

        threading.Thread(target=do_verify, daemon=True).start()
        return False  # don't repeat

    def _post_enroll_verify_done(self, success):
        self._verifying = False
        self._sync_enroll_ui()
        if success:
            self.enroll_progress.set_text("Fingerprint verified! Everything is working.")
            self.enroll_progress.set_fraction(1.0)
            self.show_toast("Fingerprint verified! You're all set.")
        else:
            self.enroll_progress.set_text("Verification failed — try Test Verify again")
            self.enroll_progress.set_fraction(0)
            self.show_toast("Verification didn't match — try again with Test Verify")
        return False

    def on_cancel_enroll(self, btn):
        log.info("User cancelled enrollment")
        self._enroll_cancel = True
        if self._enroll_process:
            try:
                self._enroll_process.terminate()
            except ProcessLookupError:
                pass

    def on_verify(self, btn):
        log.info("User clicked Test Verify")
        self.enroll_progress.set_visible(True)
        self.enroll_progress.set_fraction(0)
        self.enroll_progress.set_text("Touch the scanner with any enrolled finger...")
        self._verifying = True
        self._sync_enroll_ui()

        def do_verify():
            # "any" checks all enrolled fingers, as pam_fprintd does at login.
            # Without -f, fprintd-verify checks only the first one it lists.
            rc, out, err = run_cmd(["fprintd-verify", "-f", "any"], timeout=30)
            combined = f"{out}\n{err}".lower()
            if "verify-match" in combined:
                GLib.idle_add(self._verify_done, "Fingerprint verified!", True)
            elif "verify-no-match" in combined:
                GLib.idle_add(self._verify_done, "No match — try again or re-enroll", False)
            else:
                msg = out or err or "Verification timed out"
                GLib.idle_add(self._verify_done, msg, False)

        threading.Thread(target=do_verify, daemon=True).start()

    def _verify_done(self, message, success):
        log.info(f"Verify result: success={success} message={message!r}")
        self.enroll_progress.set_text(message)
        self.enroll_progress.set_fraction(1.0 if success else 0)
        self._verifying = False
        self._sync_enroll_ui()
        self.show_toast(message)
        return False

    def on_delete_one_finger(self, btn):
        finger_id = self._selected_finger
        name = FINGER_NAMES[finger_id].lower()
        log.info(f"User clicked Delete This Fingerprint ({finger_id})")
        dialog = Adw.AlertDialog(
            heading=f"Delete your {name}?",
            body="Your other fingerprints are kept. You can add this finger again at any time.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", self._on_delete_one_confirmed, finger_id)
        dialog.present(self)

    def _on_delete_one_confirmed(self, dialog, response, finger_id):
        if response != "delete":
            return
        self._deleting = True
        self._sync_enroll_ui()

        def do_delete():
            ok, message = delete_enrolled_finger(finger_id)
            GLib.idle_add(self._delete_one_done, finger_id, ok, message)

        threading.Thread(target=do_delete, daemon=True).start()

    def _delete_one_done(self, finger_id, ok, message):
        self._deleting = False
        if ok:
            self._enrolled_fingers.discard(finger_id)
        self._sync_enroll_ui()
        if ok:
            self._show_finger_grid()
            self.show_toast(f"{FINGER_NAMES[finger_id]} deleted")
        else:
            self.show_toast(f"Delete failed: {message}")
        self.refresh_all()
        return False

    def on_delete_fingers(self, btn):
        log.info("User clicked Delete All")
        dialog = Adw.AlertDialog(
            heading="Delete all fingerprints?",
            body="You will need to re-enroll after deletion.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete All")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", self._on_delete_confirmed)
        dialog.present(self)

    def _on_delete_confirmed(self, dialog, response):
        if response != "delete":
            return
        self._deleting = True
        self._sync_enroll_ui()

        def do_delete():
            user = os.environ.get("USER", "nobody")
            log.info(f"Delete confirmed — deleting all fingerprints for {user}")

            # Kill any running fprintd operation (verify/enroll) that holds the device
            if self._enroll_process:
                log.info("Terminating active enrollment before delete")
                try:
                    self._enroll_process.terminate()
                    self._enroll_process.wait(timeout=3)
                except Exception:
                    pass
                self._enroll_process = None

            # Also kill any stray fprintd-verify/fprintd-enroll processes
            for proc_name in ["fprintd-verify", "fprintd-enroll"]:
                subprocess.run(["pkill", "-f", proc_name], capture_output=True)
            time.sleep(0.5)

            # Retry up to 3 times in case device claim takes a moment to release
            for attempt in range(3):
                rc, out, err = run_cmd(["fprintd-delete", user], timeout=10)
                msg = err or out  # fprintd puts some errors on stdout
                if rc == 0 or "AlreadyInUse" not in msg:
                    break
                log.warning(f"Delete attempt {attempt + 1}/3 got AlreadyInUse — retrying in 2s")
                time.sleep(2)
            def _done():
                self._deleting = False
                if rc == 0:
                    self._enrolled_fingers.clear()
                    self.show_toast("All fingerprints deleted")
                else:
                    self.show_toast(f"Delete failed: {msg}")
                self._sync_enroll_ui()
                self.refresh_all()
                return False
            GLib.idle_add(_done)

        threading.Thread(target=do_delete, daemon=True).start()

    # ========================================================================
    # Scan Settings Section
    # ========================================================================

    def build_settings_section(self, parent):
        """Scanner pacing and authentication limits in ONE group.

        They were two groups with two headings and two descriptions for four
        controls that are all answers to the same question — how hard should it
        try before giving up. Merging them removes a heading, a description and
        a group gap without hiding anything.
        """
        group = Adw.PreferencesGroup(
            # NB: PreferencesGroup titles are parsed as Pango markup — a bare
            # ampersand here raises a markup error and blanks the heading.
            title="Scanner and Authentication",
            description="How the scanner paces retries, and how many tries before password",
        )
        parent.append(group)

        # Retry delay
        self.delay_row = Adw.ActionRow(title="Retry Delay",
                                       subtitle="Pause between scan attempts (ms)")
        group.add(self.delay_row)

        delay_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                            valign=Gtk.Align.CENTER)
        self.delay_row.add_suffix(delay_box)

        self.delay_adj = Gtk.Adjustment(value=1500, lower=250, upper=3000, step_increment=250)
        self.delay_scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL, adjustment=self.delay_adj,
            digits=0, draw_value=True, value_pos=Gtk.PositionType.LEFT,
            width_request=200
        )
        self.delay_scale.add_mark(250, Gtk.PositionType.BOTTOM, "250")
        self.delay_scale.add_mark(1500, Gtk.PositionType.BOTTOM, "1500")
        self.delay_scale.add_mark(3000, Gtk.PositionType.BOTTOM, "3000")
        delay_box.append(self.delay_scale)

        self.delay_label = Gtk.Label(label="ms", css_classes=["dim-label"])
        delay_box.append(self.delay_label)

        # Rebuild notice
        self.rebuild_notice = Adw.ActionRow(
            title="Rebuild Required",
            subtitle="Retry delay changes require a driver rebuild to take effect",
            visible=False,
        )
        self.rebuild_notice.add_prefix(
            Gtk.Image.new_from_icon_name("dialog-warning-symbolic")
        )
        self.rebuild_apply_btn = Gtk.Button(
            label="Rebuild Now", css_classes=["suggested-action"],
            valign=Gtk.Align.CENTER
        )
        self.rebuild_apply_btn.connect("clicked", self.on_rebuild_with_delay)
        self.rebuild_notice.add_suffix(self.rebuild_apply_btn)
        group.add(self.rebuild_notice)

        # Track changes
        self._original_delay = 1500
        self.delay_adj.connect("value-changed", self._on_delay_changed)

        # --- authentication limits, same group ---
        self.build_pam_settings_section(group)

    def _on_delay_changed(self, adj):
        current = int(adj.get_value())
        self.rebuild_notice.set_visible(current != self._original_delay)

    def on_rebuild_with_delay(self, btn):
        new_delay = int(self.delay_adj.get_value())

        btn.set_sensitive(False)
        btn.set_label("Rebuilding...")

        def do_rebuild():
            # Update source file
            if os.path.exists(CS9711_SRC):
                cmd = (
                    f"sed -i 's/#define CS9711_DEFAULT_RESET_SLEEP.*/"
                    f"#define CS9711_DEFAULT_RESET_SLEEP  {new_delay}/' "
                    f"'{CS9711_SRC}'"
                )
                subprocess.run(["bash", "-c", cmd])

            # Rebuild and install
            reinstall = os.path.join(SCRIPT_DIR, "reinstall.sh")
            rc, out, err = run_cmd(
                ["pkexec", "bash", reinstall], timeout=300
            )

            if rc == 0:
                GLib.idle_add(self._rebuild_done, new_delay, True, "Driver rebuilt!")
            else:
                GLib.idle_add(self._rebuild_done, new_delay, False, f"Rebuild failed: {err[:100]}")

        threading.Thread(target=do_rebuild, daemon=True).start()

    def _rebuild_done(self, delay, success, message):
        self.rebuild_apply_btn.set_sensitive(True)
        self.rebuild_apply_btn.set_label("Rebuild Now")
        if success:
            self._original_delay = delay
            self.rebuild_notice.set_visible(False)
        self.show_toast(message)
        self.refresh_status()
        return False

    # ========================================================================
    # PAM Settings Section
    # ========================================================================

    def build_pam_settings_section(self, group):
        """Rows only — the caller owns the group (see build_settings_section)."""
        # Max tries
        self.tries_adj = Gtk.Adjustment(value=7, lower=1, upper=15, step_increment=1)
        self.tries_row = Adw.SpinRow(
            title="Max Attempts",
            subtitle="Number of fingerprint tries before password fallback",
            adjustment=self.tries_adj,
        )
        group.add(self.tries_row)

        # Timeout
        self.timeout_adj = Gtk.Adjustment(value=30, lower=5, upper=120, step_increment=5)
        self.timeout_row = Adw.SpinRow(
            title="Timeout (seconds)",
            subtitle="Total time window for all fingerprint attempts",
            adjustment=self.timeout_adj,
        )
        group.add(self.timeout_row)

        # Apply button with note about password
        apply_row = Adw.ActionRow(
            title="",
            subtitle="Requires your login password (system files need admin access)",
        )
        self.pam_apply_btn = Gtk.Button(
            label="Apply PAM Settings", css_classes=["suggested-action"],
            valign=Gtk.Align.CENTER
        )
        self.pam_apply_btn.connect("clicked", self.on_apply_pam)
        apply_row.add_suffix(self.pam_apply_btn)
        group.add(apply_row)

    def on_apply_pam(self, btn):
        max_tries = int(self.tries_adj.get_value())
        timeout = int(self.timeout_adj.get_value())
        log.info(f"User clicked Apply PAM: max_tries={max_tries} timeout={timeout}")

        btn.set_sensitive(False)
        btn.set_label("Applying...")

        def do_apply():
            # Re-stamp the options onto every location that is currently ON,
            # through the same per-service path the switches use. This is what
            # makes Apply work on Arch/CachyOS too (issue #1): there is no
            # /etc/pam.d/common-auth there, and nothing global is ever needed —
            # each enabled service file gets its own line. All locations are
            # combined into ONE root script so pkexec prompts once, not four
            # times. With nothing enabled there is nothing to write, so say so
            # instead of silently claiming success.
            locations = get_pam_auth_locations()
            enabled = [n for n, on in locations.items() if on]
            if not enabled:
                def _noop():
                    btn.set_sensitive(True)
                    btn.set_label("Apply PAM Settings")
                    self.show_toast(
                        "Nothing enabled yet — turn on a switch under "
                        "“Where to Use Fingerprint”; these settings apply with it"
                    )
                    return False
                GLib.idle_add(_noop)
                return
            parts = [pam_toggle_cmd(n, True, max_tries, timeout) for n in enabled]
            # Safety net: refresh options on any other override we manage, and
            # keep the global common-auth files free of stray fprintd lines.
            parts.append(f'''set -u
ETC={PAM_DIR}; MARK="{PAM_MARK}"
for f in "$ETC"/*; do
  [ -f "$f" ] || continue
  grep -q "$MARK" "$f" || continue
  [ "${{f##*/}}" = gdm-password ] && continue  # own timeout, see _gdm_login_cmd
  t={timeout}; [ "${{f##*/}}" = cinnamon ] && t={min(timeout, CINNAMON_MAX_TIMEOUT)}
  sed -i -E "s/(pam_fprintd\\.so)[^#]*/\\1 max-tries={max_tries} timeout=$t /" "$f"
done
for cf in common-auth common-auth-pc; do
  [ -f "$ETC/$cf" ] && grep -q pam_fprintd "$ETC/$cf" && sed -i '/pam_fprintd/d' "$ETC/$cf"
done
true''')
            rc, _, err = run_as_root("\n".join(parts))
            def _done():
                btn.set_sensitive(True)
                btn.set_label("Apply PAM Settings")
                if rc == 0:
                    self.show_toast(
                        f"PAM updated: {max_tries} tries, {timeout}s timeout "
                        f"(applied to: {', '.join(enabled)})"
                    )
                else:
                    self.show_toast(f"Failed: {err[:80]}")
                # switches re-read real state — authoritative
                self._set_auth_switches(get_pam_auth_locations())
                return False
            GLib.idle_add(_done)

        threading.Thread(target=do_apply, daemon=True).start()

    # ========================================================================
    # Auth Locations Section
    # ========================================================================

    def build_auth_section(self, parent):
        group = Adw.PreferencesGroup(
            title="Where to Use Fingerprint",
            description="Turn fingerprint on or off for each place independently — "
                        "password always still works",
        )
        parent.append(group)

        self.auth_rows = {}
        self._auth_updating = False
        icons = {
            "Login screen": "system-users-symbolic",
            "Lock screen": "system-lock-screen-symbolic",
            "sudo": "utilities-terminal-symbolic",
            "polkit": "dialog-password-symbolic",
        }

        for name, icon in icons.items():
            row = Adw.SwitchRow(title=name, subtitle="Checking...")
            row.add_prefix(Gtk.Image.new_from_icon_name(icon))
            row.connect("notify::active", self.on_auth_toggle, name)
            self.auth_rows[name] = row
            group.add(row)

    def refresh_auth_locations(self):
        self._set_auth_switches(get_pam_auth_locations())

    def _set_auth_switches(self, locations):
        """Set switch positions from real state without firing the toggle handler."""
        self._auth_updating = True
        for name, row in self.auth_rows.items():
            enabled = bool(locations.get(name, False))
            row.set_active(enabled)
            row.set_subtitle("On" if enabled else "Off")
        self._auth_updating = False

    def on_auth_toggle(self, row, _pspec, name):
        if self._auth_updating:
            return
        enable = row.get_active()
        try:
            mt = int(self.tries_adj.get_value())
            to = int(self.timeout_adj.get_value())
        except Exception:
            mt, to = 7, 30
        row.set_sensitive(False)
        row.set_subtitle("Applying…")

        def work():
            rc, out, err = apply_auth_toggle(name, enable, mt, to)
            GLib.idle_add(self._after_auth_toggle, name, enable, rc, err)

        threading.Thread(target=work, daemon=True).start()

    def _after_auth_toggle(self, name, enable, rc, err):
        self.auth_rows[name].set_sensitive(True)
        if rc != 0:
            log.warning(f"PAM toggle failed for {name}: rc={rc} err={err!r}")
            self.show_toast(f"Couldn't change “{name}” — authentication cancelled or failed")
        else:
            self.show_toast(f"Fingerprint {'enabled' if enable else 'disabled'} for {name}")
        # Re-read the real state — it's authoritative and reverts the switch if needed.
        self._set_auth_switches(get_pam_auth_locations())
        return False

    # ========================================================================
    # Maintenance Section
    # ========================================================================

    def build_maintenance_section(self, parent):
        group = Adw.PreferencesGroup(title="Maintenance")
        parent.append(group)

        # Update checker
        self.update_row = Adw.ActionRow(
            title=f"Version: v{APP_VERSION}",
            subtitle="Click to check for updates",
        )
        self.update_row.add_prefix(Gtk.Image.new_from_icon_name("software-update-available-symbolic"))
        self.update_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4,
                                       valign=Gtk.Align.CENTER)
        self.check_update_btn = Gtk.Button(label="Check for Updates")
        self.check_update_btn.connect("clicked", self.on_check_update)
        self.update_btn_box.append(self.check_update_btn)
        self.update_row.add_suffix(self.update_btn_box)
        group.add(self.update_row)

        # Rebuild driver
        rebuild_row = Adw.ActionRow(
            title="Rebuild Driver",
            subtitle="Run after system updates overwrite the patched library",
        )
        rebuild_row.add_prefix(Gtk.Image.new_from_icon_name("system-software-install-symbolic"))
        rebuild_btn = Gtk.Button(label="Rebuild", valign=Gtk.Align.CENTER)
        rebuild_btn.connect("clicked", self.on_rebuild_driver)
        rebuild_row.add_suffix(rebuild_btn)
        group.add(rebuild_row)
        self._maintenance_rebuild_btn = rebuild_btn

        # Uninstall
        uninstall_row = Adw.ActionRow(
            title="Uninstall Everything",
            subtitle="Remove driver, fingerprints, GUI, desktop shortcut, and project files",
        )
        uninstall_row.add_prefix(Gtk.Image.new_from_icon_name("user-trash-symbolic"))
        uninstall_btn = Gtk.Button(
            label="Uninstall", css_classes=["destructive-action"],
            valign=Gtk.Align.CENTER,
        )
        uninstall_btn.connect("clicked", self.on_uninstall)
        uninstall_row.add_suffix(uninstall_btn)
        group.add(uninstall_row)

        # Uninstall progress bar (hidden until uninstall starts)
        self.uninstall_progress = Gtk.ProgressBar(show_text=True, margin_top=8, margin_bottom=4,
            margin_start=12, margin_end=12)
        self.uninstall_progress.set_fraction(0)
        self.uninstall_progress.set_text("")
        self.uninstall_progress.set_visible(False)
        parent.append(self.uninstall_progress)

        # Keyring
        keyring_row = Adw.ActionRow(
            title="GNOME Keyring Auto-Unlock",
            subtitle="Set empty keyring password for fingerprint login",
        )
        keyring_row.add_prefix(Gtk.Image.new_from_icon_name("channel-secure-symbolic"))
        keyring_btn = Gtk.Button(label="Configure", valign=Gtk.Align.CENTER)
        keyring_btn.connect("clicked", self.on_keyring)
        keyring_row.add_suffix(keyring_btn)
        group.add(keyring_row)

        # Log viewer
        log_group = Adw.PreferencesGroup(title="Diagnostics",
                                          description=f"Log: {LOG_FILE}")
        parent.append(log_group)

        log_row = Adw.ActionRow(
            title="Activity Log",
            subtitle="View all events for troubleshooting",
        )
        log_row.add_prefix(Gtk.Image.new_from_icon_name("document-open-symbolic"))
        log_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4,
                              valign=Gtk.Align.CENTER)
        view_log_btn = Gtk.Button(label="View Log")
        view_log_btn.connect("clicked", self.on_view_log)
        log_btn_box.append(view_log_btn)
        clear_log_btn = Gtk.Button(label="Clear Log", css_classes=["destructive-action"])
        clear_log_btn.connect("clicked", self.on_clear_log)
        log_btn_box.append(clear_log_btn)
        log_row.add_suffix(log_btn_box)
        log_group.add(log_row)

    def on_rebuild_driver(self, btn):
        log.info("User clicked Rebuild Driver")
        btn.set_sensitive(False)
        btn.set_label("Rebuilding...")
        self.show_toast("Rebuilding driver — this may take a minute...")

        def do_rebuild():
            script = os.path.join(SCRIPT_DIR, "reinstall.sh")
            rc, out, err = run_cmd(["pkexec", "bash", script], timeout=300)
            if rc == 0:
                GLib.idle_add(self._maintenance_done, btn, "Rebuild", "Driver rebuilt!", True)
            else:
                GLib.idle_add(self._maintenance_done, btn, "Rebuild", f"Failed: {err[:80]}", False)

        threading.Thread(target=do_rebuild, daemon=True).start()

    def on_check_update(self, btn):
        log.info("User clicked Check for Updates")
        btn.set_sensitive(False)
        btn.set_label("Checking...")
        self.update_row.set_subtitle("Checking for updates...")

        def do_check():
            # Fetch latest from remote
            rc, _, err = run_cmd(["git", "-C", SCRIPT_DIR, "fetch", "origin"], timeout=30)
            if rc != 0:
                GLib.idle_add(self._update_check_done, None, f"Fetch failed: {err[:60]}")
                return

            # Read remote VERSION
            rc, remote_version, _ = run_cmd(
                ["git", "-C", SCRIPT_DIR, "show", "origin/main:VERSION"], timeout=5
            )
            remote_version = remote_version.strip() if rc == 0 else None

            # Get changelog diff
            rc, changelog, _ = run_cmd(
                ["git", "-C", SCRIPT_DIR, "log", f"HEAD..origin/main",
                 "--oneline", "--no-decorate"], timeout=5
            )

            GLib.idle_add(self._update_check_done, remote_version, changelog)

        threading.Thread(target=do_check, daemon=True).start()

    def _update_check_done(self, remote_version, changelog):
        self.check_update_btn.set_sensitive(True)
        self.check_update_btn.set_label("Check for Updates")

        if remote_version is None:
            self.update_row.set_subtitle(f"v{APP_VERSION} — could not check remote")
            self.show_toast(f"Update check failed: {changelog}")
            return False

        if not changelog or remote_version == APP_VERSION:
            self.update_row.set_subtitle(f"v{APP_VERSION} — up to date!")
            log.info(f"No updates available (local={APP_VERSION}, remote={remote_version})")
            self.show_toast("You're on the latest version!")
            return False

        # Update available
        log.info(f"Update available: v{APP_VERSION} → v{remote_version}")
        self.update_row.set_subtitle(f"v{APP_VERSION} → v{remote_version} available")

        # Show update dialog
        dialog = Adw.AlertDialog(
            heading=f"Update available: v{remote_version}",
            body=f"You have v{APP_VERSION}. Changes:\n\n{changelog}\n\n"
                 "The GUI will restart after updating.",
        )
        dialog.add_response("cancel", "Later")
        dialog.add_response("update", "Update Now")
        dialog.set_response_appearance("update", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", self._on_update_confirmed, remote_version)
        dialog.present(self)
        return False

    def _on_update_confirmed(self, dialog, response, remote_version):
        log.info(f"Update dialog response: {response}")
        if response != "update":
            return

        self.check_update_btn.set_sensitive(False)
        self.update_row.set_subtitle("Updating...")
        log.info(f"Updating from v{APP_VERSION} to v{remote_version}")

        def do_update():
            # Pull latest
            rc, out, err = run_cmd(["git", "-C", SCRIPT_DIR, "pull", "origin", "main"], timeout=60)
            if rc != 0:
                log.error(f"git pull failed: {err}")
                GLib.idle_add(self._update_failed, err)
                return

            # Check if driver-related files changed (need rebuild)
            rc2, changed, _ = run_cmd(
                ["git", "-C", SCRIPT_DIR, "diff", "--name-only", f"HEAD~1..HEAD"], timeout=5
            )
            needs_rebuild = any(f in changed for f in [
                "install.sh", "reinstall.sh", "patches/"
            ]) if rc2 == 0 else False

            log.info(f"Update pulled. Changed files: {changed}. Needs rebuild: {needs_rebuild}")

            def _restart():
                self.update_row.set_subtitle(f"Updated to v{remote_version} — restarting...")
                self.show_toast("Updated! Restarting GUI...")

                if needs_rebuild:
                    log.info("Driver files changed — prompting rebuild after restart")

                # Restart the GUI after a short delay
                GLib.timeout_add(1500, self._restart_gui)
                return False
            GLib.idle_add(_restart)

        threading.Thread(target=do_update, daemon=True).start()

    def _update_failed(self, err):
        self.check_update_btn.set_sensitive(True)
        self.check_update_btn.set_label("Check for Updates")
        self.update_row.set_subtitle(f"v{APP_VERSION} — update failed")
        self.show_toast(f"Update failed: {err[:60]}")
        return False

    def _restart_gui(self):
        log.info("=== GUI restarting after update ===")
        # Re-launch self and exit
        subprocess.Popen(["python3", os.path.join(SCRIPT_DIR, "cs9711-manager.py")])
        self.close()
        return False

    def on_uninstall(self, btn):
        log.info("User clicked Uninstall Everything")
        dialog = Adw.AlertDialog(
            heading="Uninstall everything?",
            body="This will completely remove:\n\n"
                 "- Enrolled fingerprints\n"
                 "- Patched CS9711 driver\n"
                 "- GUI Manager and desktop shortcut\n"
                 "- The entire project folder\n\n"
                 "Stock libfprint will be restored. It will be as if this was never installed.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("uninstall", "Uninstall Everything")
        dialog.set_response_appearance("uninstall", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", self._on_uninstall_confirmed)
        dialog.present(self)

    def _on_uninstall_confirmed(self, dialog, response):
        log.info(f"Uninstall dialog response: {response}")
        if response != "uninstall":
            return

        log.info("=== UNINSTALL STARTING ===")
        project_dir = SCRIPT_DIR
        desktop_file = os.path.expanduser("~/.local/share/applications/cs9711-manager.desktop")
        user = os.environ.get("USER", "nobody")

        # Show uninstall progress bar
        self.uninstall_progress.set_visible(True)
        self.uninstall_progress.set_fraction(0)
        self.uninstall_progress.set_text("Uninstalling... removing fingerprints")

        def do_uninstall():
            def _update(fraction, text):
                self.uninstall_progress.set_fraction(fraction)
                self.uninstall_progress.set_text(text)
                return False

            GLib.idle_add(_update, 0.1, "Step 1/5 — Removing fingerprints...")
            log.info("Uninstall step 1/5: writing temp script")

            # Step 1: Write uninstall commands to a secure temp script
            fd, tmp_script = tempfile.mkstemp(prefix="cs9711-uninstall-", suffix=".sh")
            try:
                with os.fdopen(fd, "w") as f:
                    f.write("#!/bin/bash\n")
                    f.write(f"fprintd-delete {shlex.quote(user)} 2>/dev/null || true\n")
                    # Remove patched libraries — all possible arch paths
                    f.write("for libdir in"
                            " /usr/local/lib/x86_64-linux-gnu"
                            " /usr/local/lib/aarch64-linux-gnu"
                            " /usr/local/lib/arm-linux-gnueabihf"
                            " /usr/local/lib64"
                            " /usr/local/lib; do\n")
                    f.write("  rm -f \"$libdir\"/libfprint-2.so* 2>/dev/null\n")
                    f.write("  rm -f \"$libdir\"/girepository-1.0/FPrint-2.0.typelib 2>/dev/null\n")
                    f.write("done\n")
                    f.write("ldconfig\n")
                    # Reinstall stock libfprint — detect distro
                    f.write("if command -v apt >/dev/null 2>&1; then\n")
                    f.write("  apt install --reinstall -y libfprint-2-2 2>/dev/null || true\n")
                    f.write("elif command -v dnf >/dev/null 2>&1; then\n")
                    f.write("  dnf reinstall -y libfprint 2>/dev/null || true\n")
                    f.write("elif command -v pacman >/dev/null 2>&1; then\n")
                    f.write("  pacman -S --noconfirm libfprint 2>/dev/null || true\n")
                    f.write("elif command -v zypper >/dev/null 2>&1; then\n")
                    f.write("  zypper install -f -y libfprint-2-2 2>/dev/null || true\n")
                    f.write("fi\n")
                    f.write("ldconfig\n")
                    f.write("systemctl restart fprintd 2>/dev/null || true\n")
                    # Remove root-owned build files (meson creates these under sudo)
                    f.write(f"rm -rf {shlex.quote(os.path.join(project_dir, 'libfprint-CS9711', 'builddir'))} 2>/dev/null || true\n")
                os.chmod(tmp_script, 0o700)

                GLib.idle_add(_update, 0.3, "Step 2/5 — Removing driver (enter password)...")
                log.info("Uninstall step 2/5: running pkexec (password prompt expected)")

                # Step 2: Run via pkexec
                rc, out, err = run_cmd(["pkexec", tmp_script], timeout=120)
            finally:
                try:
                    os.remove(tmp_script)
                except FileNotFoundError:
                    pass

            # Abort if user cancelled pkexec or script failed
            log.info(f"Uninstall pkexec result: rc={rc}")
            if rc != 0:
                log.warning("Uninstall aborted — pkexec cancelled or failed")
                def _aborted():
                    self.uninstall_progress.set_fraction(0)
                    self.uninstall_progress.set_text("Uninstall cancelled — no changes made")
                    self.show_toast("Uninstall cancelled")
                    return False
                GLib.idle_add(_aborted)
                return

            GLib.idle_add(_update, 0.5, "Step 3/5 — Restoring stock driver...")
            time.sleep(0.5)

            GLib.idle_add(_update, 0.7, "Step 4/5 — Removing desktop shortcut...")

            # Step 3: Remove desktop shortcut
            try:
                os.remove(desktop_file)
            except FileNotFoundError:
                pass

            GLib.idle_add(_update, 0.9, "Step 5/5 — Removing project files...")

            # Step 4: Create cleanup script to delete project folder after GUI exits
            # Root-owned builddir/ was already removed in the pkexec step above
            fd2, cleanup_script = tempfile.mkstemp(prefix="cs9711-cleanup-", suffix=".sh")
            with os.fdopen(fd2, "w") as f:
                f.write("#!/bin/bash\n")
                f.write(f"while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.5; done\n")
                f.write(f"rm -rf {shlex.quote(project_dir)}\n")
                f.write(f"rm -f {shlex.quote(cleanup_script)}\n")
            os.chmod(cleanup_script, 0o700)

            # Launch cleanup and close GUI
            log.info(f"Uninstall step 5/5: launching cleanup script, GUI closing in 3s")
            subprocess.Popen([cleanup_script])
            def _done():
                self.uninstall_progress.set_fraction(1.0)
                self.uninstall_progress.set_text("Uninstall complete — closing in 3 seconds...")
                self.show_toast("Uninstall complete — everything removed")
                GLib.timeout_add(3000, lambda: self.close() or False)
                return False
            GLib.idle_add(_done)

        threading.Thread(target=do_uninstall, daemon=True).start()

    def on_keyring(self, btn):
        helper = os.path.join(SCRIPT_DIR, "helpers", "set-empty-keyring-password.py")
        if not os.path.exists(helper):
            self.show_toast("Keyring helper not found")
            return

        # Needs a terminal for password input — try common terminal emulators
        terminals = [
            ["ptyxis", "--"],
            ["gnome-terminal", "--"],
            ["kgx", "--"],
            ["konsole", "-e"],
            ["xfce4-terminal", "-e"],
            ["xterm", "-e"],
        ]
        cmd = ["python3", helper]
        for term in terminals:
            term_bin = term[0]
            if subprocess.run(["which", term_bin], capture_output=True).returncode == 0:
                subprocess.Popen(term + cmd)
                self.show_toast(f"Keyring helper opened in {term_bin}")
                return
        # Fallback: tell user to run manually
        self.show_toast("No terminal found — run manually: python3 helpers/set-empty-keyring-password.py")

    def on_about(self, btn):
        """Author credit, project links and licence.

        Adw.AboutDialog is libadwaita 1.5+; AboutWindow is the 1.2 equivalent
        and is used as the fallback so the button still works on older
        distributions rather than raising.
        """
        fields = dict(
            application_name="CS9711 Fingerprint Manager",
            application_icon="cs9711-manager",  # assets/cs9711-manager.svg
            version=APP_VERSION,
            developer_name=APP_AUTHOR,
            license_type=Gtk.License.MIT_X11,
            website=PROJECT_URL,
            issue_url=f"{PROJECT_URL}/issues",
            copyright=f"© 2026 {APP_AUTHOR}",
            comments=(
                "Driver installer and manager for the Chipsailing CS9711 "
                "fingerprint scanner (USB 2541:0236) on Linux.\n\n"
                "This manager and the installer scripts are MIT licensed. The "
                "patched libfprint driver it builds is LGPL-2.1-or-later, from "
                "the archeYR/libfprint-CS9711 community fork."
            ),
        )
        def links(d):
            d.add_credit_section("Author", [APP_AUTHOR])
            d.add_credit_section("Contributors", CONTRIBUTORS)
            d.add_link("Report an issue", f"{PROJECT_URL}/issues")
            d.add_link("Upstream driver", "https://github.com/archeYR/libfprint-CS9711")

        if hasattr(Adw, "AboutDialog"):
            dlg = Adw.AboutDialog(**fields)
            links(dlg)
            dlg.present(self)
        else:
            dlg = Adw.AboutWindow(transient_for=self, **fields)
            links(dlg)
            dlg.present()

    def on_view_log(self, btn):
        log.info("User opened log viewer")
        try:
            with open(LOG_FILE) as f:
                content = f.read()
        except FileNotFoundError:
            content = "(No log file yet)"

        # Build a scrollable text window
        dialog = Adw.Dialog()
        dialog.set_title("Activity Log")
        dialog.set_content_width(750)
        dialog.set_content_height(500)

        toolbar_view = Adw.ToolbarView()
        dialog.set_child(toolbar_view)

        header = Adw.HeaderBar()
        # Copy to clipboard button
        copy_btn = Gtk.Button(icon_name="edit-copy-symbolic", tooltip_text="Copy log to clipboard")
        header.pack_end(copy_btn)
        toolbar_view.add_top_bar(header)

        scroll = Gtk.ScrolledWindow(vexpand=True)
        text_view = Gtk.TextView(editable=False, monospace=True,
                                  wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                  top_margin=8, bottom_margin=8,
                                  left_margin=8, right_margin=8)
        text_view.get_buffer().set_text(content)
        scroll.set_child(text_view)
        toolbar_view.set_content(scroll)

        # Scroll to bottom
        def _scroll_to_end(*args):
            adj = scroll.get_vadjustment()
            adj.set_value(adj.get_upper())
            return False
        GLib.idle_add(_scroll_to_end)

        def _copy(*args):
            clipboard = self.get_clipboard()
            clipboard.set(content)
            self.show_toast("Log copied to clipboard")
        copy_btn.connect("clicked", _copy)

        dialog.present(self)

    def on_clear_log(self, btn):
        log.info("User cleared log")
        # Close and reopen the file handler to truncate
        for handler in log.handlers:
            if isinstance(handler, RotatingFileHandler):
                handler.close()
                log.removeHandler(handler)
        # Truncate the log file
        with open(LOG_FILE, "w") as f:
            f.write("")
        # Re-add the handler
        fh = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3)
        fh.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        ))
        log.addHandler(fh)
        log.info(f"=== Log cleared — CS9711 Fingerprint Manager v{APP_VERSION} ===")
        self.show_toast("Log cleared")

    def _maintenance_done(self, btn, label, message, success):
        btn.set_sensitive(True)
        btn.set_label(label)
        self.show_toast(message)
        if success:
            self.refresh_all()
        return False

    # ========================================================================
    # Refresh all
    # ========================================================================

    def refresh_all(self):
        """Refresh all sections from system state."""

        def do_refresh():
            # Gather all data in background
            scanner = is_scanner_connected()
            driver = is_driver_installed()
            # Only pay for the ldd health probe when fprintd can't see the
            # device — that's exactly the state a stranded driver produces.
            health = ("ok", "") if driver else driver_health()
            fingers = get_enrolled_fingers()
            delay = get_retry_delay()
            max_tries, timeout, pam_file = get_pam_settings()
            auth_locs = get_pam_auth_locations()

            # Update UI on main thread
            GLib.idle_add(self._apply_refresh, scanner, driver, health, fingers,
                          delay, max_tries, timeout, auth_locs)

        threading.Thread(target=do_refresh, daemon=True).start()

    def _apply_refresh(self, scanner, driver, health, fingers, delay, max_tries, timeout, auth_locs):
        broken = (not driver) and health[0] == "broken"

        # ---- hero card: headline states the ONE thing that matters ----
        # Icon names go through the theme probe — hardcoding Adwaita's
        # auth-fingerprint-symbolic here renders a broken-image glyph on KDE
        # Breeze, which ships fingerprint-symbolic instead.
        ok_icon, warn_icon = icon_fingerprint(), icon_warning()
        if broken:
            # A system library the driver links against was upgraded away
            # (usually an OpenCV 4 -> 5 bump). Rebuilding relinks against the
            # new version — do NOT chase USB/cable ghosts in this state.
            title, sub, icon = (
                "Driver needs rebuilding",
                f"Missing {health[1]} — a system library the driver was built "
                "against was upgraded. Rebuild to relink against the new one.",
                warn_icon,
            )
        elif not scanner:
            title, sub, icon = (
                "Scanner not detected",
                "Check the USB connection. If it plugs into a keyboard hub, the "
                "keyboard must be connected by cable, not wirelessly.",
                warn_icon,
            )
        elif not driver:
            title, sub, icon = (
                "Driver not installed",
                "Run install.sh, or use Rebuild Driver below if it was working before.",
                warn_icon,
            )
        elif not fingers:
            title, sub, icon = (
                "Ready to set up",
                "Scanner and driver are working — enrol a finger to start using it.",
                ok_icon,
            )
        else:
            enabled = [n for n, on in auth_locs.items() if on]
            title = "Fingerprint is ready"
            sub = (
                f"Active for {', '.join(enabled)}."
                if enabled
                else "Enrolled, but not switched on anywhere yet — see Where to Use Fingerprint."
            )
            icon = ok_icon

        self.hero_title.set_label(title)
        self.hero_sub.set_label(sub)
        self.hero_icon.set_from_icon_name(icon)
        for c in ("success", "warning", "error"):
            self.hero_icon.remove_css_class(c)
        self.hero_icon.add_css_class(
            "error" if broken or not scanner else ("warning" if not driver or not fingers else "success")
        )

        set_pill(self.pill_scanner, "Scanner ✓" if scanner else "Scanner ✕",
                 "ok" if scanner else "bad")
        set_pill(self.pill_driver,
                 "Driver ✓" if driver else ("Driver broken" if broken else "Driver ✕"),
                 "ok" if driver else "bad")
        set_pill(self.pill_fingers,
                 f"{len(fingers)} finger(s)" if fingers else "No fingers",
                 "ok" if fingers else "idle")

        # Banner carries the actionable failure to the top of the window
        if broken:
            self.health_banner.set_title(
                f"Driver cannot load — missing {health[1]} (system OpenCV upgrade?)"
            )
            self.health_banner.set_revealed(True)
        else:
            self.health_banner.set_revealed(False)

        # Enrollment tiles
        self._enrolled_fingers = set(fingers)
        self._driver_ready = driver
        self._sync_enroll_ui()

        # Scan settings
        self.delay_adj.set_value(delay)
        self._original_delay = delay
        self.rebuild_notice.set_visible(False)

        # PAM settings
        self.tries_adj.set_value(max_tries)
        self.timeout_adj.set_value(timeout)

        # Auth locations (independent per-service switches)
        self._set_auth_switches(auth_locs)

        # First-launch enrollment prompt — only once, only if no fingers enrolled
        if not self._first_refresh_done:
            self._first_refresh_done = True
            if not fingers and scanner:
                self._check_first_launch()


# ============================================================================
# Entry point
# ============================================================================


def main():
    # Allow Ctrl+C to work
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = CS9711ManagerApp()
    app.run(None)


if __name__ == "__main__":
    main()
