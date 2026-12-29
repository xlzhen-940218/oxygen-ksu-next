# 构建与设备验证记录

验证日期：2026-12-29（Asia/Shanghai）

## 1. 干净目录一键构建（含完整网络下载）

为了确认仓库不依赖之前会话的缓存，把本目录复制到 WSL 内的一个全新空目录
（没有 `.cache/`、`build/`、`dist/`），直接运行：

```bash
JOBS=8 bash build.sh
```

环境：Ubuntu 24.04.5 LTS on WSL2，x86_64，8 核，8GB 内存，AOSP clang r596125。

### 下载阶段

- 内核源码 tarball：`https://github.com/halibw/android_kernel_xiaomi_oxygen/archive/9fa2452f3b50d643994545f7234b5bf8ab04f78d.tar.gz`
  - 脚本检测到服务器不支持 HTTP Range，自动回退单连接并支持断点续传；
  - 校验通过：大小 192,610,853 字节，SHA-256 `e280e946d1bb04b2c8449e6a594ea141127597c8d82b1b2c5fa54cb3e9cd3161`。
- AOSP clang r596125：
  - 6 路并行 Range 请求，单个分片中途断开后自动重试并续传完成；
  - 校验通过：大小 1,090,971,911 字节，SHA-256 `f8019028220eedf61f4bafd62452cdad4624a8b9e954e2470e6b59fa417a457c`。
- 另外单独验证了 `scripts/download_range.py` 在 manager APK（15.9 MiB）上的断点续传：
  日志出现 `part 02 resumed after 2 attempt(s)`，最终 SHA-256 与发布资产一致。

### 编译与打包阶段

脚本完成了：

- AOSP clang 22.0.2 / r596125 解压和版本确认；
- 内核源码解压（tarball 内的 43 个符号链接正常保留）；
- 复制仓库内 vendored KernelSU-Next legacy 驱动并应用 manual hooks；
- `security/selinux/` 生成 `flask.h`、`av_permissions.h`；
- `drivers/kernelsu/` 触发 KernelSU Kbuild 的 namespace/seccomp/SELinux backport 并编译 KSU 驱动（日志确认 `Hook mode: Manual`、版本 override 33355、tag v3.4.2）；
- 一次性完成 LTO vmlinux 链接，产出 `Image.gz-dtb`；
- 校验 `System.map` 中存在 `kernelsu_init`、`ksu_handle_sys_reboot`、`ksu_handle_newfstat_ret`；
- 校验内核字符串包含 `welcome to KernelSU version 33355`；
- 使用 `scripts/repack_boot.py` 完成 boot 镜像重打包。

最终日志：

```text
==================== BUILD SUCCESS ====================
Boot image : .../dist/boot_ksunext_v3.4.2_oxygen.img
SHA-256    : 4a666791d841b63aa09f0618b2b7dcb565cb0bd002dc95a1dce24fcc25a1b3a5
Kernel     : Linux version 5.4.302-qgki (root@...) ... clang version 22.0.2 ...
=======================================================
```

输出文件：

- 大小：21,383,168 字节
- SHA-256：`4a666791d841b63aa09f0618b2b7dcb565cb0bd002dc95a1dce24fcc25a1b3a5`
- Header：v1，page_size 2048，kernel_addr `0x80008000`，ramdisk_addr `0x81000000`
- kernel blob：19,864,005 字节（gzip ARM64 Image 42,279,424 字节 + 追加 DTB 325,303 字节）
- ramdisk：1,515,295 字节，与原 ROM boot 镜像解出的 ramdisk 逐字节一致
- DTB：与原 ROM 内嵌 DTB 的 SHA-256 一致（`0062384b...d2608a61`）

> 每次编译的 `Linux version` 里带有编译时间和 hostname，因此 boot 镜像的
> SHA-256 会随构建时间变化；上值是本次验证产物的 hash，不是固定期望值。

### 配置一致性检查

用 `build/out/.config` 与从设备 `/proc/config.gz` 提取的原厂配置逐项对比：

```text
only_stock: 0
only_built: [
  '# KernelSU',
  '# end of KernelSU',
  'CONFIG_KSU=y',
  'CONFIG_KSU_MANUAL_HOOK=y',
  '# CONFIG_KSU_DEBUG is not set',
  '# CONFIG_KSU_DISABLE_MANAGER is not set',
  '# CONFIG_KSU_DISABLE_POLICY is not set',
  '# CONFIG_KSU_ALLOWLIST_WORKAROUND is not set'
]
```

也就是除 KernelSU 的 8 行外，其余配置（包括 `CONFIG_INPUT_KEYBOARD=y`、
`CONFIG_KEYBOARD_GPIO=y`、LTO/CFI、模块签名等）与原厂一致。

## 2. 真机刷入验证

把上面全新构建出的 `dist/boot_ksunext_v3.4.2_oxygen.img` 通过 fastboot 写入
`boot` 分区并重启：

```text
$ fastboot flash boot dist/boot_ksunext_v3.4.2_oxygen.img
Sending 'boot' (20882 KB)                          OKAY [  0.572s]
Writing 'boot'                                     OKAY [  0.153s]
Finished. Total time: 0.875s

$ adb shell uname -r
5.4.302-qgki

$ adb shell getprop sys.boot_completed
1

$ adb shell getenforce
Enforcing

$ adb shell su -c id
uid=0(root) gid=0(root) groups=0(root) context=u:r:ksu:s0

$ adb shell dumpsys package com.rifsxd.ksunext | grep -E 'versionName|versionCode'
versionCode=33777 ...
versionName=v3.4.2-422-g5f62366c
```

管理器界面确认：

- 状态：**工作中**，**BUILT-IN (GKI1)**
- 内核 KernelSU 版本：`v3.4.2 (33355-7)`
- 管理器版本：`v3.4.2-422-g5f62366c (33777-7)`
- Hook 模式：`Manual`
- 无“管理器版本过低”警告

截图见 [ksu-working.png](ksu-working.png)。

说明：在 `adb shell su` 第一次生效前，需要在管理器 → 超级用户 → `Shell` 中打开
“超级用户”开关；这是 KernelSU 只对白名单 UID 触发 sucompat 的默认行为。

## 3. 复现命令

```bash
# 构建（Linux / WSL2 x86_64；首次需要网络下载，之后复用 .cache）
bash build.sh

# 刷入
adb reboot bootloader
fastboot flash boot dist/boot_ksunext_v3.4.2_oxygen.img
fastboot reboot

# 管理器（UAPI 7 的 dev 构建）
adb install -r manager/KernelSU_Next_v3.4.2-422-g5f62366c_33777-release.apk
adb shell su -c id

# 回滚
adb reboot bootloader
fastboot flash boot base/boot_original_20261223.img
fastboot reboot
```

## 4. msm_vidc_3x 修复补丁同步（2026-12-29 晚，未重新编译）

`oxygen-ksu-droidspaces` 仓库在使用同一份内核源码（`9fa2452`，`lineage-24.0`）
构建的镜像上复现并修复了 DroidSpaces 启动容器时设备自动重启的问题：
`msm_vidc_3x` 的 debugfs 实例名使用 `inst_%pK`，在没有 `CAP_SYSLOG` 的进程里
全部为 `inst_0000000000000000`，第二个并发会话得到 `ERR_PTR(-EEXIST)` 并被
解引用，触发 `Kernel panic - not syncing: Fatal exception` 后看门狗重启。

已按相同内容同步到本仓库：

- 新增 `patches/kernel/0001-msm-vidc_3x-Set-device_caps-on-the-video-nodes.patch`
  与 `patches/kernel/0002-msm-vidc_3x-Fix-Oops-when-two-sessions-are-open.patch`
  （来自 [halibw/android_kernel_xiaomi_oxygen PR #2](https://github.com/halibw/android_kernel_xiaomi_oxygen/pull/2)）；
- `build.sh` 在 manual hooks 之后、生成 `.config` 之前自动用 `patch -p1` 应用这
  两枚补丁，并将 `patch` 加入依赖检查与自动安装列表。

用本仓库此前构建留下的原始内核树（`/root/oxygen-ksu-fresh3/repo/build/kernel`）
做了 `patch --dry-run`，两枚补丁均干净应用；该树中补丁前
`msm_vidc_debug.c` 第 437 行为 `snprintf(..., "inst_%pK", inst)`，
`msm_v4l2_vidc.c` 中 `device_caps` 出现 0 次，与 `oxygen-ksu-droidspaces`
修复前一致。

按本次要求**没有在 `oxygen-ksu-next` 重新编译**：

- 本仓库现有的 `dist/boot_ksunext_v3.4.2_oxygen.img`（SHA-256 `4a666791…`）以及
  GitHub Release `oxygen-build-1-9c67a4e` 是在同步补丁之前构建的，**不包含**这两枚
  修复补丁，仍存在该 panic；需要重新运行 `bash build.sh` 或 push 新提交触发
  Actions 才能得到带修复的镜像。
- 修复后的镜像、构建记录和真机验证（DroidSpaces 容器启动成功、并发打开
  `/dev/video*` 不再 panic）见 `oxygen-ksu-droidspaces` 仓库的
  `docs/VERIFICATION.md`。
