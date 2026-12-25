# coding = utf-8
"""
log_style 单元测试：警告/错误级别识别，以及 CLI（ANSI）与 GUI（HTML）配色。
"""
import log_style


# ==================== 级别识别 ====================
def test_severity_error_prefix():
    """行首 ❌ / 🛑 → error；前导空白不影响判定"""
    assert log_style.severity("❌ 发布失败") == "error"
    assert log_style.severity("  ❌ 缩进后的错误") == "error"
    assert log_style.severity("🛑 危险") == "error"


def test_severity_warning_prefix():
    """行首 ⚠️ / ⚠ → warning（含不带变体选择符的写法）"""
    assert log_style.severity("⚠️ 无法写入历史记录") == "warning"
    assert log_style.severity("⚠ 无变体选择符") == "warning"


def test_severity_tags():
    """lint 与自检输出的标签同样参与判定"""
    assert log_style.severity("行 3 [ERROR] 代码块未闭合") == "error"
    assert log_style.severity("行 3 [WARNING] 列表缩进不规范") == "warning"
    assert log_style.severity("  [缺失] requests (pip install requests)") == "error"
    assert log_style.severity("  [异常] PyQt6: boom") == "error"
    assert log_style.severity("  [错误] 配置文件无效") == "error"


def test_severity_normal():
    """普通消息不判定为警告/错误"""
    assert log_style.severity("✅ 发布成功") is None
    assert log_style.severity("📄 Markdown: a.md") is None
    assert log_style.severity("") is None


def test_severity_error_wins():
    """同时出现警告与错误标记时按错误处理"""
    assert log_style.severity("⚠️ [ERROR] 混合标记") == "error"


def test_severity_ignores_ansi():
    """已带 ANSI 色码的文本仍能正确识别"""
    assert log_style.severity("\033[31m❌ 失败\033[0m") == "error"
    assert log_style.severity("\033[33m⚠️ 警告\033[0m") == "warning"


# ==================== CLI 着色 ====================
def test_ansi_colors():
    """警告套琥珀色（33）、错误套红色（31），普通消息原样返回"""
    assert log_style.ansi("⚠️ 警告") == f"{log_style.ANSI_WARNING}⚠️ 警告{log_style.ANSI_RESET}"
    assert log_style.ansi("❌ 错误") == f"{log_style.ANSI_ERROR}❌ 错误{log_style.ANSI_RESET}"
    assert log_style.ansi("普通消息") == "普通消息"


def test_ansi_explicit_level():
    """无标记的文本可用 level 显式指定级别"""
    assert log_style.ansi("未知命令", level="error") == f"{log_style.ANSI_ERROR}未知命令{log_style.ANSI_RESET}"


def test_print_styled_enabled(capsys):
    """enabled=True：输出带 ANSI 色码"""
    log_style.print_styled("⚠️ 警告", enabled=True)
    log_style.print_styled("❌ 错误", enabled=True)
    out = capsys.readouterr().out
    assert f"{log_style.ANSI_WARNING}⚠️ 警告{log_style.ANSI_RESET}" in out
    assert f"{log_style.ANSI_ERROR}❌ 错误{log_style.ANSI_RESET}" in out


def test_print_styled_disabled(capsys):
    """enabled=False：纯文本，不输出控制符"""
    log_style.print_styled("⚠️ 警告", enabled=False)
    out = capsys.readouterr().out
    assert out == "⚠️ 警告\n"
    assert "\033[" not in out


# ==================== GUI 着色 ====================
def test_html_color():
    """GUI 警告取 amber-700、错误取 red-800，普通消息不着色"""
    assert log_style.html_color("⚠️ 警告") == log_style.GUI_WARNING_COLOR
    assert log_style.html_color("❌ 错误") == log_style.GUI_ERROR_COLOR
    assert log_style.html_color("✅ 成功") is None


def test_strip_ansi():
    """ANSI 色码可被完全移除"""
    assert log_style.strip_ansi("\033[33m⚠️ 警告\033[0m") == "⚠️ 警告"
    assert log_style.strip_ansi("普通") == "普通"
