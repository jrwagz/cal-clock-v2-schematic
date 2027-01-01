#!/bin/sh
# SPDX-License-Identifier: CERN-OHL-P-2.0
# Build the test firmware. Needs uv. The tools go to build/pio: a copy of ~/.platformio if there is one, otherwise a download.
#   ./build.sh            build
#   ./build.sh matrixportal [upload PORT]     the same program for the Adafruit Matrix Portal S3; also matrixportal_bench
#   ./build.sh upload [PORT]     build, then load over USB. Without PORT only if exactly one USB serial port is there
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
env=board
case "${1:-}" in matrixportal | matrixportal_bench) env=$1; shift ;; esac
if [ sdkconfig.defaults -nt sdkconfig.$env ]; then rm -f sdkconfig.$env; fi  # it is made from the defaults
case "${1:-}" in
    "") set -- run -e $env -j 3 ;;
    upload)
        # PlatformIO would pick a port by itself: with two boards on one desk, perhaps the wrong one
        port=${2:-${PLATFORMIO_UPLOAD_PORT:-}}
        if [ -z "$port" ]; then
            if [ $env != board ]; then echo "NOT LOADED: give the port of the Matrix Portal: ./build.sh $env upload PORT" >&2; exit 2; fi
            dev=${BOARD_TEST_DEV:-/dev}  # another folder only for prove.py
            set --
            for p in "$dev"/cu.usb* "$dev"/cu.wchusb* "$dev"/cu.SLAB* "$dev"/ttyUSB* "$dev"/ttyACM*; do if [ -e "$p" ]; then set -- "$@" "$p"; fi; done
            if [ $# -ne 1 ]; then
                echo "NOT LOADED: $# USB serial ports are here, and only one may be: $*" >&2
                echo "Unplug the other boards and adapters, or name the port: ./build.sh upload PORT" >&2
                exit 2
            fi
            port=$1
        fi
        set -- run -e $env -j 3 -t upload --upload-port "$port" ;;
    monitor) set -- device monitor -b 115200 -p "${2:?the port of the serial adapter: ls /dev/cu.*}" ;;
    *) echo "build.sh, build.sh upload [PORT] or build.sh monitor PORT" >&2; exit 2 ;;
esac
exec uvx --python 3.13 --from platformio==6.1.19 platformio "$@"
