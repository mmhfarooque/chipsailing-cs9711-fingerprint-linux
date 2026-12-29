Name:           cs9711-fingerprint
Version:        2.3.3
Release:        1%{?dist}
Summary:        Chipsailing CS9711 USB fingerprint scanner driver for Linux
License:        LGPL-2.1-or-later AND MIT
URL:            https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux
Source0:        %{name}-%{version}.tar.gz

# meson installs the full libfprint tree (headers, pkgconfig, gir); we only
# ship the runtime .so that shadows the system libfprint, so do not abort the
# build over the rest of the installed-but-unpackaged files.
%define _unpackaged_files_terminate_build 0

BuildRequires:  git gcc gcc-c++ meson
BuildRequires:  libfprint-devel glib2-devel libgusb-devel
BuildRequires:  cairo-devel opencv-devel gobject-introspection-devel
# Package names diverge between the RPM families:
%if 0%{?suse_version}
BuildRequires:  ninja libpixman-1-0-devel libopenssl-devel
%else
BuildRequires:  ninja-build pixman-devel openssl-devel
%endif

Requires:       fprintd fprintd-pam

%description
Patched libfprint with support for the Chipsailing CS9711 fingerprint
scanner (USB ID: 2541:0236). Includes a 1500ms retry delay patch for
human-friendly scanning and a GTK4 GUI manager.

Enables fingerprint login, lock screen unlock, and sudo authentication.
Based on the archeYR/libfprint-CS9711 community driver.

%prep
%setup -q
if [ ! -d libfprint-CS9711 ]; then
    git clone https://github.com/archeYR/libfprint-CS9711.git
fi
cd libfprint-CS9711
sed -i 's/#define CS9711_DEFAULT_RESET_SLEEP.*/#define CS9711_DEFAULT_RESET_SLEEP  1500/' \
    libfprint/drivers/cs9711/cs9711.c
# Scan-cancellation fix from upstream's testing branch (256ad3d) — inline copy
# of helpers/scan-cancel-patch.sh; the patch ships in Source0. Non-fatal, and a
# no-op once upstream merges it.
if grep -q 'cs9711_scan_error_action' libfprint/drivers/cs9711/cs9711.c; then
    :
elif git apply --check ../patches/cs9711-scan-cancel-cleanup.patch 2>/dev/null; then
    git apply ../patches/cs9711-scan-cancel-cleanup.patch
else
    echo "WARNING: scan-cancellation fix (upstream 256ad3d) not applied — building without it"
fi
# Make doctest optional (only needed for tests)
sed -i "s/dependency('doctest', required: true)/dependency('doctest', required: false)/" \
    libfprint/sigfm/meson.build
sed -i '/^sigfm_tests/i if doctest.found()' libfprint/sigfm/meson.build
echo "endif" >> libfprint/sigfm/meson.build
# OpenCV version-resilient (issue #2) — inline copy of helpers/opencv-flex.sh:
# opencv4 -> opencv5 -> opencv pkg-config names, then CMake's OpenCV, so a
# distro OpenCV major bump doesn't fail the build.
if ! grep -q "method: 'cmake'" libfprint/sigfm/meson.build; then
    sed -i "s|opencv = dependency('opencv4', required: true)|opencv = dependency('opencv4', required: false)\nif not opencv.found()\n  opencv = dependency('opencv5', required: false)\nendif\nif not opencv.found()\n  opencv = dependency('opencv', required: false)\nendif\nif not opencv.found()\n  opencv = dependency('OpenCV', method: 'cmake', required: true)\nendif|" \
        libfprint/sigfm/meson.build
fi

%build
cd libfprint-CS9711
meson setup builddir \
    -Ddrivers=cs9711 \
    -Dudev_rules=disabled \
    -Dudev_hwdb=disabled \
    -Ddoc=false \
    -Dinstalled-tests=false \
    -Dgtk-examples=false
meson compile -C builddir

%install
cd libfprint-CS9711
DESTDIR=%{buildroot} meson install -C builddir

%post
ldconfig

# Verify the packaged driver is the one the linker actually resolves. openSUSE
# puts /usr/local/lib{,64} first in /etc/ld.so.conf — but STOCK FEDORA DOES NOT
# cover /usr/local at all (measured on a pristine Fedora 44 KDE install,
# 2026-08-08; the top-level file is a bare include and ld.so.conf.d ships only
# a pipewire entry). Without this, the package lands where the linker never
# looks and silently does nothing — issue #2's failure mode, on Fedora.
CS9711_LDCONF=/etc/ld.so.conf.d/00-cs9711-local.conf
LIBDIR=
for d in /usr/local/lib64 /usr/local/lib; do
    if [ -e "$d/libfprint-2.so.2" ]; then LIBDIR=$d; break; fi
done
resolved() { PATH=/usr/sbin:/sbin:$PATH ldconfig -p 2>/dev/null \
    | awk '/libfprint-2\.so\.2 /{print $NF; exit}'; }
is_ours() { r=$(resolved); [ -n "$r" ] && [ -e "$r" ] \
    && grep -aq cs9711 "$r" 2>/dev/null; }
if ! is_ours && [ -n "$LIBDIR" ]; then
    echo "  Extending linker path so the packaged driver takes precedence"
    printf '# Added by cs9711-fingerprint. Removed on uninstall.\n%%s\n' "$LIBDIR" \
        > "$CS9711_LDCONF"
    chmod 644 "$CS9711_LDCONF"
    ldconfig
fi
if ! is_ours; then
    echo "  WARNING: the system still resolves $(resolved) rather than the"
    echo "           packaged driver in $LIBDIR. Fingerprint will not work."
    echo "           https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux/issues"
fi

systemctl restart fprintd 2>/dev/null || true

# Enable fingerprint auth via authselect if available
if command -v authselect &>/dev/null; then
    authselect enable-feature with-fingerprint 2>/dev/null || true
fi

echo ""
echo "CS9711 fingerprint driver installed!"
echo "  Enroll:  fprintd-enroll        (15 touches)"
echo "  Test:    fprintd-verify -f any"
echo "  GUI:     python3 /path/to/cs9711-manager.py"

%postun
# $1 = 0 on full erase (not upgrade): remove the linker-path drop-in we added
if [ "$1" -eq 0 ]; then
    rm -f /etc/ld.so.conf.d/00-cs9711-local.conf
fi
ldconfig
systemctl restart fprintd 2>/dev/null || true

%files
%license LICENSE
%doc README.md CHANGELOG.md
/usr/local/lib*/libfprint-2.so*

%changelog
* Tue Dec 29 2026 Gavin Graham <gavindi@gmail.com> - 2.3.3-1
- Version sync with the project release; the 2.3.3 changes are in the GUI,
  install.sh, the .deb and the Arch package

* Tue Dec 29 2026 Mahmud Farooque <farooque7@gmail.com> - 2.3.0-1
- openSUSE: opt-in helper for fingerprint in sudo and admin prompts
- Omarchy Shell lock-screen support; installer no longer stops silently on an
  unreadable directory in /usr/local; Arch package replaces stock libfprint

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.3.2-1
- build-rpm.sh always builds in ~/rpmbuild, where it puts the sources

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.3.1-1
- Version sync with the project release; the 2.3.1 change is in the GUI,
  which this package does not contain

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.3.0-1
- Version sync with the project release; the 2.3.0 changes are in the GUI,
  which this package does not contain

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.2.13-1
- README: update the KDE Wallet section for KDE Frameworks 6.29 and newer

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.2.12-1
- Post-install message suggests "fprintd-verify -f any", which checks all
  enrolled fingers. The other 2.2.12 fixes are in the GUI, which this package
  does not contain

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.2.11-1
- Version sync with the project release; 2.2.10 was tagged without updating
  this spec. The 2.2.10 and 2.2.11 changes are in the GUI, the install scripts
  and the .deb, which this package does not contain

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.2.9-1
- Version sync with the project release. The 2.2.9 fix is to the GUI's app
  icon, which this package does not contain

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.2.8-1
- Version sync with the project release. The 2.2.8 fixes are in the .deb
  postinst and the GUI; this package contains neither

* Wed Dec 23 2026 Gavin Graham <gavindi@gmail.com> - 2.2.7-1
- Version sync with the project release. The 2.2.7 fix (removing a stale
  fingerprint line from gdm-password) is in the installer, GUI and .deb; this
  package does not configure PAM
- Includes the scan-cancel cleanup driver patch added in 2.2.6

* Fri Aug 08 2026 Mahmud Farooque <farooque7@gmail.com> - 2.2.5-1
- The post scriptlet now verifies the linker actually resolves the packaged
  driver and extends the path via /etc/ld.so.conf.d if not, matching the .deb
  postinst. Measured on a pristine Fedora 44 KDE VM: stock Fedora ships NO
  /usr/local coverage in its linker path, so the rpm alone was silently inert
  there — the driver installed where the linker never looks.
- The postun scriptlet removes the linker drop-in on full erase.

* Wed Aug 05 2026 Mahmud Farooque <farooque7@gmail.com> - 2.2.4-1
- Confirmed working on CachyOS with opencv 5.0.0-7.1 by the original reporter
- The linker-cache refresh ran without root, so it silently did nothing:
  ldconfig -p reads the cache unprivileged but plain ldconfig REBUILDS it and
  needs root. After writing the ld.so.conf.d entry the cache was never
  refreshed, so the verification read a stale cache and aborted even though the
  fix was in place — a manual sudo ldconfig plus a re-run was the workaround.
  Query and refresh are now separate, and refresh elevates.

* Wed Aug 05 2026 Mahmud Farooque <farooque7@gmail.com> - 2.2.3-1
- Packaging parity: the .deb builds from any distro now (falls back to ar when
  dpkg-deb is absent), so it can be released from a non-Debian workstation
- Arch PKGBUILD pkgver was hardcoded at 1.2.0 while VERSION moved on; it now
  tracks VERSION and build-arch.sh syncs it before building
- .deb no longer ships meson build artifacts (.p object dir, .symbols file)
- .deb postinst verifies the linker resolves the patched driver, matching the
  install.sh check added in 2.2.2

* Wed Aug 05 2026 Mahmud Farooque <farooque7@gmail.com> - 2.2.2-1
- Installer now verifies the patched libfprint is the one the linker actually
  resolves, and extends the linker path via /etc/ld.so.conf.d if not. On
  Arch/CachyOS /usr/local is not searched, so the stock library kept winning
  and fprintd reported no device while lsusb saw the scanner (issue #2)
- Update-guard restore cache is populated from meson's real install directory
  instead of ldconfig resolution, which cached the STOCK library on Arch
- A post-install run where fprintd cannot see the scanner is now a hard error
  with diagnostics, not a warning that let a broken install look successful

* Wed Aug 05 2026 Mahmud Farooque <farooque7@gmail.com> - 2.2.1-1
- Author credit is now visible on the window itself (footer under both columns,
  with profile/email/repo links and the dual-licence note), not only inside the
  About dialog which has to be opened to be seen

* Wed Aug 05 2026 Mahmud Farooque <farooque7@gmail.com> - 2.2.0-1
- GUI rebuilt as an adaptive two-column dashboard: everything fits on screen
  instead of a ~1900px single column, and it collapses back to one column
  below 880sp for narrow/mobile-style windows
- Status is now a single hero card; scan and authentication settings merged;
  a driver stranded by a library upgrade is reported in a banner with a
  Rebuild button rather than a buried subtitle
- Added an About dialog with developer credit, project and issue links, and
  the MIT (manager) / LGPL-2.1-or-later (driver) licence note
- Icon names resolved against the running theme — auth-fingerprint-symbolic
  does not exist on KDE Breeze and rendered as a broken-image glyph

* Wed Aug 05 2026 Mahmud Farooque <farooque7@gmail.com> - 2.1.0-1
- Survive a distro OpenCV major upgrade (issue #2): sigfm now resolves OpenCV as
  opencv4 -> opencv5 -> opencv (pkg-config) -> CMake OpenCV, so an OpenCV 4 -> 5
  bump no longer fails the build or strands an installed driver
- Update guard detects an unloadable (not just replaced) driver, restores from
  cache only when that copy still loads, and names the vanished libraries;
  pacman/dnf hooks now fire on opencv transactions too
- GUI reports a stranded driver as BROKEN with the missing libraries named,
  instead of a generic not-installed message
- Apply PAM Settings works on Arch/CachyOS (issue #1) — options are re-stamped
  onto each enabled per-service file, never the absent common-auth

* Tue Jun 23 2026 Mahmud Farooque <farooque7@gmail.com> - 2.0.2-1
- Per-service PAM control: enable fingerprint independently for login, lock
  screen, sudo and polkit via each service's own PAM file (not the shared
  common-auth), so each location can be toggled on/off separately
- GUI: "Where to Use Fingerprint" is now four real on/off switches
- installer: configure_pam() rewritten to the per-service model (deb + rpm parity);
  fixes openSUSE where fingerprint PAM was never wired before
- Password fallback always preserved (fprintd is only ever 'sufficient')

* Tue Jun 23 2026 Mahmud Farooque <farooque7@gmail.com> - 2.0.1-1
- Sync spec Version with VERSION file (was stuck at 1.2.0, broke rpmbuild %%setup)
- Cross-distro BuildRequires: correct openSUSE names via %%if suse_version
  (ninja, libpixman-1-0-devel, libopenssl-devel); add gcc-c++ for sigfm/OpenCV
- Package only the runtime libfprint-2.so* (ignore meson's dev files)
- Rebuilt and hardware-verified on openSUSE Tumbleweed (CS9711 enrol + verify)

* Sat May 30 2026 Mahmud Farooque <farooque7@gmail.com> - 2.0.0-1
- Milestone: all-distro support (apt/dnf/pacman/zypper), container build-verified
- Self-healing update guard; hardened against real-world install hazards

* Sun Apr 12 2026 Mahmud Farooque <farooque7@gmail.com> - 1.2.0-1
- Add GTK4 GUI manager for scanner settings
- Fix enrollment progress showing fprintd debug noise
- Add retry feedback during enrollment (bad read, too short, not centered)
- Fix uninstall.sh for multi-distro and multi-arch support
- GLib callback pattern compliance
- Add CHANGELOG.md and VERSION tracking

* Sun Apr 12 2026 Mahmud Farooque <farooque7@gmail.com> - 1.0.0-1
- Initial package: CS9711 driver with 1500ms retry delay patch
- Multi-distro installer (apt/dnf/pacman/zypper)
- .deb, RPM, and Arch packaging
- PAM configuration with 7 retries, 30s timeout
