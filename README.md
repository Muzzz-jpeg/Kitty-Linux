# Kitty Linux

A lightweight liquid-glass Linux for the **HP x2 10-p000na** (Atom x5-Z8350, 2 GB RAM, 1280x800, detachable keyboard).
Debian 12 base (kernel 6.1), Openbox + picom blur, and a small Python/GTK shell written for this kit.

**Status: written but not yet built or booted on real hardware.** Python modules compile and the keyboard-detection
and animation maths are unit-tested, but the glass drawing and the ISO build itself have not been run. Expect a round of
tweaks on first boot (see Troubleshooting).

## What it does
* **Liquid glass**: blurred translucent top bar + floating dock (picom dual-Kawase blur), specular rim light, colourful wallpaper to refract.
* **Keyboard attach/remove**: a glass droplet rises from the bottom edge, springs into a wobbling pill, plays a *click*, draws a tick
  and plays a *success chime*, then drops away. Removal shows a slashed keyboard and a lower-pitched chime.
* **Two modes, switched mid-animation**
  * keyboard attached = **macOS-style**: slim menu bar with app name, compact dock with hover zoom, normal windows with title bars.
  * keyboard removed = **iPadOS-style**: clock-left status bar, big touch dock, borderless maximised apps, on-screen-keyboard button (bar, right).

* **Volume buttons (iOS-style)**: pressing a volume button slides a liquid-glass pill out of the screen edge right at the rocker
  (the upper/lower button position is read from your photo). The fill level rises with a little liquid ripple, the speaker icon
  changes, hitting 0 or 100 squeezes the pill like a rubber band, and it slides away after about 1.7 s. A soft tick plays on each press.
* **Charger plugged in (NameDrop-style splash)**: a liquid dome bulges out at the charging port, three iridescent glass ripples
  and a spray of droplets wash across the screen away from the port, then a "Charging 63%" glass pill settles beside it.
* Where the buttons and port are lives in `/etc/kitty/hardware.conf` (copy to `~/.config/kitty/hardware.conf` to change).
  Positions are for the tablet in native landscape and follow the screen automatically if you rotate it.

## Build the ISO (pick one; ~30-60 min, ~10 GB free disk)
1. **GitHub (no Linux needed):** push this folder to a new GitHub repo, then *Actions > Build Kitty Linux ISO > Run workflow*.
   Download `kitty-linux-iso` from the run's artifacts, unzip it.
2. **Docker / WSL2:** `docker run --rm --privileged -v "$PWD:/kitty" -w /kitty debian:bookworm bash ./build.sh`
3. **A Debian 12 machine or VM:** `sudo ./build.sh`

`build.sh` finishes by checking that the ISO contains the 32-bit UEFI loader this tablet needs.

## Flash and boot
* Write the ISO to a USB stick or USB drive with **Rufus (choose "DD Image" mode)** or balenaEtcher.
* In the tablet's firmware: **Secure Boot off**, boot from USB (Esc / F9 at power-on, with the keyboard attached).
* Login is automatic. User `kitty`, password `live`.
* To put it on the 32 GB eMMC use *Install Kitty* in the dock (Calamares). Installing to eMMC on 32-bit UEFI is the least-tested part.

## Controls and testing without the hardware events
* `Super+F12` or `kitty-modectl toggle`: play the keyboard animation and switch modes.  `kitty-modectl attach|detach|mac|ipad` also work.
* Try the new effects without touching the hardware: `kitty-modectl plug` (charging splash), `kitty-modectl vol-up`, `vol-down`, `mute`.
* Edit the dock in `~/.config/kitty/dock-items.conf`.

## Troubleshooting
* **"No bootable device"**: the firmware is 32-bit UEFI. If `build.sh` said `bootia32.efi is MISSING`, copy a `bootia32.efi`
  into `EFI/BOOT/` on the stick's FAT partition (the lamadotcare/bootia32-efi repo or Debian's `grub-efi-ia32-bin` provide one).
* **Animation never fires / fires at the wrong time**: open a terminal and run `kitty-dock-debug`, attach/remove the keyboard,
  read the device name it prints, and put a regex for it in `~/.config/kitty/dock.conf` (`match_name = ...`).
  Logs: `~/.cache/kitty-shell.log`, `~/.cache/picom.log`.
* **Volume pill / splash in the wrong place or on the wrong edge**: edit `volume_edge`, `volume_up_pos`, `volume_down_pos`,
  `charge_edge`, `charge_pos` in `hardware.conf`. If the pill appears on the wrong button, swap the up/down positions.
* **Volume buttons do nothing**: run `xev` and press one; it should report XF86AudioRaiseVolume / XF86AudioLowerVolume.
* **Charging splash never fires**: `grep . /sys/class/power_supply/*/online` with the charger in and out; one supply should flip 0 to 1.
* **Splash is choppy**: lower `splash_radius` in `hardware.conf` (try 380).
* **No blur** (flat translucency only): picom fell back from GL to xrender; check `~/.cache/picom.log`.
* **No sound**: the animation still plays silently. Check `aplay -l`; on this Atom family audio support has been patchy on Linux.
* **Wi-Fi**: click the Wi-Fi glyph in the bar (opens `nmtui`). Firmware for Realtek, Broadcom, Intel and Atheros is included.
* **Locale**: defaults to en_GB / gb keyboard / Europe/London; change `--bootappend-live` in `build.sh`.
* 2 GB RAM: zram swap is enabled. Firefox is the heaviest thing here; swap it in `config/package-lists/kitty.list.chroot`.
