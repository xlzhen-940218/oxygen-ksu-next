# Third-party components and licenses

This repository is a build recipe/packaging workspace around existing open-source
projects. Each component remains under its own license.

## Repository license

Unless otherwise noted, the original build scripts (`build.sh`, `scripts/*.py`),
the GitHub Actions workflow (`.github/workflows/*`), and the documentation in
this repository are licensed under the **Apache License, Version 2.0** — see
[`LICENSE`](LICENSE).

Third-party components listed below keep their own licenses; the Apache-2.0
license does not replace or override them. In particular, the vendored
KernelSU-Next driver and manager APK are GPL-3.0, the kernel source is
GPL-2.0, and the original ROM boot image remains subject to its source/terms.

| Component | Where | License / source |
| --- | --- | --- |
| Xiaomi Mi Max 2 kernel source (`android_kernel_xiaomi_oxygen`) | Downloaded at build time by `build.sh` from `halibw/android_kernel_xiaomi_oxygen` commit `9fa2452f3b50d643994545f7234b5bf8ab04f78d` | GPL-2.0 (upstream kernel license). The kernel source tree is **not** redistributed in this repository. |
| KernelSU-Next kernel driver | `third_party/kernelsu-next/kernel/` (legacy branch @ `aff55cb161b41be6668079b32db9b8609c7640fa`) | GPL-3.0; see `third_party/kernelsu-next/LICENSE` and `third_party/kernelsu-next/README.md`. |
| KernelSU-Next Manager dev APK | `manager/KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk` | GPL-3.0; unmodified official GitHub Actions artifact (Build Manager CI #52216545798, commit `5f62366c8d74fafea80c6911068fdc37b1cc7312`). |
| msm_vidc_3x kernel fix patches | `patches/kernel/` | GPL-2.0. From [halibw/android_kernel_xiaomi_oxygen PR #2](https://github.com/halibw/android_kernel_xiaomi_oxygen/pull/2) by Rage911: commits `64ce1774e674` (device_caps) and `8f783d7aceef` (debugfs Oops). See `patches/kernel/README.md`. |
| AOSP clang r596125 prebuilt toolchain | Downloaded at build time; cached in `.cache/` | Android Open Source Project / LLVM; see upstream `NOTICE` inside the toolchain. |
| Original boot image (`base/boot_original_20261223.img`) | `base/` | Extracted from the LineageOS `24.0-20261223-UNOFFICIAL-oxygen` ROM package; used only as the boot header/ramdisk template and for rollback. See the ROM author's source/channel for its terms. |

Build output (`dist/boot_ksunext_v3.4.2_oxygen.img`) contains GPL-licensed kernel
code and the device's original ramdisk. If you redistribute it, comply with the
applicable GPL/source-availability requirements (the kernel source is publicly
available at the pin above; KernelSU-Next source is linked in
`third_party/kernelsu-next/README.md`; the msm_vidc fixes are linked in
`patches/kernel/README.md`).
