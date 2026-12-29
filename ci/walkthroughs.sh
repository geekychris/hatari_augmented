#!/bin/sh
# Replay every game's walkthrough on the Hatari just built (called by ci/jenkins-verify.sh).
#
#   sh ci/walkthroughs.sh <empty work dir> <Hatari build dir> <parallel shards>
#
# Fetches EmuTOS and the games repository (pinned and checksummed) into the work dir and replays
# every walkthrough, on any host CPU: the game programs are checked in
# (tools/games/walkthroughs/prebuilt.tar.xz, see tools/games/prebuilt.py).  On x86-64 it also
# fetches the pinned m68k cross toolchain (x86-64 binaries only), rebuilds the games and fails if
# they differ from the checked-in ones.  No replay is skipped: a missing input or a failed
# download is a failure.  URL overrides (mirrors): CROSSMINT_URL (x86-64), EMUTOS_URL,
# ATARI_GAMES_URL.  ATARI_GAMES_REV moves the games pin (x86-64 only; the walkthroughs then need
# re-recording and the archive re-packing).
# Ports: WALKTHROUGH_PORT (default 7777) and the following ones, one per shard.
set -eu

[ $# -eq 3 ] || { echo "usage: walkthroughs.sh <work dir> <build dir> <shards>" >&2; exit 2; }
work=$1
build=$2
shards=$3
src=$(cd "$(dirname "$0")/.." && pwd)

die() {
	echo "ERROR: $*" >&2
	exit 1
}
fetch() {	# url dest sha256
	python3 "$src/ci/fetch_verified.py" "$1" "$2" "$3" || die "could not fetch $1 (status $?)"
}

[ -x "$build/src/hatari" ] || die "no Hatari at $build/src/hatari"
grep -q '^#define HAVE_LIBPNG' "$build/config.h" || die "Hatari was built without libpng: no PNG screenshots"
prebuilt=$src/tools/games/walkthroughs/prebuilt
pinned=$(python3 "$src/tools/games/prebuilt.py" rev "$prebuilt.manifest") || die "no usable $prebuilt.manifest"
ATARI_GAMES_REV=${ATARI_GAMES_REV:-281551e98e81b86d0b94d8d68b0ad277dfe9f77e}
rebuild=0
[ "$(uname -s)-$(uname -m)" != Linux-x86_64 ] || rebuild=1
[ "$rebuild" = 1 ] || [ "$ATARI_GAMES_REV" = "$pinned" ] ||
	die "ATARI_GAMES_REV=$ATARI_GAMES_REV needs x86-64 to build it: the checked-in binaries are of $pinned"
ids=$(wc -w < "$src/tools/games/walkthroughs/games.ids")
# an empty shard runs no test, which newer Pythons report as a failure
[ "$shards" -le "$ids" ] || shards=$ids

pids=
cleanup() {
	for pid in $pids; do
		kill "$pid" 2>/dev/null || true
	done
	# Hatari is started in the background by the launcher: find it by its path
	for p in /proc/[0-9]*; do
		case $(tr '\0' ' ' 2>/dev/null < "$p/cmdline" || true) in
		"$build/src/hatari "*) kill "${p#/proc/}" 2>/dev/null || true ;;
		esac
	done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "== Walkthroughs: EmuTOS =="
EMUTOS_URL=${EMUTOS_URL:-https://sourceforge.net/projects/emutos/files/emutos/1.4}
mkdir -p "$work/roms/emutos"
for pin in 192k:59abac06a2d29b0864c5a7cfb2af65f022c337aed34188e174a9a08cc737e4bc \
	1024k:dc9fbef6455a24ee8955cccd565588c718ba675fd54bc5a749003ac4bbd7f7e1; do
	zip=emutos-${pin%:*}-1.4.zip
	fetch "$EMUTOS_URL/$zip/download" "$work/$zip" "${pin#*:}"
	python3 -m zipfile -e "$work/$zip" "$work/roms/emutos"
done

echo "== Walkthroughs: games =="
ATARI_GAMES_URL=${ATARI_GAMES_URL:-https://github.com/geekychris/atari_st_games}
git init -q "$work/games"
git -C "$work/games" fetch -q --depth 1 "$ATARI_GAMES_URL" "$ATARI_GAMES_REV" ||
	die "could not fetch $ATARI_GAMES_URL at $ATARI_GAMES_REV"
git -C "$work/games" checkout -q FETCH_HEAD

if [ "$rebuild" = 1 ]; then
	echo "== Walkthroughs: m68k cross toolchain =="
	CROSSMINT_URL=${CROSSMINT_URL:-https://tho-otto.de/download/mint}
	toolchain='e37c22f84baaf8ffc890a11265d4369498f9bc4e68aaac21dcef887d3655f025 binutils-2.45-mintelf-20250812-bin-linux64.tar.xz
2c582c04d689e8fb8c3568155246fa8039a320c1fad95a02c228a001f284f57b gcc-14.3.0-mintelf-20250702-bin-linux64.tar.xz
73b8675764dd43f1c6fad5432e0e6befa6a1a1f8668774638a992bbcb89dc713 mintbin-0.4-mintelf-20230911-bin-linux64.tar.xz
0a9f4f61c976af26b3b4c2fdfbfcaaa19c671174a6a1c874496375f775ff33ec mintlib-0.60.1-mintelf-20240718-dev.tar.xz
24c684e25e8e9e3c5ecf19ab1b7ba4a8ae538c2722ccfbf4447c478a513665e7 fdlibm-20240425-mintelf-dev.tar.xz
5118ce86936c156dbb11386a3f9f9b29cbacfa5d6fe5a0f4b8e55a2d225da794 gemlib-0.44.0-mintelf-20240425-dev.tar.xz'
	# fetch-cross-mint.sh downloads what it does not find, unchecked: every name it uses must be listed
	for f in $(grep -o '[a-z0-9._-]*-mintelf[a-zA-Z0-9._$-]*\.tar\.xz' "$src/tools/agent/fetch-cross-mint.sh" |
		sed 's/\$HOST/linux64/'); do
		case $toolchain in
		*" $f"*) ;;
		*) die "no pinned SHA-256 in ci/walkthroughs.sh for $f" ;;
		esac
	done
	mkdir -p "$work/cc/dl"
	echo "$toolchain" | while read -r sum name; do
		fetch "$CROSSMINT_URL/$name" "$work/cc/dl/$name" "$sum"
	done
	sh "$src/tools/agent/fetch-cross-mint.sh" "$work/cc"
	CROSS=$work/cc/opt/cross-mint/bin/m68k-atari-mintelf-

	# built in a copy: the replays run on the checked-in binaries, unpacked into the clean checkout
	cp -R "$work/games" "$work/games-build"
	export ATARI_GAMES_DIR="$work/games-build"
	python3 -c "import sys
sys.path.insert(0, sys.argv[1])
import launcher
for g in launcher.Launcher(launcher.DEFAULT_INI).games:
    print(g.dir)" "$src/tools/games" > "$work/game-dirs"
	while read -r dir; do
		echo "make $(basename "$dir")"
		# no -j: some of the games' Makefiles race
		make -C "$dir" CROSS="$CROSS" > "$work/make.log" 2>&1 < /dev/null || {
			cat "$work/make.log"
			die "build of $(basename "$dir") failed"
		}
	done < "$work/game-dirs"
	if [ "$ATARI_GAMES_REV" = "$pinned" ]; then
		echo "== Walkthroughs: rebuilt games against the checked-in binaries =="
		python3 "$src/tools/games/prebuilt.py" verify "$work/games-build" "$prebuilt.manifest" ||
			die "the rebuilt games differ from the checked-in ones: re-pack with prebuilt.py pack (tools/games/walkthroughs/COVERAGE.md)"
	fi
else
	echo "toolchain: not needed, replaying the checked-in binaries (the m68k cross toolchain is x86-64 only; the rebuild check runs on x86-64)"
	echo "SKIP games rebuild check: needs x86-64 (the m68k cross toolchain is x86-64 binaries)"
fi
if [ "$ATARI_GAMES_REV" = "$pinned" ]; then
	python3 "$src/tools/games/prebuilt.py" unpack "$prebuilt.tar.xz" "$prebuilt.manifest" "$work/games" ||
		die "could not unpack $prebuilt.tar.xz"
	export ATARI_GAMES_DIR="$work/games"
	how="prebuilt binaries"
	[ "$rebuild" = 0 ] || how="binaries checked against a rebuild"
else
	how="binaries built here"
fi

echo "== Walkthroughs: checked-in files against games.ini =="
(cd "$src/tools/games" && python3 -m unittest -v test_walkthrough.CheckedInWalkthroughs)

echo "== Walkthroughs: replay $ids games in $shards shards =="
i=0
while [ "$i" -lt "$shards" ]; do
	HATARI="$build/src/hatari" AGENT_ROMS="$work/roms" REQUIRE_WALKTHROUGH=1 \
		AGENT_PORT=$((${WALKTHROUGH_PORT:-7777} + i)) AGENT_LOG="$work/hatari-$i.log" \
		WALKTHROUGH_SHARD="$i/$shards" \
		python3 "$src/tools/games/test_walkthrough_replay.py" -v > "$work/shard-$i.log" 2>&1 &
	pids="$pids $!"
	i=$((i + 1))
done
failed=0
for pid in $pids; do
	wait "$pid" || failed=1
done
pids=
ran=0
skipped=0
i=0
while [ "$i" -lt "$shards" ]; do
	echo "--- shard $i/$shards"
	cat "$work/shard-$i.log"
	n=$(sed -n 's/^Ran \([0-9]*\) tests\{0,1\} .*/\1/p' "$work/shard-$i.log")
	s=$(sed -n 's/^OK (skipped=\([0-9]*\))$/\1/p' "$work/shard-$i.log")
	ran=$((ran + ${n:-0}))
	skipped=$((skipped + ${s:-0}))
	i=$((i + 1))
done
[ "$failed" -eq 0 ] || die "walkthrough replays failed (see the shard logs above)"
[ "$ran" -eq "$ids" ] || die "replayed $ran of $ids games"
echo "walkthroughs replayed: $((ran - skipped)) of $ids games ($skipped listed in uncovered.txt) ($how)" |
	tee "$work/summary"
