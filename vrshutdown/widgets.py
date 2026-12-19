"""可复用的界面控件与绘制工具。

  - Stepper：VR 友好的大按钮数字步进器；
  - SegmentedControl：互斥分段按钮（主界面模式切换、设置里的关机方式/主题）；
  - ProgressLine：计时卡底部的细进度条；
  - paint_glow：在宿主窗口上叠一层随状态呼吸的径向氛围光。
"""

from __future__ import annotations

import math
import time
from typing import Iterable, Sequence

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

BUTTON_SIZE = 52
VALUE_WIDTH = 76
SEGMENT_HEIGHT = 46


class Stepper(QWidget):
    """[−] 00 [+] 形式的大按钮步进器，支持长按连续调整与滚轮。

    默认在边界处**钳制**（不回绕）：到 0 再减仍是 0，到上限再加仍是上限，
    并自动禁用对应的按钮。这样用户设置「0 分钟」之类的边界值时不会手滑。
    """

    valueChanged = Signal(int)

    def __init__(
        self,
        minimum: int = 0,
        maximum: int = 59,
        value: int = 0,
        suffix: str = "",
        step: int = 1,
        wrap: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._min = int(minimum)
        self._max = int(maximum)
        self._step = max(1, int(step))
        self._wrap = bool(wrap)
        self._value = self._clamp(value)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.minus_button = self._make_button("\u2212")
        self.plus_button = self._make_button("+")

        self.value_label = QLabel(self._format(self._value))
        self.value_label.setObjectName("StepValue")
        self.value_label.setAlignment(Qt.AlignCenter)
        self.value_label.setFixedWidth(VALUE_WIDTH)
        self.value_label.setFixedHeight(BUTTON_SIZE)

        layout.addWidget(self.minus_button)
        layout.addWidget(self.value_label)
        layout.addWidget(self.plus_button)

        self.suffix_label: QLabel | None = None
        if suffix:
            self.suffix_label = QLabel(suffix)
            self.suffix_label.setObjectName("FieldLabel")
            layout.addWidget(self.suffix_label)

        self.setFixedHeight(BUTTON_SIZE)
        self.setFocusPolicy(Qt.NoFocus)
        self.minus_button.clicked.connect(lambda: self._bump(-1))
        self.plus_button.clicked.connect(lambda: self._bump(1))
        self._update_enabled()

    # ------------------------------------------------------------------ 内部
    @staticmethod
    def _format(value: int) -> str:
        return "%02d" % value

    def _make_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("StepButton")
        button.setFixedSize(BUTTON_SIZE, BUTTON_SIZE)
        button.setAutoRepeat(True)
        button.setAutoRepeatDelay(400)
        button.setAutoRepeatInterval(90)
        button.setFocusPolicy(Qt.NoFocus)
        return button

    def _clamp(self, value: int) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError):
            return self._min
        if self._wrap:
            span = self._max - self._min + 1
            if span > 0:
                return self._min + (number - self._min) % span
        return max(self._min, min(self._max, number))

    def _update_enabled(self) -> None:
        if self._wrap:
            return
        self.minus_button.setEnabled(self._value > self._min)
        self.plus_button.setEnabled(self._value < self._max)

    def _bump(self, direction: int) -> None:
        self.setValue(self._value + direction * self._step)

    # ------------------------------------------------------------------ 接口
    def value(self) -> int:
        return self._value

    def setValue(self, value: int) -> None:
        new_value = self._clamp(value)
        if new_value == self._value:
            return
        self._value = new_value
        self.value_label.setText(self._format(new_value))
        self._update_enabled()
        self.valueChanged.emit(new_value)

    def setRange(self, minimum: int, maximum: int) -> None:
        self._min = int(minimum)
        self._max = int(maximum)
        self.setValue(self._value)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if not self.isEnabled():
            return
        delta = event.angleDelta().y()
        if delta:
            self._bump(1 if delta > 0 else -1)
        event.accept()


class SegmentedControl(QWidget):
    """一排互斥的大按钮（ModeButton 样式）。

    主界面的「倒计时 / 指定时间」、设置里的「正常关机 / 强制关机」和
    「深色 / 浅色」共用这一个实现。
    """

    changed = Signal(str)

    def __init__(
        self,
        options: Sequence[tuple[str, str]],
        current: str,
        button_height: int = SEGMENT_HEIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._values = [value for value, _ in options]

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for value, label in options:
            button = QPushButton(label)
            button.setObjectName("ModeButton")
            button.setCheckable(True)
            button.setMinimumHeight(button_height)
            button.setFocusPolicy(Qt.NoFocus)
            button.setCursor(Qt.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setChecked(value == current)
            button.clicked.connect(lambda _=False, v=value: self.changed.emit(v))
            self.group.addButton(button)
            self.buttons[value] = button
            layout.addWidget(button, 1)

    def button(self, value: str) -> QPushButton | None:
        return self.buttons.get(value)

    def value(self) -> str:
        for value, button in self.buttons.items():
            if button.isChecked():
                return value
        return self._values[0]

    def set_value(self, value: str) -> None:
        button = self.buttons.get(value)
        if button is not None:
            button.setChecked(True)

    def set_buttons_enabled(self, enabled: bool) -> None:
        for button in self.buttons.values():
            button.setEnabled(enabled)


class ProgressLine(QWidget):
    """计时卡底部的细进度条：任务进行中按已过比例填充，空闲时只留淡轨道。"""

    def __init__(
        self,
        track: str = "#223252",
        fill: str = "#38bdf8",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._fraction: float | None = None
        self._track = QColor(track)
        self._fill = QColor(fill)
        self.setFixedHeight(6)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_colors(self, track: str, fill: str) -> None:
        self._track = QColor(track)
        self._fill = QColor(fill)
        self.update()

    def set_fraction(self, fraction: float | None) -> None:
        if self._fraction != fraction:
            self._fraction = fraction
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        rect = self.rect()
        radius = rect.height() / 2.0
        track = QColor(self._track)
        if self._fraction is None:
            # 空闲：只画一条淡淡的轨道，表示这里会显示进度
            track.setAlpha(110)
            painter.setBrush(track)
            painter.drawRoundedRect(rect, radius, radius)
            painter.end()
            return
        painter.setBrush(track)
        painter.drawRoundedRect(rect, radius, radius)
        width = int(round(rect.width() * max(0.0, min(1.0, self._fraction))))
        if width > 0:
            width = max(width, rect.height())
            painter.setBrush(self._fill)
            painter.drawRoundedRect(rect.adjusted(0, 0, -(rect.width() - width), 0), radius, radius)
        painter.end()


def paint_glow(
    painter: QPainter,
    host: QWidget,
    target: QWidget,
    colors: dict[str, str],
    active: bool,
    now: float | None = None,
) -> None:
    """在 host 上、target 控件背后叠一团径向氛围光。

    颜色、基础透明度、呼吸幅度都取自调色板的 glow_* 键；运行中更亮、
    呼吸更快。调用方需在 host 的 paintEvent 里先画好样式表背景再调用。
    """
    moment = time.time() if now is None else now
    glow = QColor(colors["glow_active"] if active else colors["glow_idle"])
    base = float(colors["glow_active_alpha"] if active else colors["glow_idle_alpha"])
    amp = float(colors["glow_active_amp"] if active else colors["glow_idle_amp"])
    speed = 2.2 if active else 1.1
    glow.setAlpha(max(0, int(base + amp * math.sin(moment * speed))))

    center = target.mapTo(host, target.rect().center())
    radius = max(target.width() * 0.62, 300.0)
    gradient = QRadialGradient(QPointF(center), radius)
    gradient.setColorAt(0.0, glow)
    fade = QColor(glow)
    fade.setAlpha(0)
    gradient.setColorAt(1.0, fade)
    painter.setPen(Qt.NoPen)
    painter.fillRect(host.rect(), gradient)
