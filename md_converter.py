# coding = utf-8
# Arch   = manyArch
#
# @File name:       md_converter.py
# @brief:           WordPress Markdown → Gutenberg HTML Converter
#                   核心策略：
#                   1. 检测 Markdown 语法错误（可选，返回 warnings 列表）
#                   2. 用 python-markdown 将 Markdown 转为 HTML
#                   3. 用 BeautifulSoup 解析 HTML DOM 树
#                   4. 遍历顶层元素，逐个包裹古腾堡块注释
#                   5. 处理嵌套结构（blockquote 内的段落、列表项等）
#
#                   不使用正则表达式切分 HTML——这是之前版本的 bug 根源。
# @attention:       None
# @Author:          wyb
# @History:         2026-08-02          Create

import json
import markdown
import re
from bs4 import BeautifulSoup, Comment, NavigableString, Tag


class MarkdownSyntaxError:
    """表示一个 Markdown 语法问题"""

    def __init__(self, line: int, severity: str, message: str, suggestion: str = ""):
        self.line = line             # 行号（从1开始）
        self.severity = severity     # "error" 或 "warning"
        self.message = message       # 问题描述
        self.suggestion = suggestion # 修改建议

    def __str__(self):
        prefix = f"行 {self.line} [{self.severity.upper()}]"
        s = f"{prefix} {self.message}"
        if self.suggestion:
            s += f"\n         → 建议: {self.suggestion}"
        return s


def lint(md_text: str) -> list:
    """
    检测 Markdown 语法问题。
    
    返回 MarkdownSyntaxError 列表。空列表表示无问题。
    
    检测项目：
    - 代码块未闭合（``` 缺少配对）
    - 标题格式错误（# 后无空格）
    - 列表缩进不规范（2空格而非4空格嵌套）
    - 表格格式问题（分隔行缺失或列数不匹配）
    - 引用块格式问题
    - 空链接或空图片
    - HTML 标签未闭合
    - 连续多个空行（超过2个）
    - 行内代码未闭合（单数个反引号）
    - 引用块之间用普通空行分隔（CommonMark 会合并为一个引用块）
    """
    errors = []
    lines = md_text.split('\n')

    # 1. 代码块（``` 或 ~~~）配对检查
    fence_count = 0
    fence_char = None
    fence_start_line = 0
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if fence_count == 0:
                fence_char = chars
                fence_start_line = i
                fence_count = 1
            elif fence_char == chars[:3]:
                fence_count = 0
                fence_char = None
            else:
                # 不同的 fence 字符，忽略
                pass
    if fence_count > 0:
        errors.append(MarkdownSyntaxError(fence_start_line, "error", f"代码块未闭合（{fence_char} 开始但未找到配对的结束标记）", f"在代码块末尾添加 {fence_char}"))

    # 2. 行内代码反引号检查（仅在非代码块行内检查）
    in_code_block = False
    fence_char_track = None
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if not in_code_block:
                in_code_block = True
                fence_char_track = chars
            elif fence_char_track == chars[:3]:
                in_code_block = False
                fence_char_track = None
            continue
        if in_code_block:
            continue

        # 检查行内代码反引号（单数个）
        # 排除在链接中的情况
        temp_line = re.sub(r'`[^`]*`', '', line) # 去掉配对的反引号
        backtick_count = temp_line.count('`')
        if backtick_count % 2 != 0:
            errors.append(MarkdownSyntaxError(i, "warning", f"行内代码反引号不配对（{backtick_count}个未配对）", "检查是否遗漏了闭合的反引号"))

    # 3. 标题格式检查：# 后应该有空格
    in_code_block = False
    fence_char_track = None
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if not in_code_block:
                in_code_block = True
                fence_char_track = chars
            elif fence_char_track == chars[:3]:
                in_code_block = False
                fence_char_track = None
            continue
        if in_code_block:
            continue

        # # 后无空格
        m = re.match(r'^(#{1,6})([^\s#])', stripped)
        if m:
            errors.append(MarkdownSyntaxError(i, "warning", f"标题 '#' 后缺少空格（{m.group(1)}{m.group(2)}...）", f"改为 '{m.group(1)} {m.group(2)}...'"))

        # 超过 6 个 #
        m = re.match(r'^(#{7,})\s', stripped)
        if m:
            errors.append(MarkdownSyntaxError(i, "error", f"标题层级超过 6（{len(m.group(1))} 个 #）", "Markdown 最多支持 6 级标题（######）"))

    # 4. 表格格式检查
    in_code_block = False
    fence_char_track = None
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if not in_code_block:
                in_code_block = True
                fence_char_track = chars
            elif fence_char_track == chars[:3]:
                in_code_block = False
                fence_char_track = None
            continue
        if in_code_block:
            continue

        # 检测表格行（包含 |）
        if '|' in stripped and not stripped.startswith('>'):
            # 下一行应该是分隔行 |---|---|
            if i < len(lines):
                next_line = lines[i].strip() if i < len(lines) else ''
                # 判断是否是表格的第一行（前一行不是表格行）
                prev_line = lines[i - 2].strip() if i >= 2 else ''
                is_table_start = '|' in stripped and not prev_line or '|' not in prev_line

                if is_table_start and next_line:
                    # 检查分隔行
                    if not re.match(r'^\s*\|?[\s\-:]+\|', next_line):
                        # 可能不是表格，跳过
                        pass
                    else:
                        # 检查列数是否匹配
                        header_cols = stripped.count('|') - (1 if stripped.startswith('|') else 0) - (1 if stripped.endswith('|') else 0)
                        sep_cols = next_line.count('|') - (1 if next_line.startswith('|') else 0) - (1 if next_line.endswith('|') else 0)
                        if header_cols != sep_cols and header_cols > 0 and sep_cols > 0:
                            errors.append(MarkdownSyntaxError(i, "error", f"表格列数不匹配（表头 {header_cols} 列，分隔行 {sep_cols} 列）", "确保表头和分隔行的列数一致"))

    # 5. 空链接/空图片检查
    in_code_block = False
    fence_char_track = None
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if not in_code_block:
                in_code_block = True
                fence_char_track = chars
            elif fence_char_track == chars[:3]:
                in_code_block = False
                fence_char_track = None
            continue
        if in_code_block:
            continue

        # 空链接 [text]()
        for m in re.finditer(r'\[([^\]]*)\]\(\s*\)', line):
            errors.append(MarkdownSyntaxError(i, "warning", f"空链接（链接文本 '{m.group(1)}' 但 URL 为空）", "填写链接 URL 或删除链接语法"))

        # 空图片 ![]()
        for m in re.finditer(r'!\[([^\]]*)\]\(\s*\)', line):
            errors.append(MarkdownSyntaxError(i, "warning", f"空图片（alt 文本 '{m.group(1)}' 但 URL 为空）", "填写图片 URL 或删除图片语法"))

    # 6. 连续多个空行（超过3个）
    empty_count = 0
    for i, line in enumerate(lines, 1):
        if line.strip() == '':
            empty_count += 1
        else:
            if empty_count > 3:
                errors.append(MarkdownSyntaxError(i - 1, "warning", f"连续 {empty_count} 个空行", "建议不超过 2 个空行"))
            empty_count = 0

    # 7. 嵌套列表缩进检查（2空格而非4空格）
    in_code_block = False
    fence_char_track = None
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if not in_code_block:
                in_code_block = True
                fence_char_track = chars
            elif fence_char_track == chars[:3]:
                in_code_block = False
                fence_char_track = None
            continue
        if in_code_block:
            continue

        # 检测 2 空格缩进的列表项（应该是 4 空格）
        m = re.match(r'^(  )([*\-+]|\d+\.)\s', line)
        if m and not re.match(r'^(\t|    )([*\-+]|\d+\.)\s', line):
            errors.append(MarkdownSyntaxError(i, "warning", "嵌套列表使用 2 空格缩进，python-markdown 需要 4 空格才能正确解析嵌套", "将嵌套列表的缩进改为 4 个空格"))

    # 8. HTML 标签基本检查（仅检测常见的未闭合情况）
    in_code_block = False
    fence_char_track = None
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            chars = '```' if stripped.startswith('```') else '~~~'
            if not in_code_block:
                in_code_block = True
                fence_char_track = chars
            elif fence_char_track == chars[:3]:
                in_code_block = False
                fence_char_track = None
            continue
        if in_code_block:
            continue

        # 检测行内 HTML 标签
        # 找所有 <tag> 但不找 < (非标签)
        tags = re.findall(r'<(/?)(\w+)([^>]*)>', line)
        void_tags = {'br', 'hr', 'img', 'input', 'meta', 'link', 'area', 'base', 'col', 'embed', 'source', 'track', 'wbr'}
        for is_close, tag_name, attrs in tags:
            if tag_name.lower() in void_tags:
                continue
            if is_close:
                continue
            # 检查自闭合
            if attrs.rstrip().endswith('/'):
                continue
            # 检查是否有对应的闭合标签在同一行
            close_tag = f'</{tag_name}>'
            if close_tag not in line:
                # 检查是否是块级标签（可能跨行闭合）
                block_tags = {'div', 'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li', 'blockquote', 'pre', 'table', 'tr', 'td', 'th', 'thead', 'tbody', 'figure'}
                if tag_name.lower() in block_tags:
                    errors.append(MarkdownSyntaxError(i, "warning", f"HTML 标签 <{tag_name}> 在同一行内未闭合", "确保在适当位置添加 </{0}> 闭合标签，或使用 Markdown 语法替代".format(tag_name)))

    # 9. 引用块之间用普通空行分隔（本站约定为两个独立引用块，
    #    CommonMark 会合并成一个 blockquote，渲染效果可能不一致）
    for i, j in _find_blockquote_gaps(lines):
        errors.append(MarkdownSyntaxError(
            i + 1, "warning",
            f"引用块之间用空行分隔（第 {i + 1} 行与第 {j + 1} 行），非标准 Markdown 写法："
            "CommonMark 会合并为一个引用块，渲染效果可能不一致",
            "同一引用块内要多段落，请用 '>' 空行分隔；确实需要两个独立引用块时，请注意其他平台可能合并显示",
        ))

    return errors


# ==================== 解析前规范化 ====================
# python-markdown 列表项判定规则（blockprocessors.py 的 get_items）：
#   0-3 空格 + 标记 → 同级项（CHILD_RE）
#   4-7 空格 + 标记 → 嵌套项（INDENT_RE），更深层级靠递归剥 4 空格单位
# 因此 2 空格缩进的嵌套列表会被拍平为同级项（渲染 bug），需在解析前
# 按"2 空格 = 一级"的约定把列表项缩进 ×2 对齐为 4 空格单位。
# 注意：不能全局改 tab_length=2（会破坏正常 4 空格列表），
# 也不能无脑 2→4（孤儿列表会变代码块、多级嵌套会撞层级）。

_LIST_ITEM_RE = re.compile(r'^([ ]{0,12})([*+-]|\d+\.)[ ]+')
_QUOTE_STRIP_RE = re.compile(r'^[ ]{0,3}>[ ]?')
_FENCE_RE = re.compile(r'^[ ]{0,12}(`{3,}|~{3,})')


def _split_quote_prefix(line: str) -> tuple:
    """
    剥离块引用前缀（支持多级 `> > `，与 BlockQuoteProcessor.clean 行为一致：
    0-3 空格 + `>` + 可选 1 空格），返回 (前缀文本, 剩余内容)。
    """
    prefix = ''
    content = line
    while True:
        m = _QUOTE_STRIP_RE.match(content)
        if not m:
            return prefix, content
        prefix += content[:m.end()]
        content = content[m.end():]


def normalize_markdown(md_text: str) -> str:
    """
    解析前规范化 Markdown（不修改源文件，幂等）。

    核心：把"2 空格约定"的嵌套列表缩进 ×2 对齐为 4 空格单位，
    修复 python-markdown 将 2 空格嵌套项拍平为同级项的渲染 bug。

    规则（全部保守，不引入新错误）：
    1. 围栏代码块（``` / ~~~，含缩进围栏与 mermaid）内一律不动；
    2. 列表 run 从 0 缩进的列表项开始（孤儿 2 空格列表不动，避免变代码块），
       按块引用层级隔离（`> - a` 与 `- b` 不会互相干扰）；
    3. run 内任一列表项缩进 %4==2 → 判定为 2 空格约定 → 整个 run 的
       列表项缩进 ×2（0→0, 2→4, 4→8, 6→12…）；
       否则（全 4 空格对齐，含纯 4 空格正确列表）→ 原样保留；
    4. 非列表项行（段落、续行、空行）一律不动，run 划分镜像
       python-markdown 的 block 切分（空行后的新块结束 run）。
    """
    lines = md_text.split('\n')
    n = len(lines)
    kinds = [''] * n       # 'fence' | 'blank' | 'marker' | 'other'
    indents = [0] * n      # marker 行的缩进空格数
    depths = [0] * n       # 块引用层数（前缀中 > 的个数）
    leads = [0] * n        # 行首空格数（用于空行后的续行判定）
    prefixes = [''] * n    # 块引用前缀原文（还原用）
    contents = [''] * n    # 剥离前缀后的内容

    # 第一遍：分类
    in_fence = False
    for i, line in enumerate(lines):
        prefix, content = _split_quote_prefix(line)
        prefixes[i] = prefix
        contents[i] = content
        depths[i] = prefix.count('>')
        leads[i] = len(line) - len(line.lstrip(' '))
        if in_fence:
            kinds[i] = 'fence'
            if _FENCE_RE.match(content):
                in_fence = False
            continue
        if _FENCE_RE.match(content):
            in_fence = True
            kinds[i] = 'fence'
            continue
        if not content.strip():
            kinds[i] = 'blank'
            continue
        m = _LIST_ITEM_RE.match(content)
        if m:
            kinds[i] = 'marker'
            indents[i] = len(m.group(1))
        else:
            kinds[i] = 'other'

    # 第二遍：划分列表 run 并转换
    run_markers = []        # [(行号, 原始缩进)]
    run_quote_depth = 0
    run_active = False
    pending_blank = False
    pending_blank_depth = 0

    def apply_run():
        """把当前 run 的列表项按 2 空格约定 ×2 重排。"""
        if not run_markers:
            return
        if run_markers[0][1] != 0:
            return  # 无 0 缩进锚点（孤儿列表）→ 不动
        if not any(ind % 4 == 2 for _, ind in run_markers):
            return  # 全 4 空格对齐（正确列表）→ 不动
        for idx, ind in run_markers:
            if ind == 0:
                continue
            lines[idx] = prefixes[idx] + ' ' * (ind * 2) + contents[idx].lstrip()

    for i in range(n):
        kind = kinds[i]
        if kind == 'fence':
            if run_active and pending_blank:
                apply_run()
                run_markers.clear()
                run_active = False
            continue
        if kind == 'blank':
            if run_active:
                pending_blank = True
                pending_blank_depth = depths[i]
            continue
        if kind == 'marker':
            if not run_active:
                run_active = True
                run_quote_depth = depths[i]
                pending_blank = False
                run_markers.append((i, indents[i]))
            elif depths[i] != run_quote_depth or (
                    pending_blank and pending_blank_depth != run_quote_depth):
                # 块引用层级变化，或空行层级不匹配 → 结束旧 run，开新 run
                apply_run()
                run_markers.clear()
                run_active = True
                run_quote_depth = depths[i]
                pending_blank = False
                run_markers.append((i, indents[i]))
            else:
                run_markers.append((i, indents[i]))
                pending_blank = False
            continue
        # other：续行或新块
        if run_active:
            if pending_blank:
                if leads[i] >= 4:
                    pending_blank = False  # 空行后的缩进续行 → run 继续
                else:
                    apply_run()            # 空行后的新块 → 结束 run
                    run_markers.clear()
                    run_active = False
            # else: 无空行的续行 → run 继续（不动）
    if run_active:
        apply_run()

    result = '\n'.join(lines)
    return md_text if result == md_text else result


_H1_RE = re.compile(r'^#\s+(.+?)\s*$')
_FENCE_START_RE = re.compile(r'^[ ]{0,3}(`{3,}|~{3,})')


def extract_leading_h1(md_text: str):
    """
    提取 Markdown 开头第一个一级标题的文本（如 `# 我的标题` → '我的标题'）。

    规则（与 strip_leading_h1 的截断对象一致）：
    - 允许前导空行；
    - 第一个非空行必须是 `# 标题` 形式（##/###/`#无空格` 均不算）；
    - 开头是代码围栏（``` 或 ~~~）→ 返回 None；
    - 第一个非空行不是一级标题 → 返回 None。

    返回 None 表示"Markdown 没有内部标题"，调用方应回退用文件名。
    """
    for line in md_text.split('\n'):
        stripped = line.strip()
        if not stripped:
            continue
        if _FENCE_START_RE.match(stripped):
            return None
        m = _H1_RE.match(stripped)
        return m.group(1).strip() if m else None
    return None


def strip_leading_h1(md_text: str) -> str:
    """
    移除 Markdown 开头的一级标题行及其后的空行，避免网页上标题重复出现。

    仅当"开头存在独立一级标题"（后跟空行或文件结尾）时截断，
    `# 标题` 后紧跟正文（无空行）不截断；非 H1 开头（含代码围栏）
    原样返回。不修改源文件，幂等。
    """
    lines = md_text.split('\n')
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return md_text  # 全空
    if not _H1_RE.match(lines[i].strip()):
        return md_text  # 开头不是一级标题
    if i + 1 < len(lines) and lines[i + 1].strip():
        return md_text  # 标题后无空行（正文紧贴）→ 不截断
    j = i + 1
    while j < len(lines) and not lines[j].strip():
        j += 1
    del lines[i:j]
    return '\n'.join(lines)


# ==================== 顶层引用块分隔 ====================
# python-markdown/CommonMark 会把「引用块 + 未加引号的空行 + 引用块」合并成
# 一个 blockquote（引用块可以跨空行继续）。本站约定这种写法表示两个独立
# 引用块，因此解析前插入一个不可见的分隔注释，解析后再删除。
_BLOCKQUOTE_SPLIT_MARKER = 'MD_BQ_SPLIT'
_BLOCKQUOTE_SPLIT_LINE = f'<!-- {_BLOCKQUOTE_SPLIT_MARKER} -->'


def _find_blockquote_gaps(lines: list) -> list:
    """
    找出「顶层引用行 + 未加引号的空行 + 顶层引用行」的所有位置。

    返回 [(引用行索引, 下一个引用行索引), ...]（0 基），两者之间的行全是空行。
    判定规则与 _split_blockquotes 一致：只认行首就是 `>` 的顶层引用，
    围栏代码块（``` / ~~~，含引用块内的围栏）内一律不判定。
    """
    gaps = []
    in_fence = False
    i = 0

    while i < len(lines):
        line = lines[i]
        _, content = _split_quote_prefix(line)
        if _FENCE_RE.match(content):
            in_fence = not in_fence

        if (not in_fence and line.startswith('>')
                and i + 1 < len(lines) and not lines[i + 1].strip()):
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and lines[j].startswith('>'):
                gaps.append((i, j))
                i = j
                continue

        i += 1

    return gaps


def _split_blockquotes(md_text: str) -> str:
    """
    在顶层引用块之间插入分隔注释，避免被 python-markdown 合并。

    只处理行首就是 `>` 的顶层引用块（避免破坏列表/缩进代码中的引用）；
    围栏代码块（``` / ~~~，含引用块内的围栏）内一律不处理；
    引用块内用 `>` 表示的空白行（同一引用块的多段落）不触发分割。
    """
    lines = md_text.split('\n')
    gaps = dict(_find_blockquote_gaps(lines))
    if not gaps:
        return md_text

    result = []
    i = 0

    while i < len(lines):
        result.append(lines[i])
        if i in gaps:
            result.append('')
            result.append(_BLOCKQUOTE_SPLIT_LINE)
            result.append('')
            i = gaps[i]
            continue
        i += 1

    return '\n'.join(result)


_ALERT_ESCAPE_MARKER = 'MD_ALERT_ESCAPE'
_ALERT_LEADING_WS_RE = re.compile(
    r'^[ \t]+(?=\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\])',
    re.IGNORECASE,
)


def _escape_leading_space_alerts(md_text: str) -> str:
    """
    标记「段首多空格」的 alert 行，避免被误转换。

    `>  [!NOTE]` 在 python-markdown 输出里会被归一化成段首 `[!NOTE]`，
    仅靠 DOM 无法与 `> [!NOTE]` 区分。这里在内容最前面插入一个不可见
    HTML 注释，`_match_alert_marker` 会因首节点不是文本而跳过；解析后
    再由 `_remove_alert_escape_comments` 删除该注释。
    """
    lines = md_text.split('\n')
    result = []
    in_fence = False

    for line in lines:
        prefix, content = _split_quote_prefix(line)
        if _FENCE_RE.match(content):
            in_fence = not in_fence

        if (not in_fence and line.startswith('>')
                and _ALERT_LEADING_WS_RE.match(content)):
            content = f'<!--{_ALERT_ESCAPE_MARKER}-->' + content.lstrip(' \t')
            line = prefix + content
        result.append(line)

    return '\n'.join(result)


_TASK_MARKER_RE = re.compile(r'^\[([ xX])\][ \t]+')

# ==================== 提示块（Alert / Callout） ====================
# 支持 GitHub/Obsidian 风格：
#   > [!NOTE] 可选标题
#   > 正文，支持 Markdown
#   > [!TIP]- 折叠标题
#   > [!WARNING]+ 默认展开的折叠标题
#
# 标识符 → (类名后缀, 图标, 默认标题)
_ALERT_TYPES = {
    'NOTE': ('note', 'ℹ️', '注意'),
    'TIP': ('tip', '💡', '提示'),
    'IMPORTANT': ('important', '❗', '重要'),
    'WARNING': ('warning', '⚠️', '警告'),
    'CAUTION': ('caution', '🛑', '危险'),
}

# 标记必须紧贴引用块首个段落的开头（段首多一个空格也不转换）；
# 折叠符号紧贴 ]，标题前空格可有可无。
_ALERT_RE = re.compile(
    r'^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]([+-])?[ \t]*',
    re.IGNORECASE,
)


def _class_list(elem: Tag) -> list:
    """返回元素的 class 列表（兼容 BeautifulSoup 把 class 存成字符串的情况）。"""
    classes = elem.get('class') or []
    if isinstance(classes, str):
        return classes.split()
    return list(classes)


def _first_content_child(elem: Tag):
    """返回元素内第一个非空内容子节点（跳过纯空白文本）。"""
    for child in elem.children:
        if isinstance(child, NavigableString):
            if str(child).strip():
                return child
            continue
        return child
    return None


def _match_alert_marker(paragraph: Tag):
    """
    检查段落开头是否为 [!TYPE] / [!TYPE]- 标记。
    命中则从段落移除标记，返回 (type_key, collapse_sign)；
    未命中返回 None。
    """
    first = None
    for child in paragraph.children:
        if isinstance(child, NavigableString):
            if str(child).strip():
                first = child
                break
            continue
        return None  # 首个内容节点是标签，标记不在纯文本开头
    if first is None:
        return None

    m = _ALERT_RE.match(str(first))
    if not m:
        return None

    rest = str(first)[m.end():]
    if rest:
        first.replace_with(rest)
    else:
        first.extract()
    return m.group(1).upper(), m.group(2)


def _extract_alert_title(paragraph: Tag) -> list:
    """
    从段落第一个换行处截取标题节点（节点已从段落移出）。

    - 有换行：换行前的节点/文本作为标题，换行后的内容留在段落；
    - 无换行：整个段落内容都作为标题，段落变空。
    只处理顶层文本节点；标题里的行内标签跨换行属于误用，不额外拆分。
    """
    nodes = list(paragraph.children)
    for i, node in enumerate(nodes):
        if not isinstance(node, NavigableString):
            continue
        text = str(node)
        pos = text.find('\n')
        if pos < 0:
            continue

        title_nodes = [child.extract() for child in nodes[:i]]
        before = text[:pos]
        if before:
            title_nodes.append(NavigableString(before))
        after = text[pos + 1:]
        if after:
            node.replace_with(after)
        else:
            node.extract()
        return title_nodes

    return [child.extract() for child in nodes]


def _normalize_title_nodes(nodes: list) -> list:
    """去掉标题节点首尾的空白文本；全空则返回空列表。"""
    nodes = list(nodes)
    while nodes and isinstance(nodes[0], NavigableString) and not str(nodes[0]).strip():
        nodes.pop(0)
    while nodes and isinstance(nodes[-1], NavigableString) and not str(nodes[-1]).strip():
        nodes.pop()
    if nodes and isinstance(nodes[0], NavigableString):
        nodes[0] = NavigableString(str(nodes[0]).lstrip())
    if nodes and isinstance(nodes[-1], NavigableString):
        nodes[-1] = NavigableString(str(nodes[-1]).rstrip())
    return nodes


def _fill_alert_title(tag: Tag, nodes: list, default_text: str) -> None:
    """把标题节点填入 <p>/<summary>；节点为空时使用默认标题。"""
    for node in nodes:
        tag.append(node)
    if not tag.get_text().strip():
        tag.clear()
        tag.string = default_text


def _convert_alerts(soup) -> None:
    """
    DOM 后处理：把引用块首段的 [!TYPE] 标记转成提示块。

    非折叠：保留 wp:quote，给 blockquote 加 md-alert/md-alert-TYPE，
            并把标题拆成独立的 md-alert-title 段落。
    折叠：整体替换为 wp:details，summary 用标题，正文作为内部块。
    列表/表格中的引用不处理（其块处理逻辑不支持嵌套原生块）。
    """
    for bq in list(soup.find_all('blockquote')):
        if bq.find_parent(['li', 'table', 'td', 'th']) is not None:
            continue

        first = _first_content_child(bq)
        if not isinstance(first, Tag) or first.name != 'p':
            continue

        marker = _match_alert_marker(first)
        if marker is None:
            continue
        type_key, sign = marker
        suffix, icon, label = _ALERT_TYPES[type_key]

        title_nodes = _normalize_title_nodes(_extract_alert_title(first))
        if title_nodes:
            title_nodes.insert(0, NavigableString(icon + ' '))
        default_text = f'{icon} {label}'

        # 标题独占首段时，首段已空，移除
        if not first.get_text().strip():
            first.decompose()
            anchor = None
        else:
            anchor = first

        if sign in ('-', '+'):
            details = soup.new_tag('details')
            details['class'] = ['wp-block-details', 'md-alert', f'md-alert-{suffix}']
            if sign == '+':
                details['open'] = ''
            summary = soup.new_tag('summary')
            _fill_alert_title(summary, title_nodes, default_text)
            details.append(summary)
            for child in list(bq.children):
                details.append(child.extract())
            bq.replace_with(details)
        else:
            bq['class'] = _class_list(bq) + ['md-alert', f'md-alert-{suffix}']
            title_p = soup.new_tag('p')
            title_p['class'] = ['md-alert-title']
            _fill_alert_title(title_p, title_nodes, default_text)
            if anchor is not None:
                anchor.insert_before(title_p)
            else:
                bq.insert(0, title_p)


def _is_code_block_div(elem: Tag) -> bool:
    """
    判断 div 是否为代码块容器。
    codehilite 输出 class="codehilite"，superfences/pymdownx.highlight
    输出 class="highlight"，两者结构相同（div>pre>code）。
    """
    classes = elem.get('class') or []
    return 'codehilite' in classes or 'highlight' in classes


def _convert_task_lists(soup) -> None:
    """
    DOM 后处理：GFM 任务列表 → 可交互 checkbox。

    python-markdown 无 task list 扩展，`- [x] 文字` 输出的 li
    以字面 `[x] 文字` 开头。逐 li 检测首个文本节点，命中则：
      1. 删除 `[x] ` 文本
      2. 在 li 最前面插入 <input type="checkbox">（[x] 带 checked）
      3. 所属 ul 加 class="task-list"（块包裹阶段改走 wp:html）
    """
    for ul in soup.find_all('ul'):
        lis = [c for c in ul.children if isinstance(c, Tag) and c.name == 'li']
        if not lis:
            continue
        is_task_list = False
        for li in lis:
            # 找 li 的第一个内容节点（跳过纯空白）
            first = None
            for child in li.children:
                if isinstance(child, NavigableString) and child.strip():
                    first = child
                    break
                if isinstance(child, Tag):
                    # 首节点是标签（罕见），放弃该 li 的检测
                    break
            if first is None:
                continue
            m = _TASK_MARKER_RE.match(str(first))
            if not m:
                continue
            checked = m.group(1).lower() == 'x'
            # 去掉 "[x] " 前缀（保留其后的文本与内联标签）
            remaining = _TASK_MARKER_RE.sub('', str(first), count=1)
            first.replace_with(remaining if remaining.strip() else '')
            checkbox = soup.new_tag('input')
            checkbox['type'] = 'checkbox'
            if checked:
                checkbox['checked'] = 'checked'
            li.insert(0, checkbox)
            li['class'] = li.get('class', []) + ['task-list-item']
            is_task_list = True
        if is_task_list:
            ul['class'] = ul.get('class', []) + ['task-list']


def _strip_footnote_links(soup) -> None:
    """
    DOM 后处理：脚注去跳转（本站不需要锚点跳转，2026-09-04 确认）。

    python-markdown footnotes 扩展输出：
      正文角标：<sup class="footnote-ref"><a href="#fn:1" ...>1</a></sup>
      文末列表：li 内 <a href="#fnref:1" class="footnote-backref">↩</a>
    处理：角标 <a> 替换为纯数字（保留 sup 上标样式）；
    返回箭头链接整体删除。
    """
    for ref in soup.find_all('a', class_='footnote-ref'):
        ref.replace_with(ref.get_text())
    for back in soup.find_all('a', class_='footnote-backref'):
        back.decompose()


def _remove_blockquote_separators(soup) -> None:
    """删除 _split_blockquotes 插入的不可见分隔注释。"""
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if _BLOCKQUOTE_SPLIT_MARKER in str(comment):
            comment.extract()


def _remove_alert_escape_comments(soup) -> None:
    """删除 _escape_leading_space_alerts 插入的转义注释。"""
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if _ALERT_ESCAPE_MARKER in str(comment):
            comment.extract()


def convert(md_text: str, skip_lint: bool = False) -> str:
    """
    将 Markdown 转换为带古腾堡块注释的 HTML。
    
    参数:
        md_text: Markdown 源文本
        skip_lint: 如果 True，跳过语法检查
        
    返回:
        带古腾堡块注释的 HTML 字符串
        
    异常:
        ValueError: 当 lint 发现 error 级别问题时抛出（包含所有错误信息）
    """
    # 第一步：解析前规范化（不修改源文件，幂等）
    # 2 空格缩进的嵌套列表会被 python-markdown 拍平为同级项（渲染 bug），
    # 这里按"2 空格 = 一级"约定将列表项缩进对齐为 4 空格单位。
    md_text = normalize_markdown(md_text)

    # 第二步：语法检查
    if not skip_lint:
        issues = lint(md_text)
        errors = [e for e in issues if e.severity == "error"]
        if errors:
            msg = "Markdown 语法错误，无法转换：\n"
            for e in errors:
                msg += f"  {e}\n"
            raise ValueError(msg)

    # 顶层引用块之间仅用未加引号的空行分隔时，python-markdown 会把它们
    # 合并成一个 blockquote；这里插入不可见分隔注释，解析后再删除。
    md_text = _split_blockquotes(md_text)
    # 段首多空格的 [!TYPE]（如 `>  [!NOTE]`）在解析后会被归一化成段首
    # 标记，这里先加转义注释，确保它保持普通引用。
    md_text = _escape_leading_space_alerts(md_text)

    # 接下来：提取 mermaid 代码块（转换前预处理）
    # codehilite 扩展不认识 mermaid 语言，会将其当作普通代码块处理，
    # 因此必须在 Markdown 转换前拦截 ```mermaid 围栏代码块，
    # 替换为占位注释，待转换完成后统一还原为 <div class="mermaid">。
    mermaid_blocks = []

    def _extract_mermaid(match: re.Match) -> str:
        mermaid_blocks.append(match.group(1))
        return f'<!-- MERMAID_BLOCK_{len(mermaid_blocks) - 1} -->'

    md_text = re.sub(
        r'^```mermaid[ \t]*\n(.*?)^```[ \t]*$',
        _extract_mermaid,
        md_text,
        flags=re.MULTILINE | re.DOTALL,
    )

    # 提取数学公式（转换前预处理）
    # 背景：python-markdown 把 \ \( \) \[ \] 中的反斜杠当作转义符消费，
    # 导致 MathJax/LaTeX 分隔符丢失、公式退化为裸括号文本（已实测的发布 bug）。
    # 两种源写法均需支持，且必须先匹配双反斜杠版（更长），否则单反斜杠
    # 正则会把 \\( x \\) 拆成内层匹配，导致尾部残留多余反斜杠：
    #   标准写法：\( E = mc^2 \)（单反斜杠，MathJax 官方语法）
    #   历史写法：\\( E = mc^2 \\)（双反斜杠，旧文章靠 python-markdown
    #             把 \\ 还原为 \ 才碰巧正常，见 4432 号文章）
    # 统一提取为占位 token，转换完成后还原为单反斜杠形态。
    math_inline = []  # \( ... \)
    math_block = []   # \[ ... \]

    def _extract_math_inline(m: re.Match) -> str:
        math_inline.append(m.group(1))
        return f'EQINLINE{len(math_inline) - 1}XEQ'

    def _extract_math_block(m: re.Match) -> str:
        math_block.append(m.group(1))
        return f'EQBLOCK{len(math_block) - 1}XEQ'

    md_text = re.sub(r'\\\\\((.+?)\\\\\)', _extract_math_inline, md_text)
    md_text = re.sub(r'\\\((.+?)\\\)', _extract_math_inline, md_text)
    # 行间公式允许跨行，用 DOTALL；行内公式不跨行
    md_text = re.sub(r'\\\\\[(.+?)\\\\\]', _extract_math_block, md_text, flags=re.DOTALL)
    md_text = re.sub(r'\\\[(.+?)\\\]', _extract_math_block, md_text, flags=re.DOTALL)

    # 第二步：Markdown → HTML
    # 注意：不用 'extra' 扩展，它会把有序列表和嵌套列表错误合并
    # 改用具体扩展：superfences, tables, toc, codehilite, sane_lists
    # 2026-09-04 变更：
    #   - fenced_code → pymdownx.superfences：修复列表项内嵌 ``` 代码块
    #     不被识别的 bug（fenced_code 不支持嵌套 fence）
    #   - 新增 pymdownx.tilde（~~删除线~~ → <del>）
    #   - 新增 pymdownx.mark（==高亮== → <mark>）
    html = markdown.markdown(
        md_text,
        extensions=[
            'pymdownx.superfences',   # ``` 代码块（支持列表内嵌套 fence）
            'pymdownx.highlight',     # superfences 的高亮后端（配置从这里读）
            'tables',                 # GFM 表格
            'toc',                    # 标题自动生成 id
            'codehilite',             # 代码语法高亮（非 fence 路径仍需此扩展）
            'sane_lists',             # 正确处理有序/无序列表
            'pymdownx.tilde',         # GFM 删除线 ~~xx~~
            'pymdownx.mark',          # 高亮 ==xx==
            'admonition',             # !!! 提示块
            'footnotes',              # 脚注
        ],
        extension_configs={
            'codehilite': {
                'guess_lang': False,
                'noclasses': True,   # 不加 class，输出纯 pre/code
            },
            # superfences 不读 codehilite 配置，需单独配 pymdownx.highlight
            'pymdownx.highlight': {
                'guess_lang': False,
                'noclasses': True,
            }
        })

    # 第二步：用 BeautifulSoup 解析
    soup = BeautifulSoup(html, 'html.parser')
    _remove_blockquote_separators(soup)

    # 第二步半：DOM 后处理（块遍历之前）
    # a) 任务列表：python-markdown 不支持 GFM task list，
    #    [ ] / [x] 以字面文本存在 li 首部，替换为可交互 checkbox，
    #    并给所属 ul 打 class="task-list" 标记（块包裹阶段走 wp:html，
    #    因为古腾堡核心 list 块会剥掉 input 标签）。
    # b) 脚注去跳转：本站不需要锚点跳转（2026-09-04 彦斌确认），
    #    删除返回箭头链接、角标链接替换为纯数字，保留上标样式与文末列表。
    # c) 提示块：引用块首段的 [!NOTE]/[!TIP]... 标记转为带 md-alert 类的
    #    引用块；带 - / + 的折叠版转为原生 wp:details。
    _convert_task_lists(soup)
    _strip_footnote_links(soup)
    _convert_alerts(soup)
    _remove_alert_escape_comments(soup)

    # 第三步：遍历顶层元素，逐个处理
    blocks = []
    for element in soup.children:
        # 跳过纯空白文本节点
        if isinstance(element, NavigableString):
            text = str(element).strip()
            if text:
                blocks.append(wrap_html_block(text))
            continue

        if isinstance(element, Tag):
            block = process_element(element)
            if block:
                blocks.append(block)

    result = '\n\n'.join(blocks)

    # 第四步：还原 mermaid 占位符为可编辑 HTML 块
    # 目标结构（用户期望）：
    #   <div class="mermaid">
    #   ...mermaid 代码...
    #   </div>
    # 占位注释经 BeautifulSoup 解析后成为 Comment 节点，
    # 被 wrap_html_block 包裹为 wp:html，因此替换裸占位 token 即可。
    # mermaid 代码中的 & < > 需转义，防止被解析为 HTML 标签；
    # 前端 mermaid.js 通过 textContent 读取时仍能得到原始代码。
    for i, code in enumerate(mermaid_blocks):
        # 注意：字符串拼接 '&' + 'amp;' 是为了避免工具 XML 转义问题
        # mermaid 内容中的尖括号需转义为 HTML 实体，防止被浏览器当作标签解析；
        # 前端 mermaid.js 通过 textContent 读取时仍能还原原文。
        # 此处用 chr() 构造实体字符串，避免源码中出现 XML/HTML 特殊字符。
        amp_char = chr(38)
        amp_entity = amp_char + 'amp;'
        lt_entity = amp_char + 'lt;'
        gt_entity = amp_char + 'gt;'
        escaped = code.replace(amp_char, amp_entity)
        escaped = escaped.replace(chr(60), lt_entity)
        escaped = escaped.replace(chr(62), gt_entity)
        escaped = escaped.strip('\n')
        mermaid_html = f'<div class="mermaid">\n{escaped}\n</div>'
        result = result.replace(f'MERMAID_BLOCK_{i}', mermaid_html)

    # 第五步：还原数学公式占位符
    # 输出统一为单反斜杠形态 \( ... \) / \[ ... \]，
    # 公式内容中的 & < > 需转义为 HTML 实体，防止被浏览器
    # 当作标签解析（如不等式 x < y）；前端 MathJax 通过
    # textContent 读取时自动解码，仍能得到原始 LaTeX 源码。
    amp_char = chr(38)
    for i, content in enumerate(math_inline):
        escaped = (content
                   .replace(amp_char, amp_char + 'amp;')
                   .replace(chr(60), amp_char + 'lt;')
                   .replace(chr(62), amp_char + 'gt;'))
        result = result.replace(f'EQINLINE{i}XEQ', amp_char + '#92;(' + escaped + amp_char + '#92;)')

    for i, content in enumerate(math_block):
        escaped = (content
                   .replace(amp_char, amp_char + 'amp;')
                   .replace(chr(60), amp_char + 'lt;')
                   .replace(chr(62), amp_char + 'gt;'))
        result = result.replace(f'EQBLOCK{i}XEQ', amp_char + '#92;[' + escaped + amp_char + '#92;]')

    return result


def process_element(elem: Tag) -> str:
    """
    处理一个顶层 HTML 元素，返回带古腾堡块注释的 HTML。
    """
    tag = elem.name

    # 标题 h1-h6
    if tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
        level = int(tag[1])
        # 获取标题文本（保留内联格式）
        inner = elem.decode_contents()
        # 去掉 id 属性（古腾堡用 level 参数）
        return f'''<!-- wp:heading {{"level":{level}}} -->
<{tag} class="wp-block-heading">{inner}</{tag}>
<!-- /wp:heading -->'''

    # 段落
    if tag == 'p':
        inner = elem.decode_contents()
        classes = _class_list(elem)
        attrs = {'className': ' '.join(classes)} if classes else {}
        attr_json = (' ' + json.dumps(attrs, separators=(',', ':'))) if attrs else ''
        class_attr = ''
        if classes:
            class_attr = ' class="' + ' '.join(classes) + '"'
        return f'''<!-- wp:paragraph{attr_json} -->
<p{class_attr}>{inner}</p>
<!-- /wp:paragraph -->'''

    # 代码块 - codehilite 输出 <div class="codehilite">，superfences 走
    # pymdownx.highlight 后端输出 <div class="highlight">（均兼容）
    if tag == 'div' and _is_code_block_div(elem):
        # 提取纯代码文本
        code_elem = elem.find('code')
        if code_elem:
            # get_text() 已经过一次 HTML 解码（&lt;p&gt; → <p>）
            # 我们需要纯文本内容，然后在输出时重新转义
            # 这样代码块内的 <p> 会被转义为 &lt;p&gt;，不会被误认为 HTML
            code_text = code_elem.get_text()
            # 重新转义 HTML 特殊字符（不转义引号，保持代码可读性）
            code_text = code_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            code_text = code_text.strip('\n')
            return f'''<!-- wp:code -->
<pre class="wp-block-code"><code>{code_text}</code></pre>
<!-- /wp:code -->'''
        else:
            # 没有 code 标签，原样输出
            return wrap_html_block(str(elem))

    # 普通 pre 块（非 codehilite）
    if tag == 'pre':
        code_text = elem.get_text()
        code_text = code_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        code_text = code_text.strip('\n')
        return f'''<!-- wp:code -->
<pre class="wp-block-code"><code>{code_text}</code></pre>
<!-- /wp:code -->'''

    # 无序列表
    if tag == 'ul':
        # 任务列表：古腾堡核心 list 块不认 input 标签会剥掉，
        # 整体降级为自定义 HTML 块（2026-09-04 需求）
        if 'task-list' in (elem.get('class') or []):
            return wrap_html_block(str(elem))
        return process_list(elem, ordered=False)

    # 有序列表
    if tag == 'ol':
        return process_list(elem, ordered=True)

    # 引用
    if tag == 'blockquote':
        return process_blockquote(elem)

    # 提示块折叠（仅处理带 md-alert 的 details；手写 details 仍走 wp:html）
    if tag == 'details' and 'md-alert' in _class_list(elem):
        return process_details(elem)

    # 表格
    if tag == 'table':
        return process_table(elem)

    # 水平线
    if tag == 'hr':
        return '''<!-- wp:separator -->
<hr class="wp-block-separator"/>
<!-- /wp:separator -->'''

    # 图片（顶层 img）
    if tag == 'img':
        return f'''<!-- wp:image -->
{str(elem)}
<!-- /wp:image -->'''

    # figure（admonition 等可能输出 figure）
    if tag == 'figure':
        return wrap_html_block(str(elem))

    # 其他未识别的块
    return wrap_html_block(str(elem))


def process_list(elem: Tag, ordered: bool, top_level: bool = True) -> str:
    """
    处理列表（无序与有序统一走 wp:list 原生块，2026-09-04 第三轮起）。

    历史背景：有序列表曾用 wp:html 包裹绕过"古腾堡兼容性问题"，
    根因是 markdown 数字跳跃产出 <ol start="N"> 但块 JSON 未带 start，
    编辑器校验发现 markup 与块属性不一致，触发块恢复 → 有序列表
    不可编辑（彦斌 2026-09-04 在编辑器中实测）。现把 start 同步进
    块 JSON，有序列表恢复为可编辑的原生列表块。

    嵌套列表递归处理，结构：wp:list-item 内嵌完整 wp:list 块。
    """
    list_tag = 'ol' if ordered else 'ul'

    # 构建 li 列表
    li_parts = []
    for child in elem.children:
        if isinstance(child, NavigableString):
            continue

        if isinstance(child, Tag) and child.name == 'li':
            li_content = process_li_content(child)
            li_parts.append(f'<li>{li_content}</li>')

    # 块 JSON 属性：ordered 布尔 + start 数字（数字跳跃场景）
    # markup 的 start 属性与 JSON 必须一致，否则编辑器校验报
    # "区块包含未预料的无效内容"
    attrs = {}
    if ordered:
        attrs['ordered'] = True
        start = elem.get('start')
        if start is not None and str(start).strip().isdigit():
            attrs['start'] = int(start)

    if attrs:
        # 紧凑分隔符与古腾堡自身序列化格式一致
        attrs_json = json.dumps(attrs, separators=(',', ':'))
        block_open = f'<!-- wp:list {attrs_json} -->'
    else:
        block_open = '<!-- wp:list -->'

    item_parts = []
    for li in li_parts:
        item_parts.append(f'''<!-- wp:list-item -->
{li}
<!-- /wp:list-item -->''')
    items = '\n'.join(item_parts)

    # start 属性放回 ol markup（与块 JSON 保持一致）
    start_attr = f' start="{attrs["start"]}"' if 'start' in attrs else ''

    # 注意：<ol>/<ul> 与 wp:list-item 之间必须紧贴，不能有换行
    return f'''{block_open}
<{list_tag} class="wp-block-list"{start_attr}>{items}</{list_tag}>
<!-- /wp:list -->'''


def process_li_content(li: Tag) -> str:
    """
    处理 li 的内容，保留内联格式和嵌套列表。
    嵌套的 ul/ol 保留完整的古腾堡块注释（不剥离）。
    
    关键：内联内容（文本、strong、code、a 等）必须保持在同一行，
    不能用换行分隔，否则古腾堡会认为 list-item 内部有块级结构。
    """
    inline_parts = []
    all_parts = []

    for child in li.children:
        if isinstance(child, NavigableString):
            text = str(child)
            if text.strip():
                inline_parts.append(text.strip())
        elif isinstance(child, Tag):
            if child.name in ('ul', 'ol'):
                # 遇到嵌套列表，先把之前收集的内联内容输出
                if inline_parts:
                    all_parts.append(' '.join(inline_parts))
                    inline_parts = []
                # 嵌套列表 - 保留完整的块注释
                nested = process_list(child, ordered=(child.name == 'ol'), top_level=False)
                all_parts.append(nested)
            elif child.name == 'div' and _is_code_block_div(child):
                # 列表项内嵌代码块（superfences 支持，fenced_code 不支持）
                # 作为 li 内的嵌套块输出（古腾堡 list-item 支持内嵌块）
                if inline_parts:
                    all_parts.append(' '.join(inline_parts))
                    inline_parts = []
                all_parts.append(process_element(child))
            elif child.name == 'p':
                # 松散列表项内的段落：剥掉 p 标签保留内联内容
                # （古腾堡 list-item 只接受内联内容）
                inner = child.decode_contents()
                if inner.strip():
                    inline_parts.append(inner)
            else:
                # 内联标签（strong, em, code, a 等）- 转为字符串
                inline_parts.append(str(child))

    # 收尾：还有未输出的内联内容
    if inline_parts:
        all_parts.append(' '.join(inline_parts))

    return '\n'.join(all_parts) if all_parts else ''


def process_child_blocks(elem: Tag, skip_tags=()) -> str:
    """
    把容器（引用/折叠块）的直接子节点逐个转为古腾堡块。

    比旧版只处理 p/h 更完整：列表、代码块、表格、嵌套引用等
    也走原生块，避免在 quote/details 里留下裸 HTML。
    """
    parts = []
    for child in elem.children:
        if isinstance(child, NavigableString):
            text = str(child).strip()
            if text:
                parts.append(wrap_html_block(text))
            continue
        if isinstance(child, Tag) and child.name not in skip_tags:
            block = process_element(child)
            if block:
                parts.append(block)
    return '\n'.join(parts)


def process_blockquote(elem: Tag) -> str:
    """
    处理引用块，内部的段落作为子块。

    提示块会在 blockquote 上带 md-alert/md-alert-TYPE 类；
    这些类必须同时写进 wp:quote 的 className 和 <blockquote> 的 class，
    否则古腾堡编辑器会报「区块包含未预料的内容」。
    """
    classes = [c for c in _class_list(elem) if c != 'wp-block-quote']
    attrs = {'className': ' '.join(classes)} if classes else {}
    attr_json = (' ' + json.dumps(attrs, separators=(',', ':'))) if attrs else ''
    class_attr = 'wp-block-quote'
    if classes:
        class_attr += ' ' + ' '.join(classes)
    inner = process_child_blocks(elem)

    return f'''<!-- wp:quote{attr_json} -->
<blockquote class="{class_attr}">
{inner}
</blockquote>
<!-- /wp:quote -->'''


def process_details(elem: Tag) -> str:
    """
    处理提示块折叠块（core/details）。

    core/details 的 summary 在 block.json 里是
    `source: rich-text, selector: summary`，因此 summary 不能写进
    块注释 JSON——只写 className 与 showContent，标题保留在
    <summary> 标签内，由编辑器从 markup 读取。
    """
    classes = [c for c in _class_list(elem) if c != 'wp-block-details']
    attrs = {}
    if classes:
        attrs['className'] = ' '.join(classes)
    if elem.has_attr('open'):
        attrs['showContent'] = True
    attr_json = (' ' + json.dumps(attrs, separators=(',', ':'))) if attrs else ''

    class_attr = 'wp-block-details'
    if classes:
        class_attr += ' ' + ' '.join(classes)
    open_attr = ' open=""' if elem.has_attr('open') else ''

    summary = elem.find('summary', recursive=False)
    summary_inner = summary.decode_contents().strip() if summary else ''
    inner = process_child_blocks(elem, skip_tags=('summary',))

    return f'''<!-- wp:details{attr_json} -->
<details class="{class_attr}"{open_attr}><summary>{summary_inner}</summary>
{inner}
</details>
<!-- /wp:details -->'''


def _convert_cell_alignment(elem: Tag) -> None:
    """
    把单元格对齐转为古腾堡原生格式（就地修改）。

    python-markdown 的 tables 扩展输出 `<td style="text-align: center">`，
    但古腾堡 core/table 块只从 `data-align` 属性读取对齐，
    save() 序列化时输出 `class="has-text-align-X" data-align="X"`。
    若不转换，编辑器校验时发现多出的 style 属性 → 报
    "区块包含未预料的无效内容"，无法正常编辑（2026-09-12 修复）。

    前端居中不受影响：核心 block-library CSS 自带
    `:root .has-text-align-center{text-align:center}` 全局规则。
    """
    for cell in elem.find_all(['td', 'th']):
        align = None

        # 现代写法：style="text-align: X"
        style = cell.get('style') or ''
        m = re.search(r'text-align\s*:\s*(left|center|right)', style)
        if m:
            align = m.group(1)
            # 从 style 中剔除 text-align 声明（其余声明保留）
            new_style = re.sub(
                r'text-align\s*:\s*(left|center|right)\s*;?\s*',
                '', style, count=1).strip()
            if new_style:
                cell['style'] = new_style
            else:
                del cell['style']

        # 历史写法：align="center" 属性（部分旧版 markdown 库输出）
        if align is None:
            legacy = cell.get('align')
            if legacy in ('left', 'center', 'right'):
                align = legacy
                del cell['align']

        if not align:
            continue

        cell['data-align'] = align
        classes = cell.get('class') or []
        if f'has-text-align-{align}' not in classes:
            classes.append(f'has-text-align-{align}')
        cell['class'] = classes


def process_table(elem: Tag) -> str:
    """
    处理表格，用 figure 包裹。

    先转换单元格对齐为古腾堡原生格式（见 _convert_cell_alignment）。
    """
    _convert_cell_alignment(elem)
    # 获取 table 的 HTML
    table_html = str(elem)

    return f'''<!-- wp:table -->
<figure class="wp-block-table">{table_html}</figure>
<!-- /wp:table -->'''


def wrap_html_block(html_str: str) -> str:
    """
    对于无法识别的块，用 wp:html 包裹。
    """
    return f'''<!-- wp:html -->
{html_str.strip()}
<!-- /wp:html -->'''
