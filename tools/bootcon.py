#!/usr/bin/env python3
"""Enter the H108N boot loader console over the serial line.

Sends '1' every few milliseconds until the loader prompt <RTL867X>
appears, then runs the given console commands and prints the replies.
Power-cycle the router while it runs.  Needs pyserial.

    bootcon.py /dev/cu.PL2303G-USBtoUART50 log.bin 180 help info

Note: 'screen -X stuff' did not reach the loader at all; this script
writes to the port itself.  Never send the loader's 'tftp', 'xmodem'
or 'web' commands: they write the flash (a file of 128 KB or less
over the boot loader itself).
"""
import sys, time
import serial

port, logname, dur = sys.argv[1], sys.argv[2], float(sys.argv[3])
cmds = sys.argv[4:]
p = serial.Serial(port, 115200, timeout=0.02)
log = open(logname, 'ab')
buf = b''
t0 = time.time()
got = False
while time.time() - t0 < dur:
    if not got:
        p.write(b'1')
    d = p.read(256)
    if d:
        log.write(d)
        log.flush()
        buf = (buf + d)[-20000:]
        if b'RTL867X>' in buf and not got:
            got = True
            print('console reached', flush=True)
            for c in [''] + cmds:
                p.write(c.encode() + b'\r')
                time.sleep(1.5)
            t0 = time.time() - dur + 4
if not got:
    print('no console prompt seen')
print(buf.replace(b'\0', b'').decode('latin1'))
