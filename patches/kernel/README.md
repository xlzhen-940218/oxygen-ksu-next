# oxygen kernel fix patches (msm_vidc_3x)

These patches are not part of the DroidSpaces-OSS kernel configuration guide.
They fix a Qualcomm `msm_vidc_3x` video driver bug in the
`halibw/android_kernel_xiaomi_oxygen` `lineage-24.0` tree that makes the device
reboot as soon as two V4L2 video sessions are opened at the same time.

Upstream source: [halibw/android_kernel_xiaomi_oxygen PR #2 — "msm: vidc_3x:
Fix hardware video codecs on 5.4 (device_caps, debugfs Oops)"](https://github.com/halibw/android_kernel_xiaomi_oxygen/pull/2)

- `0001-msm-vidc_3x-Set-device_caps-on-the-video-nodes.patch`
  (commit `64ce1774e6742d1186959611c513d79a2bddbba3`, author Rage911)
- `0002-msm-vidc_3x-Fix-Oops-when-two-sessions-are-open.patch`
  (commit `8f783d7aceef232e56e2b0c63e5348d7d592400a`, author Rage911)

The patches are the upstream commits unchanged (mailbox format). The build
script applies them with `patch -p1`, which ignores the mailbox header.

## Why they are needed

Opening `/dev/video*` creates a `msm_vidc_3x` instance. Its debugfs directory
was named with `inst_%pK`, which prints `inst_0000000000000000` for processes
without `CAP_SYSLOG` (for example the DroidSpaces `ds-monitor` process that
scans `/dev/video*` in `--gpu` mode). The second session therefore gets
`-EEXIST` from `debugfs_create_dir()`, an `ERR_PTR` on Linux 5.4. The driver
only checked `if (!dir)` and dereferenced the error pointer, producing:

```text
Unable to handle kernel access to user memory outside uaccess routines at virtual address 000000000000001f
Internal error: Oops: 96000005 [#1] PREEMPT SMP
CPU: 5 PID: 3836 Comm: [ds-monitor] ...
pc : msm_vidc_debugfs_init_inst+0xbc/0x1f0
Call trace:
 msm_vidc_debugfs_init_inst
 msm_vidc_open
 msm_v4l2_open
 v4l2_open
 ...
Kernel panic - not syncing: Fatal exception
```

Patch 0002 makes instance names unique with a running counter and checks the
debugfs return values with `IS_ERR_OR_NULL()`.

Patch 0001 sets `vdev->device_caps` on the decoder and encoder nodes. On Linux
5.4, V4L2 only accepts format/buffer ioctls when `device_caps` has video
capabilities; without it `VIDIOC_QUERYCAP` reports no video capabilities, so
Android's `OMX.qcom` codecs fail to initialise and DroidSpaces does not
recognise the nodes as hardware codecs to mirror into the container.

## Verification and sync status

Both patches were verified on the Mi Max 2 with LineageOS 24.0 (Android 17,
kernel 5.4.302-qgki) in the sibling `oxygen-ksu-droidspaces` repository:
`debian13` container starts with GPU mode enabled, no Oops occurs when
DroidSpaces probes all video nodes, and the codec nodes are mirrored.

The patches and the build-script hook were synced to this `oxygen-ksu-next`
repository afterwards. **No rebuild was performed here**: the existing
`dist/boot_ksunext_v3.4.2_oxygen.img` and GitHub Releases/Tags created before
this sync were built without these patches. Run `bash build.sh` (or push this
change to trigger the Actions workflow) to produce an image containing them.

License: the upstream kernel driver and these patches are GPL-2.0.
