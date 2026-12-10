#!/usr/bin/env bash
# Build Kitty Linux (Debian 12 "bookworm", kernel 6.1) into a hybrid ISO.
# Run as root on Debian 12, or inside a Debian 12 container (see README).
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run as root:  sudo ./build.sh"; exit 1; }
cd "$(dirname "$0")"
HERE="$PWD"
chmod +x build.sh config/hooks/*/* config/includes.chroot_after_packages/usr/local/bin/* 2>/dev/null || true

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y live-build debootstrap xorriso squashfs-tools mtools dosfstools \
  grub-pc-bin grub-efi-amd64-bin grub-efi-ia32-bin syslinux syslinux-common isolinux zstd ca-certificates

rm -rf work && mkdir work && cd work

lb config \
  --mode debian \
  --distribution bookworm \
  --architectures amd64 \
  --linux-flavours amd64 \
  --archive-areas "main contrib non-free non-free-firmware" \
  --binary-images iso-hybrid \
  --bootloaders "syslinux,grub-efi" \
  --debian-installer none \
  --apt-recommends false \
  --iso-application "Kitty Linux" \
  --iso-volume "KITTY_LINUX" \
  --iso-publisher "Kitty Linux" \
  --image-name "kitty-linux" \
  --bootappend-live "boot=live components quiet splash username=kitty hostname=kitty locales=en_GB.UTF-8 keyboard-layouts=gb timezone=Europe/London"

cp -a "$HERE/config/." config/

lb build 2>&1 | tee "$HERE/build.log"

ISO="$(ls -1 *.iso | head -n1)"
OUT="$HERE/kitty-linux-$(date +%Y%m%d).iso"
mv -f "$ISO" "$OUT"
cd "$HERE"

echo
echo "== Checking the 32-bit UEFI loader (needed by the HP x2 10) =="
TMP="$(mktemp -d)"
if xorriso -osirrox on -indev "$OUT" -extract /boot/grub/efi.img "$TMP/efi.img" >/dev/null 2>&1; then
  mdir -/ -i "$TMP/efi.img" ::EFI/boot 2>/dev/null || true
  if mdir -i "$TMP/efi.img" ::EFI/boot 2>/dev/null | grep -qi bootia32; then
    echo "OK: bootia32.efi is present."
  else
    echo "WARNING: bootia32.efi is MISSING from the ISO. The tablet will not see it as bootable."
    echo "         See README.md > Troubleshooting > 'No bootable device'."
  fi
else
  echo "Could not inspect efi.img; check manually (see README)."
fi
rm -rf "$TMP"
echo
echo "Done: $OUT  ($(du -h "$OUT" | cut -f1))"
