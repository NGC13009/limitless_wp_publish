# coding = utf-8
# Arch   = manyArch
#
# @File name:       config_loader.py
# @brief:           JSON 配置加载器
#                   - 从 config.json 读取 WordPress 凭据
#                   - 支持 // 行注释和 /* 块注释 */（读取时正则剥离）
#                   - 配置文件外置：打包后位于 exe 同目录，开发时位于脚本同目录
#                   - 首次运行若配置不存在，自动生成模板并提示用户填写
#                   - 记录上次发布/更新结果（last_publish），供 CLI/GUI 无参数复用
#                   - 模板/加载/写入时自动带上 $schema 架构注解（供编辑器补全校验）
# @attention:       config.json 含凭据，请勿提交或分享
# @Author:          wyb
# @History:         2026-09-05          Create
# @History:         2026-09-12          Add save_last_publish / get_last_publish
# @History:         2026-09-12          Add $schema 架构注解（wp_publish_config_schema.json）
# @History:         2026-09-12          Add save_credentials（GUI 配置对话框写入凭据）
# @History:         2026-09-12          Add ensure_config_exists（CLI --help 配置预检）
# @History:         2026-09-13          Add history（操作历史记录读写/清空/格式化）

import os
import re
import sys
import json
from datetime import datetime

CONFIG_FILENAME = "config.json"
CONFIG_SCHEMA_FILENAME = "wp_publish_config_schema.json"

# 默认配置模板（带注释；标准 JSON 不支持注释，读取时由 strip_json_comments 剥离）
# $schema 指向同目录的 wp_publish_config_schema.json，供 VS Code 等编辑器提供补全与校验
CONFIG_TEMPLATE = """\
{
    // 配置架构注解（JSON Schema）：VS Code 等编辑器据此提供字段补全与校验
    // 架构文件与 config.json 同目录：wp_publish_config_schema.json
    "$schema": "./wp_publish_config_schema.json",

    // WordPress 登录用户 ID（注意是 ID 而非用户名，
    // 可在 WordPress 后台「用户 -> 个人资料」页面查看 URL 中的 user_id）
    "wp_user": "你的用户ID",

    // WordPress 应用密码
    // 在「用户 -> 个人资料 -> 应用程序密码」中生成
    // 格式形如 "xxxx xxxx xxxx xxxx xxxx xxxx"
    "wp_app_password": "xxxx xxxx xxxx xxxx xxxx xxxx",

    // 上次发布/更新的文章记录（程序自动维护，发布/更新成功后写入）
    // CLI 的 update/delete 不带参数时会自动复用这里的文章 ID 和 Markdown 文件
    "last_publish": null,

    // 历史操作记录（程序自动维护）：每次发布/更新/删除成功后，
    // 在列表开头插入一条记录（操作类型、标题、文章ID、作者ID、Markdown路径、链接、时间）
    // CLI 用 --history 查看、--clean-history 清空；GUI 日志区提供「打印历史 / 清空历史」按钮
    "history": []
}
"""


class ConfigError(Exception):
    """配置缺失或格式错误"""

    def __init__(self, message, path=None):
        super().__init__(message)
        self.path = path


def get_config_dir() -> str:
    """配置文件所在目录。
    打包（PyInstaller onefile）后：exe 所在目录（外置、可编辑）；
    开发态：本脚本所在目录。
    注意：不要用 sys._MEIPASS —— 那是临时解压目录，用户修改不会保留。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_config_path() -> str:
    """config.json 的绝对路径。
    查找顺序：基准目录（打包态为 exe 目录 / 开发态为脚本目录）→ 上级 → 上上级，
    找到第一个存在的 config.json 即返回；都找不到时返回基准目录下的路径
    （首次运行会在该位置生成模板）。
    """
    base = get_config_dir()
    cur = base
    for _ in range(3):  # 基准目录 + 向上两级
        path = os.path.join(cur, CONFIG_FILENAME)
        if os.path.isfile(path):
            return path
        parent = os.path.dirname(cur)
        if parent == cur:  # 已到根目录（如 C:\ 或 /）
            break
        cur = parent
    return os.path.join(base, CONFIG_FILENAME)


def strip_json_comments(text: str) -> str:
    """剥离 JSON 文本中的 // 行注释和 /* 块注释 */。
    字符串字面量内的内容原样保留（如 URL 中的 "https://" 不会被误删）。
    """
    # 优先匹配字符串（group 1），其次匹配注释（group 2）
    pattern = re.compile(
        r'("(?:\\.|[^"\\])*")|(/\*.*?\*/|//[^\n]*)',
        re.DOTALL,
    )

    def _repl(m):
        if m.group(1) is not None:
            return m.group(1)  # 字符串：原样保留
        return ""  # 注释：删除

    return pattern.sub(_repl, text)


# ==================== $schema 架构注解（供 VS Code 等编辑器定位 schema 文件） ====================
_SCHEMA_HEADER = (
    '    // 配置架构注解（JSON Schema）：VS Code 等编辑器据此提供字段补全与校验\n'
    '    // 架构文件与 config.json 同目录：wp_publish_config_schema.json\n'
    '    "$schema": "./wp_publish_config_schema.json",\n'
)
_SCHEMA_RE = re.compile(r'"\$schema"\s*:')


def _ensure_schema_field(raw: str) -> str:
    """确保配置文本含 "$schema" 字段（供编辑器定位架构文件）。
    模板已自带；对旧版/手写文件在首个 { 后注入，保留原注释与格式。"""
    if _SCHEMA_RE.search(raw):
        return raw
    idx = raw.find("{")
    if idx == -1:
        return raw
    return raw[: idx + 1] + "\n" + _SCHEMA_HEADER + raw[idx + 1:]


def ensure_config_exists() -> tuple:
    """检查 config.json 是否存在，不存在则生成模板（含 $schema 注解）。
    返回 (是否新建, 配置文件路径)。供 CLI --help 等无需凭据的场景调用：
    用户尚未配置时先落盘模板并提醒，而不是等到执行命令才报错。
    """
    path = get_config_path()
    if os.path.exists(path):
        return False, path
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(CONFIG_TEMPLATE)
    except OSError:
        pass  # 目录不可写时跳过，仍按缺失报错
    return True, path


def load_config() -> dict:
    """加载 config.json 并返回 {"wp_user": ..., "wp_app_password": ...}。
    - 文件不存在：写出模板后抛 ConfigError（提示用户填写）
    - JSON 格式错误 / 必填项未填：抛 ConfigError
    - 加载成功后自动补齐 "$schema" 架构注解（缺失时；写失败不影响主流程）
    """
    path = get_config_path()

    if not os.path.exists(path):
        # 首次运行：生成模板
        ensure_config_exists()
        raise ConfigError(
            f"配置文件不存在，已生成模板：\n{path}\n"
            f"请填写 wp_user 和 wp_app_password 后重新运行。",
            path=path,
        )

    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError as e:
        raise ConfigError(f"无法读取配置文件 {path}：{e}", path=path)

    try:
        cfg = json.loads(strip_json_comments(raw))
    except json.JSONDecodeError as e:
        raise ConfigError(
            f"配置文件 JSON 格式错误：{e}\n文件：{path}",
            path=path,
        )

    # 校验必填项（去空白；识别模板占位值）
    user = str(cfg.get("wp_user", "")).strip()
    pwd = str(cfg.get("wp_app_password", "")).strip()
    missing = []
    if not user or user == "你的用户ID":
        missing.append("wp_user")
    if not pwd or "xxxx" in pwd:
        missing.append("wp_app_password")
    if missing:
        raise ConfigError(
            f"配置未填写完整（缺少或为占位值：{', '.join(missing)}）。\n"
            f"请编辑配置文件：{path}",
            path=path,
        )

    # 确保 $schema 架构注解存在（供 VS Code 等编辑器定位 schema 文件；写失败静默）
    new_raw = _ensure_schema_field(raw)
    if new_raw != raw:
        _write_config(path, new_raw)

    return {"wp_user": user, "wp_app_password": pwd}


# ==================== 凭据写入（GUI 配置对话框使用） ====================


def _set_field(raw: str, key: str, value) -> str:
    """在 JSONC 文本中整体替换顶层 `"key": <value>` 的值为 value（JSON 编码）。
    复用 _find_value_span 定位，值与字符串是否含花括号无关；
    字段不存在时在最后一个 } 前插入。返回新文本（不涉及文件 IO）。"""
    obj = json.dumps(value, ensure_ascii=False)
    span = _find_value_span(raw, key)
    if span is not None:
        start, end = span
        return raw[:start] + obj + raw[end:]
    idx = raw.rfind("}")
    if idx == -1:
        return raw
    head = raw[:idx].rstrip()
    sep = "," if head and head[-1] not in "{," else ""
    new_field = f'"{key}": {obj}'
    return head + sep + "\n    " + new_field + "\n" + raw[idx:]


def save_credentials(wp_user: str, wp_app_password: str, path: str = None) -> bool:
    """把用户填写的凭据写入 config.json（保留原注释与格式，供 GUI 配置对话框调用）。
    文件不存在时先生成模板再写入；两个字段整体替换或插入。
    写入前自动补齐 "$schema" 架构注解。返回是否成功（不抛错）。
    """
    path = path or get_config_path()
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(CONFIG_TEMPLATE)
        except OSError:
            return False

    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return False

    raw = _ensure_schema_field(raw)
    raw = _set_field(raw, "wp_user", str(wp_user))
    raw = _set_field(raw, "wp_app_password", str(wp_app_password))
    return _write_config(path, raw)


# ==================== 上次发布/更新记录（last_publish） ====================


def _find_value_span(text: str, key: str):
    """在 JSONC 文本中定位顶层 `"key": <value>` 的 value 区间 (start, end)。
    与正则不同：跳过字符串（含转义）、跟踪括号深度，
    因此对象值内字符串含花括号（如 title = "{'raw': ...}"）时也能正确定位，
    整体替换不会残留旧字段造成 last_publish 重复。找不到时返回 None。
    """
    n = len(text)
    key_json = '"' + key + '"'
    i = 0
    while i < n:
        if text[i] != '"':
            i += 1
            continue
        if not text.startswith(key_json, i):
            # 普通字符串（含转义），整体跳过
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        # 命中目标键，定位冒号与 value 起点
        j = i + len(key_json)
        while j < n and text[j] in " \t\r\n":
            j += 1
        if j >= n or text[j] != ":":
            i = j
            continue
        j += 1
        while j < n and text[j] in " \t\r\n":
            j += 1
        if j >= n:
            return None
        start = j
        if text[j] in "{":  # 对象：按括号深度找闭合
            depth = 0
            while j < n:
                ch = text[j]
                if ch == '"':
                    j += 1
                    while j < n:
                        if text[j] == "\\":
                            j += 2
                            continue
                        if text[j] == '"':
                            j += 1
                            break
                        j += 1
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return start, j + 1
                j += 1
            return None  # 未闭合
        if text[j] in "[":  # 数组：同理
            depth = 0
            while j < n:
                ch = text[j]
                if ch == '"':
                    j += 1
                    while j < n:
                        if text[j] == "\\":
                            j += 2
                            continue
                        if text[j] == '"':
                            j += 1
                            break
                        j += 1
                    continue
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        return start, j + 1
                j += 1
            return None
        if text[j] == '"':  # 字符串值
            j += 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    return start, j + 1
                j += 1
            return None
        # 字面量 null/true/false/数字：遇到空白或分隔符结束
        while j < n and text[j] not in " \t,}\n\r":
            j += 1
        return start, j
    return None


def get_last_publish() -> dict:
    """读取 config.json 中的 last_publish 记录。
    返回 {"post_id": int, "md_file": str, "title": str, "updated_at": str}；
    字段缺失、格式错误或文件不可读时返回 None（last_publish 非必填，不抛错）。
    """
    path = get_config_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.loads(strip_json_comments(f.read()))
    except (OSError, json.JSONDecodeError):
        return None

    lp = cfg.get("last_publish")
    if not isinstance(lp, dict):
        return None
    try:
        post_id = int(lp["post_id"])
        md_file = str(lp["md_file"])
    except (KeyError, TypeError, ValueError):
        return None
    if not md_file.strip():
        return None
    return {
        "post_id": post_id,
        "md_file": md_file,
        "title": str(lp.get("title", "")),
        "updated_at": str(lp.get("updated_at", "")),
    }


def save_last_publish(post_id, md_file, title="") -> bool:
    """把上次发布/更新的文章记录写入 config.json（保留原文件注释与格式）。
    注入策略：先整体替换已有 "last_publish" 字段；找不到则在
    "wp_app_password" 字段后插入；仍失败时在最后一个 } 前兜底插入。
    写入前自动补齐 "$schema" 架构注解（缺失时，供编辑器定位 schema 文件）。
    文件缺失/只读/格式异常时返回 False（不影响发布主流程）。
    """
    path = get_config_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return False

    raw = _ensure_schema_field(raw)

    obj = json.dumps(
        {
            "post_id": int(post_id),
            "md_file": str(md_file),
            "title": str(title),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
        ensure_ascii=False,
    )

    span = _find_value_span(raw, "last_publish")
    if span is not None:
        start, end = span
        raw = raw[:start] + obj + raw[end:]
        return _write_config(path, raw)

    # 无 last_publish 字段：优先插到 wp_app_password 字段后
    new_field = f'"last_publish": {obj}'
    m = re.search(r'"wp_app_password"\s*:\s*"[^"]*"', raw)
    if m:
        raw = raw[: m.end()] + ",\n    " + new_field + raw[m.end():]
        return _write_config(path, raw)

    # 兜底：最后一个 } 前插入
    idx = raw.rfind("}")
    if idx == -1:
        return False
    head = raw[:idx].rstrip()
    sep = "," if head and head[-1] not in "{," else ""
    raw = head + sep + "\n    " + new_field + "\n" + raw[idx:]
    return _write_config(path, raw)


# ==================== 历史操作记录（history） ====================

_ACTION_NAMES = {"publish": "发布文章", "update": "更新文章", "delete": "删除文章"}


def get_history() -> list:
    """读取 config.json 中的 history 历史操作记录列表。
    返回列表（元素为 dict）；字段缺失、非列表、格式错误或文件不可读时返回 []。
    """
    path = get_config_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.loads(strip_json_comments(f.read()))
    except (OSError, json.JSONDecodeError):
        return []
    hist = cfg.get("history")
    if not isinstance(hist, list):
        return []
    return [r for r in hist if isinstance(r, dict)]


def make_history_record(action, title="", post_id=None, author_id="", md_file="", link="") -> dict:
    """构造一条历史操作记录（操作时间为当前时间）。
    action：publish / update / delete；title 文章标题；post_id 文章 ID；
    author_id 作者 ID；md_file Markdown 源文件路径；link 文章链接。
    """
    return {
        "action": str(action),
        "title": str(title or ""),
        "post_id": int(post_id) if post_id is not None else 0,
        "author_id": str(author_id or ""),
        "md_file": str(md_file or ""),
        "link": str(link or ""),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def add_history(record: dict) -> bool:
    """把一条操作记录插入 config.json 的 history 列表最前面（保留原注释与格式）。
    已存在 history 字段则整体替换为最新列表；不存在则在最后一个 } 前兜底插入。
    文件缺失/只读/JSON 格式异常时返回 False（不影响主流程）。
    """
    path = get_config_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return False

    raw = _ensure_schema_field(raw)

    try:
        cfg = json.loads(strip_json_comments(raw))
    except json.JSONDecodeError:
        return False
    hist = cfg.get("history")
    if not isinstance(hist, list):
        hist = []
    hist = [r for r in hist if isinstance(r, dict)]
    hist.insert(0, dict(record))  # 最新记录放到最前面

    obj = json.dumps(hist, ensure_ascii=False)
    span = _find_value_span(raw, "history")
    if span is not None:
        start, end = span
        raw = raw[:start] + obj + raw[end:]
        return _write_config(path, raw)

    # 无 history 字段：兜底在最后一个 } 前插入
    new_field = f'"history": {obj}'
    idx = raw.rfind("}")
    if idx == -1:
        return False
    head = raw[:idx].rstrip()
    sep = "," if head and head[-1] not in "{," else ""
    raw = head + sep + "\n    " + new_field + "\n" + raw[idx:]
    return _write_config(path, raw)


def clear_history() -> bool:
    """清空 config.json 中的 history 历史操作记录（整体替换为 []，保留注释）。
    文件缺失/只读时返回 False；本来就没有 history 字段视为已清空返回 True。
    """
    path = get_config_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return False

    raw = _ensure_schema_field(raw)
    span = _find_value_span(raw, "history")
    if span is None:
        return True  # 没有 history 字段，无需写入
    start, end = span
    return _write_config(path, raw[:start] + "[]" + raw[end:])


def format_history(records) -> list:
    """把历史操作记录列表格式化为可打印文本行（CLI/GUI 共用）。
    返回字符串列表；空列表时返回「暂无历史操作记录」提示行。
    """
    if not records:
        return ["📭 暂无历史操作记录"]
    lines = [f"📜 历史操作记录（共 {len(records)} 条）："]
    for i, r in enumerate(records, 1):
        action = _ACTION_NAMES.get(str(r.get("action", "")), str(r.get("action", "")) or "操作")
        lines.append(f"[{i}] {r.get('created_at', '')}  {action}")
        if r.get("title"):
            lines.append(f"    标题: {r['title']}")
        if r.get("post_id"):
            lines.append(f"    文章ID: {r['post_id']}")
        if r.get("author_id"):
            lines.append(f"    作者ID: {r['author_id']}")
        if r.get("md_file"):
            lines.append(f"    Markdown: {r['md_file']}")
        if r.get("link"):
            lines.append(f"    链接: {r['link']}")
    return lines


def _write_config(path, text: str) -> bool:
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return True
    except OSError:
        return False
