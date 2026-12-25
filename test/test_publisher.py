# coding = utf-8
"""
publish_article / update_article 集成测试：开头一级标题截断开关与内容转换。

requests.post 全部 mock，不访问真实站点；配置经 fake_config_dir 隔离。
"""
import pytest
from unittest.mock import patch

import wp_publisher


class FakeResp:
    """伪响应：publish 期望 201，update 期望 200"""

    def __init__(self, status_code=201):
        self.status_code = status_code

    def json(self):
        return {"id": 1, "link": "https://x/?p=1", "status": "publish",
                "modified": "2026-09-13T00:00:00"}


@pytest.fixture
def publisher_env(fake_config_dir, monkeypatch):
    """最小可用 config.json + 重置凭据缓存"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "secret 123"}', encoding="utf-8")
    monkeypatch.setattr(wp_publisher, "WP_USER", None)
    monkeypatch.setattr(wp_publisher, "WP_APP_PASSWORD", None)
    return fake_config_dir


def _run_post(store, status_code=201):
    """构造 requests.post mock：记录 json payload 并返回伪响应"""
    def fake_post(url, auth=None, headers=None, json=None):
        store["payload"] = json
        return FakeResp(status_code)
    return fake_post


# ==================== publish_article 截断 ====================
def test_publish_article_strips_leading_h1(publisher_env):
    """默认截断：payload 正文不含 h1（一级标题被移除）"""
    store = {}
    with patch.object(wp_publisher.requests, "post", side_effect=_run_post(store)):
        result = wp_publisher.publish_article("标题", "# 标题\n\n正文内容。")
    assert result is not None
    content = store["payload"]["content"]
    assert "<h1" not in content and "正文内容" in content


def test_publish_article_keep_title(publisher_env):
    """strip_h1=False：payload 正文保留 h1"""
    store = {}
    with patch.object(wp_publisher.requests, "post", side_effect=_run_post(store)):
        wp_publisher.publish_article("标题", "# 标题\n\n正文内容。", strip_h1=False)
    assert "<h1" in store["payload"]["content"]


def test_publish_article_no_leading_h1_unchanged(publisher_env):
    """无开头 H1（H2 开头）：正文原样，截断不影响"""
    store = {}
    with patch.object(wp_publisher.requests, "post", side_effect=_run_post(store)):
        wp_publisher.publish_article("标题", "## 二级标题\n\n正文")
    content = store["payload"]["content"]
    assert "<h2" in content and "<h1" not in content


# ==================== update_article 截断 ====================
def test_update_article_strips_leading_h1(publisher_env):
    """update 默认同样截断开头 H1"""
    store = {}
    with patch.object(wp_publisher.requests, "post", side_effect=_run_post(store, 200)):
        result = wp_publisher.update_article(1, "# 标题\n\n正文")
    assert result is not None
    content = store["payload"]["content"]
    assert "<h1" not in content and "正文" in content


def test_update_article_keep_title(publisher_env):
    """update strip_h1=False：保留 h1"""
    store = {}
    with patch.object(wp_publisher.requests, "post", side_effect=_run_post(store, 200)):
        wp_publisher.update_article(1, "# 标题\n\n正文", strip_h1=False)
    assert "<h1" in store["payload"]["content"]