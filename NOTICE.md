# Third-party components and licenses

This repository is a build recipe/packaging workspace around existing open-source
projects. Each component remains under its own license.

| Component | Where | License / source |
| --- | --- | --- |
| Xiaomi Mi Max 2 kernel source (`android_kernel_xiaomi_oxygen`) | Downloaded at build time by `build.sh` from `halibw/android_kernel_xiaomi_oxygen` commit `9fa2452f3b50d643994545f7234b5bf8ab04f78d` | GPL-2.0 (upstream kernel license). The kernel source tree is **not** redistributed in this repository. |
| KernelSU-Next kernel driver | `third_party/kernelsu-next/kernel/` (legacy branch @ `aff55cb161b41be6668079b32db9b8609c7640fa`) | GPL-3.0; see `third_party/kernelsu-next/LICENSE` and `third_party/kernelsu-next/README.md`. |
| KernelSU-Next Manager dev APK | `manager/KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk` | GPL-3.0; unmodified official GitHub Actions artifact (Build Manager CI #52216545798, commit `5f62366c8d74fafea80c6911068fdc37b1cc7312`). |
| AOSP clang r596125 prebuilt toolchain | Downloaded at build time; cached in `.cache/` | Android Open Source Project / LLVM; see upstream `NOTICE` inside the toolchain. |
| Original boot image (`base/boot_original_20261223.img`) | `base/` | Extracted from the LineageOS `24.0-20261223-UNOFFICIAL-oxygen` ROM package; used only as the boot header/ramdisk template and for rollback. See the ROM author's source/channel for its terms. |

Build output (`dist/boot_ksunext_v3.4.2_oxygen.img`) contains GPL-licensed kernel
code and the device's original ramdisk. If you redistribute it, comply with the
applicable GPL/source-availability requirements (the kernel source is publicly
available at the pin above; KernelSU-Next source is linked in
`third_party/kernelsu-next/README.md`).
