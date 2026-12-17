# Installing NetBSD to the flash: plan (Stage 3)

No script in this repo writes kernel1 or filesystem1. Every flash
write below is typed by hand in the boot loader console, and only after
the owner has agreed to that specific step.

## What is known (verified)

* **Stage 0:** the boot loader console can be reached over serial
  (`tools/bootcon.py`). It is the recovery path, and the install never
  touches it (flash 0x0..0x20000).
* **Stage 1:** NetBSD boots from the loader in RAM (`tools/ramboot.py`,
  docs/ramboot.md). The loader's network, the serial line and the
  kernel all work without Linux.
* **Stage 2:** a recovery image of the stock firmware exists (private).
  It matches the backup byte for byte and passes every loader check.
* **How the loader boots** (read from its code):
  1. It finds an image with the ZTE magic at 0xbd080000.
  2. It checks fwclass, the header CRC, the kernel CRC, the hardware
     version byte and the file system CRC.
  3. It LZMA-decompresses the kernel partition to 0x80002000 and jumps
     there.

  The stock kernel partition is a standard LZMA "alone" stream.

## The NetBSD image (`tftp/h108nb.zte`, built by CI)

| Flash | Content |
|---|---|
| 0x080000 | ZTE header, built by `tools/zteimg.py` |
| 0x080100 | LZMA: `flashboot` stub at 0x80002000, padding, NetBSD kernel at 0x80010000 |
| 0x480000 | 4 KB marker (file system partition; the loader requires one) |
| 0x7f0000 | scratch window with the saved SSH keys: **not written** |
| 0x000000..0x080000 | boot loader and userconfig: **not written** |

`zteimg.py check` repeats all of the loader's tests and decodes the LZMA.
The stub does what stage 2b did on the RAM path: it stops the watchdog
and the network DMA, flushes the caches and jumps.

## Steps

**3a. Rehearse the recovery (flash write, same bytes). DONE 2026-12-17: "Flashing OK!", and the stock firmware boots.**
1. In the loader console, `tftp` the stock recovery image. The loader
   rewrites kernel1/filesystem1 with exactly what is already there.
2. Power-cycle: the stock firmware must come up as before.

This proves path A of docs/recovery.md before we depend on it.

**3b. Install (flash write).**
1. `tools/zteimg.py check h108nb.zte 0` must be all ok.
2. Check the file size: it is far above 128 KB, so the loader treats it
   as firmware, not as a boot loader.
3. In the console: `tftp 192.168.1.250 192.168.1.2 h108nb.zte`.
4. Power-cycle. Expected: "Found image at 0xbd080000", "ok!",
   "h108n flashboot", the NetBSD boot, and sshd with the keys from flash.

**First attempt at 3b (2026-12-17):** "Flashing OK!", but at boot the
loader said "kernel crc error!" and stopped at its console. Nothing was
damaged. Reading the flash back (NetBSD booted in RAM, `dd` of
/dev/rflash0) showed the image correct except for the last 0x100 bytes
of the kernel, which were still 0xff. The loader's upgrade programs
"kernel length" bytes counted from the start of the file, header
included, so it always drops the kernel's last 0x100 bytes. The vendor
image avoids this because its kernel fills the partition with a 0xff
tail. `zteimg.py build` now does the same, and `check` tests for it.

**Second attempt (2026-12-17):** the loader accepted the image ("Found
image", "validImgNum: 1"), but decompression failed ("failed!"). It
then went to "Listening..." on 192.168.1.254. The cause is that
liblzma's .lzma encoder writes the uncompressed size as unknown
(all 0xff) and ends the stream with an end marker, and the loader's
LZMA SDK decoder returns an error for an unknown size. `zteimg.py build`
now writes the real size, as the vendor image has it, and `check` fails
an unknown size.

**Third attempt (2026-12-17): NetBSD boots from flash.** Two more
problems showed on the way, both fixed:
- After inflating, the loader overwrites the start of the image at
  0x80002000. A diagnostic stub there printed three characters and
  died 0x60 bytes in, so the watchdog reset the board and the loader
  booted again, in a loop. The stock kernel keeps only a jump there,
  followed by 1 KB of zeros. The image now does the same: `j 0x80008000`
  at 0x80002000, zeros, the stub at 0x80008000, the kernel at
  0x80010000.
- Before it jumps, the loader powers down the PHYs of ports 1-4 (BMCR
  power-down) and changes their port control registers (sets bit 25,
  clears bit 0 of 0xbb804108..0xbb804114). The RAM boot path never does
  this, so the link stayed down only when booting from flash. `rtsw`
  now undoes both at attach; it prints "port N: pcr ... -> on".

The result: power on, then "ok!", "h108n flashboot: jumping to
80010000", NetBSD, "settings restored from flash", and sshd after about
24 s. The link comes up and the board answers ping. Stock Linux is no
longer in the flash; `stock.bin` (step 3a) puts it back.

**3c. Back to stock, any time:** step 3a with the recovery image.

## What can go wrong

| Problem | Result | Way out |
|---|---|---|
| Power lost while writing | kernel1/filesystem1 half written; the loader finds no image | Console still works: repeat the write |
| Image rejected at boot | Loader prints the failing check and falls back to its console or net boot | Recovery image via console |
| Stub or kernel hangs | Serial shows how far it got | Power-cycle, `1`, recovery image or `ramboot.py` |
| Wrong file sent with `tftp` (≤128 KB) | **Boot loader overwritten: only a flash programmer helps** | Prevent it: check name and size before every `tftp` |
