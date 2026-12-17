#!/usr/bin/env python3
"""Boot tftp/h108nb.ram from the H108N boot loader, without flash writes.

Enters the loader console (send '1' while the router powers up), checks
the two words described in docs/ramboot.md, patches the tftpm handler in
RAM, runs tftpm and then logs the serial line.  If either check fails it
stops before writing anything.  Needs pyserial; a tftp server must be
serving h108nb.ram on port 69.

    ramboot.py /dev/cu.PL2303G-USBtoUART50 log.bin [seconds]
"""
import re
import sys
import time
import serial

port, logname = sys.argv[1], sys.argv[2]
watch = float(sys.argv[3]) if len(sys.argv) > 3 else 120
p = serial.Serial(port, 115200, timeout=0.02)
log = open(logname, 'ab')


def read_for(sec):
    out = b''
    t = time.time()
    while time.time() - t < sec:
        d = p.read(512)
        if d:
            log.write(d)
            log.flush()
            out += d
    return out.replace(b'\0', b'').decode('latin1')


def cmd(line, sec=1.5):
    p.write(line.encode() + b'\r')
    out = read_for(sec)
    print('>>> %s\n%s' % (line, out.strip()), flush=True)
    return out


buf = b''
t0 = time.time()
while b'RTL867X>' not in buf:
    if time.time() - t0 > 180:
        sys.exit('no console prompt; nothing was written')
    p.write(b'1')
    d = p.read(256)
    if d:
        log.write(d)
        buf = (buf + d)[-4000:]
print('console reached', flush=True)
time.sleep(0.5)
cmd('')

code = cmd('r 0xa1e06c14')
load = cmd('r 0x81e7ca14')
if not re.search(r'0c7811d5', code, re.I) or not re.search(r'80000000', load, re.I):
    sys.exit('unexpected loader contents; nothing was written')

cmd('w 0xa1e06c14 0x0260f809')
if not re.search(r'0260f809', cmd('r 0xa1e06c14'), re.I):
    sys.exit('patch did not read back; not running tftpm')
p.write(b'tftpm 192.168.1.250 192.168.1.2 h108nb.ram\r')
print('tftpm sent, logging for %d s' % watch, flush=True)
print(read_for(watch), flush=True)
