# NetBSD on the ZTE ZXHN H108N (Realtek RTL8672, Lexra RLX5281)

[![build](https://github.com/Gyuri1999/h108n-netbsd/actions/workflows/build.yml/badge.svg)](https://github.com/Gyuri1999/h108n-netbsd/actions/workflows/build.yml)

A port of NetBSD 11 to the ZTE ZXHN H108N, a cheap ADSL router with a
Lexra CPU that no stock compiler can target. Its first goal was a shell
prompt on the serial console. It now boots from the router's own flash
and runs a complete home-router firmware. It has a web interface with
live graphs, takes the internet from a USB Wi-Fi adapter, and shares it
over the router's own Wi-Fi and LAN ports. It also blocks ads, keeps
history, talks to Home Assistant over MQTT and serves files from a USB
stick.

![Dashboard](images/ui-dashboard.jpg)

## What it does

| | |
|---|---|
| **Internet source** | A USB Wi-Fi adapter (RTL8822BU, 2.4 and 5 GHz, WPA2 with CCMP in hardware), the built-in radio as a client, a LAN port as WAN, or an upstream router on the LAN |
| **Sharing** | The built-in radio as a WPA2 access point (`H108N`, its own network 192.168.4.0/24), the four LAN ports (192.168.3.0/24), DHCP, NAT with `npf` |
| **Web interface** | Live dashboard, network map, traffic per device, one week of history, settings for everything below. Light and dark theme. Password protected. |
| **Devices** | Fixed addresses, pause or block a device, internet hours per device, new-device alerts, "who is home" (presence) |
| **Wi-Fi** | Channel (with a "quietest channel" hint), hidden network, client isolation, on/off schedule, block list |
| **DNS** | Ad blocking with `unbound` (light or full list, allow and block lists), a choice of upstream (the home router, Quad9, Cloudflare, Google or custom), DNS over TLS, `.lan` names for the devices |
| **Smart home** | MQTT broker (`mosquitto`) or a remote one; the router shows up in Home Assistant with sensors, switches (Wi-Fi, ad blocking), buttons and device trackers |
| **Files** | A USB-stick share at `http://router:8080/` (password protected) and a Files page with drag-and-drop uploads |
| **Tools** | Ping, traceroute, DNS lookup, speed test, Wake-on-LAN, logs, port forwarding, time zone, daily restart, backup and restore |

## Screenshots

| | |
|---|---|
| ![Network map](images/ui-map.jpg) **Network map.** Internet → router → LAN / Wi-Fi → devices. The lines move faster and get thicker with each device's traffic. | ![Devices](images/ui-devices.jpg) **Devices.** Live download and upload per device, a two-minute sparkline, totals, fixed addresses, pause and hours. |
| ![History](images/ui-history.jpg) **History.** One sample a minute for a week: CPU, Wi-Fi, LAN, internet and DNS, with blocked queries. | ![Wi-Fi](images/ui-wifi.jpg) **Wi-Fi.** Access point, hidden network, client isolation and an on/off schedule. |
| ![Internet](images/ui-internet.jpg) **Internet.** Pick the source, scan for networks, port forwarding. | ![DNS and ads](images/ui-dns.jpg) **DNS & ads.** Upstream, DNS over TLS, block lists and counters. |
| ![Smart home](images/ui-home.jpg) **Smart home.** MQTT broker settings and the live state of every topic, Home Assistant discovery. | ![Files](images/ui-files.jpg) **Files.** Browse the USB stick, upload with progress and speed. |

The screenshots use sample data.

## Performance

The CPU is the limit. It is a single Lexra core built for 8-16 Mbit/s ADSL.
These were measured on the device with a phone on the router's access
point, and the internet coming in through the USB adapter on 5 GHz.

| | Download |
|---|---|
| First working version (software CCMP) | ~6 Mbit/s |
| CCMP in hardware, no swap encryption, `npf` only on the uplink | 8.8 Mbit/s |
| Kernel without `DIAGNOSTIC` | **12.3 Mbit/s** |

Under load the CPU is about 97 % busy in interrupt and network code, with
no single hot spot. The profile:

| Part | CPU |
|---|---|
| `npf` (NAT and filtering) | ~10 % |
| copies | 8 % |
| interrupt-level changes | ~7 % |
| `bpf` | 4 % |
| USB cache maintenance | 3.6 % |

The built-in radio is 802.11g, so even a faster CPU would stop at about
20 Mbit/s on that link. Uploads of files to the USB stick reach about
1 MB/s.

## Hardware support

| Works | Driver | Notes |
|---|---|---|
| Serial console, DDB | `com` | 115200 8N1 |
| Timer, interrupts, watchdog reset | board code | 100 Hz; a clock-tick PC sampler (`machdep.prof`) |
| SPI flash | `rtflash`, `flash` | read; writes only to a 64 KB scratch window (settings) |
| LAN switch (4 ports) | `rtsw` | CPU port of the switch core, polled |
| PCIe | `rtlpcie` | root complex, link to the Wi-Fi card |
| Built-in Wi-Fi RTL8192EE | `rtwe` | station, monitor and access point, 802.11g, CCMP in hardware |
| USB 2.0 / 1.1 | `ehci`, `ohci` | byte-swapping bus space for the little-endian controllers |
| USB sticks | `umass`, `sd` | FFS root for the userland, swap |
| USB Wi-Fi RTL8822BU (TP-Link Archer T3U Plus) | `rtwu` | port of Linux rtw88; 2.4 and 5 GHz, CCMP in hardware, Rx stall recovery |

| Missing | |
|---|---|
| ADSL | closed vendor firmware |
| The WAN port | not found on the switch yet; a LAN port can be the WAN |
| 802.11n/ac | NetBSD's `net80211` here has no HT/VHT |
| Real-time clock | none on the board; the time comes from NTP |

## How it fits together

```
flash 0x080000  ZTE header + LZMA kernel (with a 9 MB memory-disk root)
                 └── boots from the stock Realtek loader, no Linux
USB stick /mnt  the full NetBSD userland, settings, web pages, apps, swap
                 └── /etc/h108n.conf (kept in flash) mounts it and runs
                     /mnt/etc/h108n/apply boot
```

- **Kernel and memory disk** live in flash. They hold the serial console,
  SSH, the basic web server, `saveconf` and enough to mount the stick.
- **The USB stick is required.** It carries the NetBSD userland: libraries,
  `hostapd`, `wpa_supplicant`, `dhcpd`, `unbound`, `mosquitto`. It also
  carries the settings, the web pages, the swap, the history and the shared
  files. The router has 32 MB of RAM and 8 MB of flash, so these do not fit
  in the router itself. Without the stick it boots to the basic system on
  192.168.2.250. Do not pull the stick while the router runs.
- **`apply`** (`stick/etc/h108n/apply`) turns the settings file into a
  running router. It starts the uplink, the access point, DHCP, DNS, NAT,
  MQTT, the file share and the statistics daemon. **`sched`** runs every
  minute. It handles the Wi-Fi schedule, device hours, presence, new-device
  alerts, the daily restart, and watchdogs for the web server and the USB
  radio.
- **`webui2`** (`stick-src/webui2`) is the web server. It runs `stick/www/ui`
  as a CGI-like shell script per page and streams file uploads straight to
  the stick. **`h108nstat`** (`stick-src/h108nstat`) writes CPU, memory,
  interface counters and per-device traffic (from `bpf`, headers only) every
  2 s. The dashboard reads that, so `/api` answers in 0.3 s instead of 7 s.

## Repository layout

| Path | What it is |
|---|---|
| [`stick/`](stick/) | The router firmware on the USB stick: `etc/h108n` (settings, `apply`, `sched`, `collect`, ad-block and MQTT scripts) and `www` (the web interface) |
| [`stick-src/`](stick-src/) | C sources of `webui2` and `h108nstat` |
| [`build/`](build/) | `build-all.sh` (toolchain, kernel, ramdisk, userland) and `build-apps.sh` (mosquitto, webui2, h108nstat), Dockerfile |
| [`netbsd/`](netbsd/) | Patches against NetBSD `netbsd-11`: compiler option, Lexra support, board port, ramdisk recipe |
| [`tools/`](tools/) | `zteimg.py` (build and check flash images), `emu_lzma.py` (runs the loader's own LZMA code on an image), `bootcon.py` (loader console), `ramboot.py` |
| [`loader/`](loader/) | Earlier boot paths from the stock Linux, and the tftp server used by the loader |
| [`docs/`](docs/) | Getting root, flash backup, serial console, building, boot chain, install, recovery, status |
| [`dashboard/`](dashboard/), [`panel/`](panel/) | A serial-port dashboard for bring-up, and a small panel for the stock firmware |
| [`tests/hello/`](tests/hello/) | Bare-metal serial test programs from the first bring-up |

The NetBSD changes are commits on the fork
[`Gyuri1999/src`](https://github.com/Gyuri1999/src). The board, Lexra and
LAN work is on `h108n-lexra`, and the Wi-Fi drivers on `h108n-rtwu`.

## Building

CI does everything (`.github/workflows/`):

| Workflow | Output |
|---|---|
| `kernel.yml` | the flash image `h108nb.zte` and its symbol table `netbsd.nm` (artifact `h108nb-ko`) |
| `full.yml` | toolchain, kernel, memory disk, the full userland for the stick, and a sysroot |
| `apps.yml` | `apps.tar`, which holds `mosquitto`, `mosquitto_pub`, `mosquitto_sub`, `webui2` and `h108nstat`, built against the sysroot |

Every binary is disassembled and searched for `lwl`/`lwr`/`swl`/`swr`,
which the Lexra lacks. By hand: [docs/building.md](docs/building.md) and
[`build/`](build/).

## Installing

Read all of [docs/install-plan.md](docs/install-plan.md) and
[docs/recovery.md](docs/recovery.md) first, and keep a full flash backup
([docs/flash-backup.md](docs/flash-backup.md)). In short:

1. Open the loader console over serial (`tools/bootcon.py`, press `1`
   during the 2-second window).
2. Check the image: `tools/zteimg.py check h108nb.zte 0` must pass all of
   the loader's checks. `tools/emu_lzma.py` must decode it with the
   loader's own code, to the same bytes.
3. Flash it with the loader's `tftp` command, which writes only the kernel
   and file-system partitions. Read back the flash at a few offsets and
   compare them with the file.
4. Prepare the stick: FFS, the userland from `full.yml`, `stick/` and
   `apps.tar` unpacked on it, and `/etc/h108n.conf` saved in flash with
   `saveconf`.

The boot loader and the factory settings partition are never written. The
loader console stays the way back to the stock firmware.

## Why this router is awkward

The CPU is a **Lexra** core. It runs the MIPS-I instruction set but leaves
out four instructions that every MIPS compiler and a lot of hand-written
assembly take for granted: `lwl`, `lwr`, `swl` and `swr` (unaligned loads
and stores). Neither stock GCC nor stock NetBSD can target it, and there is
no public documentation for the SoC. Every hardware address used here was
read out of the vendor boot loader and kernel, then checked on the device.

That meant:

- **Compiler**: a new `-mlexra` option for NetBSD's GCC 12 that stops it from
  emitting the four instructions.
- **Kernel and libc assembly**: byte-wise paths in `bcopy.S`, `bcmp.S` and
  `bzero.S` for Lexra.
- **CPU support**: a CPU table entry and Lexra cache control. The cache is
  driven through CP0 register 20 instead of the R3000 cache isolation
  trick. There is also a replacement for the MIPS-I `wbflush()`, which
  spins on a `bc0f` condition this core never provides.
- **Soft float userland**: hard-float COP1 instructions never trap to the
  emulator on this core ([docs/fp-bug-investigation.md](docs/fp-bug-investigation.md)).
- **A NetBSD/mips bug** that this board found. The restartable atomic
  sequence check in `cpu_switchto` read and rewrote the saved RA instead of
  the PC. Only CPUs without LL/SC use RAS, so nobody had noticed.

## Hardware facts

The full table is in [docs/hardware.md](docs/hardware.md).

| | |
|---|---|
| SoC | Realtek RTL8672 (the vendor tree calls it RTL8676) |
| CPU | Lexra RLX5281, PRID `0x0000dc01`, big-endian MIPS-I, 64-entry R3000-style TLB |
| RAM / flash | 32 MB / 8 MB SPI (Winbond W25Q64) at `0xBD000000` |
| Wi-Fi | RTL8192EE on PCIe (2T2R, 2.4 GHz) |
| USB | EHCI `0x18021000`, OHCI `0x18020000`, IRQ 10 |
| UART | 16550A at `0xB8002100`, registers 4 bytes apart, IRQ 13 |
| Timer / watchdog | `0xB8003100` / `0xB800311C` |
| Stock firmware | Linux 2.6.30.9, Realtek RSDK GCC 4.4.7, BusyBox 1.01 |

## Safety

- **This replaces the router's firmware.** Keep a flash backup, and keep it
  private: it contains your Wi-Fi keys and ISP credentials.
- The stock loader's `tftp`, `xmodem` and `web` commands write the flash. A
  file of 128 KB or less goes over the boot loader itself and bricks the
  board. Check the file name and size every time.
- The USB hub can power the router through its USB port. To power-cycle the
  board, unplug both the router's power and the hub's cable.
- This is experimental software for one board revision: hardware
  "H108N V2.5", firmware `V2.5.0_WindT13`. Other revisions may use
  different addresses. You use it at your own risk.

## License

New code in this repository is under the BSD 2-Clause license, see
[LICENSE](LICENSE). The files under `netbsd/patches/` are changes to NetBSD
and GCC sources and carry the licenses of the files they modify. The
`rtwu` driver in the NetBSD fork is ported from Linux rtw88 (GPL-2.0 OR
BSD-3-Clause), and it carries the RTL8822B firmware under Realtek's own
licence.

No vendor firmware, binaries or documentation are included in this
repository.
