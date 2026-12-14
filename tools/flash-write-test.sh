#!/bin/sh
# Erase/program/read-back test of rtflash's scratch partition (/dev/flash5,
# the last 64 KB of the chip), run from the Mac over SSH.
#
#   sh tools/flash-write-test.sh [key]
#
# Steps: show the driver's boot lines; check the scratch area reads blank;
# write a 4 KB pattern and read it back; erase the area and check it is
# blank again; check that a read-only partition refuses a write.
# Each step prints PASS or FAIL. The pattern is not secret.
set -u
KEY=${1:-$HOME/.ssh/h108n_ed25519}
HOST=root@192.168.1.250
CTL=/tmp/h108n-ssh-$$
# The router makes a new host key at every boot (nothing persists yet), so
# this test does not record or check it. Use it only on the direct cable.
SSH="ssh -b 192.168.1.2 -i $KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ControlMaster=auto -o ControlPath=$CTL -o ControlPersist=120"
PAT=$(mktemp)
trap 'rm -f "$PAT"; ssh -o ControlPath=$CTL -O exit $HOST 2>/dev/null' EXIT

python3 -I -c "import sys; sys.stdout.buffer.write(bytes((i*7+3)&0xff for i in range(4096)))" > "$PAT"

FF64K=71189f7fb6aed638640078fba3a35fda6c39c8962e74dcc75935aac948da9063
PAT4K=7486da8f1e13943fae21a0b043f1e99640d7d8ebafb25266478b5cddae1272b5

sum() { shasum -a 256 | cut -d' ' -f1; }
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1 (got ${2%"${2#????????????????}"}...)"; fi; }

echo "== driver"
$SSH $HOST '/sbin/dmesg | while read l; do case "$l" in *flash*) echo "  $l";; esac; done' || exit 1

echo "== tests"
check "scratch reads blank" "$($SSH $HOST '/bin/dd if=/dev/rflash5 bs=64k 2>/dev/null' | sum)" $FF64K

$SSH $HOST '/bin/dd of=/dev/rflash5 bs=4096 count=1 2>&1' < "$PAT" | sed 's/^/  /'
check "4 KB pattern reads back" "$($SSH $HOST '/bin/dd if=/dev/rflash5 bs=4096 count=1 2>/dev/null' | sum)" $PAT4K

$SSH $HOST '/usr/sbin/flashctl /dev/flash5 erase 0 0x10000 2>&1' | sed 's/^/  /'
check "erased area reads blank" "$($SSH $HOST '/bin/dd if=/dev/rflash5 bs=64k 2>/dev/null' | sum)" $FF64K

# The offset lands inside the scratch window (filesystem1 + 0x53f000 =
# 0x7ff000), so even if the read-only flag failed nothing else is touched.
if $SSH $HOST '/bin/dd of=/dev/rflash4 bs=4096 count=1 seek=1343 2>/dev/null' < "$PAT"; then
	echo "FAIL  read-only partition accepted a write"
else
	echo "PASS  read-only partition refuses writes"
fi
