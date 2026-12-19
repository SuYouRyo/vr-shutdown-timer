"""核心逻辑自测（不涉及真实关机）。

    python tests/test_core.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="vrtest-")

from PySide6.QtCore import QCoreApplication, QTimer  # noqa: E402

from vrshutdown import platform_win  # noqa: E402
from vrshutdown.config import Config, config_path  # noqa: E402
from vrshutdown.scheduler import Scheduler  # noqa: E402
from vrshutdown import diag  # noqa: E402
from vrshutdown.util import (  # noqa: E402
    format_hms,
    format_moment,
    humanize,
    next_occurrence,
)

PASSED = 0
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASSED
    if condition:
        PASSED += 1
        print("  ok   %s" % name)
    else:
        FAILED.append(name)
        print("  FAIL %s %s" % (name, detail))


def test_util() -> None:
    print("[util]")
    check("format_hms", format_hms(3725) == "01:02:05", format_hms(3725))
    check("format_hms zero", format_hms(-5) == "00:00:00")
    check("humanize", humanize(3725) == "1 小时 2 分 5 秒", humanize(3725))
    check("humanize short", humanize(45) == "45 秒", humanize(45))

    from datetime import datetime, timedelta

    now = datetime(2026, 5, 1, 22, 0, 0)
    check("next_occurrence later today",
          next_occurrence(23, 30, now) == datetime(2026, 5, 1, 23, 30))
    check("next_occurrence tomorrow",
          next_occurrence(21, 0, now) == datetime(2026, 5, 2, 21, 0))
    check("next_occurrence exact now -> tomorrow",
          next_occurrence(22, 0, now) == datetime(2026, 5, 2, 22, 0))
    check("format_moment today",
          format_moment(datetime(2026, 5, 1, 23, 30), now) == "今天 23:30")
    check("format_moment tomorrow",
          format_moment(datetime(2026, 5, 2, 1, 0), now) == "明天 01:00")
    check("format_moment weekday",
          format_moment(datetime(2026, 5, 4, 9, 5), now) == "05-04 09:05")


def test_config() -> None:
    print("[config]")
    cfg = Config()
    check("default keeps last task", cfg.auto_delete_task is False, str(cfg.auto_delete_task))
    check("default blocks sleep", cfg.block_sleep is True, str(cfg.block_sleep))
    check("default no custom sound", cfg.sound_file == "", repr(cfg.sound_file))
    cfg.theme = "light"
    cfg.reminder_seconds = 99999
    cfg.last_countdown_minutes = -3
    cfg.force_shutdown = True
    cfg.autostart = 1
    cfg.save()

    check("config file created", config_path().exists(), str(config_path()))
    loaded = Config.load()
    check("theme persisted", loaded.theme == "light", loaded.theme)
    check("reminder clamped", loaded.reminder_seconds == 600, str(loaded.reminder_seconds))
    check("minutes clamped", loaded.last_countdown_minutes == 1, str(loaded.last_countdown_minutes))
    check("bool coerced", loaded.force_shutdown is True and loaded.autostart is True)
    check("pending_task none", loaded.pending_task is None)

    # 宽限时间必须和设置窗口的 Stepper(1, 60) 一致，
    # 否则用户设的 60 秒会被静默压回 30。
    loaded.grace_seconds = 60
    loaded.normalize()
    check("grace_seconds keeps 60", loaded.grace_seconds == 60, str(loaded.grace_seconds))
    loaded.grace_seconds = 999
    loaded.normalize()
    check("grace_seconds clamped high", loaded.grace_seconds == 60, str(loaded.grace_seconds))
    loaded.grace_seconds = 0
    loaded.normalize()
    check("grace_seconds clamped low", loaded.grace_seconds == 1, str(loaded.grace_seconds))

    loaded.pending_task = {"target": time.time() + 60, "mode": "countdown",
                           "duration": 60.0, "started_at": time.time()}
    loaded.save()
    again = Config.load()
    check("pending_task persisted", isinstance(again.pending_task, dict))

    again.pending_task = {"bad": "data"}
    again.normalize()
    check("bad pending_task dropped", again.pending_task is None)

    again.reset_task_defaults()
    check("reset defaults", again.last_mode == "countdown" and again.last_countdown_minutes == 30)


def test_autostart() -> None:
    print("[autostart]")
    if os.name != "nt":
        print("  skip (not windows)")
        return
    original = platform_win.autostart_command()
    command = platform_win.launch_command()
    check("launch command has --minimized", "--minimized" in command, command)

    try:
        enabled = platform_win.set_autostart(True)
    except OSError as exc:  # 不应向外抛异常
        check("set_autostart never raises", False, repr(exc))
        return

    if not enabled:
        # 沙箱/受限环境下注册表写入会被拒绝，此时只要求优雅降级
        print("  skip 注册表写入被当前环境拒绝（程序会提示用户并回滚设置）")
        check("denied write leaves state unchanged",
              platform_win.autostart_command() == original)
        return

    try:
        check("enabled detected", platform_win.is_autostart_enabled())
        check("stored command matches current",
              platform_win._normalize_command(platform_win.autostart_command())
              == platform_win._normalize_command(command))
        check("disable", platform_win.set_autostart(False))
        check("disabled detected", not platform_win.is_autostart_enabled())
    finally:
        # 逐字节还原成运行前的样子：不能简单地 set_autostart(原始布尔值)，
        # 否则机器上一条指向旧路径的残留项会被这个测试顺手删掉。
        _restore_run_value(original)
        check("restored original state",
              platform_win.autostart_command() == original)


def _restore_run_value(value: str) -> None:
    import winreg

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, platform_win.RUN_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        if value:
            winreg.SetValueEx(key, platform_win.RUN_VALUE, 0, winreg.REG_SZ, value)
        else:
            try:
                winreg.DeleteValue(key, platform_win.RUN_VALUE)
            except FileNotFoundError:
                pass


def test_shutdown_branches() -> None:
    """run_shutdown 的分支契约。

    契约（对应设置里的「正常关机 / 强制关机」与「发出指令后的宽限时间」）：
      - 正常关机不得走 `/t N>0` 的 shutdown.exe（Windows 文档：/t>0 时隐含 /f，
        会强制结束未保存的程序）。正常模式走 InitiateSystemShutdownExW(force=0)，
        保留系统倒计时且可被 `shutdown /a` 撤回；API 不可用时退回
        `shutdown.exe /s /t 0`（立即正常关机，不带 /f）。
      - 强制关机走 `shutdown.exe /s /f /t grace`，失败退回 API(force=True)。
      - 不再把正常关机自动升级为强制关机。
    全程用桩替换 _run 与 initiate_shutdown_api，**绝不会真的关机**。
    """
    print("[shutdown]")
    os.environ.pop("VRSHUTDOWN_DRY_RUN", None)

    codes: list[int | None] = []
    calls: list[list[str]] = []
    api_calls: list[tuple[bool, int]] = []
    api_ok = [True]
    original_run = platform_win._run
    original_api = platform_win.initiate_shutdown_api

    def fake_run(args, timeout=10.0):  # noqa: ANN001
        calls.append(list(args))
        return codes.pop(0) if codes else None

    def fake_api(force=False, grace=3):  # noqa: ANN001
        api_calls.append((bool(force), int(grace)))
        return api_ok[0]

    try:
        platform_win._run = fake_run
        platform_win.initiate_shutdown_api = fake_api

        # 正常关机：API(force=False) 成功，不调用 shutdown.exe
        calls.clear()
        api_calls.clear()
        api_ok[0] = True
        outcome = platform_win.run_shutdown(force=False, grace=5)
        check("normal path uses non-forced API",
              outcome.ok and not outcome.escalated and api_calls == [(False, 5)],
              "%s api=%s" % (outcome, api_calls))
        check("normal path never calls shutdown.exe when API works",
              calls == [], str(calls))

        # 正常关机：API 失败 → 退回 shutdown.exe /s /t 0（不带 /f）
        calls.clear()
        api_calls.clear()
        api_ok[0] = False
        codes[:] = [0]
        outcome = platform_win.run_shutdown(force=False, grace=5)
        check("normal fallback uses shutdown.exe without /f",
              outcome.ok and not outcome.escalated and len(calls) == 1
              and "/f" not in calls[0] and calls[0][1:4] == ["/s", "/t", "0"],
              "%s calls=%s" % (outcome, calls))
        check("fallback uses absolute shutdown path",
              calls[0][0].lower().endswith("shutdown.exe"), calls[0][0])

        # 正常关机：API 与 shutdown.exe 都失败 → 明确报失败，不升级为强制
        calls.clear()
        api_calls.clear()
        api_ok[0] = False
        codes[:] = [5]
        outcome = platform_win.run_shutdown(force=False, grace=5)
        check("normal failure does not escalate to forced",
              not outcome.ok and not outcome.escalated
              and len(calls) == 1 and "/f" not in calls[0],
              "%s calls=%s" % (outcome, calls))

        # 强制关机：shutdown.exe /f /t grace 成功
        calls.clear()
        api_calls.clear()
        codes[:] = [0]
        outcome = platform_win.run_shutdown(force=True, grace=7)
        check("forced path uses shutdown.exe with /f",
              outcome.ok and not outcome.escalated and "/f" in calls[0]
              and "7" in calls[0] and api_calls == [],
              "%s calls=%s api=%s" % (outcome, calls, api_calls))

        # 强制关机：1190（已有排队的关机）视为成功
        calls.clear()
        api_calls.clear()
        codes[:] = [1190]
        outcome = platform_win.run_shutdown(force=True, grace=1)
        check("forced already-scheduled counts as success",
              outcome.ok and not outcome.escalated, str(outcome))

        # 强制关机：shutdown.exe 失败 → API(force=True) 兜底
        calls.clear()
        api_calls.clear()
        codes[:] = [5]
        api_ok[0] = True
        outcome = platform_win.run_shutdown(force=True, grace=3)
        check("forced api fallback keeps force flag",
              outcome.ok and not outcome.escalated and (True, 3) in api_calls,
              "%s api=%s" % (outcome, api_calls))

        # 强制关机：都失败 → 报失败
        calls.clear()
        api_calls.clear()
        codes[:] = [5]
        api_ok[0] = False
        outcome = platform_win.run_shutdown(force=True, grace=3)
        check("forced failure is reported",
              not outcome.ok and not outcome.escalated, str(outcome))

        # dry-run：两条路径都不执行任何真实调用
        os.environ["VRSHUTDOWN_DRY_RUN"] = "1"
        calls.clear()
        api_calls.clear()
        o1 = platform_win.run_shutdown(force=False, grace=5)
        o2 = platform_win.run_shutdown(force=True, grace=5)
        check("dry-run skips all real calls",
              o1.ok and o2.ok and not calls and not api_calls,
              "calls=%s api=%s" % (calls, api_calls))
    finally:
        os.environ.pop("VRSHUTDOWN_DRY_RUN", None)
        platform_win._run = original_run
        platform_win.initiate_shutdown_api = original_api
        check("stubs removed", platform_win._run is original_run)


def test_scheduler() -> None:
    print("[scheduler]")
    app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
    cfg = Config()
    cfg.reminder_enabled = True
    cfg.reminder_seconds = 5
    sched = Scheduler(cfg)

    events: list[str] = []
    sched.reminder_due.connect(lambda task, secs: events.append("reminder:%d" % secs))
    sched.fired.connect(lambda task: events.append("fired"))

    # 1) 正常触发
    sched.start(target=time.time() + 1.0, mode="countdown", duration=1.0)
    check("task active", sched.is_active())
    check("pending persisted", cfg.pending_task is not None)

    deadline = time.time() + 4.0
    while time.time() < deadline and "fired" not in events:
        app.processEvents()
        time.sleep(0.02)
    check("fired on time", "fired" in events, str(events))
    check("reminder before fire",
          any(e.startswith("reminder") for e in events), str(events))
    check("task cleared after fire", not sched.is_active())

    # 2) 取消
    events.clear()
    sched.start(target=time.time() + 30, mode="clock", duration=30.0)
    check("cancel returns True", sched.cancel() is True)
    check("cancel clears pending", cfg.pending_task is None)
    check("cancel twice returns False", sched.cancel() is False)
    deadline = time.time() + 0.6
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    check("no fire after cancel", events == [], str(events))

    # 3) 重启恢复
    cfg.pending_task = {
        "target": time.time() + 120,
        "mode": "countdown",
        "duration": 600.0,
        "started_at": time.time(),
    }
    check("restore future task", sched.restore() == "restored")
    check("restored is active", sched.is_active())

    sched.cancel()
    cfg.pending_task = {
        "target": time.time() - 60,
        "mode": "countdown",
        "duration": 600.0,
        "started_at": time.time() - 660,
    }
    check("restore expired task", sched.restore() == "expired")
    check("expired task cleared", not sched.is_active() and cfg.pending_task is None)

    check("restore with nothing", sched.restore() == "none")


def test_recovery_boundaries() -> None:
    """异常恢复的边界情况：剩余时间刚好 3 秒、配置损坏。"""
    print("[recovery-boundaries]")
    app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
    cfg = Config()
    sched = Scheduler(cfg)

    # 剩余刚好 3 秒（等于 MIN_REMAINING_TO_RESTORE 阈值）应判为「已过期」，
    # 不能恢复——否则恢复后 200ms 内就触发，用户连取消的机会都没有。
    cfg.pending_task = {
        "target": time.time() + 3.0,
        "mode": "countdown",
        "duration": 600.0,
        "started_at": time.time() - 597.0,
    }
    check("exactly 3s counts as expired", sched.restore() == "expired")
    check("expired clears pending", cfg.pending_task is None)

    # 剩余略大于阈值则正常恢复
    cfg.pending_task = {
        "target": time.time() + 3.5,
        "mode": "countdown",
        "duration": 600.0,
        "started_at": time.time(),
    }
    check("just above 3s restores", sched.restore() == "restored")
    sched.cancel()

    # 配置损坏：写入非法 JSON，加载应回退到默认值且不抛异常
    config_path().write_text("{ 这不是合法的 JSON !!!", encoding="utf-8")
    recovered = Config.load()
    check("corrupt config falls back to defaults",
          recovered.theme == "dark" and recovered.pending_task is None)
    check("corrupt config auto_delete default False", recovered.auto_delete_task is False)


def test_log_rotation() -> None:
    """日志写满后应轮转为 .1 备份，而不是无限增长或抛异常。"""
    print("[log-rotation]")
    original_max = diag.MAX_BYTES
    diag.MAX_BYTES = 128  # 用很小的阈值触发轮转，避免写几百 KB
    try:
        path = diag.log_path()
        try:
            path.unlink(missing_ok=True)
            path.with_name(path.name + ".1").unlink(missing_ok=True)
        except OSError:
            pass
        for _ in range(10):
            diag.log("x" * 64)  # 每条约 85 字节，10 条约 850 字节 > 128
        check("log rotated to .1", path.with_name(path.name + ".1").exists(),
              str(path.with_name(path.name + ".1")))
        check("log file still exists", path.exists())
    finally:
        diag.MAX_BYTES = original_max


def test_sleep_block_safe() -> None:
    """阻止/恢复睡眠在任何平台上都不应抛异常（非 Windows 是空操作）。"""
    print("[sleep-block]")
    try:
        platform_win.prevent_sleep()
        platform_win.allow_sleep()
        check("prevent/allow sleep never raise", True)
    except Exception as exc:  # noqa: BLE001
        check("prevent/allow sleep never raise", False, repr(exc))


def main() -> int:
    test_util()
    test_config()
    test_autostart()
    test_shutdown_branches()
    test_scheduler()
    test_recovery_boundaries()
    test_log_rotation()
    test_sleep_block_safe()
    print()
    print("通过 %d 项，失败 %d 项" % (PASSED, len(FAILED)))
    if FAILED:
        for name in FAILED:
            print(" - " + name)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
