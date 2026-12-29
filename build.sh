#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# One-click build: Xiaomi Mi Max 2 (oxygen) LineageOS 24 kernel + KernelSU-Next.
# Tested on Ubuntu 24.04 (WSL2, x86_64) with AOSP clang r596125.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# ---------------------------------------------------------------------------
# Pinned inputs (change these together if you port this to another ROM/build)
# ---------------------------------------------------------------------------
KERNEL_COMMIT="9fa2452f3b50d643994545f7234b5bf8ab04f78d"
KERNEL_URL="https://github.com/halibw/android_kernel_xiaomi_oxygen/archive/${KERNEL_COMMIT}.tar.gz"
KERNEL_SIZE="192610853"
KERNEL_SHA256="e280e946d1bb04b2c8449e6a594ea141127597c8d82b1b2c5fa54cb3e9cd3161"

# AOSP clang 22.0.2 / r596125 (same compiler as the stock ROM kernel banner).
# SHA-256 belongs to the GitHub mirror asset; the build falls back to a single
# stream if the host does not support HTTP Range requests.
CLANG_URL="https://github.com/bachnxuan/aosp_clang_mirror/releases/download/clang-r596125-15071444/clang-r596125.tar.gz"
CLANG_SIZE="1090971911"
CLANG_SHA256="f8019028220eedf61f4bafd62452cdad4624a8b9e954e2470e6b59fa417a457c"

BASE_BOOT="${BASE_BOOT:-base/boot_original_20261223.img}"
BASE_SHA256="1cb938727546ab1914bc4aef5fc6a6247dd474e9b606b9cdcab9e67b2a02751a"
OUT_FINAL="dist/boot_ksunext_v3.4.2_oxygen.img"

# KernelSU-Next v3.4.2 legacy branch (UAPI 7). Pin the reported KSU version so
# it matches the versionCode-era expected by the manager.
KSU_VERSION="33355"
KSU_TAG="v3.4.2"

JOBS="${JOBS:-$(nproc 2>/dev/null || echo 4)}"
if [ "$JOBS" -gt 8 ]; then JOBS=8; fi
CACHE_DIR="${CACHE_DIR:-$ROOT/.cache}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build}"
OUT_DIR="$BUILD_DIR/out"
CLEAN=0

usage() {
    cat <<'EOF'
Usage: ./build.sh [--clean] [--help]

  --clean   remove build/ and dist/ before building (downloads in .cache/ stay)
  --help    show this help

Environment variables:
  JOBS=4              parallel make jobs (default: min(nproc, 8))
  SKIP_DEPS=1         do not try to apt-get install missing dependencies
  CACHE_DIR=...       download/toolchain cache (default: ./.cache)
  BUILD_DIR=...       build directory (default: ./build)
  DL_THREADS=6        parallel connections for the clang download
  BASE_BOOT=path      use another base boot.img (also see ALLOW_ANY_BASE=1)

Output: dist/boot_ksunext_v3.4.2_oxygen.img
EOF
}

for arg in "$@"; do
    case "$arg" in
        --clean) CLEAN=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown argument: $arg" >&2; usage >&2; exit 2 ;;
    esac
done

# ---------------------------------------------------------------------------
# Preconditions
# ---------------------------------------------------------------------------
case "$(uname -s)" in
    Linux) ;;
    *) echo "ERROR: this script must run on Linux or WSL2." >&2; exit 1 ;;
esac

case "$(uname -m)" in
    x86_64|amd64) ;;
    *) echo "ERROR: the pinned AOSP clang prebuilt is for x86_64 hosts." >&2
       echo "       Use an x86_64 Linux machine, x86_64 WSL2, or supply your own arm64 clang." >&2
       exit 1 ;;
esac

if [[ "$ROOT" == *" "* || "$ROOT" == *":"* ]]; then
    echo "ERROR: the repository path must not contain spaces or ':' (Linux kernel build restriction)." >&2
    echo "       Current path: $ROOT" >&2
    exit 1
fi

if [ "$CLEAN" = "1" ]; then
    rm -rf "$BUILD_DIR" "$ROOT/dist"
fi

# Build dependencies. Debian/Ubuntu is handled automatically; other distros
# get a clear message instead of failing later at a cryptic compiler error.
need_deps=0
for tool in make gcc flex bison bc patch python3 curl tar gzip xz; do
    command -v "$tool" >/dev/null 2>&1 || need_deps=1
done
for header in /usr/include/openssl/ssl.h /usr/include/libelf.h; do
    [ -f "$header" ] || need_deps=1
done
command -v aarch64-linux-gnu-elfedit >/dev/null 2>&1 || need_deps=1

if [ "$need_deps" = "1" ]; then
    if [ "${SKIP_DEPS:-0}" = "1" ]; then
        echo "ERROR: missing build dependencies, and SKIP_DEPS=1." >&2
        echo "Install: build-essential flex bison patch libssl-dev libelf-dev libncurses-dev" >&2
        echo "         bc cpio rsync python3 curl xz-utils binutils-aarch64-linux-gnu ca-certificates" >&2
        exit 1
    fi
    if command -v apt-get >/dev/null 2>&1; then
        SUDO=()
        if [ "$(id -u)" -ne 0 ]; then SUDO=(sudo); fi
        echo "[deps] installing Debian/Ubuntu build packages (apt-get; may ask for sudo)..."
        "${SUDO[@]}" apt-get update
        "${SUDO[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
            build-essential flex bison patch libssl-dev libelf-dev libncurses-dev bc cpio rsync \
            python3 curl xz-utils binutils-aarch64-linux-gnu ca-certificates
    else
        echo "ERROR: this distro has no apt-get. Install these packages manually and re-run:" >&2
        echo "  make gcc flex bison bc patch python3 curl tar gzip xz" >&2
        echo "  openssl headers (openssl-devel/libssl-dev) and libelf headers (elfutils-libelf-devel/libelf-dev)" >&2
        echo "  ncurses headers, cpio, rsync, binutils-aarch64-linux-gnu (for aarch64-linux-gnu-elfedit)" >&2
        echo "Or run inside Ubuntu 24.04 WSL2." >&2
        exit 1
    fi
fi

mem_kb="$(awk '/^MemTotal:/{print $2}' /proc/meminfo)"
if [ -n "$mem_kb" ] && [ "$mem_kb" -lt 7000000 ]; then
    echo "WARNING: only $((mem_kb / 1024)) MiB RAM. LTO+CFI linking often needs >=8 GiB." >&2
    echo "         For WSL2 add memory=8GB (and swap=4GB or more) to %UserProfile%\\.wslconfig," >&2
    echo "         then run 'wsl --shutdown' and retry." >&2
fi

avail_kb="$(df -Pk "$ROOT" | awk 'NR==2{print $4}')"
if [ -n "$avail_kb" ] && [ "$avail_kb" -lt 12582912 ]; then
    echo "ERROR: at least 12 GiB free disk space is required (15+ GiB recommended)." >&2
    echo "       Free space at $ROOT: $((avail_kb / 1024 / 1024)) GiB" >&2
    exit 1
fi

if [ ! -f "$ROOT/third_party/kernelsu-next/kernel/core/init.c" ]; then
    echo "ERROR: third_party/kernelsu-next/kernel is missing." >&2
    exit 1
fi
if [ ! -f "$ROOT/config/oxygen_ksu.config" ]; then
    echo "ERROR: config/oxygen_ksu.config is missing." >&2
    exit 1
fi

# Resolve base boot path (absolute or relative to this repository).
if [[ "$BASE_BOOT" = /* ]]; then
    BASE_BOOT_PATH="$BASE_BOOT"
else
    BASE_BOOT_PATH="$ROOT/$BASE_BOOT"
fi
if [ ! -f "$BASE_BOOT_PATH" ]; then
    echo "ERROR: base boot image not found: $BASE_BOOT_PATH" >&2
    echo "       Put the original ROM boot.img at base/boot_original_20261223.img or set BASE_BOOT=." >&2
    exit 1
fi
if [ "${ALLOW_ANY_BASE:-0}" != "1" ]; then
    base_sha="$(sha256sum "$BASE_BOOT_PATH" | awk '{print $1}')"
    if [ "$base_sha" != "$BASE_SHA256" ]; then
        echo "ERROR: base boot image SHA-256 mismatch." >&2
        echo "       got:      $base_sha" >&2
        echo "       expected: $BASE_SHA256" >&2
        echo "       Use the included base/boot_original_20261223.img, or set ALLOW_ANY_BASE=1." >&2
        exit 1
    fi
fi

mkdir -p "$CACHE_DIR" "$BUILD_DIR" "$ROOT/dist"

# ---------------------------------------------------------------------------
# Fetch pinned sources/toolchain (cached and hash-verified)
# ---------------------------------------------------------------------------
KERNEL_TAR="$CACHE_DIR/kernel-${KERNEL_COMMIT}.tar.gz"
CLANG_TAR="$CACHE_DIR/clang-r596125.tar.gz"
CLANG_DIR="$CACHE_DIR/clang-r596125"

if [ -f "$KERNEL_TAR" ] && [ "$(stat -c%s "$KERNEL_TAR" 2>/dev/null || echo 0)" = "$KERNEL_SIZE" ] \
   && echo "$KERNEL_SHA256  $KERNEL_TAR" | sha256sum -c - >/dev/null 2>&1; then
    echo "[cache] kernel tarball OK"
else
    python3 "$ROOT/scripts/download_range.py" "$KERNEL_URL" "$KERNEL_TAR" \
        --size "$KERNEL_SIZE" --sha256 "$KERNEL_SHA256" --threads "${KERNEL_DL_THREADS:-4}"
fi

if [ -f "$CLANG_TAR" ] && [ "$(stat -c%s "$CLANG_TAR" 2>/dev/null || echo 0)" = "$CLANG_SIZE" ] \
   && echo "$CLANG_SHA256  $CLANG_TAR" | sha256sum -c - >/dev/null 2>&1; then
    echo "[cache] clang r596125 tarball OK"
else
    python3 "$ROOT/scripts/download_range.py" "$CLANG_URL" "$CLANG_TAR" \
        --size "$CLANG_SIZE" --sha256 "$CLANG_SHA256" --threads "${DL_THREADS:-6}"
fi

if [ ! -x "$CLANG_DIR/bin/clang" ] || [ "$(cat "$CLANG_DIR/.verified" 2>/dev/null || true)" != "$CLANG_SHA256" ]; then
    echo "[setup] extracting clang r596125..."
    rm -rf "$CLANG_DIR"
    mkdir -p "$CLANG_DIR"
    tar -xzf "$CLANG_TAR" -C "$CLANG_DIR"
    printf '%s\n' "$CLANG_SHA256" > "$CLANG_DIR/.verified"
fi
export PATH="$CLANG_DIR/bin:$PATH"
echo "[toolchain] $(clang --version | head -n 1)"

# ---------------------------------------------------------------------------
# Fresh kernel tree + KernelSU-Next integration
# ---------------------------------------------------------------------------
rm -rf "$BUILD_DIR/kernel" "$OUT_DIR"
mkdir -p "$BUILD_DIR/kernel" "$OUT_DIR"
echo "[setup] extracting kernel source..."
tar -xzf "$KERNEL_TAR" -C "$BUILD_DIR/kernel" --strip-components=1
KROOT="$BUILD_DIR/kernel"
if [ ! -f "$KROOT/Makefile" ]; then
    echo "ERROR: kernel extraction failed." >&2
    exit 1
fi
if [ ! -L "$KROOT/scripts/dtc/include-prefixes/dt-bindings" ]; then
    echo "ERROR: kernel symlinks were not preserved. Extract the tarball on a" >&2
    echo "       Linux filesystem (not on a Windows filesystem without symlink support)." >&2
    exit 1
fi

echo "[setup] copying KernelSU-Next legacy driver..."
cp -a "$ROOT/third_party/kernelsu-next/kernel" "$KROOT/drivers/kernelsu"
if [ ! -f "$KROOT/drivers/kernelsu/include/uapi/supercall.h" ]; then
    echo "ERROR: KernelSU UAPI headers are missing in the vendored driver." >&2
    exit 1
fi

echo "[patch] applying manual hooks to the kernel source..."
python3 "$ROOT/scripts/patch_kernel.py" "$KROOT"

echo "[patch] applying oxygen kernel fix patches (msm_vidc_3x)..."
for patch_file in "$ROOT/patches/kernel/"*.patch; do
    [ -f "$patch_file" ] || { echo "ERROR: no kernel fix patches found." >&2; exit 1; }
    echo "  - $(basename "$patch_file")"
    if ! patch -p1 --batch -d "$KROOT" < "$patch_file" > "$BUILD_DIR/$(basename "$patch_file").log" 2>&1; then
        echo "ERROR: failed to apply kernel fix patch: $patch_file" >&2
        tail -n 60 "$BUILD_DIR/$(basename "$patch_file").log"
        exit 1
    fi
done

cp "$ROOT/config/oxygen_ksu.config" "$OUT_DIR/.config"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LLVM=1 LLVM_IAS=1
MAKE=(
    make -C "$KROOT" O="$OUT_DIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
    LLVM=1 LLVM_IAS=1 CC=clang DISABLE_WRAPPER=1
    KCFLAGS=-D__ANDROID_COMMON_KERNEL__
    KSU_VERSION_OVERRIDE="$KSU_VERSION" KSU_VERSION_TAG_OVERRIDE="$KSU_TAG"
    -j"$JOBS"
)

if ! "${MAKE[@]}" olddefconfig > "$BUILD_DIR/olddefconfig.log" 2>&1; then
    tail -n 60 "$BUILD_DIR/olddefconfig.log"; exit 1
fi
grep -q '^CONFIG_KSU=y$' "$OUT_DIR/.config" || { echo "ERROR: CONFIG_KSU was not enabled." >&2; exit 1; }
grep -q '^CONFIG_KSU_MANUAL_HOOK=y$' "$OUT_DIR/.config" || { echo "ERROR: CONFIG_KSU_MANUAL_HOOK was not enabled." >&2; exit 1; }

echo "[build] preparing headers/scripts..."
if ! "${MAKE[@]}" prepare > "$BUILD_DIR/prepare.log" 2>&1; then
    tail -n 60 "$BUILD_DIR/prepare.log"; exit 1
fi

# SELinux generates flask.h / av_permissions.h while building this directory;
# the KSU driver includes security/selinux headers, so those generated files
# must exist before the KSU-only dry step below.
echo "[build] generating SELinux policy headers..."
if ! "${MAKE[@]}" security/selinux/ > "$BUILD_DIR/selinux.log" 2>&1; then
    tail -n 80 "$BUILD_DIR/selinux.log"; exit 1
fi

# Building the KSU driver first causes its Kbuild to apply the required
# fs/namespace.c, seccomp.h and SELinux backports BEFORE the rest of the
# kernel is compiled.  Without this dry step the first full build would hit
# an undefined 'path_umount' at the final link and need a second run.
echo "[build] compiling KernelSU-Next driver (applies KSU Kbuild backports)..."
if ! "${MAKE[@]}" drivers/kernelsu/ > "$BUILD_DIR/ksu.log" 2>&1; then
    tail -n 80 "$BUILD_DIR/ksu.log"; exit 1
fi
if ! grep -q 'Hook mode: Manual' "$BUILD_DIR/ksu.log"; then
    echo "ERROR: KernelSU driver did not select the manual hook mode." >&2
    tail -n 60 "$BUILD_DIR/ksu.log"
    exit 1
fi

echo "[build] compiling kernel Image.gz-dtb with $JOBS job(s)..."
"${MAKE[@]}" Image.gz-dtb 2>&1 | tee "$BUILD_DIR/kernel-build.log"

KERNEL_IMAGE="$OUT_DIR/arch/arm64/boot/Image.gz-dtb"
if [ ! -f "$KERNEL_IMAGE" ]; then
    echo "ERROR: kernel image was not produced." >&2
    exit 1
fi
if ! grep -qE ' T ksu_handle_sys_reboot$' "$OUT_DIR/System.map" \
   || ! grep -qE ' T ksu_handle_newfstat_ret$' "$OUT_DIR/System.map" \
   || ! grep -qE ' T kernelsu_init$' "$OUT_DIR/System.map"; then
    echo "ERROR: built kernel is missing KernelSU symbols." >&2
    exit 1
fi
# Save strings to a file: 'strings | grep -q' under 'set -o pipefail' can fail
# with SIGPIPE (141) even when the string is present, because grep -q exits
# before strings has finished writing.
strings "$OUT_DIR/arch/arm64/boot/Image" > "$BUILD_DIR/kernel.strings"
if ! grep -q "welcome to KernelSU version ${KSU_VERSION}" "$BUILD_DIR/kernel.strings"; then
    echo "ERROR: built kernel does not report KernelSU version ${KSU_VERSION}." >&2
    exit 1
fi
KERNEL_BANNER="$(grep -m1 '^Linux version 5\.' "$BUILD_DIR/kernel.strings" || true)"

# ---------------------------------------------------------------------------
# Repack into the original boot image
# ---------------------------------------------------------------------------
echo "[repack] replacing kernel in the original boot image (ramdisk/header preserved)..."
python3 "$ROOT/scripts/repack_boot.py" --base "$BASE_BOOT_PATH" --kernel "$KERNEL_IMAGE" --output "$ROOT/$OUT_FINAL" | tee "$BUILD_DIR/repack.log"

echo
echo "==================== BUILD SUCCESS ===================="
echo "Boot image : $ROOT/$OUT_FINAL"
echo "SHA-256    : $(sha256sum "$ROOT/$OUT_FINAL" | awk '{print $1}')"
echo "Kernel     : $KERNEL_BANNER"
echo
echo "Flash (bootloader must be unlocked; existing data is kept):"
echo "  adb reboot bootloader"
echo "  fastboot flash boot \"$ROOT/$OUT_FINAL\""
echo "  fastboot reboot"
echo
echo "Manager (dev build with UAPI 7, required by this kernel):"
echo "  adb install -r \"$ROOT/manager/KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk\""
echo
echo "Rollback to the original ROM boot image:"
echo "  adb reboot bootloader"
echo "  fastboot flash boot \"$BASE_BOOT_PATH\""
echo "  fastboot reboot"
echo "======================================================="
