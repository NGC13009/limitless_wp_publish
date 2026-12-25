# coding = utf-8
"""
Worker 后台任务单元测试。

所有网络调用与发布接口均被 mock，不会真正访问站点或发布文章。
直接调用 worker._xxx() 方法（不启动 QThread），同步验证业务逻辑
与信号发射。
"""
from unittest.mock import patch, MagicMock
import pytest

from wp_publisher_GUI import Worker


# ==================== 信号收集器 ====================
class SignalCollector:
    """收集 Qt 信号以便断言"""

    def __init__(self):
        self.logs = []
        self.finished = []
        self.progress = []
        self.categories = []

    def on_log(self, msg):
        self.logs.append(str(msg))

    def on_finished(self, ok, msg):
        self.finished.append((ok, msg))

    def on_progress(self, cur, total):
        self.progress.append((cur, total))

    def on_categories(self, cats):
        self.categories.append(cats)


def make_worker(task_type, params):
    """构造 Worker 并连接信号收集器"""
    w = Worker(task_type, params)
    col = SignalCollector()
    w.signals.log.connect(col.on_log)
    w.signals.finished.connect(col.on_finished)
    w.signals.progress.connect(col.on_progress)
    w.signals.categories_ready.connect(col.on_categories)
    return w, col


# ==================== 单篇发布 ====================
def test_publish_success(tmp_path):
    """正常发布：返回 data dict → finished(True)"""
    md_file = tmp_path / "test.md"
    md_file.write_text("# Hello", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 123, "link": "https://example.com/?p=123"}
        w, col = make_worker("publish", {
            "title": "测试标题",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
            "categories": None,
        })
        w._publish()

    assert len(col.finished) == 1
    ok, msg = col.finished[0]
    assert ok is True
    assert "example.com" in msg
    mock_pub.assert_called_once()
    # 验证参数传递
    args, kwargs = mock_pub.call_args
    assert args[0] == "测试标题"
    assert kwargs["status"] == "publish"
    assert kwargs["gutenberg"] is True


def test_publish_file_not_found():
    """文件不存在 → finished(False) 含"读取文件失败" """
    with patch("wp_publisher_GUI.publish_article"):
        w, col = make_worker("publish", {
            "title": "T",
            "file": "/nonexistent/path.md",
            "status": "publish",
            "gutenberg": True,
            "categories": None,
        })
        w._publish()

    ok, msg = col.finished[0]
    assert ok is False
    assert "读取文件失败" in msg


def test_publish_failure(tmp_path):
    """publish_article 返回 None → finished(False)"""
    md_file = tmp_path / "t.md"
    md_file.write_text("content", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = None
        w, col = make_worker("publish", {
            "title": "T",
            "file": str(md_file),
            "status": "draft",
            "gutenberg": False,
            "categories": [5],
        })
        w._publish()

    ok, msg = col.finished[0]
    assert ok is False
    assert "发布失败" in msg
    # 验证 categories 与 gutenberg 参数透传
    _, kwargs = mock_pub.call_args
    assert kwargs["categories"] == [5]
    assert kwargs["gutenberg"] is False


def test_publish_exception_caught_by_run(tmp_path):
    """publish_article 抛异常 → run() 顶层 try/except 捕获 → finished(False)"""
    md_file = tmp_path / "t.md"
    md_file.write_text("x", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article", side_effect=Exception("Network error")):
        w, col = make_worker("publish", {
            "title": "T",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
            "categories": None,
        })
        w.run()  # 调 run() 而非 _publish() 触发顶层异常处理

    ok, msg = col.finished[0]
    assert ok is False
    assert "异常" in msg


def test_publish_empty_title_uses_md_h1(tmp_path):
    """标题留空 → 用 Markdown 开头一级标题作标题，并开启截断开关"""
    md_file = tmp_path / "t.md"
    md_file.write_text("# 内部标题\n\n正文内容。", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub, \
            patch("wp_publisher_GUI.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 9, "link": "x"}
        w, col = make_worker("publish", {
            "title": "",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
            "categories": None,
        })
        w._publish()

    assert mock_pub.call_args.args[0] == "内部标题"
    assert mock_pub.call_args.kwargs["strip_h1"] is True
    mock_save.assert_called_once_with(9, str(md_file), "内部标题")
    assert any("自动使用: 内部标题" in m for m in col.logs)


def test_publish_empty_title_no_h1_uses_filename(tmp_path):
    """标题留空且无一级标题 → 用文件名（去后缀）作标题"""
    md_file = tmp_path / "我的文章.md"
    md_file.write_text("正文。", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub, \
            patch("wp_publisher_GUI.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 10, "link": "x"}
        w, col = make_worker("publish", {
            "title": "",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
        })
        w._publish()

    assert mock_pub.call_args.args[0] == "我的文章"
    assert mock_pub.call_args.kwargs["strip_h1"] is True
    mock_save.assert_called_once_with(10, str(md_file), "我的文章")


def test_publish_passes_strip_h1_flag(tmp_path):
    """发布时把勾选框状态（strip_h1）传给 publish_article"""
    md_file = tmp_path / "t.md"
    md_file.write_text("# 标题\n\n正文", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub, \
            patch("wp_publisher_GUI.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("publish", {
            "title": "T",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
            "strip_h1": False,  # 用户取消勾选 → 保留正文标题
        })
        w._publish()

    assert mock_pub.call_args.kwargs["strip_h1"] is False
    assert mock_pub.call_args.args[1] == "# 标题\n\n正文"  # 未截断


# ==================== 批量发布 ====================
def test_batch_publish_all_success(tmp_path):
    """3 个文件全部成功，progress 信号 1/3 → 3/3，finished 含 3/3"""
    files = []
    for i in range(3):
        f = tmp_path / f"article{i}.md"
        f.write_text(f"# Article {i}", encoding="utf-8")
        files.append(str(f))

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 1, "link": "https://x.com"}
        w, col = make_worker("batch_publish", {
            "files": files,
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": True,
            "custom_title": None,
        })
        w._batch_publish()

    assert mock_pub.call_count == 3
    assert len(col.progress) == 3
    assert col.progress[0] == (1, 3)
    assert col.progress[2] == (3, 3)
    ok, msg = col.finished[0]
    assert ok is True
    assert "3/3" in msg


def test_batch_publish_partial_failure(tmp_path):
    """1 成功 1 失败 → finished 仍 True（批量完成），摘要含 1/2"""
    files = []
    for i in range(2):
        f = tmp_path / f"a{i}.md"
        f.write_text("x", encoding="utf-8")
        files.append(str(f))

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.side_effect = [{"id": 1, "link": "x"}, None]
        w, col = make_worker("batch_publish", {
            "files": files,
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": True,
            "custom_title": None,
        })
        w._batch_publish()

    ok, msg = col.finished[0]
    assert ok is True
    assert "1/2" in msg


def test_batch_publish_filename_as_title(tmp_path):
    """use_filename_as_title=True → 标题为文件名（去扩展名）"""
    f = tmp_path / "我的文章.md"
    f.write_text("x", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("batch_publish", {
            "files": [str(f)],
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": True,
            "custom_title": None,
        })
        w._batch_publish()

    args, _ = mock_pub.call_args
    assert args[0] == "我的文章"


def test_batch_publish_custom_prefix_title(tmp_path):
    """custom_title 模式 → 标题为 "前缀 (序号)" """
    f = tmp_path / "test.md"
    f.write_text("x", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("batch_publish", {
            "files": [str(f)],
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": False,
            "custom_title": "系列文章",
        })
        w._batch_publish()

    args, _ = mock_pub.call_args
    assert args[0] == "系列文章 (1)"


def test_batch_publish_md_title_strategy(tmp_path):
    """标题策略=Markdown 内部标题：取各文件开头 H1，无 H1 回退文件名"""
    with_h1 = tmp_path / "with.md"
    with_h1.write_text("# 文档标题\n\n正文", encoding="utf-8")
    no_h1 = tmp_path / "无标题.md"
    no_h1.write_text("正文", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("batch_publish", {
            "files": [str(with_h1), str(no_h1)],
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": False,
            "use_md_title": True,
            "custom_title": None,
        })
        w._batch_publish()

    titles = [c.args[0] for c in mock_pub.call_args_list]
    assert titles == ["文档标题", "无标题"]


def test_batch_publish_passes_strip_h1_flag(tmp_path):
    """批量发布把勾选框状态（strip_h1）传给 publish_article"""
    f = tmp_path / "t.md"
    f.write_text("# 标题\n\n正文", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("batch_publish", {
            "files": [str(f)],
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": True,
            "custom_title": None,
            "strip_h1": False,
        })
        w._batch_publish()

    assert mock_pub.call_args.kwargs["strip_h1"] is False
    assert mock_pub.call_args.args[1] == "# 标题\n\n正文"


def test_batch_publish_file_read_failure_continues(tmp_path):
    """某个文件读取失败应跳过，不影响其他文件"""
    good = tmp_path / "good.md"
    good.write_text("ok", encoding="utf-8")
    bad = "/nonexistent/bad.md"

    with patch("wp_publisher_GUI.publish_article") as mock_pub:
        mock_pub.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("batch_publish", {
            "files": [bad, str(good)],
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": True,
            "custom_title": None,
        })
        w._batch_publish()

    # 仅成功发布 1 个（good）
    assert mock_pub.call_count == 1
    ok, msg = col.finished[0]
    assert "1/2" in msg


# ==================== 更新文章 ====================
def test_update_success(tmp_path):
    md_file = tmp_path / "t.md"
    md_file.write_text("updated", encoding="utf-8")

    with patch("wp_publisher_GUI.update_article") as mock_upd:
        mock_upd.return_value = {"id": 456, "link": "https://x.com/?p=456"}
        w, col = make_worker("update", {
            "post_id": 456,
            "file": str(md_file),
            "title": None,
            "gutenberg": True,
        })
        w._update()

    ok, msg = col.finished[0]
    assert ok is True
    assert "更新成功" in msg
    _, kwargs = mock_upd.call_args
    assert kwargs["title"] is None


def test_update_with_new_title(tmp_path):
    md_file = tmp_path / "t.md"
    md_file.write_text("x", encoding="utf-8")

    with patch("wp_publisher_GUI.update_article") as mock_upd:
        mock_upd.return_value = {"id": 1, "link": "x"}
        w, col = make_worker("update", {
            "post_id": 10,
            "file": str(md_file),
            "title": "新标题",
            "gutenberg": False,
        })
        w._update()

    _, kwargs = mock_upd.call_args
    assert kwargs["title"] == "新标题"
    assert kwargs["gutenberg"] is False


def test_update_file_not_found():
    with patch("wp_publisher_GUI.update_article"):
        w, col = make_worker("update", {
            "post_id": 100,
            "file": "/nope.md",
            "title": None,
            "gutenberg": True,
        })
        w._update()

    ok, msg = col.finished[0]
    assert ok is False
    assert "读取文件失败" in msg


def test_update_failure(tmp_path):
    md_file = tmp_path / "t.md"
    md_file.write_text("x", encoding="utf-8")

    with patch("wp_publisher_GUI.update_article", return_value=None):
        w, col = make_worker("update", {
            "post_id": 1,
            "file": str(md_file),
            "title": None,
            "gutenberg": True,
        })
        w._update()

    ok, _ = col.finished[0]
    assert ok is False


def test_update_passes_strip_h1_flag(tmp_path):
    """更新时把勾选框状态（strip_h1）传给 update_article"""
    md_file = tmp_path / "t.md"
    md_file.write_text("# 标题\n\n正文", encoding="utf-8")

    with patch("wp_publisher_GUI.update_article") as mock_upd:
        mock_upd.return_value = {"id": 456, "link": "x"}
        w, col = make_worker("update", {
            "post_id": 456,
            "file": str(md_file),
            "title": None,
            "gutenberg": True,
            "strip_h1": False,
        })
        w._update()

    assert mock_upd.call_args.kwargs["strip_h1"] is False
    assert mock_upd.call_args.args[1] == "# 标题\n\n正文"


# ==================== 删除文章（支持批量） ====================
def test_delete_single_success():
    """单个 ID 删除成功 → finished(True)"""
    with patch("wp_publisher_GUI.delete_post") as mock_del:
        def fake(post_id, force=True):
            print(f"✅ 已删除文章 ID: {post_id}")
        mock_del.side_effect = fake
        w, col = make_worker("delete", {"post_ids": [123]})
        w._delete()

    ok, msg = col.finished[0]
    assert ok is True
    assert "1/1" in msg
    assert mock_del.call_count == 1


def test_delete_single_failure():
    """单个 ID 删除失败 → finished(False)"""
    with patch("wp_publisher_GUI.delete_post") as mock_del:
        def fake(post_id, force=True):
            print(f"❌ 删除失败: 404")
        mock_del.side_effect = fake
        w, col = make_worker("delete", {"post_ids": [999]})
        w._delete()

    ok, msg = col.finished[0]
    assert ok is False
    assert "0/1" in msg


def test_delete_exception_caught():
    """delete_post 抛异常 → 单个 ID 跳过，finished(False)"""
    with patch("wp_publisher_GUI.delete_post", side_effect=Exception("boom")):
        w, col = make_worker("delete", {"post_ids": [1]})
        w._delete()

    ok, msg = col.finished[0]
    assert ok is False
    assert "0/1" in msg


def test_delete_batch_all_success():
    """批量删除 3 个全部成功 → progress 1/3→3/3，finished 含 3/3"""
    with patch("wp_publisher_GUI.delete_post") as mock_del:
        def fake(post_id, force=True):
            print(f"✅ 已删除文章 ID: {post_id}")
        mock_del.side_effect = fake
        w, col = make_worker("delete", {"post_ids": [10, 20, 30]})
        w._delete()

    assert mock_del.call_count == 3
    assert len(col.progress) == 3
    assert col.progress[0] == (1, 3)
    assert col.progress[2] == (3, 3)
    ok, msg = col.finished[0]
    assert ok is True
    assert "3/3" in msg


def test_delete_batch_partial_failure():
    """批量 1 成功 1 失败 → finished True（部分成功），含 1/2"""
    calls = [0]

    def fake(post_id, force=True):
        calls[0] += 1
        if calls[0] == 1:
            print(f"✅ 已删除文章 ID: {post_id}")
        else:
            print(f"❌ 删除失败: 403")

    with patch("wp_publisher_GUI.delete_post", side_effect=fake):
        w, col = make_worker("delete", {"post_ids": [100, 200]})
        w._delete()

    ok, msg = col.finished[0]
    assert ok is True  # 部分成功 → True
    assert "1/2" in msg
    assert "部分删除成功" in msg


def test_delete_batch_exception_in_middle():
    """批量删除中间某个抛异常 → 跳过继续，finished 含部分结果"""
    def fake(post_id, force=True):
        if post_id == 20:
            raise Exception("network error")
        print(f"✅ 已删除文章 ID: {post_id}")

    with patch("wp_publisher_GUI.delete_post", side_effect=fake):
        w, col = make_worker("delete", {"post_ids": [10, 20, 30]})
        w._delete()

    ok, msg = col.finished[0]
    assert ok is True
    assert "2/3" in msg
    # 异常被记录到日志
    assert any("network error" in m for m in col.logs)


def test_delete_batch_all_fail():
    """批量全部失败 → finished(False) 含 0/N"""
    with patch("wp_publisher_GUI.delete_post") as mock_del:
        mock_del.side_effect = lambda pid, force=True: print(f"❌ 删除失败: {pid}")
        w, col = make_worker("delete", {"post_ids": [1, 2]})
        w._delete()

    ok, msg = col.finished[0]
    assert ok is False
    assert "0/2" in msg


def test_delete_batch_passes_correct_ids():
    """验证批量删除时每个 ID 都正确传给 delete_post"""
    received = []

    def fake(post_id, force=True):
        received.append(post_id)
        print(f"✅ 已删除文章 ID: {post_id}")

    with patch("wp_publisher_GUI.delete_post", side_effect=fake):
        w, col = make_worker("delete", {"post_ids": [111, 222, 333]})
        w._delete()

    assert received == [111, 222, 333]


# ==================== 分类列表 ====================
def test_list_categories_success():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = [
        {"id": 1, "name": "未分类", "count": 10},
        {"id": 5, "name": "破事水", "count": 42},
    ]

    with patch("wp_publisher_GUI.requests.get", return_value=mock_resp), \
            patch("wp_publisher_GUI.get_auth", return_value=("1", "x")):
        w, col = make_worker("list_categories", {})
        w._list_categories()

    assert len(col.categories) == 1
    cats = col.categories[0]
    assert len(cats) == 2
    assert cats[0]["name"] == "未分类"
    assert cats[1]["id"] == 5
    ok, msg = col.finished[0]
    assert ok is True
    assert "2" in msg


def test_list_categories_http_error():
    mock_resp = MagicMock()
    mock_resp.status_code = 401
    mock_resp.text = "Unauthorized"

    with patch("wp_publisher_GUI.requests.get", return_value=mock_resp), \
            patch("wp_publisher_GUI.get_auth", return_value=("1", "x")):
        w, col = make_worker("list_categories", {})
        w._list_categories()

    ok, msg = col.finished[0]
    assert ok is False
    assert "401" in msg


def test_list_categories_network_error():
    with patch("wp_publisher_GUI.requests.get", side_effect=Exception("Connection refused")), \
            patch("wp_publisher_GUI.get_auth", return_value=("1", "x")):
        w, col = make_worker("list_categories", {})
        w._list_categories()

    ok, msg = col.finished[0]
    assert ok is False
    assert "Connection refused" in msg


# ==================== 通用机制 ====================
def test_capture_redirects_stdout():
    """_capture 应捕获被调函数的 print 输出并转发到 log 信号"""
    w, col = make_worker("publish", {})

    def func_with_print():
        print("hello from func")
        return "result"

    result = w._capture(func_with_print)
    assert result == "result"
    assert any("hello from func" in m for m in col.logs)


def test_unknown_task():
    """未知 task_type → run() 走 else 分支 emit finished(False)"""
    w, col = make_worker("nonexistent_task", {})
    w.run()
    ok, msg = col.finished[0]
    assert ok is False
    assert "未知任务" in msg


# ==================== last_publish 记录 ====================
def test_publish_success_writes_last_publish(tmp_path):
    """发布成功后把文章 ID、文件路径、标题写入 last_publish"""
    md_file = tmp_path / "test.md"
    md_file.write_text("# Hello", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub, \
            patch("wp_publisher_GUI.save_last_publish") as mock_save:
        mock_pub.return_value = {"id": 123, "link": "https://x/?p=123"}
        w, col = make_worker("publish", {
            "title": "测试标题",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
        })
        w._publish()

    mock_save.assert_called_once_with(123, str(md_file), "测试标题")
    assert col.finished[0] == (True, "✅ 发布成功: https://x/?p=123")


def test_publish_failure_does_not_write_last_publish(tmp_path):
    """发布失败 → 不写入 last_publish"""
    md_file = tmp_path / "test.md"
    md_file.write_text("# Hello", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article", return_value=None), \
            patch("wp_publisher_GUI.save_last_publish") as mock_save:
        w, col = make_worker("publish", {
            "title": "测试标题",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
        })
        w._publish()

    mock_save.assert_not_called()
    assert col.finished[0][0] is False


def test_update_success_writes_last_publish(tmp_path):
    """更新成功后写入 last_publish（标题取服务端返回值）"""
    md_file = tmp_path / "test.md"
    md_file.write_text("updated", encoding="utf-8")

    with patch("wp_publisher_GUI.update_article") as mock_upd, \
            patch("wp_publisher_GUI.save_last_publish") as mock_save:
        mock_upd.return_value = {"id": 456, "link": "https://x/?p=456", "title": "新标题"}
        w, col = make_worker("update", {
            "post_id": 456,
            "file": str(md_file),
            "gutenberg": True,
        })
        w._update()

    mock_save.assert_called_once_with(456, str(md_file), "新标题")
    assert col.finished[0] == (True, "✅ 更新成功: https://x/?p=456")


# ==================== 历史操作记录 ====================
def test_publish_success_writes_history(tmp_path):
    """发布成功 → 写一条 publish 历史记录（含标题/ID/作者/路径/链接）"""
    md_file = tmp_path / "test.md"
    md_file.write_text("# Hello", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article") as mock_pub, \
            patch("wp_publisher_GUI.add_history") as mock_hist:
        mock_pub.return_value = {"id": 123, "link": "https://x/?p=123"}
        w, col = make_worker("publish", {
            "title": "测试标题",
            "file": str(md_file),
            "status": "publish",
            "gutenberg": True,
            "author_id": "bot",
        })
        w._publish()

    rec = mock_hist.call_args.args[0]
    assert rec["action"] == "publish"
    assert rec["title"] == "测试标题"
    assert rec["post_id"] == 123
    assert rec["author_id"] == "bot"
    assert rec["md_file"] == str(md_file)
    assert rec["link"] == "https://x/?p=123"


def test_publish_failure_no_history(tmp_path):
    """发布失败 → 不写历史记录"""
    md_file = tmp_path / "t.md"
    md_file.write_text("x", encoding="utf-8")

    with patch("wp_publisher_GUI.publish_article", return_value=None), \
            patch("wp_publisher_GUI.add_history") as mock_hist:
        w, col = make_worker("publish", {
            "title": "T", "file": str(md_file), "status": "publish", "gutenberg": True,
        })
        w._publish()

    mock_hist.assert_not_called()


def test_batch_publish_writes_history_per_file(tmp_path):
    """批量发布：每个成功文件写一条历史记录"""
    files = []
    for i in range(3):
        f = tmp_path / f"a{i}.md"
        f.write_text(f"# Article {i}", encoding="utf-8")
        files.append(str(f))

    with patch("wp_publisher_GUI.publish_article") as mock_pub, \
            patch("wp_publisher_GUI.add_history") as mock_hist:
        mock_pub.return_value = {"id": 1, "link": "https://x.com"}
        w, col = make_worker("batch_publish", {
            "files": files,
            "status": "publish",
            "gutenberg": True,
            "categories": None,
            "use_filename_as_title": True,
            "custom_title": None,
            "author_id": "bot",
        })
        w._batch_publish()

    assert mock_hist.call_count == 3
    assert all(c.args[0]["action"] == "publish" for c in mock_hist.call_args_list)


def test_update_success_writes_history(tmp_path):
    """更新成功 → 写一条 update 历史记录（标题取服务端返回值）"""
    md_file = tmp_path / "t.md"
    md_file.write_text("updated", encoding="utf-8")

    with patch("wp_publisher_GUI.update_article") as mock_upd, \
            patch("wp_publisher_GUI.add_history") as mock_hist:
        mock_upd.return_value = {"id": 456, "link": "https://x/?p=456", "title": "新标题"}
        w, col = make_worker("update", {
            "post_id": 456,
            "file": str(md_file),
            "title": None,
            "gutenberg": True,
            "author_id": "bot",
        })
        w._update()

    rec = mock_hist.call_args.args[0]
    assert rec["action"] == "update"
    assert rec["post_id"] == 456
    assert rec["title"] == "新标题"
    assert rec["md_file"] == str(md_file)
    assert rec["author_id"] == "bot"
    assert rec["link"] == "https://x/?p=456"


def test_delete_success_writes_history():
    """删除成功 → 写一条 delete 历史记录（链接按 ID 构造）"""
    with patch("wp_publisher_GUI.delete_post") as mock_del, \
            patch("wp_publisher_GUI.add_history") as mock_hist:
        mock_del.side_effect = lambda pid, force=True: print(f"✅ 已删除文章 ID: {pid}")
        w, col = make_worker("delete", {"post_ids": [123], "author_id": "bot"})
        w._delete()

    rec = mock_hist.call_args.args[0]
    assert rec["action"] == "delete"
    assert rec["post_id"] == 123
    assert rec["author_id"] == "bot"
    assert rec["link"] == "https://limitless.net.cn/?p=123"


def test_delete_failure_no_history():
    """删除失败 → 不写历史记录"""
    with patch("wp_publisher_GUI.delete_post") as mock_del, \
            patch("wp_publisher_GUI.add_history") as mock_hist:
        mock_del.side_effect = lambda pid, force=True: print(f"❌ 删除失败: 404")
        w, col = make_worker("delete", {"post_ids": [999]})
        w._delete()

    mock_hist.assert_not_called()


# ==================== 版本检查 ====================
def test_check_update_worker_logs_and_finishes():
    """版本检查任务：结果逐行转发到日志信号（colored=False），完成后 finished"""
    with patch("wp_publisher_GUI.check_version") as mock_check:
        w, col = make_worker("check_update", {})
        w._check_update()

    mock_check.assert_called_once()
    args, kwargs = mock_check.call_args
    assert args[0] == w.log  # 日志回调 = Worker.log
    assert kwargs["colored"] is False  # GUI 不使用 ANSI 色码
    assert col.finished == [(True, "版本检查完成")]
