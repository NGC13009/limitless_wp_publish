# coding = utf-8
"""
版本检查单元测试：version_checker.py 的解析/比较/读取/抓取/渲染全路径。

网络请求全部 mock，不访问真实站点。
"""
from unittest.mock import patch, MagicMock

import pytest

import version_checker as vc


# ==================== parse_version ====================
def test_parse_version_normal():
    """正常版本号：点号分段转整数元组"""
    assert vc.parse_version("1.0.11") == (1, 0, 11)
    assert vc.parse_version("1.2.1") == (1, 2, 1)
    assert vc.parse_version("1") == (1,)


def test_parse_version_trim_whitespace():
    """版本号首尾空白被剥离"""
    assert vc.parse_version("  1.0.8  ") == (1, 0, 8)


def test_parse_version_invalid():
    """非法版本号 → None：空、非数字段、None"""
    assert vc.parse_version("") is None
    assert vc.parse_version("1.0.x") is None
    assert vc.parse_version("1..2") is None
    assert vc.parse_version("v1.0") is None
    assert vc.parse_version(None) is None


# ==================== compare_versions ====================
def test_compare_equal():
    assert vc.compare_versions("1.2.1", "1.2.1") == 0
    assert vc.compare_versions("1.0.11", "1.0.11") == 0


def test_compare_less():
    """a < b → -1（1.0.11 > 1.0.8 的规则：段内整数比较）"""
    assert vc.compare_versions("1.0.8", "1.0.11") == -1
    assert vc.compare_versions("1.2", "1.10") == -1
    assert vc.compare_versions("0.9.9", "1.0.0") == -1


def test_compare_greater():
    assert vc.compare_versions("1.0.11", "1.0.8") == 1
    assert vc.compare_versions("1.2.1", "1.2.0") == 1


def test_compare_invalid_returns_none():
    """任一版本无法解析 → None"""
    assert vc.compare_versions("abc", "1.0.0") is None
    assert vc.compare_versions("1.0.0", "abc") is None


# ==================== get_local_version ====================
def test_get_local_version_first_line(tmp_path):
    """本地版本文件：只读首行（strip 后），忽略后续行"""
    f = tmp_path / "version.txt"
    f.write_text("  1.2.2  \n2026年9月12日\n请勿手动编辑", encoding="utf-8")
    assert vc.get_local_version(str(f)) == "1.2.2"


def test_get_local_version_missing(tmp_path):
    """文件缺失 → None"""
    assert vc.get_local_version(str(tmp_path / "nope.txt")) is None


def test_get_local_version_empty_first_line(tmp_path):
    """首行为空 → None（视为无版本）"""
    f = tmp_path / "version.txt"
    f.write_text("\n1.2.2\n", encoding="utf-8")
    assert vc.get_local_version(str(f)) is None


# ==================== fetch_remote_version ====================
def test_fetch_remote_ok():
    """远端 200：取首行版本号"""
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.text = "1.0.0\ncoding = UTF-8\n"
    with patch("version_checker.requests.get", return_value=resp) as mock_get:
        assert vc.fetch_remote_version("http://x/version.txt") == "1.0.0"
    mock_get.assert_called_once_with("http://x/version.txt", timeout=5)


def test_fetch_remote_http_error():
    """HTTP 错误（如 404）→ None"""
    resp = MagicMock()
    resp.raise_for_status.side_effect = Exception("404 Not Found")
    with patch("version_checker.requests.get", return_value=resp):
        assert vc.fetch_remote_version() is None


def test_fetch_remote_network_error():
    """网络异常（超时/断网）→ None"""
    with patch("version_checker.requests.get", side_effect=Exception("timeout")):
        assert vc.fetch_remote_version() is None


def test_fetch_remote_empty_body():
    """返回内容为空 → None"""
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.text = "   "
    with patch("version_checker.requests.get", return_value=resp):
        assert vc.fetch_remote_version() is None


# ==================== check_update 状态 ====================
def _patch_env(tmp_path, local="1.2.2", remote="1.2.2"):
    """写本地版本文件 + mock 远端请求，返回 check_update 结果"""
    f = tmp_path / "version.txt"
    f.write_text(local + "\n", encoding="utf-8")
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.text = remote + "\n"
    with patch("version_checker.requests.get", return_value=resp):
        return vc.check_update(version_path=str(f))


def test_check_update_available(tmp_path):
    """服务器更高 → update_available + 下载链接 + 明确提示替换本地文件"""
    status, lines = _patch_env(tmp_path, local="1.2.1", remote="1.2.2")
    assert status == vc.STATUS_UPDATE_AVAILABLE
    assert lines[0].startswith("程序更新可用：本地 1.2.1 → 服务器 1.2.2")
    assert "替换本地旧版文件" in lines[0]
    assert "程序包下载地址" in lines[1] and vc.DOWNLOAD_URL in lines[1]
    assert "源码包下载地址" in lines[2] and vc.SRC_DOWNLOAD_URL in lines[2]


def test_check_update_up_to_date(tmp_path):
    """版本相同 → up_to_date"""
    status, lines = _patch_env(tmp_path, local="1.2.2", remote="1.2.2")
    assert status == vc.STATUS_UP_TO_DATE
    assert "已是最新版本" in lines[0]


def test_check_update_local_newer(tmp_path):
    """本地更高 → local_newer 黄色警告（区分用户/开发者）"""
    status, lines = _patch_env(tmp_path, local="1.2.2", remote="1.0.0")
    assert status == vc.STATUS_LOCAL_NEWER
    assert "本地版本 1.2.2 高于服务器 1.0.0" in lines[0]
    assert "上传到服务器" in lines[0]


def test_check_update_local_missing(tmp_path):
    """本地版本文件缺失 → local_missing"""
    status, lines = vc.check_update(version_path=str(tmp_path / "nope.txt"))
    assert status == vc.STATUS_LOCAL_MISSING
    assert "本地版本文件缺失" in lines[0]


def test_check_update_remote_invalid(tmp_path):
    """服务器版本格式异常 → remote_invalid"""
    status, lines = _patch_env(tmp_path, local="1.2.2", remote="version-abc")
    assert status == vc.STATUS_REMOTE_INVALID
    assert "服务器版本号格式异常" in lines[0]


def test_check_update_fetch_failed(tmp_path):
    """网络请求失败 → check_failed（不影响使用）"""
    f = tmp_path / "version.txt"
    f.write_text("1.2.2\n", encoding="utf-8")
    with patch("version_checker.requests.get", side_effect=Exception("no net")):
        status, lines = vc.check_update(version_path=str(f))
    assert status == vc.STATUS_CHECK_FAILED
    assert lines[0].startswith("无法检查程序更新")


# ==================== 渲染：CLI ANSI 着色 / GUI emoji ====================
def test_render_cli_available_blue():
    """有新版本：CLI 蓝色 ANSI"""
    lines = vc._render(vc.STATUS_UPDATE_AVAILABLE, ["程序更新可用", "下载地址"], colored=True)
    assert lines[0].startswith("\033[34m") and lines[0].endswith("\033[0m")
    assert "🔵" in lines[0]


def test_render_cli_warning_yellow():
    """本地更高/请求失败：CLI 黄色 ANSI"""
    for status in (vc.STATUS_LOCAL_NEWER, vc.STATUS_CHECK_FAILED, vc.STATUS_LOCAL_MISSING,
                   vc.STATUS_REMOTE_INVALID):
        lines = vc._render(status, ["警告"], colored=True)
        assert lines[0].startswith("\033[33m") and lines[0].endswith("\033[0m")


def test_render_cli_up_to_date_no_color():
    """无更新：CLI 不着色、无 emoji"""
    lines = vc._render(vc.STATUS_UP_TO_DATE, ["已是最新"], colored=True)
    assert lines[0] == "已是最新"


def test_render_gui_available_emoji():
    """有新版本：GUI 带 🔵 emoji（无 ANSI 码）"""
    lines = vc._render(vc.STATUS_UPDATE_AVAILABLE, ["程序更新可用"], colored=False)
    assert lines[0] == "🔵 程序更新可用"


def test_render_gui_warning_emoji():
    """警告类：GUI 带 ⚠️ emoji"""
    lines = vc._render(vc.STATUS_CHECK_FAILED, ["无法检查程序更新"], colored=False)
    assert lines[0] == "⚠️ 无法检查程序更新"


def test_render_gui_up_to_date_no_emoji():
    """无更新：GUI 不带 emoji"""
    lines = vc._render(vc.STATUS_UP_TO_DATE, ["已是最新"], colored=False)
    assert lines[0] == "已是最新"


# ==================== check_and_report 入口 ====================
def test_check_and_report_cli_colored(tmp_path, capsys):
    """CLI 入口：有新版本时输出含 ANSI 蓝色色码"""
    f = tmp_path / "version.txt"
    f.write_text("1.2.1\n", encoding="utf-8")
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.text = "1.2.2\n"
    with patch("version_checker.requests.get", return_value=resp), \
            patch("version_checker.get_local_version", return_value="1.2.1"), \
            patch("log_style.color_enabled", return_value=True):
        vc.check_and_report()
    out = capsys.readouterr().out
    assert "\033[34m" in out and "\033[0m" in out
    assert vc.DOWNLOAD_URL in out
    assert vc.SRC_DOWNLOAD_URL in out


def test_check_and_report_cli_plain_without_tty(tmp_path, capsys):
    """CLI 入口：非终端（重定向/管道）时不输出 ANSI 色码"""
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.text = "1.2.2\n"
    with patch("version_checker.requests.get", return_value=resp), \
            patch("version_checker.get_local_version", return_value="1.2.1"), \
            patch("log_style.color_enabled", return_value=False):
        vc.check_and_report()
    out = capsys.readouterr().out
    assert "\033[" not in out
    assert vc.DOWNLOAD_URL in out


def test_check_and_report_never_raises(tmp_path):
    """入口永不抛异常：内部任何错误都降级为黄色警告"""
    f = tmp_path / "version.txt"
    f.write_text("1.2.2\n", encoding="utf-8")
    with patch("version_checker.requests.get", side_effect=Exception("boom")):
        vc.check_and_report()  # 不抛异常即通过


def test_check_and_report_gui_log(tmp_path):
    """GUI 入口：结果逐行交给 print_fn，且无 ANSI 码"""
    f = tmp_path / "version.txt"
    f.write_text("1.2.2\n", encoding="utf-8")
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.text = "1.2.3\n"
    got = []
    with patch("version_checker.requests.get", return_value=resp), \
            patch("version_checker.get_local_version", return_value="1.2.2"):
        vc.check_and_report(got.append, colored=False)
    assert len(got) == 3
    assert "\033" not in got[0]
    assert "🔵" in got[0]