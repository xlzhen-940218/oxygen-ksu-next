# oxygen-ksu-next

[![Build and Release](https://github.com/xlzhen-940218/oxygen-ksu-next/actions/workflows/build-release.yml/badge.svg)](https://github.com/xlzhen-940218/oxygen-ksu-next/actions/workflows/build-release.yml)

**Xiaomi Mi Max 2 (oxygen) — LineageOS 24.0（Android 17，内核 5.4.302-qgki）内置 KernelSU-Next 一键构建仓库**

在 Linux x86_64 或 WSL2（x86_64）里执行 `bash build.sh`，脚本会自动准备依赖、下载固定版本的源码和工具链、把 KernelSU-Next v3.4.2 legacy（UAPI 7）以内核内置 + manual hook 的方式编译进去，最终输出可直接 `fastboot flash boot` 的镜像。

> **2026-12-29 更新**：仓库已加入 `msm_vidc_3x` 修复补丁（`patches/kernel/`，修复并发打开 `/dev/video*` 时的 debugfs Oops/panic 并补齐 `device_caps`），`build.sh` 会自动应用。按同步要求**未在本仓库重新编译**；现有 `dist/` 镜像和此前发布的 Release 均不含该修复，需要重新运行 `bash build.sh` 或 push 触发 Actions 才会生成带修复的镜像。

仓库里的 `.cache/`、`build/`、`dist/` 都是构建产物，不提交到 Git。

![KernelSU-Next 在设备上工作](docs/ksu-working.png)

## 已验证结果

以下结果来自本仓库构建出的镜像在真机上的实际刷入与重启验证：

| 项目 | 值 |
| --- | --- |
| 设备 | Xiaomi Mi Max 2 (`oxygen`) |
| ROM | `24.0-20261223-UNOFFICIAL-oxygen`（Android 17） |
| 内核源码 | [`halibw/android_kernel_xiaomi_oxygen`](https://github.com/halibw/android_kernel_xiaomi_oxygen) @ `9fa2452f3b50d643994545f7234b5bf8ab04f78d` |
| 内核版本 | `Linux 5.4.302-qgki`（开启 LTO + CFI，与原厂一致） |
| KernelSU-Next | legacy 分支 @ `aff55cb161b41be6668079b32db9b8609c7640fa`，UAPI 7，版本号 `33355` / tag `v3.4.2` |
| Hook 模式 | `Manual`（内置驱动，非 LKM） |
| 管理器 | `KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk`（dev CI 构建，UAPI 7） |
| 编译器 | AOSP clang `22.0.2` / `r596125`（与 ROM 内核 banner 完全一致） |
| 原 ROM boot 镜像 | `base/boot_original_20261223.img`，SHA-256 `1cb938727546ab1914bc4aef5fc6a6247dd474e9b606b9cdcab9e67b2a02751a` |
| 构建输出 | `dist/boot_ksunext_v3.4.2_oxygen.img` |

刷入并重启后：

```text
$ adb shell uname -r
5.4.302-qgki

$ adb shell su -c id
uid=0(root) gid=0(root) groups=0(root) context=u:r:ksu:s0
```

管理器首页显示：**工作中 · BUILT-IN (GKI1)**、**Hook 模式 Manual**，无版本过低警告。

> 上表中的 `uname -r` 是本仓库用 tarball 构建时的结果。原 ROM 内核 banner 为 `5.4.302-qgki-10022-g6d83f53e23dc`；本仓库源码 pin 在维护者仓库分支最新提交，tarball 不含 `.git` 信息，因此后缀不同，这不影响启动、KernelSU 或系统功能。

在全新空目录（无 `.cache/build/dist`）下执行 `JOBS=8 bash build.sh` 的完整网络下载 + 编译 + 打包验证记录，以及最终镜像的刷机验证，见 [docs/VERIFICATION.md](docs/VERIFICATION.md)。

## 一键构建

### 环境要求

- **Linux x86_64** 或 **WSL2 x86_64**（推荐 Ubuntu 24.04；Debian/Ubuntu 会自动用 `apt-get` 安装缺失依赖）
- 约 **8GB 以上内存**（LTO + CFI 链接阶段较吃内存；4GB WSL 容易 OOM）
- 至少 **12GB 可用磁盘**（首次下载约 1.3GB，解压 + 构建后实际占用约 8–12GB）
- 可访问 GitHub / `android.googlesource.com` 的网络（支持 `HTTPS_PROXY`）
- **仓库路径不要包含空格或 `:`**（Linux 内核 Makefile 的限制）

WSL2 用户建议先在 Windows 的 `C:\Users\<你>\.wslconfig` 中确认：

```ini
[wsl2]
memory=8GB
swap=4GB
processors=8
```

修改后执行 `wsl --shutdown` 再重新进入 WSL。

### 运行

```bash
git clone <你的 GitHub 仓库地址> oxygen-ksu-next
cd oxygen-ksu-next

bash build.sh
# 也可以：chmod +x build.sh && ./build.sh
```

构建完成后输出：

```text
dist/boot_ksunext_v3.4.2_oxygen.img
```

脚本会打印输出文件的 SHA-256。常用选项：

```bash
./build.sh --clean       # 清理 build/ 和 dist/ 后重新构建（.cache 保留）
JOBS=4 ./build.sh        # 限制并行编译任务数
SKIP_DEPS=1 ./build.sh   # 不自动 apt-get 安装依赖
```

首次运行会下载：内核源码 tarball（约 184MB，单连接断点续传）和 AOSP clang r596125（约 1.09GB，6 路 Range 并行下载；任一分片中途断开会自动重试续传，服务器不支持 Range 时回退单连接断点续传）。二者均校验 SHA-256 并缓存在 `.cache/`，后续构建直接复用。8 核机器一次完整构建约 10–20 分钟。

### 脚本做了什么

1. 检查/安装构建依赖（`make gcc flex bison bc python3 curl xz-utils libssl-dev libelf-dev binutils-aarch64-linux-gnu` 等）。
2. 下载并校验固定 commit 的内核源码 tarball、AOSP clang r596125，解压到 Linux 文件系统（保留内核树中的符号链接）。
3. 把 `third_party/kernelsu-next/kernel`（已随仓库固定、LF 规范化）复制到 `drivers/kernelsu`，并应用 `scripts/patch_kernel.py` 的 manual hook 补丁：
   - `fs/exec.c`：`ksu_handle_execveat`
   - `fs/open.c`：`ksu_handle_faccessat`
   - `fs/stat.c`：`ksu_handle_stat` + Android 17 必需的 `ksu_handle_newfstat_ret`（否则 `init` 不会读取注入的 rc，`ksud` 不运行）
   - `fs/read_write.c`：`ksu_handle_vfs_read`
   - `kernel/reboot.c`：`ksu_handle_sys_reboot`
   - `drivers/input/input.c`：`ksu_handle_input_handle_event`
   - `drivers/Kconfig`、`drivers/Makefile`：接入 `drivers/kernelsu`
4. 应用 `patches/kernel/` 中的两枚 `msm_vidc_3x` 修复补丁（来自上游 PR #2）：
   - `0001-msm-vidc_3x-Set-device_caps-on-the-video-nodes.patch`：为解码/编码节点补上 `device_caps`；
   - `0002-msm-vidc_3x-Fix-Oops-when-two-sessions-are-open.patch`：用原子递增计数器命名 debugfs 实例，并用 `IS_ERR_OR_NULL()` 检查返回值。
5. 使用 `config/oxygen_ksu.config` 作为 `.config`。这份配置取自**原机内核内嵌配置**（`/proc/config.gz`），与原厂逐项一致，仅多出 KernelSU 的 8 行选项。
6. 先执行 `make security/selinux/` 生成 `flask.h`/`av_permissions.h`，再执行 `make drivers/kernelsu/` 触发 KernelSU Kbuild 对 `fs/namespace.c`、`fs/internal.h`、`include/linux/seccomp.h`、SELinux hooks/头文件的自动 backport，并编译 KSU 驱动；随后一次性编译 `Image.gz-dtb`。
7. 校验 `System.map` 中存在 `kernelsu_init`、`ksu_handle_sys_reboot`、`ksu_handle_newfstat_ret`，且内核字符串包含 `welcome to KernelSU version 33355`。
8. 用纯 Python 的 `scripts/repack_boot.py` 把新内核放进 `base/boot_original_20261223.img`：只替换 kernel 区，保留原 ramdisk、cmdline、加载地址、OS 版本/补丁级别、页大小等 boot header 字段，并按 AOSP `mkbootimg` 算法重算 image id。**不需要 magiskboot/mkbootimg 二进制**，x86_64/arm64 Linux 主机都能运行打包脚本。

## 刷入设备

前提：设备 Bootloader 已解锁（`ro.boot.verifiedbootstate=orange`）；本流程只写 `boot` 分区，**不会清空用户数据**。

```bash
adb reboot bootloader
fastboot devices
fastboot flash boot dist/boot_ksunext_v3.4.2_oxygen.img
fastboot reboot
```

首次启动可能需要 30–120 秒（取决于机器状态）。启动后安装仓库中附带的管理器：

```bash
adb install -r manager/KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk
```

> **必须使用仓库附带的 dev 管理器（versionCode 33777，UAPI 7）。**  
> 官方最新 Release `v3.4.2`（versionCode 33355）的管理器 UAPI 只有 5，对这份内核会显示“管理器版本 5 过低，需要 7 或以上”。本仓库的内核 UAPI 是 7，管理器 dev 构建的签名证书 SHA-256 同样为 `79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7`，与内核的 `EXPECTED_MANAGER_HASH` 匹配。

### 验证 root

KernelSU 默认只对白名单应用触发 `su` 兼容处理。首次使用 `adb shell su` 之前：

1. 打开 KernelSU-Next 管理器 → 底部“超级用户” → 点 `Shell`；
2. 打开 **超级用户** 开关（打开后该页的 App Profile 会变成“模板/自定义”）；
3. 再执行：

```bash
adb shell su -c id
# uid=0(root) gid=0(root) groups=0(root) context=u:r:ksu:s0
```

> 如果没打开 Shell 开关，直接执行 `adb shell su` 会得到 `su: inaccessible or not found`——这是 KSU sucompat 对非白名单 UID 不拦截的正常表现，不是内核没有生效。管理器首页应显示“工作中 · BUILT-IN (GKI1)”。

## 回滚到原厂 ROM 的 boot

`base/boot_original_20261223.img` 是当前 ROM 包中未修改的 `boot.img`（SHA-256 已在构建脚本中固定）。需要恢复时：

```bash
adb reboot bootloader
fastboot flash boot base/boot_original_20261223.img
fastboot reboot
```

建议保留这个原始镜像的副本。以后重新刷入同一或更新版 ROM / OTA 也会覆盖 `boot` 分区，届时需要重新刷本项目的 boot 镜像。

## 自动构建与发布（GitHub Actions）

仓库包含 [`.github/workflows/build-release.yml`](.github/workflows/build-release.yml)：

- 每次向 `main` 分支 push（以及手动 `workflow_dispatch`）都会在 `ubuntu-24.04` runner 上
  执行 `JOBS=4 bash build.sh`；
- 成功后创建一个新的 GitHub Release，tag 形如 `oxygen-build-<run_number>-<short_sha>`；
- Release 附件包含：
  - `boot_ksunext_v3.4.2_oxygen.img`
  - `KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk`
  - `SHA256SUMS.txt`
- 同时上传 30 天有效的 Actions artifact；
- 如果同一个 workflow run 被重跑且 tag 已存在，会覆盖上传 Release 附件。

Workflow 会清理 runner 上未使用的 SDK 以腾出磁盘，并缓存 `.cache/clang-r596125.tar.gz`
与 `.cache/kernel-*.tar.gz`（`build.sh` 仍会校验大小和 SHA-256）。构建脚本本身也在 workflow 中
被实际执行，因此任何 push 都能产出可下载的 boot 镜像。

## 注意事项

- **适用范围**：仅针对 Xiaomi Mi Max 2 (`oxygen`) 的 LineageOS `24.0-20261223-UNOFFICIAL-oxygen`（内核 `5.4.302-qgki`，Android 17）。其他 ROM/内核版本的 ramdisk、配置、boot header 可能不同，不能直接套用。
- **配置一致性**：`config/oxygen_ksu.config` 与设备原机 `/proc/config.gz` 对比，除 KernelSU 相关 8 行外没有任何差异（`INPUT_KEYBOARD=y`、`KEYBOARD_GPIO=y` 等按键选项均与原厂一致；LTO/CFI/模块签名等也一致）。
- **msm_vidc 修复**：本仓库与 `oxygen-ksu-droidspaces` 使用同一份内核源码。`msm_vidc_3x` 在 5.4 上并发打开两个 `/dev/video*` 会话时，会因 debugfs 实例名 `inst_%pK` 对无 `CAP_SYSLOG` 的进程输出全 0 而重名，`debugfs_create_dir()` 返回 `ERR_PTR(-EEXIST)` 并被驱动错误解引用，导致 `Kernel panic - not syncing: Fatal exception` 后看门狗重启。补丁来自 [halibw/android_kernel_xiaomi_oxygen PR #2](https://github.com/halibw/android_kernel_xiaomi_oxygen/pull/2)，见 `patches/kernel/README.md`。该修复已在 `oxygen-ksu-droidspaces` 仓库完整编译并真机验证（DroidSpaces 容器可正常启动）；本仓库仅同步补丁，未重新编译，现有 `dist/` 与旧 Release 不含修复。
- **内核模块/vermagic**：本内核只内置 KSU 驱动并生成 `Image.gz-dtb`，不编译外部 `.ko`；该 ROM 的原厂配置本身也把必要驱动编进内核（运行中 `/proc/modules` 为空）。如果之后加载其他版本编译的第三方 `.ko`，由于 `uname -r` 后缀与原厂不同，可能出现 vermagic 不匹配；这不影响本仓库目标。
- **安全补丁/版本**：内核源码 pin 在维护者仓库 `lineage-24.0` 分支提交 `9fa2452...`，内核版本 5.4.302；基础 boot 镜像来自 2026-12-23 ROM 包、原机内核 banner 为 `5.4.302-qgki-10022-g6d83f53e23dc`。KernelSU-Next legacy 的 manual hook 是基于该内核源码状态适配的。
- **管理器更新**：不要覆盖安装官方稳定版 v3.4.2（33355）管理器，否则会重新出现 UAPI 5 < 7 的警告。若要更新管理器，请确认新版本的 Kernel/Manager UAPI 都是 7（或对应调整内核）。
- **首次启动较慢**：本机实测首次启动约 30–120 秒；`fastboot boot` 临时启动时 `adb` 连接在启动阶段短暂断开再回来是正常现象。
- **不要同时刷 Magisk 等其他 root 方案**：本镜像只内置 KernelSU-Next；混用可能导致启动或 su 接管冲突。
- **`fastboot flash boot` 警告**：部分旧版 fastboot 会尝试读取 `super` 分区做 AVB footer 校验并打印 `unknown command` 警告，但随后 `Writing 'boot' OKAY` 即表示写入成功。本机实测可正常启动。

## 目录结构

```text
.
├── build.sh                         # 一键构建入口
├── README.md
├── NOTICE.md                        # 第三方组件与许可说明
├── .gitignore
├── base/
│   └── boot_original_20261223.img   # 原 ROM boot 模板（ramdisk/header/ramdisk）
├── config/
│   └── oxygen_ksu.config            # 原机内嵌配置 + KSU 选项
├── docs/
│   └── ksu-working.png              # 实机管理器截图
├── manager/
│   └── KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk
├── patches/
│   └── kernel/
│       ├── 0001-msm-vidc_3x-Set-device_caps-on-the-video-nodes.patch
│       ├── 0002-msm-vidc_3x-Fix-Oops-when-two-sessions-are-open.patch
│       └── README.md
├── scripts/
│   ├── download_range.py            # 并行/回退下载 + SHA256 校验
│   ├── patch_kernel.py              # kernel manual hooks + Kconfig/Makefile
│   └── repack_boot.py               # 纯 Python boot v1 重打包
└── third_party/
    └── kernelsu-next/
        ├── LICENSE                   # GPL-3.0
        ├── README.md
        └── kernel/                   # legacy 驱动源码（含 include/uapi 实体头文件）
```

构建产物（均在 `.gitignore` 中）：

```text
.cache/                             # 下载的 tarball 与解压后的 clang 工具链
build/kernel/                       # 临时内核源码树
build/out/                          # Kbuild 输出（vmlinux、Image、Image.gz-dtb、System.map 等）
build/*.log                         # 各步骤日志
dist/boot_ksunext_v3.4.2_oxygen.img # 最终 boot 镜像
```

## 许可与致谢

- 本仓库原创的构建脚本（`build.sh`、`scripts/*.py`）、GitHub Actions 工作流和文档采用
  **Apache License, Version 2.0**，见 [LICENSE](LICENSE)。
- 第三方组件保持各自许可证，Apache-2.0 不覆盖它们；详见 [NOTICE.md](NOTICE.md)。
- 内核源码：[`halibw/android_kernel_xiaomi_oxygen`](https://github.com/halibw/android_kernel_xiaomi_oxygen)（GPL-2.0，构建时从 GitHub 下载，不在本仓库内重分发源码树）。
- [KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next)（GPL-3.0）：`third_party/kernelsu-next` 内核驱动及 `manager/` 下的 dev 管理器 APK 均来自其官方仓库/CI，见各目录 README 与 LICENSE。
- [halibw/android_kernel_xiaomi_oxygen PR #2](https://github.com/halibw/android_kernel_xiaomi_oxygen/pull/2)：msm_vidc_3x `device_caps` 与 debugfs Oops 修复补丁（作者 Rage911）。
- AOSP clang r596125 预编译工具链来自 [Android Open Source Project](https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/) 的镜像归档。
- 原始 boot 镜像来自 LineageOS `24.0-20261223-UNOFFICIAL-oxygen` ROM 包（供保留本机 ramdisk 与 boot header 使用；如你介意再分发 ROM 组件，可用自己的同版本 `boot.img` 替换并通过 `ALLOW_ANY_BASE=1 BASE_BOOT=...` 构建）。
- 本仓库内的脚本和构建配置为配套工作流整理；第三方组件的许可以各自 LICENSE 为准，详见 [NOTICE.md](NOTICE.md)。
