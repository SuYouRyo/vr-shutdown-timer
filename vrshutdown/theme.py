"""主题：深色 / 浅色 QSS，针对 VR 环境放大字号与点击区域。

设计方向「深空极光 Aurora」：
  - 深蓝墨色底 + 顶部径向渐晕，主界面计时卡上方有一团随状态呼吸的氛围光（由
    widgets.paint_glow 在 MainWindow.paintEvent 中绘制，颜色取自 glow_* 标记）；
  - 圆角更大、描边更细，主按钮用绿色渐变，强调色只留给模式切换与焦点；
  - 所有视觉参数（颜色 + 圆角）都收在调色板字典里，换方向只需换一份字典。
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

from .config import assets_dir

# 几何圆角（px），两套主题共用
_RADIUS = {
    "r_card": "22px",
    "r_card_big": "26px",
    "r_btn": "16px",
    "r_btn_big": "18px",
    # 注意：Qt 的 border-radius 若超过控件高度的一半（如 40px 高的按钮用 24px），
    # 圆角会退化成直角；这里取 20px，保证 40px 高的「设置」按钮仍能圆角。
    "r_pill": "20px",
    "r_small": "14px",
}

DARK = {
    "bg": "#070c17",
    "bg_top": "#101d38",
    "card": "#101a2e",
    "hero_top": "#16253f",
    "card_alt": "#172440",
    "border": "#223252",
    "border_hi": "#2c426a",
    "text": "#eef4ff",
    "muted": "#8ea3c6",
    "timer": "#62d0ff",
    "timer_active": "#4fe3a1",
    "accent": "#38bdf8",
    "accent_soft": "#0f2d4a",
    "accent_text": "#a5e2ff",
    "primary": "#18b868",
    "primary_top": "#2bd881",
    "primary_bottom": "#12a45e",
    "primary_hover_top": "#37e58f",
    "primary_hover_bottom": "#18b96c",
    "primary_press_top": "#14a45c",
    "primary_press_bottom": "#0c8a4c",
    "primary_edge": "#34e08d",
    "primary_text": "#ffffff",
    "primary_disabled": "#1a3329",
    "danger": "#ff5d6c",
    "danger_hover": "#ff7d89",
    "danger_press": "#d8404f",
    "danger_top": "#ff6472",
    "danger_bottom": "#e63d4e",
    "danger_soft": "#3a1420",
    "neutral": "#16243c",
    "neutral_hover": "#1d3050",
    "neutral_press": "#0f1a2d",
    "input_bg": "#0a1426",
    "disabled": "#5b6f90",
    "menu_bg": "#111c32",
    "menu_sel": "#1b3a5e",
    "reminder_top": "#221622",
    "glow_idle": "#38bdf8",
    "glow_active": "#34d399",
    "glow_idle_alpha": "30",
    "glow_idle_amp": "10",
    "glow_active_alpha": "66",
    "glow_active_amp": "22",
    "status_error": "#ff6b78",
    "status_warn": "#fbbf24",
    "status_ok": "#4fe3a1",
    **_RADIUS,
}

LIGHT = {
    "bg": "#eaf0fa",
    "bg_top": "#ffffff",
    "card": "#ffffff",
    "hero_top": "#f3f9ff",
    "card_alt": "#f3f7fd",
    "border": "#d2deee",
    "border_hi": "#b9cbe3",
    "text": "#0e1c33",
    "muted": "#5a708f",
    "timer": "#0a7fd0",
    "timer_active": "#0f9d58",
    "accent": "#1b8df6",
    "accent_soft": "#e2f1ff",
    "accent_text": "#0b65b5",
    "primary": "#16ad62",
    "primary_top": "#24c66e",
    "primary_bottom": "#12a45c",
    "primary_hover_top": "#31d67c",
    "primary_hover_bottom": "#17b669",
    "primary_press_top": "#0f9452",
    "primary_press_bottom": "#0c8448",
    "primary_edge": "#1fb56a",
    "primary_text": "#ffffff",
    "primary_disabled": "#bfe6d0",
    "danger": "#e5484d",
    "danger_hover": "#f06065",
    "danger_press": "#bf3439",
    "danger_top": "#f06065",
    "danger_bottom": "#dc3b42",
    "danger_soft": "#ffe4e6",
    "neutral": "#ffffff",
    "neutral_hover": "#eef3fc",
    "neutral_press": "#dfe8f6",
    "input_bg": "#f7faff",
    "disabled": "#9aabc2",
    "menu_bg": "#ffffff",
    "menu_sel": "#dbeafe",
    "reminder_top": "#fff6f6",
    "glow_idle": "#38bdf8",
    "glow_active": "#34d399",
    "glow_idle_alpha": "26",
    "glow_idle_amp": "8",
    "glow_active_alpha": "48",
    "glow_active_amp": "14",
    "status_error": "#d92d3a",
    "status_warn": "#b45309",
    "status_ok": "#0f9d58",
    **_RADIUS,
}

_CHECK_NAME = "check_{theme}.png"
_check_cache: dict[str, str] = {}


def _checkmark_file(theme: str) -> str:
    """生成带白色对勾的透明 PNG，供 QCheckBox::indicator:checked 使用。

    目录不可写时返回空串：此时复选框退化为纯色方块，功能不受影响。
    """
    if theme in _check_cache:
        return _check_cache[theme]

    directory = assets_dir()
    if directory is None:
        _check_cache[theme] = ""
        return ""

    size = 48
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    path = QPainterPath(QPointF(size * 0.22, size * 0.52))
    path.lineTo(size * 0.42, size * 0.72)
    path.lineTo(size * 0.79, size * 0.29)
    pen = QPen(QColor("#ffffff"), size * 0.14)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(path)
    painter.end()

    target = directory / _CHECK_NAME.format(theme=theme)
    try:
        pix.save(str(target), "PNG")
    except Exception:
        _check_cache[theme] = ""
        return ""
    text = str(target).replace("\\", "/")
    _check_cache[theme] = text
    return text


_QSS = """
* {
    font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
}
QWidget {
    color: @text;
    font-size: 16px;
}
QWidget#Root {
    background: qradialgradient(cx: 0.5, cy: 0.2, radius: 1.05, fx: 0.5, fy: 0.2,
                                stop: 0 @bg_top, stop: 1 @bg);
}
QDialog {
    background-color: @bg;
}

/* ------------------------------------------------------------------ 卡片 -- */
QFrame#Card {
    background-color: @card;
    border: 1px solid @border;
    border-radius: @r_card;
}
QFrame#HeroCard {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                stop: 0 @hero_top, stop: 1 @card);
    border: 1px solid @border_hi;
    border-radius: @r_card;
}

/* ------------------------------------------------------------------ 文字 -- */
QLabel#TitleLabel {
    font-size: 22px;
    font-weight: 700;
    letter-spacing: 0.5px;
    color: @text;
}
QLabel#EyebrowLabel {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
    color: @muted;
}
QLabel#TimerLabel {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 82px;
    font-weight: 700;
    color: @timer;
    background: transparent;
}
QLabel#TimerLabel[state="active"] {
    color: @timer_active;
}
QLabel#SubLabel {
    font-size: 15px;
    color: @muted;
}
QLabel#FieldLabel {
    font-size: 15px;
    color: @muted;
}
QLabel#PreviewLabel {
    font-size: 16px;
    font-weight: 600;
    color: @accent_text;
}
QLabel#StatusLabel {
    font-size: 14px;
    font-weight: 600;
    color: @muted;
}
QLabel#StatusLabel[kind="error"] {
    color: @status_error;
}
QLabel#StatusLabel[kind="warn"] {
    color: @status_warn;
}
QLabel#StatusLabel[kind="ok"] {
    color: @status_ok;
}
QLabel#DialogTitle {
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 0.5px;
    color: @text;
}
QLabel#SectionLabel {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: @muted;
}
QLabel#HintLabel {
    font-size: 13px;
    color: @muted;
}
QLabel#ReminderTitle {
    font-size: 30px;
    font-weight: 800;
    color: @danger;
}
QLabel#ReminderCaption {
    font-size: 16px;
    color: @muted;
}
QLabel#ReminderCount {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 76px;
    font-weight: 700;
    color: @danger;
}
QLabel#StepValue {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 30px;
    font-weight: 700;
    color: @text;
    background-color: @input_bg;
    border: 1px solid @border;
    border-radius: @r_small;
}

/* ------------------------------------------------------------- 普通按钮 -- */
QPushButton {
    background-color: @neutral;
    border: 1px solid @border;
    border-radius: @r_btn;
    padding: 8px 16px;
    font-size: 16px;
    font-weight: 600;
    color: @text;
}
QPushButton:hover {
    background-color: @neutral_hover;
    border-color: @border_hi;
}
QPushButton:pressed {
    background-color: @neutral_press;
}
QPushButton:disabled {
    color: @disabled;
    background-color: transparent;
    border-color: @border;
}

QPushButton#PrimaryButton {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                stop: 0 @primary_top, stop: 1 @primary_bottom);
    border: 1px solid @primary_edge;
    border-radius: @r_btn_big;
    color: @primary_text;
    font-size: 27px;
    font-weight: 800;
    padding: 0px;
    letter-spacing: 1px;
}
QPushButton#PrimaryButton:hover {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                stop: 0 @primary_hover_top, stop: 1 @primary_hover_bottom);
}
QPushButton#PrimaryButton:pressed {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                stop: 0 @primary_press_top, stop: 1 @primary_press_bottom);
}
QPushButton#PrimaryButton:disabled {
    background: @primary_disabled;
    border: 1px solid transparent;
    color: @disabled;
}

QPushButton#DangerButton {
    background-color: transparent;
    border: 2px solid @danger;
    border-radius: @r_btn_big;
    color: @danger;
    font-size: 22px;
    font-weight: 700;
    padding: 0px;
    letter-spacing: 1px;
}
QPushButton#DangerButton:hover {
    background-color: @danger;
    color: #ffffff;
}
QPushButton#DangerButton:pressed {
    background-color: @danger_press;
    border-color: @danger_press;
    color: #ffffff;
}
QPushButton#DangerButton:disabled {
    border: 1px solid @border;
    color: @disabled;
    background-color: transparent;
}

QPushButton#DangerSolidButton {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                stop: 0 @danger_top, stop: 1 @danger_bottom);
    border: none;
    border-radius: @r_btn_big;
    color: #ffffff;
    font-size: 24px;
    font-weight: 800;
    padding: 0px;
    letter-spacing: 1px;
}
QPushButton#DangerSolidButton:hover {
    background-color: @danger_hover;
}
QPushButton#DangerSolidButton:pressed {
    background-color: @danger_press;
}

QPushButton#NeutralButton {
    background-color: @neutral;
    border: 1px solid @border_hi;
    border-radius: @r_btn_big;
    color: @text;
    font-size: 22px;
    font-weight: 700;
    padding: 0px;
}
QPushButton#NeutralButton:hover {
    background-color: @neutral_hover;
}

QPushButton#ModeButton {
    background-color: @input_bg;
    border: 1px solid @border;
    border-radius: @r_pill;
    color: @muted;
    font-size: 18px;
    font-weight: 700;
    padding: 6px 10px;
}
QPushButton#ModeButton:hover {
    border-color: @accent;
    color: @accent_text;
}
QPushButton#ModeButton:checked {
    background-color: @accent_soft;
    border: 2px solid @accent;
    color: @accent_text;
}
QPushButton#ModeButton:disabled {
    color: @disabled;
    border-color: @border;
    background-color: transparent;
}

QPushButton#PresetButton {
    background-color: transparent;
    border: 1px solid @border;
    border-radius: @r_pill;
    color: @text;
    font-size: 15px;
    font-weight: 600;
    padding: 6px 2px;
}
QPushButton#PresetButton:hover {
    border-color: @accent;
    color: @accent_text;
    background-color: @accent_soft;
}
QPushButton#PresetButton:pressed {
    background-color: @accent_soft;
}
QPushButton#PresetButton:disabled {
    color: @disabled;
    border-color: @border;
}

QPushButton#GhostButton {
    background-color: transparent;
    border: 1px solid @border;
    border-radius: @r_pill;
    color: @muted;
    font-size: 15px;
    font-weight: 600;
    padding: 6px 14px;
}
QPushButton#GhostButton:hover {
    border-color: @accent;
    color: @accent_text;
    background-color: @accent_soft;
}
QPushButton#GhostButton:disabled {
    color: @disabled;
    border-color: @border;
    background-color: transparent;
}

QPushButton#StepButton {
    background-color: @neutral;
    border: 1px solid @border;
    border-radius: @r_small;
    color: @text;
    font-size: 26px;
    font-weight: 700;
    padding: 0px;
}
QPushButton#StepButton:hover {
    background-color: @neutral_hover;
    border-color: @accent;
    color: @accent_text;
}
QPushButton#StepButton:pressed {
    background-color: @accent_soft;
}
QPushButton#StepButton:disabled {
    color: @disabled;
    border-color: @border;
    background-color: transparent;
}

/* ------------------------------------------------------------ 提醒弹窗 -- */
QDialog#ReminderRoot {
    background: transparent;
}
QFrame#ReminderPanel {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                stop: 0 @reminder_top, stop: 1 @card);
    border: 2px solid @danger;
    border-radius: @r_card_big;
}

/* --------------------------------------------------------------- 复选框 -- */
QCheckBox {
    font-size: 16px;
    color: @text;
    spacing: 14px;
    padding: 4px 0px;
}
QCheckBox:disabled {
    color: @disabled;
}
QCheckBox::indicator {
    width: 26px;
    height: 26px;
    border: 2px solid @border_hi;
    border-radius: 8px;
    background-color: @input_bg;
}
QCheckBox::indicator:hover {
    border-color: @accent;
}
QCheckBox::indicator:checked {
    background-color: @primary;
    border: 2px solid @primary;
    image: url("@check_img");
}
QCheckBox::indicator:disabled {
    border-color: @border;
    background-color: transparent;
}

/* ---------------------------------------------------------------- 滚动条 -- */
QScrollArea#SettingsScroll {
    background: transparent;
    border: none;
}
/* 只让视口与滚动内容透明；不能用无选择器的内联样式，否则会级联覆盖子按钮背景 */
QWidget#qt_scrollarea_viewport, QWidget#ScrollContent {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background-color: @border;
    border-radius: 5px;
    min-height: 48px;
}
QScrollBar::handle:vertical:hover {
    background-color: @accent;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    background: transparent;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    height: 0px;
}

/* ------------------------------------------------------------------ 菜单 -- */
QMenu {
    background-color: @menu_bg;
    border: 1px solid @border;
    border-radius: 12px;
    padding: 6px;
}
QMenu::item {
    padding: 10px 22px 10px 16px;
    border-radius: 8px;
    font-size: 15px;
    color: @text;
}
QMenu::item:selected {
    background-color: @menu_sel;
}
QMenu::item:disabled {
    color: @disabled;
}
QMenu::separator {
    height: 1px;
    background-color: @border;
    margin: 6px 8px;
}

QToolTip {
    background-color: @menu_bg;
    color: @text;
    border: 1px solid @border;
    padding: 6px 10px;
    font-size: 14px;
}
"""


def palette(theme: str) -> dict[str, str]:
    return LIGHT if theme == "light" else DARK


def build_qss(theme: str) -> str:
    colors = dict(palette(theme))
    colors["check_img"] = _checkmark_file(theme)
    qss = _QSS
    # 先替换较长的键，避免 @primary 抢先匹配 @primary_hover
    for key in sorted(colors, key=len, reverse=True):
        qss = qss.replace("@" + key, colors[key])
    return qss
