# coding = utf-8
# Arch   = manyArch
#
# @File name:       log_style.py
# @brief:           日志着色规则：警告琥珀色、错误红色
#                   - CLI 输出 ANSI 色码（仅在终端下生效，重定向/被捕获时保持纯文本）
#                   - GUI 日志区用 HTML 颜色（白底，取 amber-700 / red-800）
#                   - 严重级别从既有日志前缀（⚠️ / ❌）与标签（[WARNING] / [ERROR]）
#                     识别，CLI 与 GUI 共用同一套判定，避免两边规则漂移
# @attention:       None
# @Author:          wyb
# @History:         2026-11-03          Create

import os
import re
import sys

# ANSI 颜色（终端）
ANSI_WARNING = "\033[33m"   # 黄色档，终端通常显示为琥珀色
ANSI_ERROR = "\033[31m"     # 红色
ANSI_RESET = "\033[0m"

# GUI 日志区颜色（白底可读）
GUI_WARNING_COLOR = "#b45309"   # amber-700
GUI_ERROR_COLOR = "#c62828"     # red-800

_ERROR_PREFIXES = ("❌", "🛑")
_WARNING_PREFIXES = ("⚠️", "⚠")
_ERROR_TAGS = ("[ERROR]", "[错误]", "[缺失]", "[异常]")
_WARNING_TAGS = ("[WARNING]", "[警告]")

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(message) -> str:
    """移除 ANSI 色码（GUI 日志区不允许出现控制符）。"""
    return _ANSI_RE.sub("", str(message))


def severity(message):
    """判定日志级别：返回 "error" / "warning" / None（普通消息）。

    识别规则与现有输出习惯一致：
    - 行首 ❌ / 🛑，或文本含 [ERROR] / [错误] / [缺失] / [异常] → error
    - 行首 ⚠️ / ⚠，或文本含 [WARNING] / [警告] → warning
    错误优先：同一行同时出现两类标记时按错误处理。
    """
    text = strip_ansi(message).lstrip()
    if text.startswith(_ERROR_PREFIXES) or any(tag in text for tag in _ERROR_TAGS):
        return "error"
    if text.startswith(_WARNING_PREFIXES) or any(tag in text for tag in _WARNING_TAGS):
        return "warning"
    return None


def ansi(message, level=None) -> str:
    """按级别给消息套 ANSI 色码（level 为 None 时自动识别；普通消息原样返回）。"""
    text = str(message)
    level = level or severity(text)
    if level == "error":
        return f"{ANSI_ERROR}{text}{ANSI_RESET}"
    if level == "warning":
        return f"{ANSI_WARNING}{text}{ANSI_RESET}"
    return text


def html_color(message):
    """返回 GUI 日志应使用的颜色；普通消息返回 None。"""
    level = severity(message)
    if level == "error":
        return GUI_ERROR_COLOR
    if level == "warning":
        return GUI_WARNING_COLOR
    return None


def color_enabled() -> bool:
    """仅终端输出 ANSI 色码：管道/重定向/GUI 的 stdout 捕获时保持纯文本。"""
    if os.environ.get("NO_COLOR"):
        return False
    try:
        return bool(sys.stdout.isatty())
    except Exception:
        return False


def print_styled(message="", level=None, enabled=None):
    """CLI 输出：警告琥珀、错误红色，其余原样。

    enabled 显式指定是否着色（测试用）；缺省按 stdout 是否终端决定。
    """
    use_color = color_enabled() if enabled is None else enabled
    text = str(message)
    print(ansi(text, level) if use_color else text)
