# coding = utf-8
# Arch   = manyArch
#
# @File name:       version_checker.py
# @brief:           程序启动时的版本检查（用户侧程序更新提示，不是开发者上传发布）
#                   - 读取本地 version.txt（首行为版本号，程序只读不写）
#                   - 请求服务器版本文件 version.txt（https://limitless.net.cn/forDown/wp_publisher/version.txt）
#                   - 版本比较：点号分段、每段为整数，越大越新（1.0.11 > 1.0.8）
#                   - 服务器有新版本 → 蓝色提醒 + 程序包/源码包下载链接，用户下载新版并替换本地旧文件；
#                     服务器版本低于本地 → 黄色警告；请求失败/文件缺失/格式异常 → 黄色警告；
#                     无更新 → 不着色不带 emoji
#                   - CLI 用 ANSI 着色（仅终端；重定向时纯文本），GUI 用 emoji（由 check_and_report 统一渲染）
# @attention:       程序不写版本号（相信用户不手动改 version.txt），版本提升属开发者上传发布动作
# @Author:          wyb
# @History:         2026-09-12          Create

import os
import sys

import requests

import log_style

VERSION_FILENAME = "version.txt"
REMOTE_VERSION_URL = "https://limitless.net.cn/forDown/wp_publisher/version.txt"
DOWNLOAD_URL = "https://limitless.net.cn/forDown/wp_publisher/wp_publisher.zip"         # 程序包（exe，dev\build.ps1 产物）
SRC_DOWNLOAD_URL = "https://limitless.net.cn/forDown/wp_publisher/wp_publisher_src.zip" # 源码包（dev\build.ps1 产物）
CHECK_TIMEOUT = 5  # 秒；检查失败快速降级，不阻塞主流程

# 检查结果状态
STATUS_UP_TO_DATE = "up_to_date"             # 已是最新：不着色 / 无 emoji
STATUS_UPDATE_AVAILABLE = "update_available" # 服务器有新版本：需用户下载新版替换本地文件 → 蓝 / 🔵
STATUS_LOCAL_NEWER = "local_newer"           # 本地高于服务器：黄 / ⚠️
STATUS_CHECK_FAILED = "check_failed"         # 网络请求失败：黄 / ⚠️
STATUS_LOCAL_MISSING = "local_missing"       # 本地版本文件缺失：黄 / ⚠️
STATUS_REMOTE_INVALID = "remote_invalid"     # 服务器版本格式异常：黄 / ⚠️

# ANSI 颜色
_ANSI_BLUE = "\033[34m"
_ANSI_YELLOW = "\033[33m"
_ANSI_RESET = "\033[0m"

# emoji 前缀（GUI 使用；无更新时不带）
_EMOJI = {
    STATUS_UPDATE_AVAILABLE: "🔵",
    STATUS_LOCAL_NEWER: "⚠️",
    STATUS_CHECK_FAILED: "⚠️",
    STATUS_LOCAL_MISSING: "⚠️",
    STATUS_REMOTE_INVALID: "⚠️",
}


def _version_path() -> str:
    """本地 version.txt 路径。
    打包态：_MEIPASS（onedir 下即 _internal，由 spec datas 打包带进）；
    开发态：脚本所在目录。
    """
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, VERSION_FILENAME)


def get_local_version(path=None) -> str:
    """读取本地 version.txt 的首行（strip 后）作为版本号。
    文件缺失/不可读/首行为空时返回 None（程序只读该文件，绝不写入）。
    """
    try:
        with open(path or _version_path(), "r", encoding="utf-8") as f:
            first = f.readline().strip()
    except OSError:
        return None
    return first or None


def parse_version(text) -> tuple:
    """把版本号字符串解析为整数元组，如 "1.0.11" → (1, 0, 11)。
    点号分段，任何一段不是整数或文本为空时返回 None。
    """
    if text is None:
        return None
    text = str(text).strip()
    if not text:
        return None
    parts = []
    for seg in text.split("."):
        seg = seg.strip()
        if not seg.isdigit():
            return None
        parts.append(int(seg))
    if not parts:
        return None
    return tuple(parts)


def compare_versions(a, b):
    """比较两个版本号：a < b 返回 -1，相等 0，a > b 返回 1。
    任一无法解析时返回 None（交由调用方按异常状态处理）。
    """
    pa, pb = parse_version(a), parse_version(b)
    if pa is None or pb is None:
        return None
    if pa < pb:
        return -1
    if pa > pb:
        return 1
    return 0


def fetch_remote_version(url=REMOTE_VERSION_URL, timeout=CHECK_TIMEOUT) -> str:
    """请求服务器端 version.txt，返回首行版本号（strip 后）。
    HTTP 错误 / 超时 / 网络异常 / 内容为空时返回 None（快速降级）。
    """
    try:
        resp = requests.get(url, timeout=timeout)
        resp.raise_for_status()
    except Exception:
        return None
    first = resp.text.splitlines()[0].strip() if resp.text.strip() else ""
    return first or None


def check_update(version_path=None, url=REMOTE_VERSION_URL, timeout=CHECK_TIMEOUT):
    """执行完整程序版本检查（用户侧更新提示），返回 (status, lines)。
    lines 为不含 ANSI/emoji 的纯文本消息行，由调用方按 status 渲染颜色或 emoji。
    """
    local = get_local_version(version_path)
    if local is None:
        return STATUS_LOCAL_MISSING, ["本地版本文件缺失，无法检查程序更新"]

    remote = fetch_remote_version(url, timeout)
    if remote is None:
        return STATUS_CHECK_FAILED, ["无法检查程序更新：网络请求失败（可能导致无法发布文章，毕竟需要连接到limitless才能发布文章）"]

    if parse_version(remote) is None:
        return STATUS_REMOTE_INVALID, [f"服务器版本号格式异常: {remote}"]

    cmp = compare_versions(local, remote)
    if cmp is None:                                                                               # 本地版本也无法解析（理论不可达，防御）
        return STATUS_REMOTE_INVALID, [f"本地版本号格式异常: {local}"]
    if cmp < 0:
        return STATUS_UPDATE_AVAILABLE, [
            f"程序更新可用：本地 {local} → 服务器 {remote}，请下载新版压缩包并替换本地旧版文件（手动更新，记得先备份 config.json）",
            f"程序包下载地址（exe）：{DOWNLOAD_URL}",
            f"源码包下载地址（src）：{SRC_DOWNLOAD_URL}",
        ]
    if cmp > 0:
        return STATUS_LOCAL_NEWER, [f"本地版本 {local} 高于服务器 {remote}（用户请勿手动修改 version.txt；开发者请确认已将最新 version.txt 上传到服务器）"]
    return STATUS_UP_TO_DATE, [f"当前版本 {local}，服务器 {remote}，已是最新版本"]


def _render(status, lines, colored):
    """按状态渲染消息行：CLI（colored=True）用 ANSI 着色；
    GUI（colored=False）只加 emoji 前缀（无更新两者都不加）。
    """
    if status == STATUS_UP_TO_DATE or status not in _EMOJI:
        return lines[:] # 无更新：不着色 / 不带 emoji
    emoji = _EMOJI[status]
    if not colored:
        return [f"{emoji} {line}" for line in lines]
    color = _ANSI_BLUE if status == STATUS_UPDATE_AVAILABLE else _ANSI_YELLOW
    return [f"{color}{emoji} {line}{_ANSI_RESET}" for line in lines]


def check_and_report(print_fn=print, colored=None):
    """统一入口：执行版本检查并把结果逐行交给 print_fn。
    CLI：check_and_report()（终端下 ANSI 着色，重定向时自动纯文本）；
    GUI：check_and_report(self.log, colored=False)（emoji，无 ANSI 码污染日志区）。
    任何异常都不抛出，保证不影响主流程。
    """
    if colored is None:
        colored = log_style.color_enabled()
    try:
        status, lines = check_update()
    except Exception:
        status, lines = STATUS_CHECK_FAILED, ["无法检查程序更新：发生未知错误（不影响使用）"]
    for line in _render(status, lines, colored):
        print_fn(line)
