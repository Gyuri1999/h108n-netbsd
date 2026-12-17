# Booting NetBSD from the boot loader, without Linux and without flash writes

The stock boot loader ("RTL8676 LOADER (LZMA)" V1.0.2) has a serial
console (`tools/bootcon.py`). Its `tftpm` command fetches a file over TFTP
to 0x80300000 (load address 0x80000000 + 0x300000). It then prints
"Boot from file..." but calls the same routine as a normal boot, which
starts the firmware from flash, so the file is never run.

The fix is made in RAM only. The loader runs from RAM at 0x81e00000, and
the console's `w` command writes a word of memory. At 0x81e06c14 the
`tftpm` handler has `jal 0x81e04754` (word `0c7811d5`). Replace it with
`jalr $s3` (word `0260f809`): `$s3` holds the download address. The
instruction before it and the one in its delay slot only set argument
registers, so they do no harm. Write the word through the uncached alias
0xa1e06c14 so that it reaches RAM.

`tftp/h108nb.ram` (built by `loader/build_kboot.sh`) is linked to run at
0x80300000. It works like this:

1. It stops the loader's network DMA.
2. It moves the compressed kernel and stage 2b to the top of RAM.
3. Stage 2b inflates the kernel to 0x80010000 and jumps to it.

Nothing touches the flash, and a power cycle brings back the stock
firmware.

## Network notes

* The router runs no DHCP server while it sits in the boot loader. Give
  the Mac's Ethernet a fixed address:
  `sudo networksetup -setmanual Ethernet 192.168.1.2 255.255.255.0`.
* The loader truncates TFTP file names to 20 characters, so keep names short.
* The loader sends on every LAN port but receives on only one. On the
  other ports, tftpm fails with "lookupARP failed". If that happens, move
  the cable from port to port and run tftpm again.

## Result

First tried on 2026-12-17. tftpm fetched 4148992 bytes. The kernel was
inflated, NetBSD booted, settings were restored from flash, and sshd came
up. The stock Linux never ran, and the flash was not written.

## Steps

1. On the Mac, serve the image on the standard TFTP port. macOS allows
   port 69 without root only on the wildcard address, and `tftpd.py` does
   that by itself:

       python3 -I loader/tftpd.py <dir with h108nb.ram> 69 192.168.1.2

2. Run `tools/ramboot.py <serial port> <log>` and power-cycle the router.
   The script does the following by itself, and stops before the `w` if
   either check fails:

       r 0xa1e06c14            (must show 0c7811d5)
       r 0x81e7ca14            (load address, must show 80000000)
       w 0xa1e06c14 0x0260f809
       tftpm 192.168.1.250 192.168.1.2 h108nb.ram

Never use the console's `tftp`, `xmodem` or `web`: they write the flash.
