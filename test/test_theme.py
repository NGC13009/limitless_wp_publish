# coding = utf-8
"""
主题配色测试。
验证 apply_light_theme 强制设置的 QPalette 各角色颜色符合设计：
  - 主背景 #efefef / 主文字 #1e1e1e
  - 输入区背景 #1e1e1e / 输入区文字 #efefef
  - 按钮 #ffffff / 按钮文字 #1e1e1e
"""
from PyQt6.QtGui import QPalette
from wp_publisher_GUI import apply_light_theme


def test_fusion_style(qapp):
    apply_light_theme(qapp)
    assert qapp.style().objectName().lower() == "fusion"


def test_main_background(qapp):
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.Window).name() == "#efefef"


def test_main_text(qapp):
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.WindowText).name() == "#1e1e1e"


def test_input_background_white(qapp):
    """输入区背景应为白色 #ffffff"""
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.Base).name() == "#ffffff"


def test_input_text_dark(qapp):
    """输入区文字应为暗色 #1e1e1e（白底上的可读文字）"""
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.Text).name() == "#1e1e1e"


def test_button_background_white(qapp):
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.Button).name() == "#ffffff"


def test_button_text_dark(qapp):
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.ButtonText).name() == "#1e1e1e"


def test_highlight_color(qapp):
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.Highlight).name() == "#3daee9"


def test_highlighted_text_white(qapp):
    apply_light_theme(qapp)
    assert qapp.palette().color(QPalette.ColorRole.HighlightedText).name() == "#ffffff"


def test_disabled_text_not_white(qapp):
    """禁用态文字不能是白色（暗底上不可见）"""
    apply_light_theme(qapp)
    c = qapp.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
    assert c.name() != "#ffffff"


def test_disabled_basetext_not_white(qapp):
    """禁用态 WindowText 不能是白色"""
    apply_light_theme(qapp)
    c = qapp.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText)
    assert c.name() != "#ffffff"


def test_contrast_main(qapp):
    """主背景与主文字应形成足够对比（亮底暗字）"""
    apply_light_theme(qapp)
    bg = qapp.palette().color(QPalette.ColorRole.Window)
    fg = qapp.palette().color(QPalette.ColorRole.WindowText)
    # 简单亮度差：背景应明显亮于文字
    def lum(c):
        return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    assert lum(bg) > lum(fg)


def test_contrast_input(qapp):
    """输入区应白底暗字（与主区一致的亮底暗字方向）"""
    apply_light_theme(qapp)
    bg = qapp.palette().color(QPalette.ColorRole.Base)
    fg = qapp.palette().color(QPalette.ColorRole.Text)

    def lum(c):
        return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    # 白底亮度高于暗字
    assert lum(bg) > lum(fg)
