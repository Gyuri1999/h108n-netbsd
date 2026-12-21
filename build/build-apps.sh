#!/bin/sh
#
# build-apps.sh -- cross-build extra programs for the USB stick with the
# Lexra flags, against the headers and libraries of a full build.
#
#   TOOLS    cross tools (nb/tools of a build-all.sh run)
#   SYSROOT  unpacked sysroot.tgz (artifact "sysroot" of full.yml)
#   OUT      output directory; the result is $OUT/apps.tar, laid out for /mnt
#   REPO     this repository (stick-src/), default: the script's parent
#
# Programs: mosquitto (MQTT broker) and mosquitto_pub/_sub, no TLS;
# webui2 (the web interface with streaming uploads); h108nstat (live
# statistics and traffic per device for the dashboard).
# Every binary is checked for lwl/lwr/swl/swr (the Lexra lacks them).

set -eu
: "${TOOLS:?}" "${SYSROOT:?}" "${OUT:?}"
REPO=${REPO:-$(cd "$(dirname "$0")/.." && pwd)}
MOSQ_VER=2.0.22
MOSQ_SHA256=2f752589ef7db40260b633fbdb536e9a04b446a315138d64a7ff3c14e2de6b68

CC="$TOOLS/bin/mipseb--netbsd-gcc"
AR="$TOOLS/bin/mipseb--netbsd-ar"
FLAGS="--sysroot=$SYSROOT -mlexra -D__LEXRA__ -msoft-float -Os"
mkdir -p "$OUT/src" "$OUT/root/usr/pkg/sbin" "$OUT/root/usr/pkg/bin"

echo ">>> mosquitto $MOSQ_VER"
cd "$OUT/src"
curl -sSfL -o mosquitto.tgz "https://mosquitto.org/files/source/mosquitto-$MOSQ_VER.tar.gz"
echo "$MOSQ_SHA256  mosquitto.tgz" | sha256sum -c -
tar xzf mosquitto.tgz
cd "mosquitto-$MOSQ_VER"
M="UNAME=NetBSD CC=$CC AR=$AR CROSS_COMPILE= \
   WITH_TLS=no WITH_TLS_PSK=no WITH_EC=no WITH_CJSON=no WITH_DOCS=no \
   WITH_WEBSOCKETS=no WITH_SRV=no WITH_SOCKS=no WITH_EPOLL=no WITH_SYSTEMD=no \
   WITH_SHARED_LIBRARIES=no WITH_STATIC_LIBRARIES=yes WITH_CONTROL=no \
   WITH_BRIDGE=no WITH_MEMORY_TRACKING=no WITH_STRIP=no"
# shellcheck disable=SC2086
make -C lib $M CFLAGS="$FLAGS" LDFLAGS="--sysroot=$SYSROOT -msoft-float" libmosquitto.a
# shellcheck disable=SC2086
make -C src $M CFLAGS="$FLAGS" LDFLAGS="--sysroot=$SYSROOT -msoft-float" mosquitto
# shellcheck disable=SC2086
make -C client $M CFLAGS="$FLAGS" LDFLAGS="--sysroot=$SYSROOT -msoft-float" static_pub static_sub
cp src/mosquitto "$OUT/root/usr/pkg/sbin/"
cp client/mosquitto_pub client/mosquitto_sub "$OUT/root/usr/pkg/bin/"

echo ">>> webui2 (stick-src/webui2: the web interface with fast uploads)"
"$CC" $FLAGS -static -o "$OUT/root/usr/pkg/sbin/webui2" "$REPO/stick-src/webui2/webui2.c" -lcrypt

echo ">>> h108nstat (stick-src/h108nstat: live statistics and traffic per device)"
"$CC" $FLAGS -static -o "$OUT/root/usr/pkg/sbin/h108nstat" "$REPO/stick-src/h108nstat/h108nstat.c"

echo ">>> checking for instructions the Lexra lacks"
bad=0
for f in "$OUT"/root/usr/pkg/sbin/* "$OUT"/root/usr/pkg/bin/*; do
	n=$("$TOOLS/bin/mipseb--netbsd-objdump" -d "$f" | grep -cE '\s(lwl|lwr|swl|swr)\s' || true)
	echo "$f: $n"
	[ "$n" = 0 ] || bad=1
done
[ $bad = 0 ] || { echo "FAIL: unaligned load/store instructions"; exit 1; }
"$TOOLS/bin/mipseb--netbsd-strip" "$OUT"/root/usr/pkg/sbin/* "$OUT"/root/usr/pkg/bin/*
( cd "$OUT/root" && tar --numeric-owner --owner=0 --group=0 -cf "$OUT/apps.tar" . )
ls -l "$OUT/apps.tar" "$OUT"/root/usr/pkg/*/*
