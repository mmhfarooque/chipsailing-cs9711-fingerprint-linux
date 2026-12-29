#!/bin/bash
# ============================================================================
# Build a .deb package for CS9711 fingerprint driver
# ============================================================================
# Creates a .deb that:
#   - Installs the patched libfprint .so to the correct lib path
#   - Runs ldconfig and restarts fprintd on install
#   - Configures PAM with sensible defaults
#   - Declares runtime dependencies (fprintd, libpam-fprintd)
#
# Usage: ./packaging/deb/build-deb.sh
# Output: ./cs9711-fingerprint_1.0.0_<arch>.deb
# ============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
DRIVER_DIR="$PROJECT_DIR/libfprint-CS9711"
VERSION=$(cat "$PROJECT_DIR/VERSION" 2>/dev/null | tr -d '[:space:]' || echo "1.2.0")
ARCH=$(dpkg --print-architecture 2>/dev/null || echo "amd64")

case "$ARCH" in
    amd64)   LIB_ARCH="x86_64-linux-gnu" ;;
    arm64)   LIB_ARCH="aarch64-linux-gnu" ;;
    armhf)   LIB_ARCH="arm-linux-gnueabihf" ;;
    *)       LIB_ARCH="$ARCH-linux-gnu" ;;
esac

PKG_NAME="cs9711-fingerprint"
PKG_DIR="$PROJECT_DIR/build/${PKG_NAME}_${VERSION}_${ARCH}"
DEB_OUTPUT="$PROJECT_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"

echo ""
echo "=== Building CS9711 .deb package ==="
echo "  Version: $VERSION"
echo "  Arch:    $ARCH ($LIB_ARCH)"
echo ""

# ---- Step 1: Build the driver ----
echo "[1/4] Building driver from source..."
if [ ! -d "$DRIVER_DIR/.git" ]; then
    echo "  Cloning driver source..."
    git clone https://github.com/archeYR/libfprint-CS9711.git "$DRIVER_DIR"
fi

# Apply patch
CS9711_FILE="$DRIVER_DIR/libfprint/drivers/cs9711/cs9711.c"
if ! grep -q "CS9711_DEFAULT_RESET_SLEEP  1500" "$CS9711_FILE"; then
    sed -i 's/#define CS9711_DEFAULT_RESET_SLEEP.*/#define CS9711_DEFAULT_RESET_SLEEP  1500/' "$CS9711_FILE"
fi
# Scan-cancellation fix from upstream's testing branch (256ad3d) — non-fatal
source "$PROJECT_DIR/helpers/scan-cancel-patch.sh"
if ! apply_scan_cancel_patch "$DRIVER_DIR" "$PROJECT_DIR/patches/cs9711-scan-cancel-cleanup.patch"; then
    echo "  WARNING: scan-cancellation fix (upstream 256ad3d) no longer applies — building without it"
fi

# Make doctest optional (only needed for tests, not the driver)
SIGFM_MESON="$DRIVER_DIR/libfprint/sigfm/meson.build"
# OpenCV version-resilient (opencv4 -> opencv5 -> opencv -> cmake), issue #2
source "$PROJECT_DIR/helpers/opencv-flex.sh"
patch_opencv_flex "$SIGFM_MESON"
if [ -f "$SIGFM_MESON" ] && grep -q "required: true" "$SIGFM_MESON"; then
    sed -i "s/dependency('doctest', required: true)/dependency('doctest', required: false)/" "$SIGFM_MESON"
    if ! grep -q "if doctest.found()" "$SIGFM_MESON"; then
        sed -i '/^sigfm_tests/i if doctest.found()' "$SIGFM_MESON"
        echo "endif" >> "$SIGFM_MESON"
    fi
fi

cd "$DRIVER_DIR"
rm -rf builddir
meson setup builddir \
    -Ddrivers=cs9711 \
    -Dudev_rules=disabled \
    -Dudev_hwdb=disabled \
    -Ddoc=false \
    -Dinstalled-tests=false \
    -Dgtk-examples=false
meson compile -C builddir
echo "  Build complete"
echo ""

# ---- Step 2: Create package structure ----
echo "[2/4] Creating package structure..."
rm -rf "$PKG_DIR"
mkdir -p "$PKG_DIR/DEBIAN"
mkdir -p "$PKG_DIR/usr/local/lib/$LIB_ARCH"
mkdir -p "$PKG_DIR/usr/share/doc/$PKG_NAME"

# Copy the built library — the real .so and its symlinks ONLY.
# meson's build tree also holds `libfprint-2.so.2.0.0.p/` (an object dir) and a
# `.symbols` file; both matched the old glob and got shipped inside the package.
find "$DRIVER_DIR/builddir/libfprint/" -maxdepth 1 \
    \( -type f -o -type l \) -name 'libfprint-2.so*' \
    ! -name '*.symbols' ! -name '*.p' \
    -exec cp -P {} "$PKG_DIR/usr/local/lib/$LIB_ARCH/" \;

# Copy docs
cp "$PROJECT_DIR/README.md" "$PKG_DIR/usr/share/doc/$PKG_NAME/"
cp "$PROJECT_DIR/CHANGELOG.md" "$PKG_DIR/usr/share/doc/$PKG_NAME/" 2>/dev/null || true
echo ""

# ---- Step 3: Create debian control files ----
echo "[3/4] Creating package metadata..."

# Installed size in KB
INSTALLED_SIZE=$(du -sk "$PKG_DIR" 2>/dev/null | awk '{print $1}')

# The driver links against this distro release's OpenCV, whose package names
# change between releases. Have dpkg work the names out: without them the package
# installs where the driver cannot load, and fingerprint stops working.
LIB_DEPENDS=""
if command -v dpkg-shlibdeps >/dev/null 2>&1; then
    SHLIB_DIR=$(mktemp -d)
    mkdir "$SHLIB_DIR/debian"
    printf 'Source: %s\n\nPackage: %s\nArchitecture: any\n' "$PKG_NAME" "$PKG_NAME" \
        > "$SHLIB_DIR/debian/control"
    LIB_FILE=$(readlink -f "$PKG_DIR/usr/local/lib/$LIB_ARCH/libfprint-2.so.2")
    LIB_DEPENDS=$(cd "$SHLIB_DIR" && dpkg-shlibdeps -O "$LIB_FILE" | sed -n 's/^shlibs:Depends=//p')
    rm -rf "$SHLIB_DIR"
fi
if [ -z "$LIB_DEPENDS" ]; then
    echo "  WARNING: could not work out the library dependencies (needs dpkg-dev on"
    echo "           Debian/Ubuntu). The package will not declare OpenCV: only install"
    echo "           it where the matching OpenCV version is already present."
    LIB_DEPENDS="libglib2.0-0 (>= 2.50), libgusb2 (>= 0.3.0)"
fi

cat > "$PKG_DIR/DEBIAN/control" << EOF
Package: $PKG_NAME
Version: $VERSION
Section: libs
Priority: optional
Architecture: $ARCH
Depends: fprintd, libpam-fprintd, $LIB_DEPENDS
Installed-Size: $INSTALLED_SIZE
Maintainer: Mahmud Farooque <farooque7@gmail.com>
Homepage: https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux
Description: Chipsailing CS9711 USB fingerprint scanner driver for Linux
 Patched libfprint with support for the Chipsailing CS9711 fingerprint
 scanner (USB ID: 2541:0236). Includes a 1500ms retry delay patch for
 human-friendly scanning and PAM configuration for fingerprint auth.
 .
 Enables fingerprint login, lock screen unlock, and sudo authentication.
 .
 Based on the archeYR/libfprint-CS9711 community driver.
 .
 Includes GTK4 GUI manager for scanner settings.
 See CHANGELOG.md for version history.
EOF

# postinst — runs after install
cat > "$PKG_DIR/DEBIAN/postinst" << 'EOF'
#!/bin/bash
set -e

# Update library cache
ldconfig

# Verify the packaged driver is the one the linker actually resolves. Debian and
# Ubuntu ship /usr/local/lib/<triplet> in /etc/ld.so.conf.d, so this normally
# passes — but a trimmed or derivative image may not, and then the stock
# libfprint keeps winning while fprintd reports no device (issue #2, seen on
# Arch). Cheap to check, and it removes a silent-failure mode.
CS9711_LDCONF=/etc/ld.so.conf.d/00-cs9711-local.conf
LIBDIR="__LIBDIR__"
resolved() { PATH=/usr/sbin:/sbin:$PATH ldconfig -p 2>/dev/null \
    | awk '/libfprint-2\.so\.2 /{print $NF; exit}'; }
is_ours() { local r; r=$(resolved); [ -n "$r" ] && [ -e "$r" ] \
    && grep -aq cs9711 "$r" 2>/dev/null; }
if ! is_ours; then
    if [ -e "$LIBDIR/libfprint-2.so.2" ]; then
        echo "  Extending linker path so the patched driver takes precedence"
        printf '# Added by cs9711-fingerprint. Removed on purge.\n%s\n' "$LIBDIR" \
            > "$CS9711_LDCONF"
        chmod 644 "$CS9711_LDCONF"
        ldconfig
    fi
fi
if ! is_ours; then
    echo "  WARNING: the system still resolves $(resolved)"
    echo "           rather than the patched driver in $LIBDIR."
    echo "           Fingerprint will not work. Please report this:"
    echo "           https://github.com/mmhfarooque/chipsailing-cs9711-fingerprint-linux/issues"
fi

# Restart fprintd to pick up the new driver
if systemctl is-active --quiet fprintd 2>/dev/null; then
    systemctl restart fprintd
fi

# Configure PAM per-service (login, lock screen, sudo, polkit) — independent
# toggles. Each service's own file gets fprintd as 'sufficient'; the full vendor
# stack incl. the password path is preserved, so password auth can't be locked out.
set +e
ETC=/etc/pam.d; VENDOR=/usr/lib/pam.d; MARK="# cs9711-managed"
INS="auth\tsufficient\tpam_fprintd.so\tmax-tries=7 timeout=30\t$MARK"
# Cinnamon 6.8+ shows no password field until fingerprint gives up, and closes
# the unlock dialog after 30 idle seconds, so its timeout has to be shorter.
INS_CINNAMON="auth\tsufficient\tpam_fprintd.so\tmax-tries=7 timeout=10\t$MARK"
# Native = a distro-shipped fprintd line (ours carry MARK). Debian and Ubuntu keep
# gdm-fingerprint in /etc/pam.d, so both dirs count. Mirrors install.sh.
has_vendor_fp(){ _hvf "$1" 0; }
_hvf(){ local s="$1" depth="$2" f t
  [ "$depth" -ge 3 ] && return 1
  for f in "$ETC/$s" "$VENDOR/$s"; do
    [ -f "$f" ] || continue
    grep -E '^[^#]*pam_fprintd\.so' "$f" 2>/dev/null | grep -qv "$MARK" && return 0
    for t in $(awk '$1=="auth" && ($2=="include"||$2=="substack"){print $3}' "$f"); do
      _hvf "$t" $((depth+1)) && return 0
    done
  done
  return 1; }
ensure_copy(){ [ -f "$ETC/$1" ] || { [ -f "$VENDOR/$1" ] && cp -a "$VENDOR/$1" "$ETC/$1"; }; }
# 'sufficient' skips everything below it on a successful touch, so the line must
# sit AFTER the required/requisite pre-checks (pam_nologin, user != root) and
# right before the common stack's include. .debs up to 2.2.7 put it at the top
# of the file, so a line we already manage is moved, keeping its options.
add_fp(){ ensure_copy "$1"; [ -f "$ETC/$1" ] || return 0
  local line; line=$(grep "pam_fprintd\.so.*$MARK" "$ETC/$1" | head -1)
  [ -n "$line" ] || { line="$INS"; [ "$1" = cinnamon ] && line="$INS_CINNAMON"; }
  awk -v ins="$line" -v m="$MARK" '
    /pam_fprintd\.so/ && index($0, m) { next }
    { lines[++n]=$0
      if (!anchor && (($1=="@include" && $2 ~ /auth/) ||
                      ($1=="auth" && ($2=="include" || $2=="substack")))) anchor=n
      if ($1=="auth" && ($2=="required" || $2=="requisite")) lastreq=n }
    END{ if (anchor) pos=anchor-1; else if (lastreq) pos=lastreq;
         else pos=(lines[1] ~ /^#/) ? 1 : 0
         for (i=1;i<=n;i++) { if (i==pos+1) print ins; print lines[i] }
         if (pos>=n) print ins }' "$ETC/$1" > "$ETC/$1.tmp" \
    || { rm -f "$ETC/$1.tmp"; return 0; }
  mv "$ETC/$1.tmp" "$ETC/$1"; chmod 644 "$ETC/$1"; }
enable_loc(){ local native='' s; for s in "$@"; do has_vendor_fp "$s" && native=x; done
  [ -n "$native" ] && return 0
  for s in "$@"; do [ -f "$ETC/$s" ] || [ -f "$VENDOR/$s" ] || continue; add_fp "$s"; done; }
# Repair lines left by .debs up to 2.2.7, separately from enable_loc: that skips
# a whole location once one native service exists (e.g. GDM and LightDM both
# installed). Drop our line where the file ships its own; otherwise move it.
for s in sddm gdm-fingerprint lightdm lxdm kde-fingerprint kscreenlocker kscreenlocker_greet kde cinnamon-screensaver mate-screensaver xfce4-screensaver light-locker sudo sudo-i polkit-1 polkit-1-kde-1; do
  grep -q "pam_fprintd\.so.*$MARK" "$ETC/$s" 2>/dev/null || continue
  if has_vendor_fp "$s"; then sed -i "/pam_fprintd\.so.*$MARK/d" "$ETC/$s"; else add_fp "$s"; fi
done
# gdm-password is deliberately excluded: it carries the pam_gnome_keyring
# auth capture, and a 'sufficient' fprintd line ahead of that short-circuits
# the stack on a successful touch, so the keyring never gets the password and
# every saved credential looks lost. GDM's own fingerprint path is
# gdm-fingerprint (unlock only from GNOME 51, where fingerprint login is opt-in
# through the GUI's Login screen switch).
enable_loc sddm gdm-fingerprint lightdm lxdm
enable_loc kde-fingerprint kscreenlocker kscreenlocker_greet kde gdm-fingerprint cinnamon cinnamon-screensaver mate-screensaver xfce4-screensaver light-locker
enable_loc sudo sudo-i
enable_loc polkit-1 polkit-1-kde-1
# Older versions wrote our line into gdm-password, which blocks typed passwords
# until the fingerprint timeout, on the lock screen too. Remove it, but keep the
# login-only pair the GUI's Login screen switch adds for GNOME 51+.
if [ -f "$ETC/gdm-password" ] && { [ -f "$ETC/gdm-fingerprint" ] || [ -f "$VENDOR/gdm-fingerprint" ]; }; then
  grep -q "$MARK login-only" "$ETC/gdm-password" || sed -i "/$MARK/d" "$ETC/gdm-password"
fi
for cf in common-auth common-auth-pc; do
  [ -f "$ETC/$cf" ] && grep -q pam_fprintd "$ETC/$cf" && sed -i '/pam_fprintd/d' "$ETC/$cf"
done
set -e

echo ""
echo "============================================"
echo "  CS9711 fingerprint driver installed!"
echo "============================================"
echo ""
echo "  Enroll:  fprintd-enroll        (15 touches)"
echo "  Test:    fprintd-verify -f any"
echo "  Check:   fprintd-list \$(whoami)"
echo ""
EOF
# The postinst is written as a literal heredoc (so its own $vars survive), so
# the install libdir is substituted in afterwards.
sed -i "s|__LIBDIR__|/usr/local/lib/$LIB_ARCH|g" "$PKG_DIR/DEBIAN/postinst"
chmod 755 "$PKG_DIR/DEBIAN/postinst"

# postrm — runs after removal
cat > "$PKG_DIR/DEBIAN/postrm" << 'EOF'
#!/bin/bash
set -e
# The postinst may have added a linker-path drop-in; take it with us on
# removal (the comment in that file has promised this since 2.2.3).
case "$1" in
    remove|purge) rm -f /etc/ld.so.conf.d/00-cs9711-local.conf ;;
esac
ldconfig
if systemctl is-active --quiet fprintd 2>/dev/null; then
    systemctl restart fprintd
fi
EOF
chmod 755 "$PKG_DIR/DEBIAN/postrm"

echo ""

# ---- Step 4: Build the .deb ----
echo "[4/4] Building .deb package..."
if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb --build "$PKG_DIR" "$DEB_OUTPUT"
else
    # No dpkg on this host (building the deb from Fedora/openSUSE/Arch). A .deb
    # is just an ar archive of three members in a fixed order, so assemble it
    # with binutils ar + tar instead of requiring Debian tooling. Same output.
    echo "  dpkg-deb not present — assembling with ar (portable path)"
    command -v ar >/dev/null 2>&1 || { echo "  ERROR: neither dpkg-deb nor ar available"; exit 1; }
    STAGE=$(mktemp -d)
    echo "2.0" > "$STAGE/debian-binary"
    # control.tar.gz: the DEBIAN/ metadata, at the archive root
    tar -C "$PKG_DIR/DEBIAN" --owner=root --group=root --numeric-owner \
        -czf "$STAGE/control.tar.gz" .
    # data.tar.gz: the installed tree, minus DEBIAN/
    tar -C "$PKG_DIR" --exclude=./DEBIAN --owner=root --group=root --numeric-owner \
        -czf "$STAGE/data.tar.gz" .
    rm -f "$DEB_OUTPUT"
    # Member ORDER is part of the format: debian-binary, control, data.
    ( cd "$STAGE" && ar rc "$DEB_OUTPUT" debian-binary control.tar.gz data.tar.gz )
    rm -rf "$STAGE"
fi
echo ""

# Cleanup build dir
rm -rf "$PROJECT_DIR/build"

echo "============================================"
echo "  Package built: $DEB_OUTPUT"
echo "============================================"
echo ""
echo "  Install:    sudo dpkg -i $DEB_OUTPUT"
echo "  Or:         sudo apt install ./$DEB_OUTPUT"
echo "  Remove:     sudo apt remove $PKG_NAME"
echo ""
echo "  Only for this distro release: it needs the same OpenCV version."
echo ""
