#!/bin/sh
# SPDX-License-Identifier: CERN-OHL-P-2.0
# Build the test firmware. Needs uv. The tools go to build/pio: a copy of ~/.platformio if there is one, otherwise a download.
#   ./build.sh            build
#   ./build.sh upload     build, then load over USB (plug the board into this computer first)
#   ./build.sh monitor /dev/cu.usbserial-XXXX     the serial line at TP8 and TP9 (Ctrl+C ends it)
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
export PLATFORMIO_CORE_DIR="$root/build/pio" PLATFORMIO_BUILD_DIR="$root/build/fw" PLATFORMIO_LIBDEPS_DIR="$root/build/libdeps"
export PLATFORMIO_SETTING_ENABLE_TELEMETRY=no
if [ ! -d "$PLATFORMIO_CORE_DIR" ]; then
    mkdir -p "$root/build"
    if [ -d "$HOME/.platformio" ]; then cp -Rc "$HOME/.platformio" "$PLATFORMIO_CORE_DIR" 2>/dev/null || cp -R "$HOME/.platformio" "$PLATFORMIO_CORE_DIR"; fi
fi
export PATH="$PLATFORMIO_CORE_DIR/penv/bin:$PATH"
cd "$here"
if [ sdkconfig.defaults -nt sdkconfig.board ]; then rm -f sdkconfig.board; fi  # it is made from the defaults
case "${1:-}" in
    "") set -- run -j 3 ;;
    upload) set -- run -j 3 -t upload ;;
    monitor) set -- device monitor -b 115200 -p "${2:?the port of the serial adapter: ls /dev/cu.*}" ;;
    *) echo "build.sh, build.sh upload or build.sh monitor PORT" >&2; exit 2 ;;
esac
exec uvx --python 3.13 --from platformio==6.1.19 platformio "$@"
