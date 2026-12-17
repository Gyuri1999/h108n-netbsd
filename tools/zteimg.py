#!/usr/bin/env python3
"""Check and build ZTE H108N firmware images.

    zteimg.py check FILE [OFFSET]
    zteimg.py build STUB STUB_ADDR KERNEL KERNEL_ADDR OUT

check: FILE is a flash dump (header at OFFSET, default 0x80000) or an
image file (OFFSET 0).  Prints the header and repeats every test the
stock boot loader makes before it boots an image or accepts it as an
upgrade: magic, fwclass, upgrade key, header CRC32 (bytes 0x14..0xb8,
stored at 0xb8), kernel CRC32 (0x50), file system CRC32 (0x5c),
hardware version byte (0xa0) and the word at 0xcc.  It also checks that
the kernel fills its partition and ends in 0x100 bytes of 0xff: the
loader's upgrade programs only "kernel length" bytes counted from the
header, so it never writes those last 0x100 bytes.  For an image file
it also decodes the LZMA kernel partition.

build: makes an image whose kernel partition decompresses, at the
loader's fixed address 0x80002000, to STUB followed by KERNEL at
KERNEL_ADDR.  The file system partition holds only a small marker.
Layout on the flash, as recorded in the header:

    0x080000  header + kernel partition (0x400000)
    0x480000  file system partition     (0x370000)
    0x7f0000  scratch window, not part of the image (/dev/flash5)

The header is built from scratch.  The vendor's own header carries the
same constant fields: magic, upgrade key 0x250/1, the "THIS IS H108N
VERSION" string, and word 9 at 0xb4.
"""
import lzma
import struct
import sys
import zlib

MAGIC = bytes.fromhex('9999999944444444' '55555555aaaaaaaa')
HDR = 0x100
LOADER_DEST = 0x80002000          # where the loader inflates the kernel
KPART, KSIZE = 0x80000, 0x400000
FPART, FSIZE = 0x480000, 0x370000
SCRATCH = 0x7f0000


def be(b, o):
    return struct.unpack_from('>I', b, o)[0]


def check(img, off):
    h = img[off:off + HDR]
    if h[:16] != MAGIC:
        print('bad magic')
        return False
    ok = True

    def test(name, cond, detail=''):
        nonlocal ok
        print('%-12s %s %s' % (name, 'ok ' if cond else 'BAD', detail))
        ok &= bool(cond)

    klen, hlen, kcrc = be(h, 0x48), be(h, 0x4c), be(h, 0x50)
    flen, foffs, fcrc = be(h, 0x54), be(h, 0x58), be(h, 0x5c)
    koff, ksize, foff, fsize = (be(h, o) for o in (0x60, 0x64, 0x68, 0x6c))
    print('version      %s' % h[0x24:0x40].split(b'\0')[0].decode('latin1'))
    print('kernel       len %#x at +%#x, partition %#x size %#x'
          % (klen, hlen, koff, ksize))
    print('filesystem   len %#x at +%#x, partition %#x size %#x'
          % (flen, foffs, foff, fsize))
    test('fwclass', be(h, 0x18) == 0)
    test('upgrade key', be(h, 0x1c) == 0x250 and be(h, 0x20) == 1)
    c = zlib.crc32(h[0x14:0xb8])
    test('header CRC', c == be(h, 0xb8), '%08x' % c)
    k = img[off + hlen:off + hlen + klen]
    c = zlib.crc32(k)
    test('kernel CRC', c == kcrc and len(k) == klen, '%08x' % c)
    # In a flash dump the file system is at its partition; in a file at
    # the offset the header gives.
    fstart = foff if off == koff else off + foffs
    f = img[fstart:fstart + flen]
    c = zlib.crc32(f)
    test('fs CRC', c == fcrc and len(f) == flen, '%08x at %#x' % (c, fstart))
    test('hw version', h[0xa0] == 0)
    test('word 0xcc', be(h, 0xcc) != 0xffffffff)
    test('fills part.', hlen + klen == ksize
         and img[off + ksize - 0x100:off + ksize] == b'\xff' * 0x100,
         '(loader programs klen bytes from the header: tail must be 0xff)')
    test('layout', hlen + klen <= ksize and koff + ksize <= foff
         and foff + fsize <= 0x800000 and foffs == foff - koff)
    if off == 0:
        end = koff + foffs + flen       # what the loader writes
        test('no scratch', end <= SCRATCH, 'writes flash up to %#x' % end)
        size = struct.unpack_from('<Q', k, 5)[0]
        test('LZMA size', size != 2 ** 64 - 1, '%#x (the loader refuses "unknown")' % size)
        try:
            # liblzma always ends a .lzma stream with an end marker, and
            # newer liblzma rejects a marker after a known size.  The
            # loader stops at the size (tools/emu_lzma.py); decode here
            # with the size marked unknown and compare afterwards.
            try:        # vendor style: known size, no end marker
                out = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(k)
            except lzma.LZMAError:
                out = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(
                    k[:5] + b'\xff' * 8 + k[13:])
            if size != 2 ** 64 - 1:
                test('size match', len(out) == size)
            test('LZMA', True, '%#x bytes at %#x..%#x'
                 % (len(out), LOADER_DEST, LOADER_DEST + len(out)))
            test('below loader', LOADER_DEST + len(out) < 0x81e00000)
        except lzma.LZMAError as e:
            test('LZMA', False, str(e))
    return ok


def build(stub, stub_addr, kernel, kernel_addr, out):
    if stub_addr != LOADER_DEST or kernel_addr <= stub_addr + len(stub):
        sys.exit('stub must sit at %#x, below the kernel' % LOADER_DEST)
    flat = stub + b'\0' * (kernel_addr - stub_addr - len(stub)) + kernel
    z = lzma.compress(flat, format=lzma.FORMAT_ALONE, filters=[{
        'id': lzma.FILTER_LZMA1, 'preset': 9 | lzma.PRESET_EXTREME,
        'dict_size': 1 << 23, 'lc': 3, 'lp': 0, 'pb': 2}])
    # liblzma's .lzma encoder writes "size unknown" (all 0xff) and an end
    # marker; the loader's decoder refuses an unknown size (LzmaDecode
    # returns -3, "failed!" at boot).  Put the real size in, as the
    # vendor's image has it; the decoder then stops at that size.
    z = z[:5] + struct.pack('<Q', len(flat)) + z[13:]
    if HDR + len(z) > KSIZE:
        sys.exit('kernel partition too small: %#x > %#x' % (HDR + len(z), KSIZE))
    used = len(z)
    # The loader's upgrade programs "kernel length" bytes starting at the
    # header, not after it, so the last 0x100 bytes of the kernel never
    # reach the flash.  The vendor pads the kernel with 0xff to fill the
    # partition; the lost bytes are then 0xff, as the erase left them.
    z += b'\xff' * (KSIZE - HDR - len(z))
    fs = b'NetBSD/h108n: no file system here\n'.ljust(0x1000, b'\0')

    h = bytearray(HDR)
    h[0:16] = MAGIC
    struct.pack_into('>II', h, 0x1c, 0x250, 1)            # upgrade key
    h[0x24:0x40] = b'NetBSD-h108n'.ljust(0x1c, b'\0')
    struct.pack_into('>IIIIII', h, 0x48, len(z), HDR, zlib.crc32(z),
                     len(fs), FPART - KPART, zlib.crc32(fs))
    struct.pack_into('>IIII', h, 0x60, KPART, KSIZE, FPART, FSIZE)
    h[0x80:0x96] = b'THIS IS H108N VERSION\0'
    struct.pack_into('>I', h, 0xb4, 9)
    struct.pack_into('>I', h, 0xb8, zlib.crc32(bytes(h[0x14:0xb8])))

    img = bytes(h) + z
    img += b'\xff' * (FPART - KPART - len(img)) + fs
    open(out, 'wb').write(img)
    print('%s: kernel partition %d KB used of %d KB, image %#x bytes'
          % (out, (HDR + used) // 1024, KSIZE // 1024, len(img)))


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'check':
        data = open(a[1], 'rb').read()
        sys.exit(0 if check(data, int(a[2], 0) if len(a) > 2 else 0x80000) else 1)
    if len(a) == 6 and a[0] == 'build':
        build(open(a[1], 'rb').read(), int(a[2], 0),
              open(a[3], 'rb').read(), int(a[4], 0), a[5])
        sys.exit(0)
    sys.exit(__doc__)
