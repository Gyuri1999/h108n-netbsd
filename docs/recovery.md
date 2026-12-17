# Getting the stock firmware back

The boot loader (0x0..0x20000) and userconfig (0x20000..0x80000) are never
written. As long as the boot loader is intact, the two partitions an
install changes can always be rewritten. Those are kernel1
(0x80000..0x2c0000) and filesystem1 (0x2c0000..0x800000).

## The recovery image

Cut the flash range 0x80000..0x800000 from the original flash backup.
This repo does not include it: it is the vendor's firmware, and it stays
private with the backup.

    sha256 35debf43b0d9f009bc44739ac0084978e9d5d78e81cb2606c1ff0aa52d7f0927
    size   0x780000

`tools/zteimg.py check <image> 0` must report three good CRCs (header
1beab8b3, kernel 1b2f3dc2, file system 8b4ade17). The image matches the
later dump byte for byte, apart from the scratch window, which is
blank in the original.

## Path A: the boot loader's own upgrade

The loader's `tftp` (and `web`) command takes a file of this form: a
"version file". It is recognised because the first word is not the
loader's own 0x100000ff and the size is below 16 MB. The loader then
checks the following:

* upgrade key: header words 0x1c = 0x250 and 0x20 = 1;
* header CRC32 over bytes 0x14..0xb8, stored at 0xb8;
* kernel CRC32 (0x50) and file system CRC32 (0x5c).

It then writes the file system from file offset 0x58 (0x240000) to
flash 0x68 (0x2c0000), and the header and kernel from the start of the
file to flash 0x60 (0x80000). The recovery image above has exactly this
layout: it is the flash range itself.

**Tested on 2026-12-17.** The recovery image, served as `stock.bin`,
was written over itself. The loader printed "version file", then
erased and programmed the file system (0x2C0000, flen 3518464, erasing
the whole 0x540000 partition), then the kernel partition (0x80000,
0x240000). It ended with "Flashing OK!". After a power cycle the stock
firmware booted as before.

Notes:

* The loader erases whole partitions as the image header gives them.
  The stock header's file system partition runs to 0x800000, so going
  back to stock also clears the scratch window (the saved SSH keys).
* File names are truncated to 20 characters.
* The console's `reboot` does nothing: power-cycle instead, from the
  power switch. Do not press the reset button, which is a factory
  reset in the stock firmware. A file of
**128 KB or less** sent the same way is written over the **boot loader
itself**, so always check the file name and size first.

    (Mac)     python3 -I loader/tftpd.py <dir> 69 192.168.1.2
    (console) tftp 192.168.1.250 192.168.1.2 <recovery image>

## Path B: from NetBSD booted in RAM

`tools/ramboot.py` starts NetBSD from the loader without using the flash
(docs/ramboot.md). A kernel whose rtflash(4) allows writing kernel1 and
filesystem1 could then write the recovery image back with `dd`. That
needs a separate kernel option, and does not exist yet.
