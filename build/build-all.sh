#!/bin/sh
# Reproducible build of the H108N/Lexra NetBSD port.
#
# Clones the NetBSD fork branch that carries the Lexra patches as commits,
# cross-builds the toolchain and the RTL8672 kernel, and checks that no
# forbidden Lexra instruction (lwl/lwr/swl/swr) slipped into the kernel.
#
# With FULL=1 it also builds the memory-disk kernel (RTL8672_MD) and, if a
# checkout of this repo is given in REPO, the loader module (tftp/h108nb.ko).
#
# Runs on Linux (incl. CI and the Docker image here) and on the BSDs. On
# macOS use a case-sensitive volume for WORK; Linux is case-sensitive already.
#
# Env knobs (all optional):
#   FORK_URL  NetBSD fork (default https://github.com/Gyuri1999/src.git)
#   BRANCH    branch with the port    (default h108n-lexra)
#   WORK      build directory         (default ./nb)
#   JOBS      parallelism             (default: CPU count)
#   FULL      1 = also ramdisk + MD kernel + loader (default 0)
#   REPO      path to a checkout of h108n-netbsd (needed for the loader)
#   RAMDISK_FS with FULL=1: reuse this memory-disk image instead of building
#             userland and the ramdisk (kernel/driver changes only; fast)
set -eu
RAMDISK_FS="${RAMDISK_FS:-}"

FORK_URL="${FORK_URL:-https://github.com/Gyuri1999/src.git}"
BRANCH="${BRANCH:-h108n-lexra}"
WORK="${WORK:-$PWD/nb}"
JOBS="${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"
FULL="${FULL:-0}"
REPO="${REPO:-}"

SRC="$WORK/src"; OBJ="$WORK/obj"; TOOLS="$WORK/tools"
TAB=$(printf '\t')
mkdir -p "$WORK"

if [ ! -d "$SRC/.git" ]; then
  echo ">>> cloning $FORK_URL @ $BRANCH (depth 1)"
  git clone --depth 1 --branch "$BRANCH" "$FORK_URL" "$SRC"
fi
cd "$SRC"

echo ">>> [1/4] cross toolchain"
./build.sh -U -j"$JOBS" -m evbmips-eb -O "$OBJ" -T "$TOOLS" tools

echo ">>> [2/4] -mlexra present in the cross gcc?"
"$TOOLS/bin/mipseb--netbsd-gcc" --target-help 2>/dev/null | grep -i lexra \
  || { echo "FAIL: -mlexra option missing from the cross compiler"; exit 1; }

echo ">>> [3/4] RTL8672 kernel"
./build.sh -U -u -j"$JOBS" -m evbmips-eb -O "$OBJ" -T "$TOOLS" kernel=RTL8672
K="$OBJ/sys/arch/evbmips/compile/RTL8672/netbsd"

echo ">>> [4/4] forbidden-instruction check (must be 0)"
n=$("$TOOLS/bin/mipseb--netbsd-objdump" -d "$K" \
      | grep -c -E "${TAB}(lwl|lwr|swl|swr)${TAB}" || true)
echo "forbidden instructions in kernel: $n"
[ "$n" = "0" ] || { echo "FAIL: forbidden Lexra instruction in the kernel"; exit 1; }
echo ">>> OK: clean kernel at $K"

if [ "$FULL" != "1" ]; then
  echo ">>> done (tools + RTL8672 kernel). Set FULL=1 for ramdisk + loader."
  exit 0
fi

if [ -n "$RAMDISK_FS" ]; then
  echo ">>> [full] reusing memory-disk image $RAMDISK_FS (kernel-only rebuild)"
else
echo ">>> [full] userland distribution with Lexra flags (soft-float)"
# MKSOFTFLOAT=yes: the Lexra has no FPU, and its COP1 arithmetic does not
# reach the kernel's FP emulator (results come back untouched). Soft-float
# userland never emits COP1 instructions; libgcc does the math in integer
# code, which is also faster than trap-and-emulate.
./build.sh -U -u -j"$JOBS" -m evbmips-eb -O "$OBJ" -T "$TOOLS" \
    -V CPUFLAGS="-mlexra -D__LEXRA__" \
    -V MKSOFTFLOAT=yes \
    -V MKCXX=no -V MKMAN=no -V MKDOC=no -V MKINFO=no -V MKHTML=no -V MKNLS=no \
    -V MKKERBEROS=no -V MKLDAP=no -V MKPAM=no -V MKYP=no -V MKLLVM=no \
    -V MKX11=no -V MKGDB=no -V MKGCCCMDS=no -V MKBINUTILS=no -V MKRUMP=no \
    distribution || echo "(checkflist may fail with these MK* off; everything is built — continuing)"

# Full userland for a USB stick: everything the distribution built, minus
# headers, tests and docs.  Unpacked on the router onto the stick.
DD=$(ls -d "$OBJ"/destdir.evbmips* 2>/dev/null | head -1)
if [ -n "$DD" ] && [ -d "$DD/usr/bin" ]; then
  ( cd "$DD" && tar --numeric-owner --owner=0 --group=0 -cf "$WORK/userland.tar" \
      --exclude=./usr/include --exclude=./usr/tests --exclude=./usr/share/doc \
      --exclude=./usr/share/man --exclude=./usr/share/info --exclude=./usr/share/examples \
      --exclude='*.a' --exclude='*_p.a' --exclude='*_pic.a' . ) &&
    ls -l "$WORK/userland.tar"
fi
# Headers and libraries for cross-building extra programs (build/build-apps.sh)
if [ -n "$DD" ] && [ -d "$DD/usr/include" ]; then
  ( cd "$DD" && tar --numeric-owner --owner=0 --group=0 -czf "$WORK/sysroot.tgz" \
      --exclude='*_p.a' --exclude='*_pic.a' ./usr/include ./usr/lib ./lib ) &&
    ls -l "$WORK/sysroot.tgz"
fi

echo ">>> [full] ramdisk"
( cd etc && "$TOOLS/bin/nbmake-evbmips-eb" obj MAKEDEV )
( cd distrib/evbmips/rtl8672ramdisk && "$TOOLS/bin/nbmake-evbmips-eb" obj dependall )
RAMDISK_FS="$OBJ/distrib/evbmips/rtl8672ramdisk/ramdisk.fs"
RB="$OBJ/distrib/evbmips/rtl8672ramdisk/ramdiskbin"
n=$("$TOOLS/bin/mipseb--netbsd-objdump" -d "$RB" \
      | grep -c -E "${TAB}(lwl|lwr|swl|swr)${TAB}" || true)
echo "forbidden instructions in the ramdisk binary: $n"
[ "$n" = "0" ] || { echo "FAIL: forbidden Lexra instruction in the ramdisk"; exit 1; }
if "$TOOLS/bin/mipseb--netbsd-readelf" -l "$RB" | grep -q INTERP; then
  echo "FAIL: the ramdisk binary is dynamically linked (no ld.elf_so on the ramdisk)"; exit 1
fi
ls -l "$RB" "$RAMDISK_FS"
cp "$RAMDISK_FS" "$WORK/ramdisk.fs"	# kept for kernel-only rebuilds
# The same crunched binary with its symbols, for reading crash addresses
# (the image holds the stripped one; relinking gives identical code).
( cd "$OBJ/distrib/evbmips/rtl8672ramdisk" && rm -f ramdiskbin &&
  "$TOOLS/bin/nbmake-evbmips-eb" -f ramdiskbin.mk ramdiskbin &&
  cp ramdiskbin "$WORK/ramdiskbin.debug" ) ||
  echo "warning: no symbol copy of the ramdisk binary"
fi

echo ">>> [full] RTL8672_MD kernel"
./build.sh -U -u -j"$JOBS" -m evbmips-eb -O "$OBJ" -T "$TOOLS" kernel=RTL8672_MD
KM="$OBJ/sys/arch/evbmips/compile/RTL8672_MD"
cp "$KM/netbsd" "$KM/netbsd.md"
"$TOOLS/bin/mipseb--netbsd-mdsetimage" -v "$KM/netbsd.md" "$RAMDISK_FS"
# symbol table for reading ddb backtraces (ddb has no symbols here)
[ -n "$REPO" ] && mkdir -p "$REPO/loader/tftp" &&
    "$TOOLS/bin/mipseb--netbsd-nm" -n "$KM/netbsd.md" > "$REPO/loader/tftp/netbsd.nm" || true
echo ">>> OK: memory-disk kernel at $KM/netbsd.md"

if [ -n "$REPO" ] && [ -d "$REPO/loader" ]; then
  echo ">>> [full] loader module h108nb.ko"
  ( cd "$REPO/loader" && TOOLS="$TOOLS/bin" sh build_kboot.sh "$KM/netbsd.md" )
  echo ">>> OK: loader at $REPO/loader/tftp/h108nb.ko"
else
  echo ">>> skipping loader (set REPO=/path/to/h108n-netbsd to build it)"
fi
echo ">>> full build done"
