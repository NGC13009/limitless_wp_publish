# coding = utf-8
"""
CLI 命令单元测试：last_publish 复用、delete 二次确认、操作上下文日志。

所有网络调用与 input 均被 mock，不访问真实站点。
通过 monkeypatch sys.argv 驱动 wp_publisher._main()。
"""
import json
import sys
from unittest.mock import patch

import pytest

import wp_publisher
from wp_publisher import _main
import log_style


@pytest.fixture
def cli_env(fake_config_dir, monkeypatch):
    """最小可用 config.json + 重置凭据缓存，返回配置目录"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "secret 123"}', encoding="utf-8"
    )
    monkeypatch.setattr(wp_publisher, "WP_USER", None)
    monkeypatch.setattr(wp_publisher, "WP_APP_PASSWORD", None)
    return fake_config_dir


def _write_last_publish(cfg_dir, post_id=4547, md_file="a.md", title="上次标题"):
    (cfg_dir / "config.json").write_text(
        json.dumps({
            "wp_user": "bot",
            "wp_app_password": "x",
            "last_publish": {"post_id": post_id, "md_file": md_file,
                             "title": title, "updated_at": "2026-09-12 00:00:00"},
        }),
        encoding="utf-8",
    )


# ==================== update 参数省略 ====================
def test_update_no_args_reuses_last_publish(cli_env, tmp_path, monkeypatch, capsys):
    """update 无参数：post_id 与 Markdown 均复用上次记录，日志显示全部上下文"""
    md = tmp_path / "a.md"
    md.write_text("# 内容\n\n正文", encoding="utf-8")
    _write_last_publish(cli_env, md_file=str(md))
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "update"])

    with patch("wp_publisher.update_article") as mock_upd, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_upd.return_value = {"id": 4547, "link": "https://x/?p=4547", "title": "上次标题"}
        _main()

    assert mock_upd.call_args.args[0] == 4547  # 复用上次文章 ID
    assert mock_upd.call_args.args[1] == "# 内容\n\n正文"  # 复用上次 Markdown 内容
    assert mock_upd.call_args.kwargs["strip_h1"] is True  # 默认截断开头 H1
    mock_save.assert_called_once_with(4547, str(md), "上次标题")
    out = capsys.readouterr().out
    assert "📄 Markdown:" in out and str(md) in out
    assert "📝 标题: 上次标题" in out
    assert "🆔 文章ID: 4547" in out
    assert "👤 作者ID: bot" in out


def test_update_with_id_only_uses_last_md(cli_env, tmp_path, monkeypatch):
    """update 只给 <post_id>：Markdown 复用上次记录"""
    md = tmp_path / "a.md"
    md.write_text("# 内容\n\n正文", encoding="utf-8")
    _write_last_publish(cli_env, md_file=str(md))
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "update", "777"])

    with patch("wp_publisher.update_article") as mock_upd, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_upd.return_value = {"id": 777, "link": "https://x/?p=777", "title": "T"}
        _main()

    assert mock_upd.call_args.args[0] == 777
    assert mock_upd.call_args.args[1] == "# 内容\n\n正文"
    assert mock_upd.call_args.kwargs["strip_h1"] is True
    mock_save.assert_called_once_with(777, str(md), "T")


def test_update_no_args_without_record_exits(cli_env, monkeypatch):
    """update 无参数且无 last_publish 记录 → 报错退出"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "update"])
    with patch("wp_publisher.update_article") as mock_upd, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_upd.assert_not_called()


def test_update_with_id_only_without_record_exits(cli_env, monkeypatch):
    """update 只给 id 但无 last_publish → 报错退出"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "update", "777"])
    with patch("wp_publisher.update_article") as mock_upd, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_upd.assert_not_called()


# ==================== publish 成功后记录 ====================
def test_publish_success_records_last_publish(cli_env, tmp_path, monkeypatch):
    """publish 成功后把文章 ID、Markdown 路径、标题写入 last_publish"""
    md = tmp_path / "a.md"
    md.write_text("# 内容", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md), "--title", "新标题"])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 888, "link": "https://x/?p=888", "status": "publish"}
        _main()

    mock_save.assert_called_once_with(888, str(md), "新标题")
    # publish_article 被 mock：此处只验证传给它的原文与截断开关
    # （截断行为本身的集成测试见 test_publisher.py）
    assert mock_pub.call_args.args[1] == "# 内容"
    assert mock_pub.call_args.kwargs["strip_h1"] is True


def test_publish_failure_does_not_record(cli_env, tmp_path, monkeypatch):
    """publish 失败 → 不写入 last_publish"""
    md = tmp_path / "a.md"
    md.write_text("# 内容", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md), "--title", "标题"])

    with patch("wp_publisher.publish_article", return_value=None) as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        _main()

    mock_pub.assert_called_once()
    mock_save.assert_not_called()


# ==================== publish 标题缺省与截断 ====================
def test_publish_no_title_uses_md_h1(cli_env, tmp_path, monkeypatch, capsys):
    """publish 不指定标题：用 Markdown 开头一级标题，且正文截断该标题"""
    md = tmp_path / "a.md"
    md.write_text("# 内部标题\n\n正文内容。", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md)])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 1, "link": "x", "status": "publish"}
        _main()

    assert mock_pub.call_args.args[0] == "内部标题"  # 自动标题
    assert mock_pub.call_args.kwargs["strip_h1"] is True  # 截断开关由 --keep-title 控制
    mock_save.assert_called_once_with(1, str(md), "内部标题")
    out = capsys.readouterr().out
    assert "📝 未指定标题，自动使用: 内部标题" in out
    assert "📝 标题: 内部标题" in out


def test_publish_no_title_no_h1_uses_filename(cli_env, tmp_path, monkeypatch):
    """publish 不指定标题且 Markdown 无一级标题：用文件名（去后缀）"""
    md = tmp_path / "我的文章.md"
    md.write_text("正文内容。", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md)])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 2, "link": "x", "status": "publish"}
        _main()

    assert mock_pub.call_args.args[0] == "我的文章"
    assert mock_pub.call_args.kwargs["strip_h1"] is True
    mock_save.assert_called_once_with(2, str(md), "我的文章")


def test_publish_keep_title_preserves_h1(cli_env, tmp_path, monkeypatch):
    """--keep-title：正文保留开头一级标题（不截断）"""
    md = tmp_path / "a.md"
    md.write_text("# 标题\n\n正文", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md), "--keep-title"])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 3, "link": "x", "status": "publish"}
        _main()

    assert mock_pub.call_args.args[0] == "标题"
    assert mock_pub.call_args.kwargs["strip_h1"] is False


def test_publish_with_md_flag(cli_env, tmp_path, monkeypatch):
    """--md 显式指定文件路径（无位置参数）"""
    md = tmp_path / "a.md"
    md.write_text("# 标题\n\n正文", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", "--md", str(md)])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 4, "link": "x", "status": "publish"}
        _main()

    assert mock_pub.call_args.args[0] == "标题"
    assert mock_pub.call_args.kwargs["strip_h1"] is True


def test_publish_positional_and_md_conflict_exits(cli_env, tmp_path, monkeypatch, capsys):
    """位置参数与 --md 同时给出 → 报错退出 1"""
    md = tmp_path / "a.md"
    md.write_text("x", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md), "--md", str(md)])

    with patch("wp_publisher.publish_article") as mock_pub, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_pub.assert_not_called()
    assert "二选一" in capsys.readouterr().out


def test_publish_too_many_positionals_exits(cli_env, monkeypatch, capsys):
    """位置参数超过 1 个 → 报错退出 1"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", "a.md", "b.md"])
    with patch("wp_publisher.publish_article") as mock_pub, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_pub.assert_not_called()
    assert "位置参数过多" in capsys.readouterr().out


def test_publish_missing_file_arg_exits(cli_env, monkeypatch, capsys):
    """既无位置参数也无 --md → 报错退出 1"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", "--draft"])
    with patch("wp_publisher.publish_article") as mock_pub, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_pub.assert_not_called()
    assert "缺少 Markdown 文件路径" in capsys.readouterr().out


def test_publish_category_after_flags(cli_env, tmp_path, monkeypatch):
    """--category 的值不被当作位置参数（旗标穿插不影响解析）"""
    md = tmp_path / "a.md"
    md.write_text("# 标题\n\n正文", encoding="utf-8")
    monkeypatch.setattr(sys, "argv",
                        ["wp_publisher.py", "publish", "--category", "12", str(md), "--title", "指定标题"])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 5, "link": "x", "status": "publish"}
        _main()

    assert mock_pub.call_args.args[0] == "指定标题"
    assert mock_pub.call_args.kwargs["categories"] == [12]
    assert mock_pub.call_args.kwargs["strip_h1"] is True


# ==================== delete 确认与复用 ====================
def test_delete_confirm_no(cli_env, monkeypatch, capsys):
    """确认输入 n → 不删除，退出码 0"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "123"])
    with patch("wp_publisher.delete_post") as mock_del, \
            patch("builtins.input", return_value="n"), pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 0
    mock_del.assert_not_called()
    assert "已取消删除" in capsys.readouterr().out


def test_delete_confirm_empty_defaults_n(cli_env, monkeypatch, capsys):
    """回车（空输入）→ 默认 n 取消"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "123"])
    with patch("wp_publisher.delete_post") as mock_del, \
            patch("builtins.input", return_value=""), pytest.raises(SystemExit):
        _main()
    mock_del.assert_not_called()
    assert "已取消删除" in capsys.readouterr().out


def test_delete_confirm_yes(cli_env, monkeypatch):
    """确认输入 y → 执行删除"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "123"])
    with patch("wp_publisher.delete_post") as mock_del, \
            patch("builtins.input", return_value="y"):
        _main()
    mock_del.assert_called_once_with(123)


def test_delete_force_y_flag_skips_confirm(cli_env, monkeypatch):
    """带 -y → 不询问直接删除（-y 在 ID 前后均可）"""
    for argv in (["wp_publisher.py", "delete", "123", "-y"],
                 ["wp_publisher.py", "delete", "-y", "123"]):
        monkeypatch.setattr(sys, "argv", argv)
        with patch("wp_publisher.delete_post") as mock_del, \
                patch("builtins.input") as mock_input:
            _main()
        mock_del.assert_called_once_with(123)
        mock_input.assert_not_called()


def test_delete_no_args_uses_last_publish(cli_env, tmp_path, monkeypatch, capsys):
    """delete 无参数：复用上次文章 ID，确认 y 后删除，日志显示完整上下文"""
    md = tmp_path / "a.md"
    _write_last_publish(cli_env, post_id=4547, md_file=str(md), title="上次标题")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete"])
    with patch("wp_publisher.delete_post") as mock_del, \
            patch("builtins.input", return_value="y"):
        _main()
    mock_del.assert_called_once_with(4547)
    out = capsys.readouterr().out
    assert "📄 Markdown:" in out and str(md) in out
    assert "📝 标题: 上次标题" in out
    assert "🆔 文章ID: 4547" in out
    assert "👤 作者ID: bot" in out


def test_delete_no_args_without_record_exits(cli_env, monkeypatch):
    """delete 无参数且无 last_publish → 报错退出"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete"])
    with patch("wp_publisher.delete_post") as mock_del, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_del.assert_not_called()


def test_delete_invalid_id_exits(cli_env, monkeypatch):
    """delete 参数非数字 → 报错退出"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "abc"])
    with patch("wp_publisher.delete_post") as mock_del, pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    mock_del.assert_not_called()


# ==================== --help 配置检查 ====================
def test_help_creates_config_when_missing(fake_config_dir, monkeypatch, capsys):
    """--help 且配置不存在 → 生成模板并提醒用户配置，退出码 0"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "--help"])
    with pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 0
    cfg = fake_config_dir / "config.json"
    assert cfg.exists()
    raw = cfg.read_text(encoding="utf-8")
    assert '"wp_user"' in raw and '"wp_app_password"' in raw
    out = capsys.readouterr().out
    assert "已生成模板" in out
    assert "wp_app_password" in out


def test_help_no_reminder_when_config_exists(fake_config_dir, monkeypatch, capsys):
    """--help 且配置已存在 → 不生成模板、不提醒（即使内容未填写）"""
    (fake_config_dir / "config.json").write_text(
        '{"wp_user": "bot", "wp_app_password": "secret 123"}', encoding="utf-8"
    )
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "-h"])
    with pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "已生成模板" not in out
    assert "用法: python wp_publisher.py" in out


def test_no_args_creates_config_and_exits_1(fake_config_dir, monkeypatch):
    """无参数（同样打印帮助）→ 也生成模板提醒，但退出码为 1"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py"])
    with pytest.raises(SystemExit) as exc:
        _main()
    assert exc.value.code == 1
    assert (fake_config_dir / "config.json").exists()


# ==================== 历史操作记录 ====================
def _write_history(cfg_dir, records):
    (cfg_dir / "config.json").write_text(
        json.dumps({
            "wp_user": "bot",
            "wp_app_password": "x",
            "history": records,
        }),
        encoding="utf-8",
    )


def test_history_command_prints_records(cli_env, monkeypatch, capsys):
    """--history：格式化打印 config.json 中的历史操作记录"""
    _write_history(cli_env, [
        {"action": "publish", "title": "标题A", "post_id": 1, "author_id": "bot",
         "md_file": "a.md", "link": "https://x/?p=1", "created_at": "2026-09-13 10:00:00"},
    ])
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "--history"])
    _main()
    out = capsys.readouterr().out
    assert "历史操作记录" in out
    assert "标题A" in out
    assert "文章ID: 1" in out
    assert "https://x/?p=1" in out


def test_history_command_empty(cli_env, monkeypatch, capsys):
    """--history 无记录 → 提示暂无"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "--history"])
    _main()
    assert "暂无历史操作记录" in capsys.readouterr().out


def test_clean_history_command_clears(cli_env, monkeypatch, capsys):
    """--clean-history：清空 history 并提示"""
    _write_history(cli_env, [{"action": "publish", "title": "T", "post_id": 1}])
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "--clean-history"])
    _main()
    assert "已清空历史操作记录" in capsys.readouterr().out
    from config_loader import strip_json_comments
    data = json.loads(strip_json_comments((cli_env / "config.json").read_text(encoding="utf-8")))
    assert data["history"] == []


def test_help_lists_history_commands(fake_config_dir, monkeypatch, capsys):
    """--help 应说明 --history 与 --clean-history"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "--help"])
    with pytest.raises(SystemExit):
        _main()
    out = capsys.readouterr().out
    assert "--history" in out
    assert "--clean-history" in out


def test_publish_success_records_history(cli_env, tmp_path, monkeypatch):
    """publish 成功 → 写入一条 publish 历史记录"""
    md = tmp_path / "a.md"
    md.write_text("# 内容", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md), "--title", "新标题"])

    with patch("wp_publisher.publish_article") as mock_pub, \
            patch("wp_publisher.add_history") as mock_hist:
        mock_pub.return_value = {"id": 888, "link": "https://x/?p=888", "status": "publish"}
        _main()

    mock_hist.assert_called_once()
    rec = mock_hist.call_args.args[0]
    assert rec["action"] == "publish"
    assert rec["title"] == "新标题"
    assert rec["post_id"] == 888
    assert rec["author_id"] == "bot"
    assert rec["md_file"] == str(md)
    assert rec["link"] == "https://x/?p=888"


def test_publish_failure_no_history(cli_env, tmp_path, monkeypatch):
    """publish 失败 → 不写历史记录"""
    md = tmp_path / "a.md"
    md.write_text("# 内容", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "publish", str(md), "--title", "标题"])

    with patch("wp_publisher.publish_article", return_value=None), \
            patch("wp_publisher.add_history") as mock_hist:
        _main()
    mock_hist.assert_not_called()


def test_update_success_records_history(cli_env, tmp_path, monkeypatch):
    """update 成功 → 写入一条 update 历史记录（标题取服务端返回值）"""
    md = tmp_path / "a.md"
    md.write_text("x", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "update", "777", str(md)])

    with patch("wp_publisher.update_article") as mock_upd, \
            patch("wp_publisher.add_history") as mock_hist:
        mock_upd.return_value = {"id": 777, "link": "https://x/?p=777", "title": "新标题"}
        _main()

    rec = mock_hist.call_args.args[0]
    assert rec["action"] == "update"
    assert rec["post_id"] == 777
    assert rec["title"] == "新标题"
    assert rec["md_file"] == str(md)
    assert rec["author_id"] == "bot"


def test_delete_success_records_history(cli_env, monkeypatch):
    """delete 成功（delete_post 返回 True）→ 写入一条 delete 历史记录，链接按 ID 构造"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "123", "-y"])
    with patch("wp_publisher.delete_post", return_value=True) as mock_del, \
            patch("wp_publisher.add_history") as mock_hist:
        _main()
    mock_del.assert_called_once_with(123)
    rec = mock_hist.call_args.args[0]
    assert rec["action"] == "delete"
    assert rec["post_id"] == 123
    assert rec["author_id"] == "bot"
    assert rec["link"] == "https://limitless.net.cn/?p=123"


def test_delete_failure_no_history(cli_env, monkeypatch):
    """delete 失败（delete_post 返回 False）→ 不写历史记录"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "123", "-y"])
    with patch("wp_publisher.delete_post", return_value=False) as mock_del, \
            patch("wp_publisher.add_history") as mock_hist:
        _main()
    mock_del.assert_called_once()
    mock_hist.assert_not_called()


# ==================== 警告/错误着色 ====================
def test_error_output_red_when_color_enabled(cli_env, monkeypatch, capsys):
    """错误提示在终端下用红色 ANSI 着色"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "abc"])
    monkeypatch.setattr(log_style, "color_enabled", lambda: True)
    with pytest.raises(SystemExit):
        _main()
    out = capsys.readouterr().out
    assert f"{log_style.ANSI_ERROR}❌ 无效的文章 ID: abc{log_style.ANSI_RESET}" in out


def test_lint_warning_amber_when_color_enabled(cli_env, tmp_path, monkeypatch, capsys):
    """lint 警告在终端下用琥珀色 ANSI 着色（test 命令）"""
    md = tmp_path / "warn.md"
    # 两个引用块之间用普通空行分隔 → lint 报 warning（规范化不会处理引用块）
    md.write_text("> 引用一\n\n> 引用二\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "test", str(md)])
    monkeypatch.setattr(log_style, "color_enabled", lambda: True)
    _main()
    out = capsys.readouterr().out
    assert "[WARNING]" in out
    assert log_style.ANSI_WARNING in out


def test_error_output_plain_without_tty(cli_env, monkeypatch, capsys):
    """输出被重定向（非终端）时不输出 ANSI 控制符"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "delete", "abc"])
    with pytest.raises(SystemExit):
        _main()
    out = capsys.readouterr().out
    assert "❌ 无效的文章 ID: abc" in out
    assert "\033[" not in out


# ==================== 启动版本检查 ====================
def test_main_checks_version_on_startup(cli_env, tmp_path, monkeypatch):
    """每次启动都会执行版本检查（命令分发之前）"""
    md = tmp_path / "a.md"
    md.write_text("# 内容", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "test", str(md)])
    with patch("wp_publisher.check_version") as mock_check:
        _main()
    mock_check.assert_called_once_with()


def test_main_checks_version_even_for_help(fake_config_dir, monkeypatch):
    """--help 启动路径同样执行版本检查"""
    monkeypatch.setattr(sys, "argv", ["wp_publisher.py", "--help"])
    with patch("wp_publisher.check_version") as mock_check, pytest.raises(SystemExit):
        _main()
    mock_check.assert_called_once_with()