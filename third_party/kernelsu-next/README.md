# KernelSU-Next kernel driver (vendored)

- Upstream: https://github.com/KernelSU-Next/KernelSU-Next
- Branch: `legacy`
- Commit: `aff55cb161b41be6668079b32db9b8609c7640fa` ("kernel: backport UID policy snapshots (UAPI v3.4.2)")
- Reported KSU version: `33355` (v3.4.2), kernel UAPI version: 7
- License: GPL-3.0 (see `LICENSE`)

## What is included

`kernel/` is a copy of the upstream `kernel/` directory at the commit above,
with these packaging-only adjustments:

- Line endings normalized to LF.
- `include/uapi` is a real directory containing the upstream `uapi/` headers
  (instead of the upstream Git symlink), so the repository works on Windows
  checkouts and on filesystems that do not preserve symlinks.

The build script copies this directory to `drivers/kernelsu` in the kernel
tree and compiles it as a built-in driver with `CONFIG_KSU=y` and
`CONFIG_KSU_MANUAL_HOOK=y`. Manual hook call sites live in
`../../scripts/patch_kernel.py`.

Upstream managers with UAPI 7 (the dev build in this repository, versionCode
33777) should be used with this driver. The stable v3.4.2 manager (33355) has
UAPI 5 and will warn that it is too old for this kernel.
