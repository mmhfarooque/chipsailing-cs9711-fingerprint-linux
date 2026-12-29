#!/bin/bash
# ============================================================================
# openSUSE / SLES: make fingerprint work for sudo and admin (polkit) prompts
# ============================================================================
# openSUSE ships 'Defaults targetpw', so sudo and polkit authenticate ROOT, not
# you. pam_fprintd then looks for root's fingerprints, finds none, and falls
# through to the password prompt without a word.
#
# The distro's own answer is the package sudo-policy-wheel-auth-self: members
# of the 'wheel' group authenticate as themselves, for sudo and polkit alike.
#
# This changes who can become root: afterwards YOUR password or fingerprint is
# enough, as on Ubuntu or Fedora. So it is opt-in, and it can be undone.
#
# Usage: helpers/opensuse-sudo.sh            enable for the current user
#        helpers/opensuse-sudo.sh --check    report only (exit 0 = enabled)
#        helpers/opensuse-sudo.sh --undo     revert what this script changed
# ============================================================================
set -uo pipefail

PKG=sudo-policy-wheel-auth-self
STATE=/var/lib/cs9711-fingerprint/opensuse-sudo
TARGET=$(id -un)
# SUDO_USER only means something when we really are root via sudo.
[ "$TARGET" != root ] || TARGET="${SUDO_USER:-root}"

fail(){ echo "FAILED: $*" >&2; exit 1; }
in_wheel(){ id -nG "$TARGET" | tr ' ' '\n' | grep -qx wheel; }
enabled(){ rpm -q "$PKG" >/dev/null 2>&1 && in_wheel; }

command -v zypper >/dev/null 2>&1 || fail "this is only for openSUSE / SLES."
[ "$TARGET" != root ] || fail "run this as your normal user, not as root."

case "${1:-}" in
    --check)
        if enabled; then echo "Enabled for $TARGET."; exit 0; fi
        echo "Not enabled for $TARGET."; exit 1 ;;
    --undo)
        sudo -v || fail "could not get admin rights."
        sudo test -f "$STATE" || fail "nothing to undo: this script has not changed this system."
        # One root shell for all of it: halfway through, sudo's own rules change.
        sudo sh -c '
            set -e
            if grep -qx "user=$1" "$2"; then gpasswd -d "$1" wheel >/dev/null; fi
            if grep -qx package "$2"; then zypper --non-interactive remove "$3" >/dev/null; fi
            rm -f "$2"' sh "$TARGET" "$STATE" "$PKG" || fail "could not undo everything."
        echo "SUCCESS: sudo asks for root's password again. Log out and back in to finish."
        exit 0 ;;
    "") ;;
    *) fail "unknown option $1 (use --check or --undo)." ;;
esac

if enabled; then echo "SUCCESS: already enabled for $TARGET, nothing to do."; exit 0; fi

sudo -v || fail "could not get admin rights."
# Afterwards sudo wants the user's own password. Without one, only the
# fingerprint would be left, so refuse.
[ "$(sudo passwd -S "$TARGET" 2>/dev/null | awk '{print $2}')" = P ] \
    || fail "$TARGET has no usable password. Set one with 'passwd' first."

sudo mkdir -p "$(dirname "$STATE")"
if ! rpm -q "$PKG" >/dev/null 2>&1; then
    sudo zypper --non-interactive install "$PKG" || fail "could not install $PKG."
    echo package | sudo tee -a "$STATE" >/dev/null
fi
if ! in_wheel; then
    sudo usermod -aG wheel "$TARGET" || fail "could not add $TARGET to wheel."
    echo "user=$TARGET" | sudo tee -a "$STATE" >/dev/null
fi

enabled || fail "the change did not take effect."
echo ""
echo "SUCCESS: sudo and admin prompts now accept $TARGET's fingerprint or password."
echo "Log out and back in, then test with: sudo -k; sudo true"
echo "To revert: helpers/opensuse-sudo.sh --undo"
