#!/usr/bin/env python3
"""Run the stock boot loader's own LZMA routine on a ZTE image.

    emu_lzma.py LOADER IMAGE [EXPECTED]

LOADER is the boot loader's unpacked code: the LZMA stream at offset
0x6020 of flash 0x0..0x20000, decompressed. It runs at 0x81e00000 and is
not in this repo, since it is the vendor's. The script emulates the
routine at 0x81e0c6e4 with Unicorn: (dest 0x80002000, &size, kernel
partition, length), with malloc and free stubbed. It prints the
routine's return value, where 0 is what the loader needs to boot. If
EXPECTED is given, it also compares the output with that file. Needs
the Python packages unicorn and pyserial.

This found the second install failure (-3: the .lzma header said "size
unknown") before a third flash write.
"""
import sys,struct,time
from unicorn import *
from unicorn.mips_const import *
loader=open(sys.argv[1],'rb').read(); img=open(sys.argv[2],'rb').read()
klen=struct.unpack_from('>I',img,0x48)[0]; src=img[0x100:0x100+klen]
mu=Uc(UC_ARCH_MIPS,UC_MODE_MIPS32+UC_MODE_BIG_ENDIAN)
# kseg0 addresses are unmapped segments: unicorn strips them to physical
def m(a,sz): mu.mem_map(a&0x1fffffff,sz)
LB=0x81e00000; m(LB,0x100000); mu.mem_write(LB&0x1fffffff,loader)
OUT=0x80002000; m(0x80000000,0x1000000)
SRC=0x82000000; m(SRC,0x800000); mu.mem_write(SRC&0x1fffffff,src)
HEAP=0x83000000; m(HEAP,0x400000); heap=[HEAP]
STK=0x81ef0000; END=0x81efff00
mu.reg_write(UC_MIPS_REG_SP,STK); mu.reg_write(UC_MIPS_REG_GP,0x81e1c1c0); mu.reg_write(UC_MIPS_REG_RA,END)
mu.reg_write(UC_MIPS_REG_A0,OUT); mu.reg_write(UC_MIPS_REG_A1,STK+0x100); mu.reg_write(UC_MIPS_REG_A2,SRC); mu.reg_write(UC_MIPS_REG_A3,klen)
def hook(mu,addr,size,u):
    if addr==0x81e01378:      # malloc(a0)
        n=mu.reg_read(UC_MIPS_REG_A0); p=heap[0]; heap[0]+=(n+15)&~15
        mu.mem_write(p&0x1fffffff,b'\0'*n)
        mu.reg_write(UC_MIPS_REG_V0,p); mu.reg_write(UC_MIPS_REG_PC,mu.reg_read(UC_MIPS_REG_RA))
    elif addr==0x81e01340:    # free
        mu.reg_write(UC_MIPS_REG_PC,mu.reg_read(UC_MIPS_REG_RA))
mu.hook_add(UC_HOOK_CODE,hook,begin=0x81e01340,end=0x81e01380)
t=time.time()
try: mu.emu_start(0x81e0c6e4,END,timeout=0)
except UcError as e: print('emu error',e,hex(mu.reg_read(UC_MIPS_REG_PC)))
v0=mu.reg_read(UC_MIPS_REG_V0); n=struct.unpack('>I',mu.mem_read((STK+0x100)&0x1fffffff,4))[0]
print('loader LZMA returned %d (0 = ok), size field %#x, %.1fs'%(v0 if v0<0x80000000 else v0-2**32,n,time.time()-t))
if v0==0 and len(sys.argv)>3:
    want=open(sys.argv[3],'rb').read()
    got=bytes(mu.mem_read(OUT&0x1fffffff,len(want)))
    print('output equals expected flat image:',got==want)
