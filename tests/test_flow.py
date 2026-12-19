"""端到端流程自测：提醒弹窗、取消、到点执行、任务自动删除。

通过 VRSHUTDOWN_DRY_RUN=1 保证**绝不会真的关机**。

    python tests/test_flow.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="vrflow-")
os.environ["VRSHUTDOWN_DRY_RUN"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from vrshutdown.app import Controller  # noqa: E402
from vrshutdown import platform_win  # noqa: E402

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


def pump(app: QApplication, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)


def main() -> int:
    check("dry-run enabled", platform_win.dry_run())
    # 关机命令用 System32 下的绝对路径，避免 PATH 被劫持或裁剪。
    exe = platform_win.shutdown_exe()
    check("shutdown path is absolute",
          exe.lower().endswith("system32\\shutdown.exe"), exe)
    # 「正常关机」不得走会隐含 /f 的 /t>0 形态；只保留 /t 0 的立即正常关机兜底。
    check("normal shutdown args never imply force",
          platform_win.shutdown_args(False, 3) == [exe, "/s", "/t", "0"],
          str(platform_win.shutdown_args(False, 3)))
    check("forced shutdown args",
          platform_win.shutdown_args(True, 5) ==
          [exe, "/s", "/f", "/t", "5", "/c", "VR Shutdown Timer"],
          str(platform_win.shutdown_args(True, 5)))

    app = QApplication(sys.argv[:1])
    ctrl = Controller(app, enable_tray=False)
    cfg = ctrl.config
    cfg.reminder_enabled = True
    cfg.reminder_seconds = 5
    cfg.sound_enabled = False
    cfg.auto_delete_task = True

    # ---------------------------------------------------------- 场景一：提醒 + 取消
    print("[提醒与取消]")
    ctrl.start_task(target=time.time() + 6, mode="countdown", duration=6.0)
    check("task started", ctrl.scheduler.is_active())
    check("persisted for crash recovery", isinstance(cfg.pending_task, dict))

    pump(app, 4.0)
    check("reminder dialog shown",
          ctrl.reminder_dialog is not None and ctrl.reminder_dialog.isVisible())
    check("main window refreshed in countdown state",
          ctrl.window.timer_label.text() != "00:00:00")

    if ctrl.reminder_dialog is not None:
        ctrl.reminder_dialog._on_cancel()
    pump(app, 1.0)
    check("cancel from reminder clears task", not ctrl.scheduler.is_active())
    check("cancel clears persisted task", cfg.pending_task is None)
    check("reminder dialog closed", ctrl.reminder_dialog is None)
    check("cancel status message", "取消" in ctrl.window.status_label.text(),
          ctrl.window.status_label.text())

    # ---------------------------------------------------------- 场景二：到点执行（后台发指令）
    print("[到点执行 - 后台线程]")
    import threading

    original_run_shutdown = platform_win.run_shutdown
    worker_threads: list[str] = []
    gap = {"max": 0.0, "last": time.monotonic()}

    def slow_run_shutdown(force=False, grace=3):  # noqa: ANN001
        worker_threads.append(threading.current_thread().name)
        time.sleep(0.9)  # 模拟 shutdown.exe / 系统响应慢
        return platform_win.ShutdownOutcome(True, False, "stub")

    tick_timer = QTimer()
    tick_timer.setInterval(50)

    def _tick() -> None:
        now = time.monotonic()
        gap["max"] = max(gap["max"], now - gap["last"])
        gap["last"] = now

    tick_timer.timeout.connect(_tick)
    platform_win.run_shutdown = slow_run_shutdown
    tick_timer.start()
    gap["last"] = time.monotonic()
    try:
        ctrl.start_task(target=time.time() + 0.6, mode="countdown", duration=0.6)
        pump(app, 2.6)
    finally:
        tick_timer.stop()
        platform_win.run_shutdown = original_run_shutdown
    check("shutdown ran off the main thread",
          bool(worker_threads) and worker_threads[0] != "MainThread", str(worker_threads))
    check("ui event loop stayed responsive during slow shutdown",
          gap["max"] < 0.5, "max gap %.2fs" % gap["max"])
    check("result applied after background shutdown",
          "关机指令已发出" in ctrl.window.status_label.text(),
          ctrl.window.status_label.text())

    # ---------------------------------------------------------- 场景二·补：发送期间取消
    print("[发送期间取消]")
    worker_started = {"flag": False}

    def slow_ok_shutdown(force=False, grace=3):  # noqa: ANN001
        worker_started["flag"] = True
        time.sleep(0.5)
        return platform_win.ShutdownOutcome(True, False, "stub")

    abort_state = {"calls": 0, "ok": True}

    def fake_abort() -> bool:
        abort_state["calls"] += 1
        return abort_state["ok"]

    original_abort = platform_win.abort_shutdown
    platform_win.run_shutdown = slow_ok_shutdown
    platform_win.abort_shutdown = fake_abort
    try:
        ctrl.start_task(target=time.time() + 0.4, mode="countdown", duration=0.4)
        deadline = time.time() + 2.5
        while time.time() < deadline and not worker_started["flag"]:
            app.processEvents()
            time.sleep(0.02)
        check("shutdown became in-flight", ctrl._shutdown_in_flight)
        ctrl.cancel_task()
        check("cancel during in-flight is deferred",
              "撤回" in ctrl.window.status_label.text(),
              ctrl.window.status_label.text())
        pump(app, 1.2)
    finally:
        platform_win.run_shutdown = original_run_shutdown
        platform_win.abort_shutdown = original_abort
    check("cancel during in-flight aborts once issued",
          abort_state["calls"] == 1 and not ctrl._shutdown_issued,
          "calls=%s issued=%s" % (abort_state["calls"], ctrl._shutdown_issued))
    check("withdrawn status shown after abort",
          "已撤回" in ctrl.window.status_label.text(),
          ctrl.window.status_label.text())

    # ---------------------------------------------------------- 场景三：到点执行（dry-run）
    print("[到点执行 - 自动删除]")
    ctrl.start_task(target=time.time() + 2, mode="countdown", duration=2.0)
    pump(app, 4.0)
    check("task cleared after fire", not ctrl.scheduler.is_active())
    check("auto delete cleared pending", cfg.pending_task is None)
    check("auto delete reset defaults",
          cfg.last_countdown_minutes == 30 and cfg.last_mode == "countdown",
          "minutes=%s mode=%s" % (cfg.last_countdown_minutes, cfg.last_mode))
    check("status reports shutdown issued",
          "关机指令已发出" in ctrl.window.status_label.text(),
          ctrl.window.status_label.text())

    # ---------------------------------------------------------- 场景三：保留设定
    print("[到点执行 - 保留设定]")
    cfg.auto_delete_task = False
    ctrl.window.set_mode("countdown")
    ctrl.window.spin_hours.setValue(2)
    ctrl.window.spin_minutes.setValue(15)
    ctrl.start_task(target=time.time() + 1, mode="countdown", duration=1.0)
    pump(app, 3.0)
    check("pending cleared even when keeping settings", cfg.pending_task is None)
    check("last countdown kept", cfg.last_countdown_minutes == 135,
          str(cfg.last_countdown_minutes))

    # ---------------------------------------------------------- 场景四：无任务时的取消
    print("[边界情况]")
    ctrl.cancel_task()
    check("cancel without task is safe", not ctrl.scheduler.is_active())
    check("cancel without task reports idle",
          "没有进行中" in ctrl.window.status_label.text(),
          ctrl.window.status_label.text())

    ctrl.window.spin_hours.setValue(0)
    ctrl.window.spin_minutes.setValue(0)
    ctrl.window.set_mode("countdown")
    ctrl.window._on_start()
    check("reject zero-length countdown",
          "大于 0" in ctrl.window.status_label.text(),
          ctrl.window.status_label.text())

    # ---------------------------------------------------------- 场景五：时钟模式
    cfg.reminder_enabled = False
    ctrl.window.set_mode("clock")
    ctrl.window.spin_clock_hour.setValue(3)
    ctrl.window.spin_clock_minute.setValue(0)
    ctrl.window._on_start()
    check("clock mode starts task", ctrl.scheduler.is_active())
    task = ctrl.scheduler.task()
    from datetime import datetime, timedelta

    expected = datetime.now().replace(hour=3, minute=0, second=0, microsecond=0)
    if expected <= datetime.now():
        expected += timedelta(days=1)
    check("clock target computed correctly",
          abs(task.target - expected.timestamp()) < 2.0,
          "%s vs %s" % (datetime.fromtimestamp(task.target), expected))
    ctrl.cancel_task()

    print()
    print("通过 %d 项，失败 %d 项" % (PASSED, len(FAILED)))
    for name in FAILED:
        print(" - " + name)
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
