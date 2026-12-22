# Status and open problems

## Current state (December 2026)

NetBSD boots from the router's flash and runs the whole home-router
firmware from a USB stick (see the README for the feature list).

- **Kernel**: branch `h108n-rtwu` of the fork, built by `kernel.yml`,
  without `DIAGNOSTIC`. Its checks cost CPU on every packet: removing them
  took the phone's download from 8.8 to 12.3 Mbit/s.
- **USB Wi-Fi Rx stalls**: under heavy download the RTL8822BU can stop
  completing Rx transfers for good. No frames, no beacons and no USB
  error come back, and `ifconfig rtwu0 down up` cures it. The driver's
  watchdog now counts completed Rx transfers and, after 6 s without one,
  initialises the chip again from its own USB task (`vmstat -e`:
  "rx stall resets"). `sched` does `down/up` after a quiet minute as a
  second line.
- **Per-device traffic**: `h108nstat` keeps one `bpf` listener per LAN
  interface. It copies only the Ethernet and IPv4 headers and counts only
  addresses in the interfaces' own networks. It writes `/tmp/h108n/stats`
  every 2 s, which the dashboard, the map and the Devices page read.
- **Web server**: `webui2` from the stick replaces the memory disk's
  `webui` on port 80. It is the same code plus streaming uploads
  (`POST /upload`, about 1 MB/s to the stick, versus 9 KB chunks before).
- **Profiling**: `machdep.prof=1` samples the interrupted PC at every clock
  tick into a 4096-entry ring (41 s); `sysctl -xx machdep.profbuf` reads
  it, and `netbsd.nm` from CI symbolizes it. During a download the CPU is
  ~97 % in interrupt and network code, spread thin: `npf` ~10 %, `memcpy`
  8 %, spl changes ~7 %, `bpf` 4 %, `bus_dmamap_sync` 3.6 %. The Rx copy
  in `rtwu` is cheap, because the USB buffers are cached. Log while
  profiling with shell builtins only: on this CPU every `fork` costs about
  0.1 s and distorts the test.
- **Process names**: on this system `pgrep -x` does not match a program
  started by its full path; scripts use `pgrep -f sbin/NAME`.
- **Power**: a powered USB hub feeds the router back through its USB
  port, so a power cycle needs both cables out.


## What has been seen working on the device

- The kernel boots, identifies the CPU, calibrates its delay loop and takes
  clock interrupts at 100 Hz. The clock advances at the right rate.
- The serial console works for output and input, including the kernel
  debugger (`ddb`).
- With a memory disk root, `init` starts a root shell. `ls`, `ps`, `df`,
  `mount`, `sysctl`, shell arithmetic, and writing files on the memory disk
  all behave.
- A loop of 150 iterations that each started two programs (300 process
  creations) ran to completion without a fault.
- `reboot` shuts down cleanly and resets the board through the watchdog.
- USB Wi-Fi: the TP-Link Archer T3U Plus (RTL8822BU, 2357:0138) works
  with `rtwu(4)`, a port of the Linux rtw88 8822B code (branch
  `h108n-rtwu` of the NetBSD fork; firmware built in). Tested on
  2026-12-21 through a powered USB hub next to the stick: it attaches,
  scans 2.4 and 5 GHz, joins a WPA2 network on 5 GHz (802.11a, 54M;
  net80211 here has no 802.11n/ac) with CCMP in hardware, and is the
  internet uplink while the built-in radio runs the access point.
  Router-local download ~14 Mbit/s; a phone on the access point got
  8 down / 6 up. Both are limited by the CPU (85-99 % system time).
  Software CCMP gave ~6 Mbit/s at 100 % CPU, so `hw.rtwu0.hwcrypt`
  defaults to 1.

## Open problems

**A crash that was seen once.** On the first boot with a memory disk, about
31 seconds after start, `init` began to fault in an endless loop
(`Process (pid 1) got sig 11`, repeated with the same timestamp). It has
not happened again in later boots with the same user programs, and its
cause is unknown. The memory-disk kernel is built with `TRAP_SIGDEBUG` so
that the next occurrence reports the faulting address and registers.

**Floating point — fixed.** `sysctl vm.loadavg` used to print `nan nan nan`:
on the Lexra, hard-float COP1 arithmetic never reached the kernel's FP
emulator and left its registers untouched. Userland is now built
soft-float (`MKSOFTFLOAT=yes`); on the device `fptest` returns the exact
IEEE-754 results and `vm.loadavg` prints `0.00 0.00 0.00`. See
[fp-bug-investigation.md](fp-bug-investigation.md).

**No real-time clock.** Time starts from the file system's time stamp.

**Little is persistent.** The root file system lives in RAM and the system
is loaded from the stock Linux on every boot. Only the SSH host key and
root's `authorized_keys` survive a reboot, in the flash scratch window (see
below).

**Network and SSH: first version.** The LAN ports work through `rtsw(4)`,
a driver for the CPU interface of the integrated switch core at 0xB8010000
(the SoC's Fast Ethernet MAC at 0xB8018000 is not clocked on this board).
At boot the memory disk's `.profile` sets rtsw0 to 192.168.1.250/24, makes
an ed25519 host key on the device unless one was kept in flash, fetches
root's `authorized_keys` from the tftp server that served the loader
(192.168.1.2:6969) if it answers, and starts `sshd` (public keys only) if it
has keys: `ssh root@192.168.1.250` works.
Limits: rtsw polls from a callout instead of taking interrupts, copies
every frame, uses a fixed locally administered MAC address
(02:00:86:72:00:01) and relies on the switch configuration the stock
firmware left.

**Settings kept in flash.** `/sbin/saveconf` writes the SSH host key and
root's `authorized_keys` as a ustar archive to `/dev/flash5` (erase, write,
then list it back); `saveconf -c` clears it. At boot `.profile` extracts the
archive if there is one and runs `saveconf` only when something changed (a
new host key, or a different `authorized_keys` from tftp), so the flash is
not rewritten every boot. Checked on the device: after a power cycle the
host key was the same and `ssh` connected without a host-key prompt.

**SPI flash: reads, and writes in a scratch window.** `rtflash(4)` drives
the SPI controller at 0xB8001200 (status/data registers at +0x8/+0xc on this
board). The chip is a Winbond W25Q64 (JEDEC ef4017, 8 MB), status register
00. `flash(4)` devices: `/dev/flash0` is the whole chip and `flash1`..`flash4`
the stock partitions (bootloader, userconfig, kernel1, filesystem1), all
read only; `flash5` is a 64 KB scratch window at 0x7f0000, blank in the
stock image, and the only place the driver itself will erase (4 KB sector
erase) or program (256-byte pages). Read back over SSH at about 1.1 MB/s,
the chip matches an earlier backup except for four sectors of userconfig
that the stock firmware rewrites. `tools/flash-write-test.sh` checks blank,
write and read-back, erase, and that a read-only partition refuses writes:
all pass. The status register is never written.

**Web interface.** `webui`, a small HTTP/1.0 server in the memory disk,
serves `http://192.168.1.250/`: status, network settings (address,
netmask, gateway, host name), SSH keys, save, reboot. The first visit
sets the password of user `admin` (bcrypt, kept in flash with the other
settings); after that every page asks for it. Forms are accepted only
from the router's own pages. The pages are the shell script
`/var/www/ui`.

**PCIe: link up.** `rtlpcie(4)` repeats the stock kernel's bring-up
(card reset on GPIO 11, PCIe block reset, PHY parameters for this chip,
revision 0x6333) and finds the Wi-Fi chip at once: `10ec:818b`, the
RTL8192EE, class 0280. There is no pci(4) bus and no Wi-Fi driver yet.

**USB works (h108n-lexra 5adf897a3d11 + disksubr fix).** The RTL8672 has a
standard little-endian EHCI at 0x18021000 with an OHCI companion at
0x18020000, both on IRQ 10. They attach through a new byte-swapping bus
space tag (rtl8672_busle.c). Before the first attach, rtlusb.c enables the
USB IP and PHYs (system registers 0x30c/0x31c) and programs the USB PHY
through EHCI INSNREG05 (base + 0xa4) with the vendor values for chip 0x6333.
A 60 GB stick attaches as sd0 (umass); FFSv2 on the whole disk mounts and
reads at about 10 MB/s and writes at about 2.4 MB/s. The ramdisk has no sd
device nodes yet (made by hand: sd is block 8 / char 8).

**Full userland from a USB stick.** The full build now publishes the whole
Lexra userland as an artifact (`userland`, about 225 MB, no headers, docs or
tests). Unpacked onto an FFS stick (`ssh root@router 'cd /mnt && pax -r -pe'
< userland.tar`), it runs from the ramdisk system once /lib, /usr/lib and
both ld.elf_so paths point into the stick. A boot hook in /etc/h108n.conf
(example: docs/examples/h108n.conf.usb; kept in flash by saveconf) makes the
sd nodes in a small mfs, mounts the stick on /mnt, makes those links and
puts the stick's programs in PATH for the console and ssh sessions.

**Wi-Fi access point with WPA2 (branch h108n-usbwifi).** hostapd from the
USB stick, bridged to the LAN, 802.11g. Two driver changes made it usable:
hardware rate fallback for unicast data (DISDATAFB was set on every frame)
and CCMP in hardware for pairwise keys (CAM slots 4..31; group keys stay in
software). A phone went from 2.7 Mb/s (11b, software CCMP, CPU 75-95% busy)
to 11.8 down / 22.6 up with the CPU about 15% busy. After a flash write the
loader command `w 0xb800311c 0` resets the board through the watchdog.

**Open: a userland crash that depends on code layout.** With extra tools
in the crunched ramdisk binary (grep, head, tail, wc, uname, kill,
hostname, netstat, tr, libbz2), `sh -c 'echo x >&2'` crashed every time
on the device, at the same address, whatever the kernel did with the
caches, the scratchpads or page faults, with good RAM (boot RAM test) and
even with all user memory uncached.  The same binary runs correctly in
an emulator (tools/emu_lzma.py's sibling, work/emush.py), and every
MIPS-I hazard scan of it is clean; small test programs for page-end
loads, delay slots and link registers all pass on the device.  The
registers at the crash fit `_strtoimax` returning straight into
`fixredir`, skipping `number()`.  The Dec 17 program set plus the web
server does not crash, so that is the current ramdisk; the tools come
back one at a time, each tested on the device.

Fixed on the way: the switch NIC's transmit stalls (watchdog), and a
NetBSD/mips bug in cpu_switchto's restartable-atomic-sequence check,
which read and rewrote the saved RA instead of the PC (only CPUs without
LL/SC use RAS, so it went unnoticed).

**Boot loader: understood well enough to plan an install.** The flash starts
with Realtek's "RTL8676 LOADER (LZMA)" V1.0.2 (runs at 0x81e00000). Sending
`1` on the serial line during its 2-second window opens its console
(`<RTL867X>`, `tools/bootcon.py`): `help`, `info` (entry and load address
0x80000000), `r`/`w`/`d` memory, `run`, `load`, `entry`, and `tftp`,
`tftpm`, `xmodem`, `web`. `tftp`, `xmodem` and `web` **write the flash** (a
file of 128 KB or less goes over the boot loader itself); `tftpm` loads to
RAM and boots from there. The console's `reboot` does nothing here: power
cycle instead. The stock image at 0x80000 has a 256-byte ZTE header: magic
`99999999 44444444 55555555 aaaaaaaa`, kernel length and CRC32 at 0x48/0x50
(data from header + 0x100), file system length and CRC32 at 0x54/0x5c
(squashfs at 0x2c0000), partition offsets and sizes at 0x60..0x6c, and a
CRC32 of header bytes 0x14..0xb8 stored at 0xb8. All three checksums were
verified against the flash backup.

**Cache operations are coarse.** Every cache request flushes the whole
cache. Correct, but slow.

**Interrupt routing is copied, not understood.** The routing registers are
written with the vendor kernel's values, and the timer's CPU line is found
at boot by experiment. If another device ends up on the same line as the
timer, the interrupt levels will be wrong.

## What was checked for forbidden instructions

The kernel, the loader, the panel, the ramdisk binary (now with OpenSSH,
checked by every full build, which also fails if it is not static) and the static and
shared C library were disassembled and searched for `lwl`, `lwr`, `swl` and
`swr`: none. The rest of the installed base system was built with the same
flags but was **not** checked program by program.

## What would come next

1. Network: take interrupts (IRQ 15), read the station address.
2. ~~SPI flash: a real install with NetBSD in flash, without the stock Linux.~~
   Done: NetBSD boots from flash on power-on (docs/install-plan.md).
3. Finding the cause of the `init` fault and of the floating point results.
4. A time counter based on the second on-chip timer.
