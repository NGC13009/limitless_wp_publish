# coding = utf-8
"""
pytest 共享 fixtures。
提供 QApplication 单例给所有 GUI 测试使用。
"""
import sys
import pytest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    """会话级 QApplication 单例"""
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


@pytest.fixture
def fake_config_dir(tmp_path, monkeypatch):
    """把配置目录重定向到临时目录，测试互不干扰。"""
    import config_loader
    monkeypatch.setattr(config_loader, "get_config_dir", lambda: str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def _no_config_write(monkeypatch):
    """防呆：默认屏蔽 GUI 侧 last_publish / 历史记录写入，避免测试把临时路径写进真实 config.json。
    需要验证写入逻辑的测试自行显式 patch wp_publisher_GUI.save_last_publish / add_history。"""
    import wp_publisher_GUI
    monkeypatch.setattr(wp_publisher_GUI, "save_last_publish", lambda *a, **k: True)
    monkeypatch.setattr(wp_publisher_GUI, "add_history", lambda *a, **k: True)


@pytest.fixture(autouse=True)
def _no_version_check(monkeypatch):
    """防呆：默认屏蔽启动版本检查（CLI 的 _main / GUI 的 Worker 都会调用），
    避免测试触发真实网络请求。版本检查自身的测试在 test_version.py 中显式 patch。
    注意：CLI/GUI 都是 `from version_checker import ...` 的绑定引用，
    必须 patch 调用点模块（wp_publisher.check_version / wp_publisher_GUI.check_version）。"""
    import wp_publisher
    import wp_publisher_GUI
    monkeypatch.setattr(wp_publisher, "check_version", lambda *a, **k: None)
    monkeypatch.setattr(wp_publisher_GUI, "check_version", lambda *a, **k: None)
