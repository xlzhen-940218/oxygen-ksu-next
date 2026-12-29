#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Integrate KernelSU-Next (manual hooks) into the oxygen 5.4 kernel tree."""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/root/oxygen-ksu/kernel")


def patch(rel, old, new, count=1):
    p = ROOT / rel
    s = p.read_text(errors="surrogateescape")
    n = s.count(old)
    if n != count:
        raise SystemExit(f"[FAIL] {rel}: expected {count} match(es), found {n}")
    p.write_text(s.replace(old, new, count), errors="surrogateescape")
    print(f"[OK] {rel}")


def replace_once(rel, old, new):
    patch(rel, old, new, 1)


# ---------------------------------------------------------------- fs/exec.c
replace_once(
    "fs/exec.c",
    """static int do_execveat_common(int fd, struct filename *filename,
\t\t\t      struct user_arg_ptr argv,
\t\t\t      struct user_arg_ptr envp,
\t\t\t      int flags)
{
\treturn __do_execve_file(fd, filename, argv, envp, flags, NULL);
}""",
    """#ifdef CONFIG_KSU
extern int ksu_handle_execveat(int *fd, struct filename **filename_ptr,
\t\t\t       void *argv, void *envp, int *flags);
#endif

static int do_execveat_common(int fd, struct filename *filename,
\t\t\t      struct user_arg_ptr argv,
\t\t\t      struct user_arg_ptr envp,
\t\t\t      int flags)
{
#ifdef CONFIG_KSU
\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);
#endif
\treturn __do_execve_file(fd, filename, argv, envp, flags, NULL);
}""",
)

# ---------------------------------------------------------------- fs/open.c
replace_once(
    "fs/open.c",
    """long do_faccessat(int dfd, const char __user *filename, int mode)
{
\tconst struct cred *old_cred;""",
    """#ifdef CONFIG_KSU
extern int ksu_handle_faccessat(int *dfd, const char __user **filename_user,
\t\t\t\tint *mode, int *__unused_flags);
#endif

long do_faccessat(int dfd, const char __user *filename, int mode)
{
#ifdef CONFIG_KSU
\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);
#endif
\tconst struct cred *old_cred;""",
)

# ---------------------------------------------------------------- fs/stat.c
replace_once(
    "fs/stat.c",
    """int vfs_statx(int dfd, const char __user *filename, int flags,
\t      struct kstat *stat, u32 request_mask)
{
\tstruct path path;
\tint error = -EINVAL;
\tunsigned int lookup_flags = LOOKUP_FOLLOW | LOOKUP_AUTOMOUNT;

\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |""",
    """#ifdef CONFIG_KSU
extern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);
#endif
#ifdef CONFIG_KSU_MANUAL_HOOK
extern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);
#endif

int vfs_statx(int dfd, const char __user *filename, int flags,
\t      struct kstat *stat, u32 request_mask)
{
\tstruct path path;
\tint error = -EINVAL;
\tunsigned int lookup_flags = LOOKUP_FOLLOW | LOOKUP_AUTOMOUNT;

#ifdef CONFIG_KSU
\tksu_handle_stat(&dfd, &filename, &flags);
#endif
\tif ((flags & ~(AT_SYMLINK_NOFOLLOW | AT_NO_AUTOMOUNT |""",
)
replace_once(
    "fs/stat.c",
    """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat(&stat, statbuf);

\treturn error;
}""",
    """SYSCALL_DEFINE2(newfstat, unsigned int, fd, struct stat __user *, statbuf)
{
\tstruct kstat stat;
\tint error = vfs_fstat(fd, &stat);

\tif (!error)
\t\terror = cp_new_stat(&stat, statbuf);
#ifdef CONFIG_KSU_MANUAL_HOOK
\t/* Android 17 init reads init.rc using st_size: report injected KSU rc too */
\tif (!error)
\t\tksu_handle_newfstat_ret(&fd, &statbuf);
#endif

\treturn error;
}""",
)

# ---------------------------------------------------------------- fs/read_write.c
replace_once(
    "fs/read_write.c",
    """ssize_t vfs_read(struct file *file, char __user *buf, size_t count, loff_t *pos)
{
\tssize_t ret;

\tif (!(file->f_mode & FMODE_READ))""",
    """#ifdef CONFIG_KSU
extern bool ksu_vfs_read_hook;
extern int ksu_handle_vfs_read(struct file **file_ptr, char __user **buf_ptr,
\t\t\t       size_t *count_ptr, loff_t **pos);
#endif

ssize_t vfs_read(struct file *file, char __user *buf, size_t count, loff_t *pos)
{
\tssize_t ret;

#ifdef CONFIG_KSU
\tif (unlikely(ksu_vfs_read_hook))
\t\tksu_handle_vfs_read(&file, &buf, &count, &pos);
#endif

\tif (!(file->f_mode & FMODE_READ))""",
)

# ---------------------------------------------------------------- kernel/reboot.c
replace_once(
    "kernel/reboot.c",
    """SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
\t\tvoid __user *, arg)
{
\tstruct pid_namespace *pid_ns = task_active_pid_ns(current);
\tchar buffer[256];
\tint ret = 0;

\t/* We only trust the superuser with rebooting the system. */""",
    """#ifdef CONFIG_KSU
extern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd,
\t\t\t\t void __user **arg);
#endif

SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,
\t\tvoid __user *, arg)
{
\tstruct pid_namespace *pid_ns = task_active_pid_ns(current);
\tchar buffer[256];
\tint ret = 0;

#ifdef CONFIG_KSU
\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);
#endif

\t/* We only trust the superuser with rebooting the system. */""",
)

# ---------------------------------------------------------------- drivers/input/input.c
replace_once(
    "drivers/input/input.c",
    """static void input_handle_event(struct input_dev *dev,
\t\t\t       unsigned int type, unsigned int code, int value)
{
\tint disposition = input_get_disposition(dev, type, code, &value);

\tif (disposition != INPUT_IGNORE_EVENT && type != EV_SYN)""",
    """#ifdef CONFIG_KSU
extern bool ksu_input_hook;
extern int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code,
\t\t\t\t\t int *value);
#endif

static void input_handle_event(struct input_dev *dev,
\t\t\t       unsigned int type, unsigned int code, int value)
{
\tint disposition = input_get_disposition(dev, type, code, &value);

#ifdef CONFIG_KSU
\tif (unlikely(ksu_input_hook))
\t\tksu_handle_input_handle_event(&type, &code, &value);
#endif

\tif (disposition != INPUT_IGNORE_EVENT && type != EV_SYN)""",
)

# ---------------------------------------------------------------- drivers/Kconfig / Makefile
p = ROOT / "drivers/Kconfig"
s = p.read_text()
if "drivers/kernelsu/Kconfig" not in s:
    idx = s.rfind("endmenu")
    if idx < 0:
        raise SystemExit("drivers/Kconfig: endmenu not found")
    s = s[:idx] + 'source "drivers/kernelsu/Kconfig"\n\n' + s[idx:]
    p.write_text(s)
    print("[OK] drivers/Kconfig")
else:
    print("[SKIP] drivers/Kconfig already patched")

p = ROOT / "drivers/Makefile"
s = p.read_text()
if "kernelsu" not in s:
    if not s.endswith("\n"):
        s += "\n"
    s += "\nobj-$(CONFIG_KSU) += kernelsu/\n"
    p.write_text(s)
    print("[OK] drivers/Makefile")
else:
    print("[SKIP] drivers/Makefile already patched")

# ---------------------------------------------------------------- defconfig
p = ROOT / "arch/arm64/configs/vendor/msm8953_defconfig"
s = p.read_text()
if "CONFIG_KSU=y" not in s:
    if not s.endswith("\n"):
        s += "\n"
    s += "\n# KernelSU-Next\nCONFIG_KSU=y\nCONFIG_KSU_MANUAL_HOOK=y\n"
    p.write_text(s)
    print("[OK] defconfig")
else:
    print("[SKIP] defconfig already has CONFIG_KSU")

print("All patches applied.")
