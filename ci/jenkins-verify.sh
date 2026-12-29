#!/bin/sh
# Host-side checks run by Jenkins pr-check (see cloudstack.build.yaml).
# Run from anywhere: sh ci/jenkins-verify.sh
# REQUIRE_EMULATOR=1, REQUIRE_SCREEN=1: fail instead of skipping (README.md).
set -eu

cd "$(dirname "$0")/.."
src=$(pwd)

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir "$work/home"
export HOME="$work/home"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy PYTHONDONTWRITEBYTECODE=1

# Pods report the host's cores: cap the default to avoid running out of memory.
if [ -z "${JOBS:-}" ]; then
	JOBS=$(getconf _NPROCESSORS_ONLN)
	[ "$JOBS" -le 4 ] || JOBS=4
fi

SDL2_VERSION=2.30.9
SDL2_URL=${SDL2_URL:-https://github.com/libsdl-org/SDL/releases/download/release-$SDL2_VERSION/SDL2-$SDL2_VERSION.tar.gz}
SDL2_SHA256=24b574f71c87a763f50704bbb630cbe38298d544a1f890f099a4696b1d6beba4

skips="$work/skips"
: > "$skips"
skip() {
	echo "SKIP $*" | tee -a "$skips"
}
die() {
	echo "ERROR: $*" >&2
	exit 1
}

echo "== Python: compile check =="
python3 -c "import os
[compile(open(os.path.join(r, f), 'rb').read(), os.path.join(r, f), 'exec')
 for d in ('tools', 'python-ui') for r, _, fs in os.walk(d) for f in fs if f.endswith('.py')]"

python_counts=
for suite in tools/devbench tools/games; do
	echo "== Python: unit tests in $suite =="
	rc=0
	python3 -m unittest discover -v -s "$suite" -p 'test_*.py' > "$work/unittest.log" 2>&1 || rc=$?
	cat "$work/unittest.log"
	[ "$rc" -eq 0 ] || die "unit tests in $suite failed"
	ran=$(grep '^Ran ' "$work/unittest.log")
	result=$(grep '^OK' "$work/unittest.log" | tail -n 1)
	python_counts="$python_counts
  $suite: $ran: $result"
done
skip "tools/devbench/ui/test_*.py: need Playwright and Chromium"
skip "examples/interact/tests/*.sh: need a TOS/EmuTOS image and an m68k cross compiler"

mode=full
prefix=
if pkg-config --exists sdl2 2>/dev/null || pkg-config --exists sdl3 2>/dev/null ||
   command -v sdl2-config >/dev/null 2>&1; then
	echo "== SDL: using the system installation =="
else
	echo "== SDL: none installed, fetching SDL2 $SDL2_VERSION =="
	# Exit status: 0 verified, 3 download failed, 4 checksum mismatch.
	rc=0
	python3 - "$SDL2_URL" "$work/sdl2.tar.gz" "$SDL2_SHA256" "$work/download-error" <<'PY' || rc=$?
import hashlib, http.client, sys, time, urllib.request

url, dest, want, errfile = sys.argv[1:]
for attempt in range(3):
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        break
    except (OSError, http.client.HTTPException) as error:
        print("download attempt %d failed: %s" % (attempt + 1, error))
        with open(errfile, "w") as f:
            f.write(str(error))
        if attempt < 2:
            time.sleep(5)
else:
    sys.exit(3)
got = hashlib.sha256(data).hexdigest()
if got != want:
    print("SHA-256 mismatch for %s: got %s, want %s" % (url, got, want))
    sys.exit(4)
with open(dest, "wb") as f:
    f.write(data)
PY
	case $rc in
	0)
		mkdir "$work/sdlsrc"
		tar -xzf "$work/sdl2.tar.gz" -C "$work/sdlsrc"
		cmake -S "$work/sdlsrc/SDL2-$SDL2_VERSION" -B "$work/sdlbuild" \
			-DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$work/sdl" \
			-DSDL_STATIC=OFF -DSDL_TEST=OFF
		cmake --build "$work/sdlbuild" -j "$JOBS"
		cmake --install "$work/sdlbuild"
		prefix="$work/sdl"
		;;
	3)
		reason="no SDL2 and the pinned source could not be downloaded: $(cat "$work/download-error")"
		[ "${REQUIRE_EMULATOR:-}" != 1 ] || die "REQUIRE_EMULATOR=1: $reason"
		mode=host-tests-only
		;;
	*)
		die "fetching SDL2 failed (status $rc)"
		;;
	esac
fi

echo "== CTest: configure and build ($mode) =="
build="$work/build"
if [ "$mode" = full ]; then
	cmake -S "$src" -B "$build" ${prefix:+"-DCMAKE_PREFIX_PATH=$prefix"}
else
	cmake -S "$src" -B "$build" -DHATARI_HOST_TESTS_ONLY=ON
fi
cmake --build "$build" -j "$JOBS"

exclude=
if [ "$mode" = full ]; then
	missing=
	command -v gm >/dev/null 2>&1 || command -v identify >/dev/null 2>&1 ||
		missing="ImageMagick/GraphicsMagick"
	grep -q '^#define HAVE_LIBPNG' "$build/config.h" ||
		missing="${missing:+$missing and }libpng"
	if [ -n "$missing" ]; then
		[ "${REQUIRE_SCREEN:-}" != 1 ] || die "REQUIRE_SCREEN=1: missing $missing"
		exclude='^screen-fullscreen'
		skip "screen-fullscreen-st, screen-fullscreen-ste: missing $missing"
	fi
	ctest --test-dir "$build" -N > "$work/ctest-list"
	grep -q ': retro$' "$work/ctest-list" || skip "retro: needs libretro.h"
else
	[ "${REQUIRE_SCREEN:-}" != 1 ] || die "REQUIRE_SCREEN=1: $reason"
	skip "emulator CTest suites (command-fifo, config-file, blitter, buserror, cpu, cycles," \
		"gemdos, mem_end, natfeats, options, profile, serial, xbios, screen, retro): $reason"
fi

echo "== CTest: run =="
ctest --test-dir "$build" -N ${exclude:+-E "$exclude"} > "$work/ctest-list"
total=$(sed -n 's/^Total Tests: //p' "$work/ctest-list")
[ "${total:-0}" -gt 0 ] || die "no CTest tests registered"
ctest --test-dir "$build" --output-on-failure --no-tests=error --timeout 120 \
	-j "$JOBS" ${exclude:+-E "$exclude"}

echo
echo "===== pr-check summary ====="
echo "mode: $mode"
echo "CTest tests run: $total"
echo "Python unit tests:$python_counts"
echo "skipped (Python per-test reasons are in the -v output above):"
cat "$skips"
