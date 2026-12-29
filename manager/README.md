# KernelSU-Next Manager (dev build, UAPI 7)

- File: `KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk`
- Package: `com.rifsxd.ksunext`
- Version name: `v3.4.2-422-g5f62366c`
- Version code: `33777`
- Kernel/Manager UAPI version: `7`
- Source: KernelSU-Next `dev` branch, commit `5f62366c8d74fafea80c6911068fdc37b1cc7312`
- CI run: Build Manager CI #52216545798 (2026-12-28), artifact `manager`
- APK SHA-256: `78a95af760e0423d45cb93a767a464dfa64c56414bddc158da049ad62d782b81`
- Signing certificate SHA-256: `79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7`
  (matches the kernel's `EXPECTED_MANAGER_HASH` / `KSU_NEXT_MANAGER_HASH`)

## Why this dev build is bundled

The kernel built by this repository is from KernelSU-Next `legacy` branch
commit `aff55cb161b41be6668079b32db9b8609c7640fa`, which uses **UAPI version 7**.

The latest stable GitHub release `v3.4.2` (versionCode 33355) manager uses
**UAPI version 5**. With the kernel above it shows:

> 当前 KernelSU 管理器版本 5 过低，KernelSU 无法正常工作。请将 KernelSU 管理器版本升级至 7 或以上！

The official `dev` CI artifact versionCode 33777 has UAPI 7 and works without
any warning (verified on device: `工作中 · BUILT-IN (GKI1)`, manager version
`v3.4.2-422-g5f62366c (33777-7)`).

## Install

```bash
adb install -r KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk
```

After installation, open the manager and enable the **超级用户** switch on the
`Shell` entry (超级用户 tab) if you want `adb shell su -c id` to work.

## License

KernelSU-Next is licensed under GPL-3.0. This APK is an unmodified CI build
downloaded from the official KernelSU-Next GitHub Actions run.
