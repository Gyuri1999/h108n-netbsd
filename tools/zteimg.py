#!/usr/bin/env python3
"""Check (and later build) ZTE H108N firmware images.

    zteimg.py check FILE [OFFSET]

FILE is a flash dump (header at OFFSET, default 0x80000) or a file that
starts with the header (OFFSET 0).  Prints the header fields and checks
its three CRC32s: the header (bytes 0x14..0xb8, stored at 0xb8), the
kernel (stored at 0x50, over the data after the 0x100-byte header) and
the file system (stored at 0x5c, over the squashfs).
"""
import struct
import sys
import zlib

HDR = 0x100


def be(b, o):
    return struct.unpack_from('>I', b, o)[0]


def check(img, off):
    h = img[off:off + HDR]
    ok = True
    if h[:16] != bytes.fromhex('9999999944444444' '55555555aaaaaaaa'):
        print('bad magic'); return False
    klen, hlen, kcrc = be(h, 0x48), be(h, 0x4c), be(h, 0x50)
    flen, fcrc = be(h, 0x54), be(h, 0x5c)
    koff, ksize, foff, fsize = (be(h, o) for o in (0x60, 0x64, 0x68, 0x6c))
    print('version     %s' % h[0x24:0x40].split(b'\0')[0].decode('latin1'))
    print('header size %#x' % hlen)
    print('kernel      len %#x, partition %#x size %#x' % (klen, koff, ksize))
    print('filesystem  len %#x, partition %#x size %#x' % (flen, foff, fsize))
    c = zlib.crc32(h[0x14:0xb8])
    print('header CRC  %08x stored %08x %s' % (c, be(h, 0xb8), 'ok' if c == be(h, 0xb8) else 'BAD'))
    ok &= c == be(h, 0xb8)
    k = img[off + hlen:off + hlen + klen]
    c = zlib.crc32(k)
    print('kernel CRC  %08x stored %08x %s' % (c, kcrc, 'ok' if c == kcrc else 'BAD'))
    ok &= c == kcrc
    # In a flash dump the file system sits in its own partition; in a file
    # it follows the kernel partition.
    fstart = foff if off == koff else off + (foff - koff)
    f = img[fstart:fstart + flen]
    c = zlib.crc32(f)
    print('fs CRC      %08x stored %08x %s (at %#x, %s)' % (c, fcrc, 'ok' if c == fcrc else 'BAD',
          fstart, f[:4].decode('latin1')))
    ok &= c == fcrc
    return ok


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] != 'check':
        sys.exit(__doc__)
    data = open(sys.argv[2], 'rb').read()
    off = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x80000
    sys.exit(0 if check(data, off) else 1)
