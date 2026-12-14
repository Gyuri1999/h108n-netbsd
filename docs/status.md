# Status and open problems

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

**Nothing is persistent.** There is no flash driver. The root file system
lives in RAM and the system is loaded from the stock Linux on every boot.

**Network and SSH: first version.** The LAN ports work through `rtsw(4)`,
a driver for the CPU interface of the integrated switch core at 0xB8010000
(the SoC's Fast Ethernet MAC at 0xB8018000 is not clocked on this board).
At boot the memory disk's `.profile` sets rtsw0 to 192.168.1.250/24, makes
an ed25519 host key on the device, fetches root's `authorized_keys` from
the tftp server that served the loader (192.168.1.2:6969), and starts
`sshd` (public keys only) if it got one: `ssh root@192.168.1.250` works.
Limits: rtsw polls from a callout instead of taking interrupts, copies
every frame, uses a fixed locally administered MAC address
(02:00:86:72:00:01) and relies on the switch configuration the stock
firmware left. The host key is new on every boot, since nothing persists
yet.

**SPI flash: read only.** `rtflash(4)` drives the SPI controller at
0xB8001200 (it sends only RDSR, RDID and READ) and attaches `flash(4)`
devices: `/dev/flash0` is the whole 8 MB chip, `flash1`..`flash4` the stock
partitions (bootloader, userconfig, kernel1, filesystem1), all read only.
Read back over SSH (`dd if=/dev/rflash0`, about 1.1 MB/s) it matches an
earlier backup exactly except for four 4 KB sectors in userconfig, which
the stock firmware rewrites. There is no write or erase support yet.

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
2. SPI flash: write and erase (first in a scratch area), then a persistent
   partition for the host key and settings, and finally a real install.
3. Finding the cause of the `init` fault and of the floating point results.
4. A time counter based on the second on-chip timer.
