# Chipsailing CS9711 Fingerprint Scanner — Linux Driver Installer

**Current version: 2.3.3** (29 December 2026) · [What's new](#whats-new-in-v233) · [Full changelog](CHANGELOG.md)

One-command installer for the **Chipsailing CS9711** USB fingerprint scanner on Linux.

Stock `libfprint` does **not** support this chip. This project automates the entire setup: detecting your distro, installing dependencies, cloning the community driver, applying patches, building, installing, and configuring PAM — so your fingerprint works for login, lock screen, and sudo.

## What's New in v2.3.3

By [@gavindi](https://github.com/gavindi) (#17), with fixes for issues #5, #6, #11, #14, #15 and #16:

- **Login security:** the `.deb` puts fingerprint after the disabled-login and root checks, and switching fingerprint off in the GUI no longer leaves a fingerprint-only login without a credential check.
- **GUI:** finger grid, delete a single finger, and an image that fills in as you enroll.
- **Lock screen:** works on Cinnamon 6.8 and later (Linux Mint 27).

> **Turned fingerprint off in the app before 2.3.3?** After updating, open the app and flip any switch under "Where to Use Fingerprint" once. That repairs login files the old off switch left without a credential check.

### New in v2.3.0

- **openSUSE:** fingerprint can now work for `sudo` and admin prompts, with [one opt-in command](#opensuse-fingerprint-for-sudo-and-admin-prompts).
- **Omarchy Shell:** lock-screen support, by [@kazuhidet](https://github.com/kazuhidet) (#13).
- **Installer:** no longer stops silently when `/usr/local` has an unreadable folder, by [@popy2k14](https://github.com/popy2k14) (#4).
- **Arch package:** replaces the stock `libfprint` cleanly, by [@thankarezos](https://github.com/thankarezos) (#10), and builds on a clean system.
- Install-tested on openSUSE Tumbleweed, Fedora 45, Ubuntu 26.04 and Arch.

**Already installed?** Update with:

```bash
cd chipsailing-cs9711-fingerprint-linux
git pull
./install.sh
```

## Supported Hardware

| Detail | Value |
|--------|-------|
| **Chip** | Chipsailing CS9711 |
| **USB ID** | `2541:0236` |
| **Form factor** | USB dongle / integrated sensor |
| **Matching algorithm** | sigfm (optimised for small sensors) |
| **Enrollment** | 15 touches per finger |

To check if you have this device:

```bash
lsusb | grep 2541:0236
```

### Important: USB Connection Requirement

This USB fingerprint sensor can be connected in two ways:

**Option 1: Directly to the PC** — Plug the scanner into any USB port on your computer (front panel, rear I/O, USB hub connected to the PC). This always works.

**Option 2: Via a keyboard's USB passthrough port** — Many mechanical keyboards (e.g. Royal Kludge RK84) have a USB-A port on the back for plugging in peripherals like this scanner. **This only works if the keyboard is connected to the PC via USB cable.** If the keyboard is connected via Bluetooth or 2.4GHz wireless, the keyboard's USB port is dead — the scanner may light up (it gets power) but the PC cannot see it (no data connection).

| Connection | Scanner works? |
|---|---|
| Scanner → PC USB port directly | Yes, always |
| Scanner → Keyboard USB port, keyboard wired to PC | Yes |
| Scanner → Keyboard USB port, keyboard on Bluetooth | **No** — no data, only power |
| Scanner → Keyboard USB port, keyboard on 2.4GHz wireless | **No** — no data, only power |
| Scanner → **unpowered** USB hub | Sometimes **No** — see below |

If `lsusb | grep 2541:0236` shows nothing, check your USB connection first.

> **Power note:** the CS9711 is power-sensitive. On some machines it enumerates
> fine in a rear/direct port but **fails to be detected behind an unpowered USB
> hub** — the LED lights (it draws a little power) but the PC never sees the
> data device. If `lsusb` doesn't list it through a hub, plug it directly into
> the PC or use a **hub with its own power supply**.

## Supported Distros

| Distro Family | Tested On | Package Manager |
|---------------|-----------|-----------------|
| **Ubuntu / Kubuntu / Debian** | Ubuntu 24.04, **26.04 LTS**, Kubuntu 26.04 (Plasma 6.6.4, reference HW), Debian 12+ / **13 Trixie** | apt |
| **Linux Mint / Pop!_OS** | **Mint 22**, Mint 21+, Pop 22.04+ | apt |
| **Fedora / RHEL** | **Fedora 45**, 44, RHEL 9+ | dnf |
| **Arch / Manjaro** | Arch, Manjaro, EndeavourOS | pacman |
| **openSUSE** | Tumbleweed, Leap 15.5+ | zypper |

Every distro above is **container build-verified** (v2.0.0, 2026-05-30) — and bleeding-edge branches (Fedora Rawhide/F45, Debian sid, Ubuntu devel) build clean too. See `COMPAT-CHECKLIST.md`.

The `.desktop` file ships with a bundled SVG icon (referenced by absolute path), so the launcher entry renders correctly on every freedesktop-compliant DE — KDE Plasma, GNOME, Cinnamon (Mint), MATE, XFCE — without depending on the user's icon theme.

The installer auto-detects your distro and uses the right package manager.

## Quick Start (All Distros)

> ⚠️ **Only run this if you have the Chipsailing CS9711 (`lsusb` shows `2541:0236`).**
> The installer builds a **CS9711-only** `libfprint` into `/usr/local`, which takes
> precedence over your system `libfprint`. If your machine has a **different**
> fingerprint reader (most laptops — Goodix, Synaptics, ELAN, etc.), running this
> will **shadow the driver that reader needs and stop it working**. The installer
> refuses to proceed if the CS9711 isn't detected (override with `CS9711_FORCE=1`).
> `./uninstall.sh` fully restores your stock `libfprint`.

```bash
git clone https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux.git
cd chipsailing-cs9711-fingerprint-linux
chmod +x install.sh setup-gui.sh
./install.sh
```

The installer will:

1. Detect your Linux distro and package manager
2. Install all build dependencies
3. Clone the [archeYR/libfprint-CS9711](https://github.com/archeYR/libfprint-CS9711) community driver
4. Apply the **1500ms retry delay patch** (see below)
5. Build and install the patched `libfprint`
6. Configure PAM for fingerprint auth
7. Verify the scanner is detected

Then enroll your fingerprint:

```bash
fprintd-enroll          # 15 touches required
fprintd-verify -f any   # test it
```

## Complete Setup (Driver + GUI)

For the full experience — driver install, enrollment, and graphical manager:

```bash
git clone https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux.git
cd chipsailing-cs9711-fingerprint-linux
chmod +x install.sh setup-gui.sh

# Step 1: Install driver (builds from source, configures PAM)
./install.sh

# Step 2: Enroll your fingerprint (15 touches)
fprintd-enroll
fprintd-verify -f any

# Step 3: Install GUI manager (adds desktop shortcut)
./setup-gui.sh

# Step 4: Launch — or search "CS9711" in your app menu
python3 cs9711-manager.py
```

After setup, you can manage everything from the GUI — enrollment, retry delay, PAM settings, and driver maintenance.

## Install via .deb Package (Ubuntu / Debian / Mint / Pop!_OS)

> ⚠️ **Do not use the `.deb` from v2.2.4 or earlier.** It places fingerprint too early in the login files, so a successful touch can skip the disabled-login and root checks. Installing the 2.3.3 `.deb` or later moves the line to the right place.

Pre-built `.deb` packages are available in [Releases](https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux/releases). They are built for Ubuntu 24.04, 26.04 and 26.10, and Debian 13. Pick the one for your release: each is built against that release's OpenCV and will not install on another. Linux Mint 22 uses the Ubuntu 24.04 package.

Or build your own:

```bash
# Install build dependencies first
sudo apt install -y git dpkg-dev meson ninja-build libfprint-2-dev libglib2.0-dev \
  libgusb-dev libpixman-1-dev libcairo2-dev libssl-dev libopencv-dev \
  doctest-dev gobject-introspection libgirepository1.0-dev fprintd libpam-fprintd

# Build the .deb
chmod +x packaging/deb/build-deb.sh
./packaging/deb/build-deb.sh

# Install it
sudo apt install ./cs9711-fingerprint_*_amd64.deb
```

Remove: `sudo apt remove cs9711-fingerprint`

## Install via RPM (Fedora / RHEL / openSUSE)

Pre-built `.rpm` packages for Fedora 44 and 45 and openSUSE Tumbleweed are in [Releases](https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux/releases) too. To build your own:

```bash
# Build the RPM
chmod +x packaging/rpm/build-rpm.sh
./packaging/rpm/build-rpm.sh

# Install (Fedora/RHEL)
sudo dnf install ~/rpmbuild/RPMS/x86_64/cs9711-fingerprint-*.rpm

# Install (openSUSE)
sudo zypper install ~/rpmbuild/RPMS/x86_64/cs9711-fingerprint-*.rpm
```

## Install via PKGBUILD (Arch / Manjaro / EndeavourOS)

```bash
cd packaging/arch
makepkg -si
```

Or use the helper script:

```bash
chmod +x packaging/arch/build-arch.sh
./packaging/arch/build-arch.sh
```

## After System Updates

When your package manager updates `libfprint`, it may overwrite the patched library. Just run:

```bash
./reinstall.sh
```

This rebuilds from the existing local source — no re-download needed.

An update guard installed by `install.sh` watches for this automatically on apt, dnf and pacman systems and restores the patched library from a root-owned cache after each transaction.

### OpenCV major upgrades (e.g. CachyOS 4.13 → 5.0)

The driver links against your distro's OpenCV. When a distro moves to a new OpenCV **major** version, the old libraries disappear and the driver can no longer load — `fprintd` reports no device while `lsusb` still shows the scanner. A cache restore cannot fix that (the cached copy was built against the same vanished libraries), so since v2.1.0:

- the guard detects the unloadable state, logs which libraries vanished, and the GUI's Driver status row names them and points at **Maintenance → Rebuild Driver**;
- the pacman/dnf hooks also fire on `opencv` transactions;
- the build resolves OpenCV as `opencv4` → `opencv5` → `opencv` → CMake's `OpenCV`, so the rebuild links against whatever your distro now ships.

One `./reinstall.sh` (or the GUI Rebuild button) after the OpenCV upgrade puts everything back.

## The 1500ms Retry Delay Patch

The upstream driver uses a 250ms delay between scan retries. This is too fast — the scanner burns through all retry attempts before you can reposition your finger.

This project patches `CS9711_DEFAULT_RESET_SLEEP` from `250` to `1500` (milliseconds), giving you a comfortable pause between scans.

The patch is in `patches/cs9711-retry-delay-1500ms.patch`.

## Scan Cancellation Fix (from upstream testing)

`patches/cs9711-scan-cancel-cleanup.patch` is upstream commit [`256ad3d`](https://github.com/archeYR/libfprint-CS9711/commit/256ad3d70d13e4d6949f09e5018602b352d8f82f) ("Fix CS9711 scan cancellation cleanup"), which so far exists only on the driver's `cs9711-rebase-testing` branch. Cancelling a scan used to surface as a read failure; with the fix the scan state machine completes cleanly, deactivation waits for a running scan, and the post-scan command is only sent when a scan actually started. Every build path (`install.sh`, `reinstall.sh`, the .deb, Arch and RPM packages) applies it on top of the default `cs9711-rebase` branch, after the retry-delay patch, via `helpers/scan-cancel-patch.sh`. It is non-fatal — if a future upstream change stops it applying, the build continues without it and prints a warning — and it becomes a no-op automatically once upstream merges the fix into `cs9711-rebase`.

## PAM Configuration

Since v2.0.2, fingerprint is wired **per service**, not globally: each auth location (login screen, lock screen, `sudo`, polkit) gets the `pam_fprintd` line in its **own** PAM service file, tagged `# cs9711-managed`, and the GUI's four switches control them independently. Nothing is ever written to the shared `common-auth`/`system-auth` stack — which also means the tool works the same on **Arch/CachyOS**, where `/etc/pam.d/common-auth` does not exist at all (v2.1.0 fixed “Apply PAM Settings” accordingly, issue #1).

For shared password/fingerprint services, the line is only ever added as `sufficient`, with the full vendor stack preserved — **password authentication can never be locked out**, and every change is reversible (toggling off removes only the managed line/override).

**GNOME on Ubuntu/Debian:** the login and lock screens share one PAM service, so
the GUI switches them through GNOME's own fingerprint setting instead. **Login
screen** applies to all users, from the next time the login screen starts;
**Lock screen** applies to the current user only.

GNOME 51 and later no longer offer fingerprint on the login screen, only on the
lock screen. There, the **Login screen** switch is off by default and adds
fingerprint to `/etc/pam.d/gdm-password` for login only. The login screen then
asks for the fingerprint first, so a typed password waits until that times out
(at most 5 seconds). A fingerprint login does not unlock the GNOME keyring.

**Cinnamon 6.8 and later (Linux Mint 27):** the lock screen is part of Cinnamon
and uses `/etc/pam.d/cinnamon` instead of `cinnamon-screensaver`. It asks for the
fingerprint first and shows the password field only when that times out, so the
timeout for this service is at most 10 seconds, whatever you set in the GUI.

**Password login takes 30 seconds?** This is not a driver fault. On login screens
that ask for the fingerprint first (such as SDDM on KDE), a typed password waits
until the fingerprint step times out. Lower the timeout in the GUI, for example to
5 seconds, and click **Apply PAM Settings** (#12).

**Omarchy Shell:** the installer and GUI's **Lock screen** switch configure
`/etc/pam.d/omarchy-lock-fingerprint` when Omarchy Shell is installed or its
password PAM service exists. This dedicated service uses `required pam_fprintd.so`
and `account include system-local-login`; the separate password service is preserved.
Disabling the switch removes the managed fingerprint service entirely. Attempts and
timeout are applied to this service too. Existing unmarked settings are preserved by the installer. The GUI can adopt
the standard Omarchy fingerprint-only stack, saving the original as
`omarchy-lock-fingerprint.cs9711-backup` before the first change. Custom PAM
stacks are preserved and rejected by the toggle.
This integration targets Omarchy Shell, not older Omarchy releases using Hyprlock.

Defaults:
- **max-tries=7** — 7 fingerprint attempts before falling back to password (default is 1)
- **timeout=30** — 30-second window for all attempts (default is 10)

“Apply PAM Settings” in the GUI re-stamps these options onto every location that is currently enabled.

## openSUSE: Fingerprint for sudo and Admin Prompts

openSUSE Tumbleweed sets `Defaults targetpw`, so `sudo` and admin pop-ups ask for **root's** password and check **root's** fingerprints. Your own fingerprint is never tried there, although login and lock screen work. The installer offers to fix this, or run it yourself:

```bash
./helpers/opensuse-sudo.sh           # enable, then log out and back in
./helpers/opensuse-sudo.sh --check   # show the current state
./helpers/opensuse-sudo.sh --undo    # go back to the openSUSE default
```

(Tested on Tumbleweed; not yet on Leap.) It installs openSUSE's own `sudo-policy-wheel-auth-self` package and adds you to the `wheel` group. **This changes who can become root:** your own password or fingerprint is then enough, as on Ubuntu or Fedora, and `sudo` no longer accepts root's password from you.

## What It Enables

- Lock screen unlock via fingerprint
- `sudo` authentication (fingerprint prompt before password)
- Login screen fingerprint auth
- All via `libpam-fprintd`

## GUI Manager

A GTK4 graphical manager is included for easy configuration:

![CS9711 Fingerprint Manager in dark mode, showing the scanner status, finger grid, authentication switches and maintenance options](screenshot.png)

```bash
./setup-gui.sh       # Install GUI dependencies + desktop shortcut
python3 cs9711-manager.py   # Launch
```

Or search **"CS9711"** or **"Fingerprint Manager"** in your app launcher after setup.

The GUI lets you:
- See at a glance whether fingerprint is working — scanner, driver and enrolled fingers in one status card
- See all ten fingers at once, with enrolled ones highlighted in green
- Click a finger to add it, or to delete just that one and keep the others
- Watch the fingerprint image fill in from grey to green as you enroll, one step per accepted touch
- Test your fingerprints against every enrolled finger
- Adjust retry delay (250ms–3000ms slider)
- Set PAM max attempts and timeout
- Turn fingerprint on or off independently for login, lock screen, `sudo` and polkit
- Check for updates, and rebuild or uninstall the driver
- Configure GNOME Keyring auto-unlock
- View, copy or clear the activity log for troubleshooting

**Adaptive layout (since v2.2.0).** The window lays out as two columns when there is room — workflow on the left, configuration and upkeep on the right — and collapses to a single vertical column below 880sp. That means it fits a wide desktop window on KDE Plasma, GNOME or Cinnamon, and equally a half-tiled or narrow/mobile-style window, without the endless scrolling of earlier versions. Styling uses no hardcoded colours, so it follows your theme in both light and dark.

If a system update strands the driver, the GUI says so directly — a banner across the top names the missing libraries and offers the rebuild, rather than leaving you to guess at a USB fault.

## Optional: Auto-Unlock GNOME Keyring

By default, GNOME Keyring requires your password to unlock (fingerprint login skips it). To set an empty keyring password so it auto-unlocks:

```bash
python3 helpers/set-empty-keyring-password.py
```

## Optional: Auto-Unlock KDE Wallet

KWallet has the same problem in reverse: it is opened by a PAM module that captures your login *password*, so a fingerprint login short-circuits past it and the wallet — and everything that depends on it, such as browser saved passwords — stays locked.

[autokdewallet](https://github.com/Himalian/autokdewallet) by @Himalian unlocks the wallet at login, fingerprint included, using a wallet password encrypted with `systemd-creds` (backed by the TPM where available). It was recommended by @popy2k14 from a working Fedora 44 KDE setup in [#1](https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux/issues/1). Follow the install steps in its README.

- **Needs:** KDE Frameworks 6.29 or newer, systemd 256 or newer, and a password-protected `kdewallet` using Blowfish (GPG wallets are not supported).
- **Installed it before 2026-11-09?** KDE Frameworks 6.29 removed the `pamOpen` call that older versions used, so they no longer unlock the wallet. Reinstall from its current README; the file layout has changed too. @popy2k14 contributed the fix ([PR](https://github.com/Himalian/autokdewallet/pull/1), [#5](https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux/issues/5)).
- **Switching to password login?** If PAM unlocks the wallet at password login, disable the autokdewallet service first. Otherwise both try to start the wallet daemon.

## File Structure

```
.
├── install.sh                   # Universal installer (auto-detects distro)
├── reinstall.sh                 # Quick rebuild (after system updates)
├── uninstall.sh                 # Remove driver, restore stock libfprint
├── cs9711-manager.py            # GTK4 GUI manager
├── setup-gui.sh                 # GUI dependency installer + desktop shortcut
├── cs9711-manager.desktop       # Desktop entry template
├── screenshot.png               # GUI screenshot used in this README
├── assets/
│   └── cs9711-manager.svg       # App icon
├── patches/
│   ├── cs9711-retry-delay-1500ms.patch
│   └── cs9711-scan-cancel-cleanup.patch   # upstream 256ad3d (testing branch)
├── helpers/
│   ├── cs9711-update-guard      # Restores the driver after system updates
│   ├── install-guard.sh         # Installs the update guard and package-manager hooks
│   ├── link-path.sh             # Library path setup shared by the install scripts
│   ├── opencv-flex.sh           # Lets the build use whichever OpenCV the distro ships
│   ├── scan-cancel-patch.sh     # Applies the scan-cancellation patch (all build paths)
│   ├── opensuse-sudo.sh         # openSUSE: fingerprint for sudo (opt-in)
│   └── set-empty-keyring-password.py
├── packaging/
│   ├── deb/
│   │   └── build-deb.sh        # Build .deb package
│   ├── rpm/
│   │   ├── build-rpm.sh        # Build RPM package
│   │   └── cs9711-fingerprint.spec
│   └── arch/
│       ├── build-arch.sh       # Build Arch package
│       └── PKGBUILD
├── scripts/
│   ├── build-in-container.sh    # Build the driver inside one distro container
│   └── distro-build-matrix.sh   # Run that build across the supported distros
├── .github/workflows/
│   └── packages.yml             # Builds the release packages (started by hand)
├── COMPAT-CHECKLIST.md          # Distro compatibility notes
├── VERSION                      # Current version number
├── CHANGELOG.md                 # Version history and release notes
├── LICENSE
└── README.md
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `No devices available` | Check USB connection. Run `sudo ldconfig`. Run `lsusb \| grep 2541`. |
| Scanner in `lsusb` but not in `fprintd` after a distro OpenCV upgrade | The driver can no longer load (`ldd` on the patched `libfprint-2.so.2` shows `not found` OpenCV libs). Run `./reinstall.sh` — v2.1.0+ relinks against the new OpenCV. The GUI shows this state as *BROKEN — missing libopencv_…* |
| `verify-no-match` | Old enrollment data. Run `fprintd-delete $(whoami) && fprintd-enroll`. |
| System update broke it | Run `./reinstall.sh`, or reinstall the .rpm package. |
| Scanner not detected | If plugged into a keyboard's USB port, the keyboard **must be connected via USB cable** (not Bluetooth/wireless). See USB Connection Requirement above. |
| Burns through retries | Check patch: `grep CS9711_DEFAULT_RESET_SLEEP` in `cs9711.c` should show `1500`. |
| Unsupported distro | Install dependencies manually (see source), then run `install.sh`. |

## Useful Commands

```bash
fprintd-enroll                        # Enroll default finger (right index)
fprintd-enroll -f left-index-finger   # Enroll specific finger
fprintd-list $(whoami)                # List enrolled fingers
fprintd-verify -f any                 # Test against all enrolled fingers
fprintd-delete $(whoami)              # Delete all enrolled fingerprints
lsusb | grep 2541                     # Check if scanner is connected
```

Without `-f any`, `fprintd-verify` checks only the first finger it lists. Login checks all enrolled fingers.

## Credits

- **Community driver:** [archeYR/libfprint-CS9711](https://github.com/archeYR/libfprint-CS9711) (maintained fork, originally by [ddlsmurf](https://github.com/ddlsmurf))
- **Installer and GUI, retry delay patch & Linux integration:** Mahmud Farooque ([mmhfarooque](https://github.com/mmhfarooque))
- **Contributor (GUI, PAM and packaging work since 2.2.6):** Gavin Graham ([gavindi](https://github.com/gavindi))
- **Finger grid design:** based on [fingwit](https://github.com/xapp-project/fingwit)

> **Installer vs driver:** this repo is the *installer / setup* layer. The driver and its fingerprint **matching** (e.g. `verify-no-match`) live upstream in [archeYR/libfprint-CS9711](https://github.com/archeYR/libfprint-CS9711) — report matching/driver issues there. After installing, **re-enroll** for a clean template: `fprintd-delete $(whoami) && fprintd-enroll`.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for full version history and release notes.

## License

The libfprint driver is licensed under LGPL-2.1 (same as upstream libfprint). The installer scripts in this repo are MIT licensed.
