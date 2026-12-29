# Changelog

All notable changes to the CS9711 Fingerprint Manager are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [2.3.3] - 2026-12-29

**The Lock screen switch works on Linux Mint 27 and other systems with Cinnamon 6.8 or later.**

### Fixed
- **Fingerprint unlock can be turned on for Cinnamon's new lock screen** (reported by @Albion2402, issue #16). Since 6.8 the lock screen is part of Cinnamon and uses the PAM service `cinnamon`, which the GUI, `install.sh` and the `.deb` did not know, so the switch went straight back to Off.
- On that lock screen the fingerprint timeout is at most 10 seconds, whatever is set in the GUI, because the password field only appears once it runs out.
- Fingerprint-only KDE logins left without a credential check by the old off switch are now repaired; the repair skipped `kde-fingerprint` because its session section also names `pam_deny`.

## [2.3.0] - 2026-12-29

**openSUSE `sudo`, Omarchy Shell, and three community fixes.** Install-tested in clean VMs of openSUSE Tumbleweed, Fedora 45, Ubuntu 26.04 and Arch (without a scanner attached).


### Added
- **openSUSE: fingerprint for `sudo` and admin prompts.** openSUSE authenticates root there (`Defaults targetpw`), so the user's fingerprint was never tried. New opt-in `helpers/opensuse-sudo.sh` (with `--check` and `--undo`) sets up the distro's `sudo-policy-wheel-auth-self`, and `install.sh` offers it.
- Omarchy Shell lock-screen support, by @kazuhidet (#13).

### Fixed
- `install.sh` / `reinstall.sh` no longer stop silently before installing the update guard when `/usr/local` contains an unreadable directory, by @popy2k14 (#4, issue #3).
- The Arch package replaces the stock `libfprint` instead of conflicting with it, by @thankarezos (#10), and builds on a clean system (`glib2-devel` was missing from `makedepends`).

### Known issue
- **The `.deb` places fingerprint too early in the login files on Debian/Ubuntu** (reported and fixed by @gavindi in their fork). A successful touch can skip the disabled-login (`pam_nologin`) and root checks of the display manager. This release therefore shipped without packages. Fixed in 2.3.3.

> Versions 2.2.6 to 2.3.2 dated 2026-11-02 to 2026-12-23 below were released on [@gavindi's fork](https://github.com/gavindi/chipsailing-cs9711-fingerprint-linux) and reach this repository with 2.3.3. The fork's 2.3.0 is a different release from the 2.3.0 above.

## [2.3.2] - 2026-12-23

**Packages are built when you ask for them, for the version you pick.**

### Changed
- **Pushing a tag no longer starts a package build.** Start one from GitHub: Actions > Packages > Run workflow, then pick the version under "Use workflow from" > Tags. This works for 2.3.2 and later.

### Fixed
- `build-rpm.sh` always builds in `~/rpmbuild`, where it puts the sources, instead of relying on the distro's default folder.

## [2.3.1] - 2026-12-23

**The fingerprint image fills in as you enroll, and `.deb` and `.rpm` packages are built automatically.**

### Added
- **GitHub builds the packages for each version tag**: `.deb` for Ubuntu 24.04, 26.04 and 26.10 and Debian 13, `.rpm` for Fedora 44 and 45 and openSUSE Tumbleweed. Each one is test-installed, then attached to a draft release. A tag that does not match `VERSION`, the RPM spec and the PKGBUILD is refused.

### Changed
- **The fingerprint image shows enrollment progress.** Its lines turn from grey to green with each accepted touch, and go back to grey if enrollment is cancelled or fails. An enrolled finger opens fully green.
- The finger tiles use the same drawing, based on the app icon, instead of the desktop theme's fingerprint icon.

### Fixed
- **The `.deb` declares the libraries the driver needs, including OpenCV.** Before, it could be installed on a system without the right OpenCV version, where the driver does not load.

## [2.3.0 (fork)] - 2026-12-23

**Choose fingers from a grid that shows which ones are enrolled, and delete them one at a time.**

### Added
- **Delete a single fingerprint.** Click an enrolled finger, then **Delete This Fingerprint**. The others are kept. Before, the GUI could only delete all of them.

### Changed
- **All ten fingers are shown as tiles, with enrolled ones highlighted in green.** Click a finger to add or delete it. This replaces the text list of enrolled fingers and the separate "Finger to enroll" dropdown. The design follows [fingwit](https://github.com/xapp-project/fingwit).
- To redo an enrolled finger, delete it and add it again.
- **The credit footer is gone from the main window.** The About window credits Mahmud Farooque as the author and Gavin Graham as a contributor, and links to the project website and issues.

### Fixed
- **Re-enrolling a finger no longer deletes all the others.** The GUI ran `fprintd-delete <user> <finger>` first, but that tool takes a list of usernames, so it deleted every fingerprint of the user.
- **The window grows when a progress bar, notice or banner appears**, instead of showing a scroll bar.
- The About window shows the app icon instead of a "missing icon" symbol.
- Enrolling a fingerprint that is already saved now says so, and cancelling is reported as "Cancelled". Both used to show "Enrollment failed".

## [2.2.13] - 2026-12-23

**The update guard installs on systems without `/usr/local/bin`, and the README's KDE Wallet advice is correct for KDE Frameworks 6.29 and newer.**

### Changed
- **The KDE Wallet section of the README is up to date** (reported by @popy2k14, issue #5). KDE Frameworks 6.29 removed the `pamOpen` call that autokdewallet relied on, so copies installed before 2026-11-09 no longer unlock the wallet there. @popy2k14's fix is now part of autokdewallet, and the README says who needs to reinstall, what the current version requires, and when to turn its service off. It also no longer says the wallet password is always secured by the TPM: that depends on the machine.

### Fixed
- **The update guard installs when `/usr/local/bin` does not exist** (reported by @pdapalma, issue #14), as on a fresh Kubuntu 26.04. `install.sh` and `reinstall.sh` now create the folder. Before 2.2.11 the missing folder stopped `install.sh` at step 7b; 2.2.11 and 2.2.12 finished with a warning, but without the guard or its package-manager hook. If you saw that warning, run `./reinstall.sh` to add them.

## [2.2.12] - 2026-12-23

**Test Verify checks every enrolled finger, not just one.**

### Fixed
- **Test Verify accepts any enrolled finger** (reported by @mqatgit, issue #11). The GUI ran `fprintd-verify` without naming a finger, and that tool then checks only the first one it lists, so every other finger showed "No match". It now asks for any enrolled finger, the same request `pam_fprintd` makes at login.
- **The check offered after enrolling tests the finger you just enrolled.** It had the same problem, and could report a failure for a finger that had enrolled correctly. The prompt now names the finger to touch.
- The install messages and README suggest `fprintd-verify -f any` for the same reason.

## [2.2.11] - 2026-12-23

**The update guard is installed even if a later install step fails, and the install scripts no longer stop silently.**

### Changed
- **The update guard is installed right after the driver, before anything else that can fail** (suggested by @popy2k14, issue #3). 2.2.6 fixed the specific lookup that aborted `install.sh` / `reinstall.sh`, but the guard and package-manager hook still came near the end, so any other failure, such as `fprintd` not restarting, left a working driver without protection from system updates. A guard that cannot be installed is now a warning and no longer stops the remaining steps.

### Fixed
- **The version number is correct again.** The 2.2.10 tag still carried 2.2.9 in `VERSION`, the PKGBUILD and the RPM spec, so the GUI and any packages built from it report 2.2.9.
- **`install.sh` and `reinstall.sh` no longer stop without saying so.** If either ends early, it now prints the exit code and, where known, the line, and that later steps were skipped.
- **`install.sh` no longer aborts silently when updating an existing driver checkout whose `origin/HEAD` is not set.** Same `pipefail` trap as issue #3: the script ended before reaching its own fallback. Recent git versions set `origin/HEAD` on fetch and were not affected.

## [2.2.10] - 2026-12-23

**Fingerprint login is back on GNOME 51 for Ubuntu and Debian, as an opt-in switch.**

### Fixed
- **Fingerprint login is available again on GNOME 51 (Ubuntu/Debian).** 2.2.7 removed the `pam_fprintd` line from `gdm-password` on the grounds that GDM runs `gdm-fingerprint` alongside it. That holds for the lock screen, and for login up to GNOME 50, but GNOME Shell 51 no longer offers fingerprint at login, so that line was the only thing providing it. On GNOME 51+ the GUI's **Login screen** switch now adds fingerprint to `gdm-password` for login only: unlocking skips it, so typed passwords on the lock screen are not delayed. At login the fingerprint is asked for first, and a typed password waits until that times out, now at most 5 seconds instead of 30. It is opt-in: turn the switch on to get fingerprint login back. The switch also showed "On" there when it had no effect.

## [2.2.9] - 2026-12-23

**The app icon is no longer blank in the GNOME launcher.**

### Fixed
- **The app icon shows on GNOME again** (reported by @dishanagalawatta, issue #15). `assets/cs9711-manager.svg` began with an XML declaration and a long comment, which put `<svg` at byte 380. GdkPixbuf, which GNOME Shell uses for launcher icons, detects SVG by content and only looks near the start of the file, so it took the icon for generic XML and refused to load it. `<svg` is now the first thing in the file; the artwork is unchanged.

## [2.2.8] - 2026-12-23

**Two login security fixes — the .deb could let a fingerprint match skip the disabled-login and root checks, and the GUI's off switch could leave a stack needing no credential — plus working Login and Lock screen switches on Ubuntu GNOME.**

### Fixed
- **Security: the .deb no longer places fingerprint above the login pre-checks on Debian/Ubuntu.** Its postinst did not recognise the `@include common-auth` form and fell back to the top of the file, so in display-manager stacks a successful touch skipped `pam_nologin` and the `user != root` check. It also missed the `pam_fprintd` line that `/etc/pam.d/gdm-fingerprint` already ships, and added a second one there. The postinst now uses `install.sh`'s detection and insertion point. Installing this version also repairs earlier installs: the extra `gdm-fingerprint` line is removed, and misplaced lines in other services are moved, keeping their max-tries/timeout.
- **Security: turning a fingerprint switch off can no longer leave a login stack that needs no credential.** On distros that ship a fingerprint-only service in `/usr/lib/pam.d` with `auth required pam_fprintd.so`, the GUI's off switch deleted that line, and the remaining stack could succeed without a fingerprint or password. The line is now replaced with `pam_deny`. Overrides written by earlier versions are repaired the next time any switch or "Apply PAM Settings" is used.
- **The GUI's Login screen and Lock screen switches now work on Ubuntu/Debian GNOME.** Switching either one off did nothing, because both share `/etc/pam.d/gdm-fingerprint` and there is no vendor copy to override. They now use GNOME's own `enable-fingerprint-authentication` setting and are independent: Login screen sets it in `/etc/gdm3/greeter.dconf-defaults` for all users and applies from the next time the login screen starts; Lock screen sets it for the current user only and needs no password.

## [2.2.7] - 2026-12-23

**Typed passwords log in immediately again on GNOME machines upgraded from older versions.**

### Fixed
- **Password login on GNOME no longer waits for the fingerprint timeout on upgraded installs.** 2.2.6 stopped writing a `pam_fprintd` line to `/etc/pam.d/gdm-password` but left an existing one in place, so a typed password was still held for up to 30 seconds. `install.sh`, `reinstall.sh` (and so the GUI's Rebuild), the .deb postinst and the GUI's fingerprint switches now remove it. Only the line tagged `# cs9711-managed` is deleted, and only when `gdm-fingerprint` exists; fingerprint login continues through that service.

## [2.2.6] - 2026-11-02

**Community PRs — Omarchy Shell lock-screen support, a package that actually replaces libfprint on Arch, and the silent abort that could skip the update guard — plus GNOME lock-screen and window-sizing fixes.**

### Added
- `patches/cs9711-scan-cancel-cleanup.patch` — upstream driver commit `256ad3d` ("Fix CS9711 scan cancellation cleanup", 2026-09-20), which is so far only on archeYR's `cs9711-rebase-testing` branch. A cancelled scan now completes the scan state machine instead of failing it as a read error, deactivation waits for an in-flight scan, and the post-scan command is sent only if a scan started. `install.sh`, `reinstall.sh` (and so the GUI's Rebuild), `build-deb.sh`, the PKGBUILD and the RPM spec all apply it after the retry-delay patch; `scripts/build-in-container.sh` applies it too and fails if it no longer applies, so the distro build matrix catches drift. Shared logic is in `helpers/scan-cancel-patch.sh` (PKGBUILD and spec carry inline copies). Idempotent and non-fatal: `cs9711_scan_error_action` is the done-marker, so reruns and an upstream merge are no-ops, and a patch that stops applying is warned about rather than aborting the install.
- **Omarchy Shell lock-screen support** (@kazuhidet, PR #13). The installer and the GUI's **Lock screen** switch now manage a dedicated `/etc/pam.d/omarchy-lock-fingerprint` stack (`auth required pam_fprintd.so`, `account include system-local-login`), because Omarchy Shell starts its own fingerprint-only PAM conversation and does not consult the login or hyprlock stacks. It is written only when Omarchy Shell is detected (`omarchy-shell` on `PATH` or `/etc/pam.d/omarchy-lock-password` present), removed entirely when the switch is turned off, and receives the configured max-tries/timeout like every other location. An existing standard Omarchy fingerprint stack is adopted after an `omarchy-lock-fingerprint.cs9711-backup` copy is saved; a custom stack is refused rather than rewritten. Targets Omarchy Shell, not older Hyprlock-based Omarchy releases.
- **The GUI recognises the scanner under its second USB ID** (@kazuhidet, PR #13). `2541:9711` is accepted alongside `2541:0236` in both the sysfs scan and the `lsusb` fallback. The driver already listed both IDs; the manager did not, so a supported reader was reported as not connected.

### Changed
- **The window opens at its measured content size.** The hardcoded `1120×720` default is gone — and it was already slightly too small for the real content. The window now takes its natural size from the live theme, font and icon metrics, capped at 85% of the monitor work area, with the existing 440×600 manual floor and scrolling as the fallback. (UI-Dimensions branch)

### Fixed
- **The GNOME Lock screen switch no longer writes to `gdm-password`.** The GUI's service table was missing `gdm-fingerprint`, so on stock Ubuntu/GNOME the switch injected a `sufficient` line above `@include common-auth` in `gdm-password`. GNOME runs `gdm-password` and `gdm-fingerprint` in parallel, so that copy could never claim the reader and every password unlock blocked for the full 30-second timeout; the `sufficient` hit also skipped `pam_gnome_keyring`'s password capture. With `gdm-fingerprint` in the list the native short-circuit engages, `gdm-password` is left alone, and the location status reports correctly.
- **The .deb postinst now mirrors `install.sh` for GNOME.** It no longer enables `gdm-password` for either login or lock screen; the lock screen uses `gdm-fingerprint`.
- **`install.sh` / `reinstall.sh` no longer abort silently before installing the update guard** (@popy2k14, PR #4). `find /usr/local -name 'FPrint-2.0.typelib' | head -1` exits 1 if any directory it walks is unreadable — routine when another package owns a root-only directory under `/usr/local` — and `set -e -o pipefail` turned that into a silent exit immediately after "Installed to …". The driver was installed, but the guard, the package-manager hook and the `fprintd` restart were skipped, leaving exactly the "working driver, no hook, PAM by hand" state described in 2.2.5. The lookup is now `find … -print -quit 2>/dev/null || true`, so a best-effort search can never be fatal.
- **The Arch package actually replaces libfprint** (@thankarezos, PR #10, tested on EndeavourOS). `libfprint` was listed in `depends` while the package tried to replace it, so pacman could keep or pull back the stock library. It is gone from `depends`; the package now declares `provides=('libfprint' 'libfprint-2.so=2-64')` and `conflicts=('libfprint' 'libfprint-cs9711-rebase-git')`. OpenCV moved from `makedepends` to `depends` because the built driver links it at runtime, `fprintd` became an optdepend (needed only for enrol/verify), and MIT was dropped from `license` since only the LGPL-2.1-or-later driver is packaged. `makepkg -Cfs` and `namcap` are clean, and `fprintd-verify` returns `verify-match`.

## [2.2.5] - 2026-08-08

**Fedora, measured for the first time on real (virtual) hardware — two silent-failure modes fixed.**

Everything below comes from a pristine Fedora 44 KDE VM with a passed-through CS9711, built to answer the questions @popy2k14's report left open in #1. The driver itself works on Fedora 44 — `fprintd` lists the scanner — but two of our own delivery paths were broken in ways that reported nothing.

### Fixed
- **The RPM was silently inert on stock Fedora.** Stock Fedora 44 ships NO `/usr/local` coverage in the dynamic linker path — `/etc/ld.so.conf` is a bare include line and `ld.so.conf.d/` holds only a pipewire entry (the `local-lib64.conf` seen on a user's box in #1 turned out to be third-party). The rpm installs the driver under `/usr/local/lib64`, so on stock Fedora the linker never resolved it: install clean, nothing works, no error. The rpm's post scriptlet now runs the same resolved-library check as the .deb postinst — if the resolved libfprint is not ours it writes `/etc/ld.so.conf.d/00-cs9711-local.conf`, refreshes the cache and re-verifies. The erase scriptlet removes the drop-in.
- **The installer's device check misread a polkit denial as a missing device.** `fprintd` queries are polkit-gated; a session that is not local-and-active (ssh, some pkexec paths) gets *Not Authorized*, which the step-6 check treated as scanner-not-found — a hard abort AFTER the driver was correctly installed but BEFORE PAM, the update guard and the package-manager hooks were configured. That truncated state matches @popy2k14's machine exactly (working driver, no dnf5 hook, PAM done by hand) and is very likely how it got that way. The check now retries via sudo — root is implicitly authorised — before concluding anything, and the enrolment-staleness checks reuse the same output. Same lesson as v2.2.4's ldconfig bug: never let a check's own failure mode impersonate the failure it checks for.
- **The PAM step died silently on Fedora — and its own safety net was unreachable.** The per-service PAM script ends with a cleanup loop whose last test legitimately fails on distros without `common-auth` (Fedora, Arch), making the script's exit status nonzero even on success; under `set -e` that killed `install.sh` mid-step-7 before the `rc` capture that was *designed* to downgrade PAM issues to a warning could ever run. The capture is now `set -e`-safe and the inner script exits 0 explicitly.
- **`plasmalogin` (the Plasma 6.7+ login manager that replaced sddm, shipped on Fedora 44 KDE) is now configured for fingerprint login.** It was missing from the service list entirely. The insertion follows the recipe @popy2k14 verified on Fedora 44 in #1 — `pam_unix` first so a typed password authenticates instantly, fingerprint as the fallback — inserted after `pam_selinux_permit`, which must stay first. (`plasmalogin` has no parallel password+fingerprint prompt yet — KDE tracks that upstream.)
- **Native-fingerprint detection now scans `/etc/pam.d` as well as `/usr/lib/pam.d`** — Fedora ships its `kde-fingerprint` service file in `/etc`, so the vendor-only check couldn't see it and the lock-screen location risked a duplicate line.
- **The .deb postrm now actually removes `00-cs9711-local.conf`** on remove/purge — its comment has promised that since 2.2.3 without the code doing it.
- **`build-rpm.sh` now syncs the spec's `Version:` from the VERSION file** before building, the same way `build-arch.sh` syncs `pkgver` — this field has drifted twice before (v2.0.1, v2.1.0) when left to manual edits.

### Fixed — Arch and COSMIC, measured on a real Arch install for the first time
Both of this project's GitHub issues came from Arch/CachyOS users and it had never once run on Arch. An Arch VM with COSMIC 1.5.0 found four more problems.

- **The installer refused to run on Arch with the scanner plugged in.** Detection used `lsusb`, and Arch does not ship `usbutils` in a base install — the scanner was present and listed in sysfs, but with `lsusb` missing the check failed and the installer aborted saying no scanner was found. That check also runs before dependencies are installed, so it could never repair itself. Detection now reads `/sys/bus/usb/devices` directly and keeps `lsusb` only as a fallback; the GUI's scanner check got the same treatment.
- **Fingerprint was inserted above `pam_securetty` and `pam_nologin` on Arch — a security bug.** With no `common-auth` to anchor on, the old code fell back to inserting at line 1, and because the line is `sufficient`, a successful touch short-circuited the stack and skipped those checks: fingerprint login would sail past an `/etc/nologin` lockout. The insertion point is now computed — immediately before the include of the common stack where one exists, otherwise after the last `required`/`requisite` auth line, and only as a last resort at the top. The anchor also recognises Debian and Ubuntu's `@include` form, which the old literal match never caught.
- **COSMIC login was never configured, and the first attempt at fixing it was wrong.** COSMIC authenticates through greetd, which was missing from the login list entirely. But adding `/etc/pam.d/greetd` would have changed nothing: COSMIC ships `/etc/greetd/cosmic-greeter.toml` with `[general] service = "login"`, so user authentication goes through `/etc/pam.d/login`. The installer now reads the greeter's own config to learn the service name, and only when a greetd-family greeter is the active display manager — so a stray `/etc/greetd` cannot cause the console login stack to be edited on a machine that never uses it.
- **The installer now says so when it edits a keyring-bearing stack.** A `sufficient` fingerprint line short-circuits the module that captures the password to unlock the login keyring or wallet, which is how a fingerprint login can make every saved credential look erased. Where a dedicated fingerprint service exists we no longer touch those stacks at all; `plasmalogin` has none yet, so there the trade is now stated out loud with pointers to autokdewallet and the keyring helper.

### Measured on the Arch + COSMIC VM (for the record)
- **The v2.2.2 linker fix is confirmed on real Arch, not just inferred.** Stock Arch's `/etc/ld.so.conf` carries no `/usr/local` entry and `/etc/ld.so.conf.d/` is empty — exactly the silent-failure condition behind issue #2. The installer's fallback wrote its drop-in, after which the linker resolves the patched driver ahead of the distro copy, `ldd` shows the OpenCV libraries, and `fprintd` sees the scanner. `install.sh` completed all eight steps on Arch for the first time.
- **Enrolling a fingerprint through a GUI does not work on COSMIC 1.5.0.** polkit denies `net.reactivated.fprint.device.enroll` immediately and shows no dialog, on a session that is local and active with `cosmic-osd` running. Enrolment from a root shell works. This appears to be a COSMIC integration gap rather than a driver problem, and is being investigated upstream.
- **Fingerprint templates are portable between machines.** A template enrolled under `/var/lib/fprint/<user>/cs9711/` on one system was copied to another and recognised there — useful when reinstalling or moving to a new machine, and previously undocumented.
- **The scanner cannot complete an enrolment through QEMU USB passthrough.** It reports *Device disabled to prevent overheating* and drops off the bus, repeatably after four capture stages, and only a full guest reboot clears the firmware latch. Bare metal is unaffected. Anyone testing this driver in a VM should expect it.

### Measured on the Fedora 44 VM (for the record)
- `install.sh` end-to-end: Fedora dependency names resolve, the fork builds clean, the v2.2.2 linker fallback fires (writes the drop-in) and the driver is the resolved library.
- `fprintd` 1.94.5 + our libfprint fork: scanner listed, no ABI trouble, no SELinux denials under enforcing mode.
- Fedora 44 KDE ships authselect's `with-fingerprint` feature already enabled on the default profile.
- `libdnf5-plugin-actions` is not preinstalled — the update-guard hook depends on the installer pulling it, so a package-only install has no update protection (packages remain driver-only by design; run `install.sh` for the guard, GUI and PAM tooling).

---

## [2.2.4] - 2026-08-05

**The Arch fix now works on the first run — confirmed working on CachyOS with OpenCV 5.**

@josepcarles confirmed v2.2.2 gets a CS9711 scanner working again on CachyOS with `opencv 5.0.0-7.1`, which closes out the original report. But his first `reinstall.sh` run failed, and he only got through by running `sudo ldconfig` by hand and trying again. That was a real bug in my fix.

### Fixed
- **The linker-cache refresh was running without root, so it silently did nothing.** `ldconfig -p` reads the cache and works unprivileged; plain `ldconfig` *rebuilds* it and needs root. The helper called the rebuild without `sudo` and sent the resulting permission error to `/dev/null`, so after writing `/etc/ld.so.conf.d/00-cs9711-local.conf` the cache was never actually rebuilt. The verification then read a **stale** cache, concluded the patched driver still was not being resolved, and aborted — even though the fix was correctly in place. A manual `sudo ldconfig` plus a re-run was the only way past it.
- The helper now separates the two operations explicitly: an unprivileged query for reading, and a root-elevated refresh for rebuilding, with the failure surfaced rather than swallowed.

If you installed v2.2.2 or v2.2.3 and saw the abort message about the system still resolving `/usr/lib/libfprint-2.so.2`, this is why — and `sudo ldconfig` followed by `./reinstall.sh` was the correct workaround. On v2.2.4 the first run should just work.

---

## [2.2.3] - 2026-08-05

**Packaging parity: the .deb ships again, the Arch version stops lying, and both packages carry the install verification.**

Until now every release attached only an x86_64 RPM. The .deb build script existed and worked — it was the original packaging path, written on Ubuntu — but no .deb had been built or attached for any recent release.

### Fixed
- **The .deb can now be built from any distro.** `build-deb.sh` required `dpkg-deb`, so it could only run on a Debian-family machine. A `.deb` is just an `ar` archive of three members in a fixed order, so when `dpkg-deb` is absent the script now assembles it with `ar` and `tar` instead. Same output, no Debian tooling needed — which is what lets it be released from a Fedora/openSUSE/Arch workstation.
- **The Arch `PKGBUILD` version was hardcoded at `1.2.0`** while `VERSION` had moved on for many releases, so pacman compared the wrong version on upgrade. It now tracks `VERSION`, and `build-arch.sh` syncs it before building. (Same class of drift that broke the v2.0.1 RPM.)
- **The .deb was shipping build artifacts** — meson's `libfprint-2.so.2.0.0.p/` object directory and a `.symbols` file both matched the copy glob and ended up inside the package. Now only the real library and its symlinks are packaged.
- **The .deb postinst now verifies the install took effect**, the same check `install.sh` gained in v2.2.2: if the linker does not resolve our patched library it adds the install directory to `/etc/ld.so.conf.d` and re-checks, and warns clearly if it still does not. Debian and Ubuntu normally ship `/usr/local/lib/<triplet>` in the linker path so this passes silently, but a trimmed or derivative image may not — and that silent-failure mode is exactly what issue #2 turned out to be.

### Note on packages
The RPM and .deb contain **the patched driver only** — the library, plus docs and licence. They do not include the GTK4 GUI manager or `install.sh`. For the GUI, the update guard and the PAM management, use the repository route (`git clone` then `./install.sh`), which remains the supported path on every distro.

There is **no AppImage and cannot be one**: the whole job is patching the system's libfprint and editing `/etc/pam.d`, neither of which a sandboxed bundle can do. Package parity targets are deb and rpm.

---

## [2.2.2] - 2026-08-05

**The installer now verifies that it actually took effect — fixes the second half of #2 on Arch/CachyOS.**

Reported by @josepcarles, who retested v2.1.0 on CachyOS with `opencv 5.0.0-7.1`: the build completed with no errors (so the OpenCV work in v2.1.0 did its job), but enrolment still failed with *No devices available* while `lsusb` showed the scanner.

### Fixed
- **The patched library was installed where the linker never looks.** `meson` installs under `/usr/local`, which only shadows the distro's own libfprint when `/usr/local/lib{,64}` is in the dynamic linker's search path. openSUSE lists it first in `/etc/ld.so.conf` and Debian ships it via a drop-in under `/etc/ld.so.conf.d/`; **stock Fedora, Arch and CachyOS do not cover it at all** — glibc's built-in search covers `/usr/lib` and `/lib` only. So on Arch the stock libfprint kept winning, `fprintd` saw no device, and the install looked successful. *(Corrected twice, finally on 2026-08-08: this entry originally claimed openSUSE, Fedora and Debian all list it first in `/etc/ld.so.conf`. A first correction, based on a user's Fedora 44 box in #1, said Fedora covers it via a `local-lib64.conf` drop-in — but a pristine Fedora 44 KDE VM then proved that drop-in was third-party, not the distro: stock Fedora ships NO `/usr/local` coverage whatsoever, and relies on this release's fallback exactly like Arch. The installer never trusts any of this: since v2.2.2 it verifies what the linker actually resolves.)*
  - The installer and the rebuild path now check whether the **resolved** libfprint is actually ours (it carries the `cs9711` marker). If not, they add the real install directory to `/etc/ld.so.conf.d/00-cs9711-local.conf`, refresh the cache and re-verify. Reversible: `uninstall.sh` removes the file.
  - We deliberately do **not** install with `--prefix=/usr`, which would overwrite a distro-owned file that the next package update clobbers anyway.
  - Diagnostic worth knowing: run `ldd` on the resolved libfprint. Our build links OpenCV (the sigfm matcher needs it); a resolved library with **no OpenCV libraries at all** is the distro's, not ours.
- **The update guard was caching the wrong library on Arch.** The restore cache was populated from whatever `ldconfig` resolved — which on Arch was the stock library, recorded against `/usr/lib`. The guard was therefore silently useless there. The cache now comes from meson's real install directory.
- **A failed install no longer reports success.** The post-install check that `fprintd` can see the scanner was a warning; it is now a hard error with the exact diagnostics to paste into a bug report. That warning is how this stayed hidden through a run that finished without errors.

---

## [2.2.1] - 2026-08-05

**Author credit is visible in the app, not hidden behind a dialog.**

### Changed
- v2.2.0 put the developer credit only in the About dialog, which has to be opened before it can be seen. There is now a **footer across the bottom of the window**, under both columns: developer name linking to the GitHub profile, contact email as a mailto link, a link to the source and issue tracker, and the version plus dual-licence line (MIT for this manager, LGPL-2.1-or-later for the patched driver). The About dialog keeps the same details.

---

## [2.2.0] - 2026-08-05

**GUI rebuilt as an adaptive two-column dashboard — no more endless scrolling.**

### Changed
- **The window is no longer one tall column.** Seven stacked groups ran to roughly 1900px, so Maintenance and Diagnostics sat below the fold on most screens. The layout is now two columns: the left carries the workflow (status → enrol → scanner/authentication tuning), the right carries configuration and upkeep (where fingerprint applies → maintenance → diagnostics). Everything fits on screen at once at 1120×720.
- **Adaptive, not merely wide.** An `Adw.Breakpoint` collapses the two columns back into a single vertical column below 880sp, so the app stays correct in a narrow/mobile GNOME context, a half-tiled window, or on a small laptop screen. Verified programmatically: horizontal at 1200sp, vertical at 600sp.
- **Status is a hero card**, not three stacked rows. One headline answers whether fingerprint works right now, with Scanner / Driver / Fingers as colour-coded chips beneath it — ~120px instead of ~200px, and the three facts are only ever read together anyway.
- **Scan Settings and Authentication Settings merged** into a single group. Two headings and two descriptions for four controls that all answer the same question (how hard should it try before giving up).
- **A broken driver is now an `Adw.Banner`** across the top of the window with a Rebuild button, instead of a subtitle buried mid-page.

### Added
- **About dialog** (header bar) with developer credit, contact, GitHub profile, project and issue links, upstream driver link, and the correct dual-licence note — MIT for this manager and installer, LGPL-2.1-or-later for the patched libfprint driver.

### Fixed
- **Icon names are resolved against the running icon theme.** `auth-fingerprint-symbolic` is an Adwaita name that KDE Breeze does not ship, so it rendered as the broken-image glyph — the same portability trap already documented for the `.desktop` file. A fallback chain now picks the first name the theme actually has.
- A bare ampersand in a `PreferencesGroup` title raised a Pango markup error and blanked the heading (those titles are parsed as markup).

### Notes
- Styling uses only alpha-over-currentColor, no hardcoded colours, so it reads correctly under Adwaita, Breeze, Cinnamon and XFCE in both light and dark variants.
- No change to the driver, installer, PAM model or packaging — this release is the GUI only.

---

## [2.1.0] - 2026-08-05

**OpenCV-upgrade resilience + Arch/CachyOS PAM apply — fixes #1 and #2.**

### Fixed
- **A distro OpenCV major upgrade (4 → 5) no longer strands the driver** (issue #2, reported on CachyOS with `opencv 5.0.0-1`). The patched `libfprint` links against specific OpenCV sonames; when the distro removes them, `fprintd` silently loses the device while `lsusb` still shows it — and the old restore-from-cache guard could not help, because the cached copy was built against the same vanished sonames.
  - The sigfm build patch now resolves OpenCV as `opencv4` → `opencv5` → `opencv` (pkg-config), then falls back to **CMake's `OpenCV`** — which works on Arch-family systems even when no `.pc` file is shipped. Trees still carrying the old two-step patch are upgraded in place, so a plain `./reinstall.sh` picks this up.
  - Applied identically in `install.sh`, `reinstall.sh`, the container build, **PKGBUILD**, the **RPM spec** and the **deb build** (the packaged builds previously still hard-required `opencv4`).
- **The update guard now detects an unloadable driver**, not just a replaced one: after every package transaction it `ldd`-checks the active library, restores from cache only when the cached copy itself still loads, and otherwise logs exactly which libraries vanished and flags the state for the GUI. The pacman and dnf hooks additionally **fire on `opencv` transactions**, not just `libfprint`.
- **GUI diagnoses the stranded-driver state** (issue #2's confusing symptom): when `fprintd` reports no device, the Driver status row now runs a loadability check and shows *BROKEN — missing libopencv_… (system OpenCV upgrade?) — use Maintenance → Rebuild Driver* instead of a generic not-installed message.
- **“Apply PAM Settings” now works on Arch/CachyOS** (issue #1). It re-stamps max-tries/timeout onto every location that is currently enabled, through the same per-service files the switches manage — no `common-auth` involved, which Arch does not have. All locations are combined into one `pkexec` call, and with nothing enabled the GUI now says to turn a location switch on instead of silently claiming success.
- Per-service insertion now also anchors on `system-auth` / `system-login` includes (Arch-family), not just `common-auth`.

### Changed
- `reinstall.sh` refreshes the update guard and package-manager hooks on every rebuild, so existing installs receive the new guard without rerunning `install.sh`.
- Guard/hook installation moved to shared `helpers/install-guard.sh` + `helpers/cs9711-update-guard`; the OpenCV meson patch to `helpers/opencv-flex.sh` (PKGBUILD/spec carry an inline copy — they build from the bare fork checkout).

---

## [2.0.2] - 2026-06-23

**Per-location fingerprint control — independent on/off switches.**

### Added
- **"Where to Use Fingerprint" is now four real on/off switches** (Login screen, Lock screen, sudo, polkit) instead of read-only status. Each can be enabled or disabled independently from the GUI.
- Per-service PAM model: fingerprint is wired into each service's **own** PAM file (`sddm`/display-manager, `kde-fingerprint`/lock, `sudo`, `polkit-1`) rather than the shared `common-auth`, so toggling one location no longer affects the others.

### Fixed
- **openSUSE PAM was never configured by the installer** (no `pam-auth-update`/`authselect`, and the old fallback only edited a line if one already existed). `configure_pam()` is rewritten to the per-service model and now works on openSUSE too — **deb + rpm parity**.
- Vendor-dir PAM layout (`/usr/lib/pam.d`) is now detected, so KDE's `kde-fingerprint` lock-screen stack and openSUSE service files are seen correctly.
- "Apply PAM Settings" (max-tries/timeout) now updates the per-service override files instead of `common-auth`.

### Safety
- Every override preserves the full vendor stack and adds `pam_fprintd` only as `sufficient`, so **password authentication can never be locked out**. Changes are reversible (remove the override → revert to vendor).

---

## [2.0.1] - 2026-06-23

**Packaging fix — RPM now builds and is hardware-verified on openSUSE.**

### Fixed
- **RPM spec version drift.** `cs9711-fingerprint.spec` was pinned at `1.2.0` while `VERSION` had moved to `2.0.0`, so `build-rpm.sh` produced a `…-2.0.0.tar.gz` tarball that `%setup` (expecting `…-1.2.0`) could not unpack — the RPM build was broken. Spec version now tracks `VERSION`.
- **openSUSE BuildRequires.** The spec used Fedora-only package names (`ninja-build`, `pixman-devel`, `openssl-devel`). Added an `%if 0%{?suse_version}` branch with the correct openSUSE names (`ninja`, `libpixman-1-0-devel`, `libopenssl-devel`) and added `gcc-c++` (required by the sigfm/OpenCV C++ build).
- **Unpackaged-files build abort.** `meson install` lays down the full libfprint tree (headers, pkgconfig, gir). Since the package only ships the runtime `libfprint-2.so*` that shadows the system library, the build no longer aborts over the unpackaged dev files.

### Verified
- Built and installed as an RPM on **openSUSE Tumbleweed** on real CS9711 hardware (`2541:0236`); enrol + verify confirmed.

---

## [2.0.0] - 2026-05-30

**Milestone release.** Consolidates the v1.9.x line into one headline: the CS9711 installer now builds and sets up correctly on **every current mainstream Linux distro**, repairs itself after system updates, and is hardened against the two real-world hazards an end-user review surfaced. No breaking changes — the major bump marks the leap from "tested on one machine" to "verified across the ecosystem."

### All-distro compatibility — container-verified (2026-05-30)
Build-tested green (deps → meson → compile → `cs9711` driver present in the `.so`) on:
- **Stable / LTS:** Ubuntu 26.04 LTS, Fedora 44, Arch Linux, openSUSE Tumbleweed, Debian 13 (Trixie), Linux Mint 22.
- **Bleeding-edge:** Fedora Rawhide (F45 prerelease), Debian sid, Ubuntu devel ("Resolute Raccoon").
- **Reference platform (real hardware, daily use):** Kubuntu 26.04 / Plasma 6.6.4 — enroll, verify/match, and `sudo`/lock/login all functional.

Real packaging gaps the matrix exposed and fixed (each would have failed a fresh install):
- No C/C++ compiler in the dep lists → added `build-essential` (apt) and `gcc gcc-c++` (dnf/zypper); Arch's `base-devel` already covered it.
- **Arch** split the glib dev tools out → added `glib2-devel` (build failed at `meson setup` without it).
- **openSUSE** package name `pixman-devel` → `libpixman-1-0-devel`.
- **OpenCV:** sigfm hardcoded `opencv4` (`required: true`) → now prefers `opencv4` and falls back to `opencv5` for future distros (control-flow proven; OpenCV 5 ships nowhere yet — even Rawhide is 4.13.0).

### Self-healing update guard — fixes the #1 community complaint
*"A system update overwrote libfprint and broke fingerprint."* A package-manager post-transaction hook now detects when the active libfprint loses the `cs9711` driver and **restores it automatically**:
- Hooks: apt `DPkg::Post-Invoke`, **dnf5 `libdnf5-plugin-actions`** (verified firing on Fedora 44), dnf4 `post-transaction-actions`, pacman `PostTransaction`.
- Restore is from a **root-owned cache** (`/var/lib/cs9711-fingerprint`) via plain file-copy — fast, can't fail to compile, and never executes build files as root.

### Security & footgun hardening (end-user review pass)
- **No build-as-root.** Earlier guards ran `meson` as root from the user's home directory — a local privilege-escalation vector. Replaced with the root-owned-cache restore above.
- **Won't silently break a different reader.** The installer builds a CS9711-only libfprint into `/usr/local` that shadows the system one; on a laptop with a *different* fingerprint reader that would break it. Now **aborts if the CS9711 (`2541:0236`) isn't detected** (override `CS9711_FORCE=1`) + prominent README warning.
- `uninstall.sh` removes the guard / hooks / cache **first**, so reinstalling stock libfprint can't re-trigger the guard.

### Scope note
This project is the **installer / setup / packaging layer**. The driver and its fingerprint *matching* (e.g. `verify-no-match`) are upstream **[archeYR/libfprint-CS9711](https://github.com/archeYR/libfprint-CS9711)** — we default users to that best-maintained fork and prompt a clean re-enroll.

*(Rolls up [1.9.0] + [1.9.1] + [1.9.2]; granular history below.)*

---

## [1.9.2] - 2026-05-30

### Changed — security & robustness (end-user review pass)
- **The update guard no longer compiles as root.** v1.9.0–1.9.1 ran `meson compile && meson install` *as root* from the source tree in the user's home directory — a local privilege-escalation vector (root executing build files from a user-writable path) and a silent-failure risk if the toolchain was missing. The built driver is now snapshotted into a **root-owned cache** (`/var/lib/cs9711-fingerprint`) at install time, and the guard restores it with a **plain file copy** — faster, can't fail to compile, and never executes anything from a user-writable directory. Verified end-to-end in a container (install → cache → simulated update wipe → guard restore).

### Fixed — footgun for users with a *different* fingerprint reader
- **install.sh refuses to silently shadow another reader's driver.** The installer builds a CS9711-only `libfprint` into `/usr/local` that takes precedence over the system one, so running it on a typical laptop (Goodix/Synaptics/ELAN reader) would break that reader. It now **aborts when the CS9711 (`2541:0236`) isn't detected** rather than building blindly — the old non-interactive/GUI path auto-continued. Override with `CS9711_FORCE=1`. README carries a prominent warning.

---

## [1.9.1] - 2026-05-30

### Fixed
- **`uninstall.sh` could un-uninstall itself.** Step 3 reinstalls stock libfprint via the package manager, which fired the new update-guard hook — the guard then saw stock libfprint (no `cs9711`) and rebuilt the patched driver right back. The guard + all package-manager hooks are now removed **first** (new step `[0/4]`), before any package operation.
- **Fedora / dnf5 auto-guard now actually wires up.** v1.9.0 only handled the dnf4 `post-transaction-actions` plugin (absent on Fedora 41+/dnf5), so the #1 complaint — which originated from Fedora users — wasn't auto-fixed there. `install.sh` now detects dnf5, installs `libdnf5-plugin-actions`, and writes `/etc/dnf/libdnf5-plugins/actions.d/cs9711.actions` (`post_transaction:libfprint*:::…`) — verified to fire on a libfprint transaction in a Fedora 44 container. dnf4 path retained as fallback.

### Verified (sanity-check pass)
- Full build matrix re-run **against the released code** — green on Ubuntu 26.04 LTS, Fedora 44, Arch, openSUSE Tumbleweed, Debian 13, Linux Mint 22.
- OpenCV `opencv4`→`opencv5` fallback control flow proven (meson falls through when the first dependency is absent).
- Update-guard detection proven (patched lib with `cs9711` marker → no-op; stock lib → rebuild).

---

## [1.9.0] - 2026-05-30

### Added
- **All-latest-distro compatibility, container-validated.** The driver build-tests green on **Ubuntu 26.04 LTS, Fedora 44, Arch Linux, openSUSE Tumbleweed, Debian 13, and Linux Mint 22** via the new `scripts/distro-build-matrix.sh` (podman). Tracked in `COMPAT-CHECKLIST.md`.
- **Update guard — fixes the #1 community complaint ("a system update broke fingerprint").** `install.sh` deploys `/usr/local/bin/cs9711-update-guard` plus a package-manager post-transaction hook (apt `DPkg::Post-Invoke`, dnf `post-transaction-actions`, pacman `PostTransaction`). After any transaction, if the active `libfprint` no longer carries the `cs9711` driver marker, the guard rebuilds + reinstalls from local source in the background. `uninstall.sh` removes the guard and all hooks.

### Fixed
- **OpenCV 5 build break.** sigfm hardcoded `dependency('opencv4', required: true)`, which fails on distros that have moved to OpenCV 5. `install.sh` and `reinstall.sh` now patch it to prefer `opencv4` and fall back to `opencv5`.
- **Missing build dependencies on minimal / fresh installs** (caught by the container matrix):
  - No explicit C/C++ compiler in the apt/dnf/zypper dep lists — added `build-essential` (apt) and `gcc gcc-c++` (dnf/zypper). Arch's `base-devel` already covered it.
  - **Arch:** missing `glib2-devel` — Arch split the glib dev tools (incl. `glib-mkenums`) into a separate package, so `meson setup` failed.
  - **openSUSE:** wrong package name `pixman-devel` → `libpixman-1-0-devel`.
- **README:** documented the unpowered-USB-hub detection failure (the CS9711 is power-sensitive) and the powered-hub fix.

### Notes
- Container tests validate the **build** path only (deps + meson + compile + cs9711 driver marker present). PAM / desktop-environment behaviour, fingerprint enrollment, and the update-guard's live trigger still need a real machine per distro — tracked in `COMPAT-CHECKLIST.md`.

---

## [1.8.3] - 2026-05-02

### Fixed
- **App icon was blank on every non-GNOME desktop** — the `.desktop` file referenced `Icon=auth-fingerprint-symbolic`, which only ships in the Adwaita icon set. KDE Plasma (Breeze), Cinnamon (Mint-Y), MATE, XFCE, and any user not on Adwaita got the generic blank-page glyph in their app launcher. v1.4.0's claim "Native fingerprint icon — uses auth-fingerprint-symbolic from Adwaita/Yaru" was GNOME-only. Now ships a bundled `assets/cs9711-manager.svg` and the `.desktop` writes `Icon=$SCRIPT_DIR/assets/cs9711-manager.svg` (absolute path) — theme-independent on every freedesktop-compliant DE.
- **GUI auth-locations panel falsely reported "Lock screen: Not configured" / "polkit: Not configured" while fingerprint actually worked** — `get_pam_auth_locations()` did substring-only matching ("common-auth" in content) and never followed `@include` / `include` / `substack` directives, so on Debian/Ubuntu/Mint where `/etc/pam.d/sudo` etc. just say `@include common-auth` (with the actual `pam_fprintd.so` line living in `common-auth`), some contexts were missed. On Kubuntu specifically `/etc/pam.d/polkit-1` and `/etc/pam.d/kscreenlocker` aren't even shipped — those services fall back to PAM defaults — and the old code had no concept of that fallback. Now the function recursively resolves `@include` (Debian/Ubuntu/openSUSE), `include`, and `substack` (Fedora/Arch) directives with cycle detection, lists per-DE PAM files for KDE Plasma / GNOME / Cinnamon / MATE / XFCE / LightDM / LXDM, checks all distro common-auth equivalents (`common-auth`, `system-auth`, `password-auth`, `fingerprint-auth`, `common-auth-pc`), and reports services that have no specific PAM file as enabled when the common stack carries fprintd.

### Tested
- Kubuntu 26.04 LTS / Plasma 6.6.4 — icon renders in app launcher; all four auth contexts (Login, Lock, sudo, polkit) correctly report Enabled.

---

## [1.8.2] - 2026-04-25

### Fixed
- **PAM never enabled on a fresh Debian/Ubuntu install** — `configure_pam()` only edited an existing `pam_fprintd.so` line in `/etc/pam.d/common-auth`, but on a fresh install that line doesn't exist yet (the `libpam-fprintd` profile at `/usr/share/pam-configs/fprintd` ships disabled by default with `Default: no`). The script silently skipped PAM configuration, leaving fingerprint working only for `fprintd-verify` while `sudo`, lock screen, and SDDM never even tried it. The Fedora branch handled this via `authselect enable-feature with-fingerprint`; Ubuntu had no equivalent. Now also runs `pam-auth-update --enable fprintd` and bumps `max-tries=7 timeout=30` directly in the source pam-configs profile so the change survives package upgrades.

### Added
- **Stale-enrollment warning in step 6** — if `fprintd-list` shows an enrolled fingerprint after a fresh driver build, the installer now warns that templates from a previous driver version typically `verify-no-match` against the new build, and prints the exact `fprintd-delete && fprintd-enroll` command to re-enroll cleanly. Doesn't auto-delete (could destroy a working enrollment from the same driver build).

---

## [1.8.1] - 2026-04-12

### Fixed
- **Uninstall left behind folder with root-owned files** — `meson install` runs via sudo, creating root-owned build artifacts in `libfprint-CS9711/builddir/`. The cleanup script's `rm -rf` ran as the normal user and couldn't delete these files, leaving an undeletable folder. Now the pkexec uninstall step removes `builddir/` while it still has root privileges, before the cleanup script runs. CLI `uninstall.sh` also fixed with `sudo rm -rf` on the builddir.

---

## [1.8.0] - 2026-04-12

### Added
- **Self-update from Git** — new "Check for Updates" button in Maintenance section. Shows current version, fetches the latest from GitHub, displays what changed, and offers a one-click update. After updating, the GUI auto-restarts with the new version. No uninstall/reinstall needed — the app runs directly from the git clone.

---

## [1.7.1] - 2026-04-12

### Fixed
- **Delete All always failed after enrollment** — the auto-verify process (`fprintd-verify`, 30s timeout) kept the device claimed, blocking `fprintd-delete`. Now kills any running `fprintd-verify` or `fprintd-enroll` process before attempting delete.
- **Post-enrollment verify confused users** — after 15 touches, the GUI silently started `fprintd-verify` requesting another touch, making users think enrollment wasn't done. Now shows a clear dialog: "Enrollment complete! All 15 touches recorded. Would you like to verify?" with Skip/Verify buttons.

### Removed
- **Full Install button** — running `install.sh` via pkexec failed because the script refuses to run as root. Rebuild Driver covers the use case. Users who need a fresh install should run `./install.sh` from the terminal.

---

## [1.7.0] - 2026-04-12

### Added
- **Comprehensive activity logging** — every user action, system command, and result is logged to `~/.local/share/cs9711-manager/cs9711.log`. Includes GUI events, fprintd operations, pkexec auth, install/uninstall steps, and errors. Log file auto-rotates at 1MB (keeps 3 backups).
- **In-GUI log viewer** — "View Log" button in the Diagnostics section opens a scrollable, read-only text view of the log. Includes a "Copy to clipboard" button for easy bug reporting.
- **Clear Log button** — resets the log for fresh debugging sessions.
- **Install/uninstall script logging** — `install.sh` and `uninstall.sh` also write to the same log file, creating a complete timeline from install through usage to uninstall.

---

## [1.6.2] - 2026-04-12

### Fixed
- **"Delete All" fingerprints failed** — `fprintd-delete` returned "AlreadyInUse" because the scanner device was still claimed from a recent operation (enrollment, verify, or status refresh). The error message was also blank because fprintd puts errors on stdout, not stderr. Now retries up to 3 times with a 1.5s pause between attempts, and shows the actual error message if all retries fail. Delete also runs in a background thread so the UI stays responsive.

---

## [1.6.1] - 2026-04-12

### Fixed
- **Double password prompt on first enrollment** — `fprintd-delete` was called before every enrollment, even the first time when no fingers exist. Both `fprintd-delete` and `fprintd-enroll` trigger polkit authentication, so users saw two back-to-back password dialogs on first use. Now only deletes if the specific finger is already enrolled — single password prompt on first enrollment.

---

## [1.6.0] - 2026-04-12

### Security
- **Shell injection in GUI uninstall** — user/path variables were written directly into temp shell scripts that run as root via pkexec. Now uses `shlex.quote()` to safely escape all values
- **TOCTOU race condition** — uninstall and cleanup scripts used predictable filenames (`/tmp/cs9711-uninstall-now.sh`, `/tmp/cs9711-cleanup.sh`). A local attacker could replace the file between creation and pkexec execution for privilege escalation. Now uses `tempfile.mkstemp()` with randomised names and `0o700` permissions
- **Cleanup script race** — project folder deletion used a fixed 2-second `sleep` delay. Now waits for the GUI process to actually exit (`kill -0` PID check loop) before deleting

### Fixed
- **GUI uninstall was x86_64 and apt-only** — the temp script only removed x86_64 library paths and ran `apt install --reinstall`. On arm64 or Fedora/Arch/openSUSE, the patched driver would remain and stock wouldn't be restored. Now matches the full multi-distro, multi-arch logic from `uninstall.sh`
- **pkexec cancellation ignored** — if the user dismissed the password dialog during uninstall, the GUI continued anyway: removed the desktop shortcut and queued project folder deletion while the driver stayed installed. Now checks the return code and aborts cleanly with "Uninstall cancelled — no changes made"
- **refresh_status() blocked the UI** — called `fprintd-list` and `lsusb` synchronously on the GTK main thread, freezing the window for seconds. Replaced with async `refresh_all()` which runs in a background thread
- **install.sh hung when launched from GUI** — the `read -p "Continue anyway?"` prompt requires a terminal (stdin). When the GUI's "Full Install" button ran install.sh via pkexec, the prompt hung forever. Now detects non-interactive mode (`[ -t 0 ]`) and skips the prompt
- **kill $PPID could kill wrong process** — after install, `kill -9 $PPID` was unconditional. If install.sh was launched from a script, IDE terminal, or the GUI, it would kill the wrong parent. Now checks that the parent is actually a shell (bash/zsh/sh/fish) before killing
- **install.sh and reinstall.sh silently swallowed pipe failures** — used `set -e` but piped to `tail`, masking errors from `apt`/`meson`. Now uses `set -eo pipefail`

### Improved
- **Friendly finger names** — enrolled fingers now display as "Right index finger" instead of fprintd's raw "right-index-finger" format throughout the GUI
- **Uninstall progress bar in correct location** — progress bar is now in the Maintenance section directly below the Uninstall button, not hidden in the Enrollment section

---

## [1.5.1] - 2026-04-12

### Fixed
- **Welcome dialog showed even with fingers enrolled** — was triggered before refresh finished. Now triggers only after refresh confirms no fingers exist
- **Enrollment Status stuck on "Checking..."** — `_apply_refresh` wasn't updating enrollment banner. Now properly shows "Enrolled: N finger(s)" or "Not Enrolled"
- **Re-enrolling same finger failed** — fprintd-enroll fails if finger already enrolled. Now auto-deletes old enrollment for that finger before re-enrolling
- **Enrollment progress text** — shows "Touch the scanner NOW" prominently during enrollment

### Added
- **Uninstall progress bar** — shows step-by-step progress: removing fingerprints → removing driver → cleaning up → removing project files → closing GUI
- Uninstall shows 100% and "closing in 3 seconds" before auto-closing

---

## [1.5.0] - 2026-04-12

### Added
- **First-launch enrollment prompt** — when GUI opens with no enrolled fingers, shows a welcome dialog explaining what's about to happen, which finger will be scanned, and how to change it for left-handers
- **Apply PAM shows "Applying..." spinner** — button disables and shows progress text while running
- **Password requirement note** — "Requires your login password" shown next to Apply PAM button so users aren't surprised by the password prompt after just scanning their finger

### Fixed
- **Multiple instances bug** — clicking the app icon while GUI is open no longer launches a second instance. Uses GApplication single-instance to bring existing window to front
- **Terminal stays in project folder** — script can't cd parent shell, so now shows "Run 'cd ~' or close this terminal" message
- **GUI uninstall failing** — multi-line pkexec string was breaking. Now uses temp script file

---

## [1.4.1] - 2026-04-12

### Changed
- **Uninstall is now full cleanup** — "Uninstall Everything" removes driver, fingerprints, GUI, desktop shortcut, AND the entire project folder. System returns to a state as if it was never installed. GUI auto-closes after uninstall.

---

## [1.4.0] - 2026-04-12

### Added
- **Enrollment status banner** — shows "Enrolled: 1 finger(s) enrolled: right-index-finger" or "Not Enrolled" with guidance to enroll
- **Re-enroll confirmation** — if fingerprints already exist, clicking Enroll shows a dialog: "Fingerprints already enrolled. Add another finger?" instead of silently starting enrollment
- **Auto-verify after enrollment** — after successful 15-touch enrollment, the GUI automatically asks you to touch the scanner to verify the fingerprint works, confirming everything is set up
- **Dynamic button label** — "Enroll" changes to "Add Another Finger" when fingerprints are already enrolled

### Fixed
- **Empty desktop shortcut** — heredoc in install.sh was writing 0-byte .desktop file, making app invisible in launcher. Switched to echo.
- **Native fingerprint icon** — uses `auth-fingerprint-symbolic` from Adwaita/Yaru instead of generic gear icon

---

## [1.3.0] - 2026-04-12

### Changed
- **GUI Manager now installs automatically** — `install.sh` step 8/8 installs GTK4 deps, creates desktop shortcut, no separate `setup-gui.sh` needed
- Install completion message now shows the GUI launch command (`python3 cs9711-manager.py`)
- Install completion message now shows uninstall command (`./uninstall.sh`)

### Fixed
- GUI shortcut was not created during install — users searching "CS9711" in app launcher found nothing
- Completion message had no way to launch GUI or uninstall

### Improved
- `uninstall.sh` now asks whether to also delete the project folder for full cleanup (`y/N` prompt)
- Steps renumbered from 7 to 8 across all install output

---

## [1.2.1] - 2026-04-12

### Fixed
- **CRITICAL:** GUI custom retry delay was silently overwritten back to 1500ms by `reinstall.sh` — now preserves any custom value already set in source
- **CRITICAL:** Keyring helper (`set-empty-keyring-password.py`) crashed when launched from GUI because `getpass` needs a terminal — now opens in a terminal emulator (ptyxis/gnome-terminal/konsole/xterm)
- `$USER` resolved to "root" when scripts ran via pkexec from GUI, causing `fprintd-list` to check root's prints instead of the real user — all scripts now resolve the real user via `SUDO_USER`/`PKEXEC_UID`

---

## [1.2.0] - 2026-04-12

### Fixed
- GLib idle callbacks now return `False` to prevent re-execution (GTK4 pattern compliance)
- `reinstall.sh` validates `cs9711.c` exists before attempting sed patch
- `install.sh` validates package installer function exists before calling it

---

## [1.1.0] - 2026-04-12

### Fixed
- `uninstall.sh` now supports all distros (apt/dnf/pacman/zypper) — previously apt-only
- `uninstall.sh` detects library path by architecture (x86_64/aarch64/armv7l) — previously x86_64-only
- `uninstall.sh` removes GUI desktop shortcut on uninstall
- `.desktop` template no longer has misleading hardcoded `/opt/` path
- `reinstall.sh` shows clearer error when driver source is missing
- `setup-gui.sh` shows fallback instructions for unknown package managers
- Enrollment progress bar no longer shows fprintd debug noise (`ListEnrolledFingers failed`)
- Enrollment now shows retry feedback: bad read, too short, not centered, lift and retry

### Added
- GTK4 + libadwaita GUI manager (`cs9711-manager.py`)
  - Status panel: scanner, driver, enrolled fingers
  - Fingerprint enrollment with live 15-touch progress bar
  - Verify and delete fingerprints
  - Retry delay slider (250ms–3000ms) with rebuild trigger
  - PAM settings: max attempts (1–15), timeout (5–120s)
  - Auth location status: login, lock screen, sudo, polkit
  - Maintenance: rebuild, full install, uninstall, keyring auto-unlock
- `setup-gui.sh` — installs GTK4 deps and creates desktop shortcut
- GUI screenshot in README
- "Complete Setup (Driver + GUI)" section in README
- `install.sh` now mentions GUI setup in completion message

---

## [1.0.0] - 2026-04-12

### Added
- Universal `install.sh` — auto-detects distro (Ubuntu, Debian, Mint, Pop!_OS, Fedora, RHEL, Arch, Manjaro, openSUSE) and installs correct dependencies via apt/dnf/pacman/zypper
- `reinstall.sh` — quick rebuild after system updates overwrite patched library
- `uninstall.sh` — clean removal, restores stock libfprint
- `.deb` package builder (`packaging/deb/build-deb.sh`)
- RPM spec + builder for Fedora/RHEL/openSUSE (`packaging/rpm/`)
- Arch PKGBUILD for Arch/Manjaro/EndeavourOS (`packaging/arch/`)
- 1500ms retry delay patch (`patches/cs9711-retry-delay-1500ms.patch`)
- GNOME Keyring auto-unlock helper (`helpers/set-empty-keyring-password.py`)
- Distro-aware PAM configuration (common-auth vs authselect)
- Architecture-aware library paths (x86_64, aarch64, armv7l)
- Doctest dependency made optional (upstream changed it to required but it lacks pkg-config on Debian)
- Pre-built `.deb` in GitHub Releases (amd64)

### Hardware
- **Chip:** Chipsailing CS9711
- **USB ID:** `2541:0236`
- **Matching:** sigfm algorithm, 15-touch enrollment

### Tested On
- Ubuntu 24.04 LTS (Noble Numbat)
- Ubuntu 26.04 LTS (Resolute Reedbuck)
