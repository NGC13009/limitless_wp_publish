# coding = utf-8
"""config_loader 单元测试：注释剥离、配置加载、缺失生成模板、错误处理、last_publish 读写。
不读取真实 config.json，全部使用 tmp_path 隔离。"""
import json
import sys

import pytest

import config_loader
from config_loader import (
    strip_json_comments,
    load_config,
    ConfigError,
    CONFIG_TEMPLATE,
    get_last_publish,
    save_last_publish,
    save_credentials,
    get_history,
    add_history,
    clear_history,
    make_history_record,
    format_history,
)


# ==================== 注释剥离 ====================
def test_strip_line_comment():
    text = '{\n  "a": 1  // 行注释\n}'
    assert json.loads(strip_json_comments(text)) == {"a": 1}


def test_strip_block_comment():
    text = '{\n  /* 块注释 */\n  "a": 1\n}'
    assert json.loads(strip_json_comments(text)) == {"a": 1}


def test_strip_multiline_block_comment():
    text = '{\n  /* 多行\n     块注释 */\n  "a": 1\n}'
    assert json.loads(strip_json_comments(text)) == {"a": 1}


def test_comment_inside_string_preserved():
    """字符串内的 // 不得被误删（如 URL https://）"""
    text = '{"url": "https://example.com/path", "b": 2}'
    result = strip_json_comments(text)
    assert "https://example.com/path" in result
    assert json.loads(result) == {"url": "https://example.com/path", "b": 2}


def test_comment_markers_inside_string_with_real_comment():
    """同一行：字符串内含 //，行尾另有真注释"""
    text = '{"u": "https://x"} // 真注释'
    result = strip_json_comments(text)
    assert json.loads(result) == {"u": "https://x"}
    assert "真注释" not in result


def test_full_template_is_valid_json_after_strip():
    """内置模板剥离注释后必须是合法 JSON 且含两个必填键"""
    data = json.loads(strip_json_comments(CONFIG_TEMPLATE))
    assert data["wp_user"] == "你的用户ID"
    assert "wp_app_password" in data


# ==================== load_config ====================
def test_load_valid_config_with_comments(fake_config_dir):
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n  // 用户 ID\n  "wp_user": "alice",\n'
        '  /* 密码 */\n  "wp_app_password": "abcd efgh"\n}',
        encoding="utf-8",
    )
    cfg = load_config()
    assert cfg["wp_user"] == "alice"
    assert cfg["wp_app_password"] == "abcd efgh"


def test_load_missing_config_creates_template(fake_config_dir):
    """配置不存在 → 生成模板文件并抛 ConfigError（path 指向新文件）"""
    cfg_path = fake_config_dir / "config.json"
    assert not cfg_path.exists()

    with pytest.raises(ConfigError) as exc_info:
        load_config()

    assert cfg_path.exists()  # 模板已生成
    assert "模板" in str(exc_info.value)
    assert exc_info.value.path == str(cfg_path)
    # 生成的模板剥离注释后是合法 JSON
    data = json.loads(strip_json_comments(cfg_path.read_text(encoding="utf-8")))
    assert "wp_user" in data and "wp_app_password" in data


def test_load_invalid_json_raises(fake_config_dir):
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", broken json', encoding="utf-8"
    )
    with pytest.raises(ConfigError) as exc_info:
        load_config()
    assert "JSON 格式错误" in str(exc_info.value)


def test_load_placeholder_user_raises(fake_config_dir):
    """仍是模板占位值 → 报错提示填写"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "你的用户ID", "wp_app_password": "real pass"}',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc_info:
        load_config()
    assert "wp_user" in str(exc_info.value)


def test_load_placeholder_password_raises(fake_config_dir):
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "xxxx xxxx xxxx"}',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc_info:
        load_config()
    assert "wp_app_password" in str(exc_info.value)


def test_load_empty_values_raises(fake_config_dir):
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "  ", "wp_app_password": ""}', encoding="utf-8"
    )
    with pytest.raises(ConfigError):
        load_config()


def test_load_strips_whitespace(fake_config_dir):
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "  bot  ", "wp_app_password": "  ab cd  "}',
        encoding="utf-8",
    )
    cfg = load_config()
    assert cfg["wp_user"] == "bot"
    assert cfg["wp_app_password"] == "ab cd"


# ==================== 向上查找 config.json ====================
def test_get_config_path_finds_in_parent_dir(tmp_path, monkeypatch):
    """基准目录下无 config.json，但上级目录有 → 返回上级路径"""
    base = tmp_path / "sub"
    base.mkdir()
    (tmp_path / "config.json").write_text(
        '{"wp_user": "parent", "wp_app_password": "abcd efgh"}', encoding="utf-8"
    )
    monkeypatch.setattr(config_loader, "get_config_dir", lambda: str(base))
    assert config_loader.get_config_path() == str(tmp_path / "config.json")


def test_get_config_path_finds_in_grandparent_dir(tmp_path, monkeypatch):
    """上级也没有，上上级有 → 返回上上级路径"""
    base = tmp_path / "sub" / "subsub"
    base.mkdir(parents=True)
    (tmp_path / "config.json").write_text(
        '{"wp_user": "grandparent", "wp_app_password": "abcd efgh"}', encoding="utf-8"
    )
    monkeypatch.setattr(config_loader, "get_config_dir", lambda: str(base))
    assert config_loader.get_config_path() == str(tmp_path / "config.json")


def test_get_config_path_fallback_to_base_dir(tmp_path, monkeypatch):
    """本级、上级、上上级都没有 → 回退到基准目录路径（用于生成模板）"""
    base = tmp_path / "sub"
    base.mkdir()
    monkeypatch.setattr(config_loader, "get_config_dir", lambda: str(base))
    assert config_loader.get_config_path() == str(base / "config.json")


def test_load_config_prefers_parent_config(tmp_path, monkeypatch):
    """基准目录无配置但上级有 → load_config 加载上级配置，不在基准目录生成模板"""
    base = tmp_path / "sub"
    base.mkdir()
    (tmp_path / "config.json").write_text(
        '{"wp_user": "parent", "wp_app_password": "abcd efgh"}', encoding="utf-8"
    )
    monkeypatch.setattr(config_loader, "get_config_dir", lambda: str(base))
    cfg = load_config()
    assert cfg["wp_user"] == "parent"
    assert not (base / "config.json").exists()  # 未在基准目录生成模板


def test_load_config_base_dir_wins_over_parent(tmp_path, monkeypatch):
    """基准目录与上级都有 config.json → 优先基准目录"""
    base = tmp_path / "sub"
    base.mkdir()
    (tmp_path / "config.json").write_text(
        '{"wp_user": "parent", "wp_app_password": "abcd efgh"}', encoding="utf-8"
    )
    (base / "config.json").write_text(
        '{"wp_user": "base", "wp_app_password": "abcd efgh"}', encoding="utf-8"
    )
    monkeypatch.setattr(config_loader, "get_config_dir", lambda: str(base))
    assert load_config()["wp_user"] == "base"


# ==================== last_publish 读写 ====================
def test_template_contains_last_publish():
    """内置模板应包含 last_publish 字段（null），剥离注释后合法"""
    data = json.loads(strip_json_comments(CONFIG_TEMPLATE))
    assert "last_publish" in data
    assert data["last_publish"] is None


def test_save_last_publish_on_template_file(fake_config_dir):
    """模板文件（含注释）上写入 last_publish：注释保留、字段可读回"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    assert save_last_publish(4547, r"D:\文章.md", "测试标题") is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert "用户 ID" in raw  # 注释保留
    assert "应用密码" in raw
    lp = get_last_publish()
    assert lp["post_id"] == 4547
    assert lp["md_file"] == r"D:\文章.md"
    assert lp["title"] == "测试标题"
    assert lp["updated_at"]  # 时间戳已写入


def test_save_last_publish_updates_existing(fake_config_dir):
    """已有 last_publish 字段时整体替换，其余内容与注释不动"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n// 注释\n"wp_user": "bot",\n"wp_app_password": "x",\n'
        '"last_publish": {"post_id": 1, "md_file": "a.md", "title": "t", "updated_at": ""}\n}',
        encoding="utf-8",
    )
    assert save_last_publish(9999, "b.md", "新标题") is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert "// 注释" in raw
    assert '"post_id": 1' not in raw  # 旧值被替换
    assert get_last_publish()["post_id"] == 9999
    assert get_last_publish()["title"] == "新标题"


def test_save_last_publish_with_braces_in_title(fake_config_dir):
    """title 含花括号（WP API 字典字符串）时仍整体覆盖，不叠加重复字段"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n// 注释\n"wp_user": "bot",\n"wp_app_password": "x",\n'
        '"last_publish": {"post_id": 1, "md_file": "a.md",'
        ' "title": "{...}", "updated_at": ""}\n}',
        encoding="utf-8",
    )
    assert save_last_publish(9999, "b.md", "{'raw': 't', 'rendered': 't'}") is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert raw.count("last_publish") == 1  # 严格覆盖，不追加第二个字段
    assert json.loads(strip_json_comments(raw))["last_publish"]["post_id"] == 9999
    assert get_last_publish()["title"] == "{'raw': 't', 'rendered': 't'}"


def test_save_last_publish_multiline_overwrite_no_duplicate(fake_config_dir):
    """多行格式的 last_publish 连续保存多次 → 始终只有 1 个字段且为最新值"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n    // 注释\n    "wp_user": "bot",\n    "wp_app_password": "x",\n'
        '    "last_publish": {\n'
        '        "post_id": 1,\n'
        '        "md_file": "a.md",\n'
        '        "title": "{...}",\n'
        '        "updated_at": ""\n'
        "    }\n}",
        encoding="utf-8",
    )
    for i in (1001, 1002, 1003):
        assert save_last_publish(i, "b.md", "t%d" % i) is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert raw.count("last_publish") == 1
    assert get_last_publish()["post_id"] == 1003
    assert json.loads(strip_json_comments(raw))["last_publish"]["post_id"] == 1003


def test_save_last_publish_replaces_null_template(fake_config_dir):
    """模板里 last_publish: null 被替换为对象，不新增第二个字段"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n    "wp_user": "bot",\n    "wp_app_password": "x",\n'
        '    "last_publish": null\n}',
        encoding="utf-8",
    )
    assert save_last_publish(7, "c.md", "标题") is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert raw.count("last_publish") == 1
    assert get_last_publish()["post_id"] == 7


def test_save_last_publish_on_plain_json(fake_config_dir):
    """纯 JSON 无 last_publish：插入到 wp_app_password 字段后"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text('{"wp_user": "bot", "wp_app_password": "abcd efgh"}', encoding="utf-8")
    assert save_last_publish(123, "a.md") is True
    assert get_last_publish()["post_id"] == 123
    # 写入后仍是合法 JSON
    data = json.loads(strip_json_comments(cfg_file.read_text(encoding="utf-8")))
    assert data["last_publish"]["md_file"] == "a.md"


def test_save_last_publish_empty_object_fallback(fake_config_dir):
    """空对象 {} 兜底插入"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text('{"wp_user": "bot"}', encoding="utf-8")
    assert save_last_publish(1, "b.md") is True
    assert get_last_publish()["post_id"] == 1


def test_save_last_publish_missing_file_returns_false(fake_config_dir):
    """文件不存在 → 返回 False 不抛错"""
    assert save_last_publish(1, "a.md") is False


# ==================== save_credentials（GUI 配置对话框写入凭据） ====================
def test_save_credentials_creates_template_and_fills(fake_config_dir):
    """文件不存在 → 生成模板并写入两个字段，注释保留，load_config 可读回"""
    assert save_credentials("12345", "abcd efgh ijkl mnop") is True
    cfg_file = fake_config_dir / "config.json"
    assert cfg_file.exists()
    raw = cfg_file.read_text(encoding="utf-8")
    assert "用户 ID" in raw  # 注释保留
    cfg = load_config()
    assert cfg["wp_user"] == "12345"
    assert cfg["wp_app_password"] == "abcd efgh ijkl mnop"


def test_save_credentials_overwrites_placeholders(fake_config_dir):
    """模板占位值被整体替换，$schema 不重复注入"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    assert save_credentials("bot", "secret 123") is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert "你的用户ID" not in raw
    assert '"wp_user": "bot"' in raw
    assert '"wp_app_password": "secret 123"' in raw
    assert raw.count("$schema") == 1
    assert load_config() == {"wp_user": "bot", "wp_app_password": "secret 123"}


def test_save_credentials_only_replaces_own_fields(fake_config_dir):
    """已有 last_publish 等其他字段不被破坏"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n// 注释\n"wp_user": "old",\n"wp_app_password": "old pass",\n'
        '"last_publish": {"post_id": 1, "md_file": "a.md"}\n}',
        encoding="utf-8",
    )
    assert save_credentials("new", "new pass") is True
    data = json.loads(strip_json_comments(cfg_file.read_text(encoding="utf-8")))
    assert data["wp_user"] == "new"
    assert data["wp_app_password"] == "new pass"
    assert data["last_publish"]["post_id"] == 1


def test_save_credentials_value_with_special_chars(fake_config_dir):
    """凭据值含中文/花括号等特殊字符时仍正确写入并可读回"""
    assert save_credentials("作者{ID}", "密码 123 abc") is True
    cfg = load_config()
    assert cfg["wp_user"] == "作者{ID}"
    assert cfg["wp_app_password"] == "密码 123 abc"


# ==================== $schema 架构注解自动补齐 ====================
def test_load_config_adds_schema_when_missing(fake_config_dir):
    """旧版/手写 config.json 无 $schema → 加载成功后自动补齐（保留注释）"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n// 我的注释\n"wp_user": "alice",\n"wp_app_password": "abcd efgh"\n}',
        encoding="utf-8",
    )
    assert load_config()["wp_user"] == "alice"
    raw = cfg_file.read_text(encoding="utf-8")
    assert '"$schema": "./wp_publish_config_schema.json"' in raw
    assert "// 我的注释" in raw  # 原有注释保留
    # 补齐后仍是合法 JSON
    assert json.loads(strip_json_comments(raw))["wp_user"] == "alice"


def test_load_config_keeps_existing_schema(fake_config_dir):
    """已有 $schema → 不重复注入"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n"$schema": "./wp_publish_config_schema.json",\n'
        '"wp_user": "alice",\n"wp_app_password": "abcd efgh"\n}',
        encoding="utf-8",
    )
    assert load_config()["wp_user"] == "alice"
    raw = cfg_file.read_text(encoding="utf-8")
    assert raw.count("$schema") == 1


def test_save_last_publish_adds_schema_when_missing(fake_config_dir):
    """写入 last_publish 时自动补齐 $schema（旧文件无该字段）"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n"wp_user": "bot",\n"wp_app_password": "abcd efgh"\n}',
        encoding="utf-8",
    )
    assert save_last_publish(123, "a.md") is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert '"$schema": "./wp_publish_config_schema.json"' in raw
    assert get_last_publish()["post_id"] == 123


def test_get_last_publish_none_when_missing_or_invalid(fake_config_dir):
    """无 last_publish / 值非对象 / post_id 非法 → None"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x"}', encoding="utf-8"
    )
    assert get_last_publish() is None

    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x", "last_publish": 123}',
        encoding="utf-8",
    )
    assert get_last_publish() is None

    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x",'
        ' "last_publish": {"post_id": "bad", "md_file": "a.md"}}',
        encoding="utf-8",
    )
    assert get_last_publish() is None

    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x",'
        ' "last_publish": {"post_id": 1, "md_file": "   "}}',
        encoding="utf-8",
    )
    assert get_last_publish() is None


# ==================== 历史操作记录（history） ====================
def test_template_contains_history():
    """内置模板应包含 history 字段（空列表），剥离注释后合法"""
    data = json.loads(strip_json_comments(CONFIG_TEMPLATE))
    assert "history" in data
    assert data["history"] == []


def test_add_history_on_template_file(fake_config_dir):
    """模板文件上写入 history：注释保留、记录可读回、字段唯一"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    rec = make_history_record("publish", "测试标题", 4547, "bot", r"D:\文章.md", "https://x/?p=4547")
    assert add_history(rec) is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert "用户 ID" in raw  # 注释保留
    hist = get_history()
    assert len(hist) == 1
    assert hist[0]["post_id"] == 4547
    assert hist[0]["title"] == "测试标题"
    assert hist[0]["author_id"] == "bot"
    assert hist[0]["md_file"] == r"D:\文章.md"
    assert hist[0]["link"] == "https://x/?p=4547"
    assert hist[0]["action"] == "publish"
    assert hist[0]["created_at"]  # 时间戳已写入


def test_add_history_prepends_newest_first(fake_config_dir):
    """多次写入 → 最新记录始终在列表最前面（insert(0)）"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    add_history(make_history_record("update", "旧记录", 100, "bot"))
    add_history(make_history_record("delete", "新记录", 200, "bot"))
    hist = get_history()
    assert [r["post_id"] for r in hist] == [200, 100]
    # 写入后仍是合法 JSON，history 字段唯一
    data = json.loads(strip_json_comments(cfg_file.read_text(encoding="utf-8")))
    assert data["history"][0]["post_id"] == 200


def test_add_history_into_plain_json(fake_config_dir):
    """纯 JSON 无 history 字段 → 兜底插入，last_publish 等不受影响"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text('{"wp_user": "bot", "wp_app_password": "abcd efgh"}', encoding="utf-8")
    assert add_history(make_history_record("publish", "标题", 1, "bot")) is True
    data = json.loads(strip_json_comments(cfg_file.read_text(encoding="utf-8")))
    assert data["history"][0]["post_id"] == 1
    assert data["wp_user"] == "bot"


def test_add_history_replaces_existing_field_no_duplicate(fake_config_dir):
    """已有 history 字段时整体替换，不追加第二个字段"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{"wp_user": "bot", "wp_app_password": "x",'
        ' "history": [{"post_id": 1}], "last_publish": null}',
        encoding="utf-8",
    )
    assert add_history(make_history_record("update", "新", 999, "bot")) is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert raw.count("history") == 1
    hist = get_history()
    assert [r["post_id"] for r in hist] == [999, 1]


def test_get_history_empty_when_missing_or_invalid(fake_config_dir):
    """无 history / 值非列表 / 文件缺失 → []"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x"}', encoding="utf-8"
    )
    assert get_history() == []

    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x", "history": "not-a-list"}',
        encoding="utf-8",
    )
    assert get_history() == []

    assert get_history() == []  # 无文件（fake_config_dir 下仍指向临时目录）


def test_get_history_filters_non_dict_entries(fake_config_dir):
    """列表里混入非字典项 → 过滤掉，只保留字典"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x",'
        ' "history": [{"post_id": 1}, "bad", 42]}',
        encoding="utf-8",
    )
    hist = get_history()
    assert len(hist) == 1
    assert hist[0]["post_id"] == 1


def test_clear_history_clears_and_preserves_comments(fake_config_dir):
    """清空后 history 为 []，注释与 last_publish 保留"""
    cfg_file = fake_config_dir / "config.json"
    cfg_file.write_text(
        '{\n// 注释\n"wp_user": "bot",\n"wp_app_password": "x",\n'
        '"history": [{"post_id": 1}],\n"last_publish": {"post_id": 2, "md_file": "a.md"}\n}',
        encoding="utf-8",
    )
    assert clear_history() is True
    raw = cfg_file.read_text(encoding="utf-8")
    assert "// 注释" in raw
    assert '"last_publish"' in raw
    assert get_history() == []
    assert json.loads(strip_json_comments(raw))["history"] == []


def test_clear_history_no_field_returns_true(fake_config_dir):
    """没有 history 字段 → 视为已清空返回 True，不抛错"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "x"}', encoding="utf-8"
    )
    assert clear_history() is True


def test_clear_history_missing_file_returns_false(fake_config_dir):
    """文件不存在 → 返回 False"""
    assert clear_history() is False


def test_make_history_record_fields():
    """make_history_record 生成完整字段，缺省值兜底为空字符串"""
    rec = make_history_record("delete", post_id=7, author_id="bot")
    assert rec == {
        "action": "delete",
        "title": "",
        "post_id": 7,
        "author_id": "bot",
        "md_file": "",
        "link": "",
        "created_at": rec["created_at"],
    }
    assert rec["created_at"]


def test_format_history_lines():
    """格式化：首行计数、每条含操作类型中文名与字段"""
    records = [
        {"action": "publish", "title": "标题A", "post_id": 1, "author_id": "bot",
         "md_file": "a.md", "link": "https://x/?p=1", "created_at": "2026-09-13 10:00:00"},
        {"action": "delete", "title": "", "post_id": 2, "author_id": "bot",
         "md_file": "", "link": "https://x/?p=2", "created_at": "2026-09-13 11:00:00"},
    ]
    lines = format_history(records)
    assert "共 2 条" in lines[0]
    assert "发布文章" in lines[1]
    assert "标题A" in lines[2]
    assert "文章ID: 1" in lines[3]
    assert "https://x/?p=1" in lines[6]
    assert "删除文章" in lines[7]


def test_format_history_empty():
    """空列表 → 返回「暂无历史操作记录」提示行"""
    assert format_history([]) == ["📭 暂无历史操作记录"]


# ==================== 与 wp_publisher 集成 ====================
def test_wp_publisher_get_auth(fake_config_dir, monkeypatch):
    """wp_publisher.get_auth() 从 config.json 惰性加载凭据"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bob", "wp_app_password": "secret 123"}',
        encoding="utf-8",
    )
    import wp_publisher
    # 重置模块级缓存，强制重新加载
    monkeypatch.setattr(wp_publisher, "WP_USER", None)
    monkeypatch.setattr(wp_publisher, "WP_APP_PASSWORD", None)

    assert wp_publisher.get_auth() == ("bob", "secret 123")
    # 第二次走缓存
    assert wp_publisher.WP_USER == "bob"


def test_wp_publisher_get_auth_missing_config_raises(fake_config_dir, monkeypatch):
    import wp_publisher
    monkeypatch.setattr(wp_publisher, "WP_USER", None)
    monkeypatch.setattr(wp_publisher, "WP_APP_PASSWORD", None)
    with pytest.raises(ConfigError):
        wp_publisher.get_auth()


def test_wp_publisher_cli_logs_author_id(fake_config_dir, monkeypatch, capsys):
    """CLI 执行需凭据命令时，日志显示作者 ID（截断网络调用）"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bob", "wp_app_password": "secret 123"}',
        encoding="utf-8",
    )
    import wp_publisher
    monkeypatch.setattr(wp_publisher, "WP_USER", None)
    monkeypatch.setattr(wp_publisher, "WP_APP_PASSWORD", None)
    monkeypatch.setattr(wp_publisher, "list_categories", lambda: None)
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "categories"])
    wp_publisher._main()
    out = capsys.readouterr().out
    assert "作者ID: bob" in out
