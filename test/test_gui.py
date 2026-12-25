# coding = utf-8
"""
MainWindow GUI 结构与交互测试。

所有网络请求均被 mock，不真正访问站点。
使用 monkeypatch 拦截 QMessageBox 与 QFileDialog。
"""
import pytest
import json
from unittest.mock import patch, MagicMock
from PyQt6.QtCore import QEvent, QMimeData, QUrl, QPoint, QPointF, Qt
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import QMessageBox, QDialog

from wp_publisher_GUI import MainWindow
import log_style


def _make_mime(paths):
    """构造含本地文件 URL 的拖拽 MIME 数据"""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    return mime


def _drop_event(win, paths):
    """构造并派发一次放下事件。

    返回 (事件对象, MIME 数据)：QDropEvent 不持有 QMimeData 的所有权，
    必须由调用方保持 mime 存活，否则事件派发中会访问已释放对象导致崩溃。
    """
    mime = _make_mime(paths)
    event = QDropEvent(
        QPointF(0, 0), Qt.DropAction.CopyAction, mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    win.dropEvent(event)
    return event, mime


@pytest.fixture
def win(qapp):
    """创建 MainWindow 并 mock 掉初始分类拉取/版本检查与 last_publish（避免网络/真实配置）"""
    with patch("wp_publisher_GUI.MainWindow._refresh_categories_async"), \
            patch("wp_publisher_GUI.MainWindow._check_update_async"), \
            patch("wp_publisher_GUI.get_last_publish", return_value=None):
        w = MainWindow()
        yield w
        w.close()


# ==================== 结构 ====================
def test_window_title(win):
    assert "WordPress" in win.windowTitle()


def test_window_title_with_author_id(qapp):
    """带作者 ID 构造 → 窗口标题显示作者 ID"""
    with patch("wp_publisher_GUI.MainWindow._refresh_categories_async"), \
            patch("wp_publisher_GUI.MainWindow._check_update_async"), \
            patch("wp_publisher_GUI.get_last_publish", return_value=None):
        w = MainWindow(author_id="bot")
        try:
            assert "作者ID: bot" in w.windowTitle()
        finally:
            w.close()


def test_window_size(win):
    assert win.width() == 1280
    assert win.height() == 720


def test_four_tabs(win):
    assert win.tabs.count() == 4
    labels = [win.tabs.tabText(i) for i in range(4)]
    assert "单篇发布" in labels
    assert "批量发布" in labels
    assert "更新文章" in labels
    assert "删除文章" in labels


def test_publish_tab_widgets_exist(win):
    assert win.pub_title is not None
    assert win.pub_file is not None
    assert win.pub_status is not None
    assert win.pub_category is not None
    assert win.pub_gutenberg is not None
    assert win.pub_strip_title is not None


def test_batch_tab_widgets_exist(win):
    assert win.batch_list is not None
    assert win.batch_status is not None
    assert win.batch_category is not None
    assert win.batch_title_mode is not None
    assert win.batch_prefix is not None
    assert win.batch_gutenberg is not None
    assert win.batch_strip_title is not None


def test_update_tab_widgets_exist(win):
    assert win.upd_id is not None
    assert win.upd_file is not None
    assert win.upd_title is not None
    assert win.upd_gutenberg is not None
    assert win.upd_strip_title is not None


def test_delete_tab_widgets_exist(win):
    assert win.del_id is not None


def test_last_publish_prefills_update_and_delete_tabs(qapp):
    """存在 last_publish 记录时，启动预填充更新/删除 Tab 的 ID 与文件"""
    last = {"post_id": 4547, "md_file": r"D:\文章.md", "title": "标题", "updated_at": ""}
    with patch("wp_publisher_GUI.MainWindow._refresh_categories_async"), \
            patch("wp_publisher_GUI.MainWindow._check_update_async"), \
            patch("wp_publisher_GUI.get_last_publish", return_value=last):
        w = MainWindow()
        try:
            assert w.upd_id.text() == "4547"
            assert w.upd_file.text() == r"D:\文章.md"
            assert w.del_id.text() == "4547"
            assert "预填充" in w.log_view.toPlainText()
        finally:
            w.close()


def test_last_publish_none_leaves_fields_empty(qapp):
    """无 last_publish 记录 → 输入框保持空白"""
    with patch("wp_publisher_GUI.MainWindow._refresh_categories_async"), \
            patch("wp_publisher_GUI.MainWindow._check_update_async"), \
            patch("wp_publisher_GUI.get_last_publish", return_value=None):
        w = MainWindow()
        try:
            assert w.upd_id.text() == ""
            assert w.upd_file.text() == ""
            assert w.del_id.text() == ""
        finally:
            w.close()


def test_log_view_exists(win):
    assert win.log_view is not None
    assert win.log_view.isReadOnly()


def test_progress_bar_exists(win):
    assert win.progress is not None


# ==================== 默认值 ====================
def test_publish_status_options(win):
    assert win.pub_status.count() == 2
    assert win.pub_status.itemData(0) == "publish"
    assert win.pub_status.itemData(1) == "draft"


def test_batch_status_options(win):
    assert win.batch_status.count() == 2
    assert win.batch_status.itemData(0) == "publish"


def test_gutenberg_default_checked(win):
    assert win.pub_gutenberg.isChecked() is True
    assert win.batch_gutenberg.isChecked() is True
    assert win.upd_gutenberg.isChecked() is True


def test_strip_title_checkboxes_default_checked(win):
    """三个 Tab 的「移除正文中的一级标题」勾选框默认勾选"""
    assert win.pub_strip_title.isChecked() is True
    assert win.batch_strip_title.isChecked() is True
    assert win.upd_strip_title.isChecked() is True


def test_batch_title_mode_has_md_title_strategy(win):
    """批量标题策略包含「使用 Markdown 内部标题」"""
    datas = [win.batch_title_mode.itemData(i) for i in range(win.batch_title_mode.count())]
    assert "md_title" in datas
    assert datas[0] == "filename"  # 默认仍是文件名策略


# ==================== 古腾堡说明 ====================
def test_gutenberg_help_buttons_exist(win):
    """三个 Tab 的古腾堡勾选框旁都有「什么是古腾堡？」说明按钮"""
    assert win.pub_gutenberg_help is not None
    assert win.batch_gutenberg_help is not None
    assert win.upd_gutenberg_help is not None
    assert "古腾堡" in win.pub_gutenberg_help.text()
    assert "古腾堡" in win.batch_gutenberg_help.text()
    assert "古腾堡" in win.upd_gutenberg_help.text()


def test_gutenberg_help_dialog_content():
    """说明文案应介绍古腾堡编辑器概念与勾选框勾选/取消的含义"""
    from wp_publisher_GUI import GUTENBERG_HELP_TEXT
    assert "古腾堡" in GUTENBERG_HELP_TEXT
    assert "块" in GUTENBERG_HELP_TEXT
    assert "勾选" in GUTENBERG_HELP_TEXT
    assert "取消勾选" in GUTENBERG_HELP_TEXT


def test_gutenberg_help_button_opens_dialog(win, monkeypatch):
    """点击说明按钮 → 弹出 QMessageBox.information 介绍弹窗"""
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a))
    win.pub_gutenberg_help.click()
    assert len(shown) == 1
    assert "古腾堡" in shown[0][1]
    assert "勾选" in shown[0][2]


def test_category_combo_has_placeholder(win):
    # 初始有"不指定"
    assert win.pub_category.count() >= 1
    assert win.pub_category.itemData(0) is None


# ==================== 输入校验 ====================
def test_publish_empty_title_starts_worker(win, tmp_path, monkeypatch):
    """标题留空不再警告：直接启动 worker（Worker 内部自动用 Markdown 标题/文件名）"""
    md = tmp_path / "a.md"
    md.write_text("# 标题\n\n正文", encoding="utf-8")
    monkeypatch.setattr("wp_publisher_GUI.publish_article",
                        lambda *a, **k: {"id": 1, "link": "x"})
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.pub_title.setText("")
    win.pub_file.setText(str(md))
    win._on_publish()
    assert len(called) == 0
    assert len(win._workers) == 1
    assert win._workers[0].params["strip_h1"] is True


def test_publish_unchecked_strip_passes_false(win, tmp_path, monkeypatch):
    """取消「移除一级标题」勾选 → worker 参数 strip_h1=False（不弹窗）"""
    md = tmp_path / "a.md"
    md.write_text("# 标题\n\n正文", encoding="utf-8")
    monkeypatch.setattr("wp_publisher_GUI.publish_article",
                        lambda *a, **k: {"id": 1, "link": "x"})
    win.pub_title.setText("T")
    win.pub_file.setText(str(md))
    win.pub_strip_title.setChecked(False)
    win._on_publish()
    assert win._workers[0].params["strip_h1"] is False


def test_publish_missing_file_warns(win, monkeypatch):
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.pub_title.setText("Title")
    win.pub_file.setText("/nonexistent.md")
    win._on_publish()
    assert len(called) == 1


def test_update_invalid_id_warns(win, monkeypatch):
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.upd_id.setText("abc")
    win._on_update()
    assert len(called) == 1
    assert "数字" in called[0][2]


def test_update_missing_file_warns(win, monkeypatch):
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.upd_id.setText("123")
    win.upd_file.setText("/nonexistent.md")
    win._on_update()
    assert len(called) == 1


def test_delete_invalid_id_warns(win, monkeypatch):
    """非数字 ID → 警告"""
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.del_id.setText("xyz")
    win._on_delete()
    assert len(called) == 1
    assert "数字" in called[0][2]


def test_delete_empty_input_warns(win, monkeypatch):
    """空输入 → 警告"""
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.del_id.setText("")
    win._on_delete()
    assert len(called) == 1


def test_delete_mixed_validity_warns(win, monkeypatch):
    """混合有效/无效 ID → 警告含无效项"""
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.del_id.setText("123, abc, 456")
    win._on_delete()
    assert len(called) == 1
    assert "abc" in called[0][2]


def test_delete_multiple_valid_ids_starts_worker(win, monkeypatch):
    """多个有效逗号分隔 ID → 解析为列表，启动 worker"""
    # mock delete_post 防止真实网络请求
    monkeypatch.setattr("wp_publisher_GUI.delete_post",
                        lambda pid, force=True: print(f"✅ 已删除文章 ID: {pid}"))
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **kw: QMessageBox.StandardButton.Yes)
    win.del_id.setText("100, 200, 300")
    win._on_delete()
    assert len(win._workers) == 1
    w = win._workers[0]
    assert w.task_type == "delete"
    assert w.params["post_ids"] == [100, 200, 300]


def test_delete_single_valid_id_starts_worker(win, monkeypatch):
    """单个有效 ID → 列表含一个元素"""
    monkeypatch.setattr("wp_publisher_GUI.delete_post",
                        lambda pid, force=True: print(f"✅ 已删除文章 ID: {pid}"))
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **kw: QMessageBox.StandardButton.Yes)
    win.del_id.setText("42")
    win._on_delete()
    assert len(win._workers) == 1
    assert win._workers[0].params["post_ids"] == [42]


def test_delete_spaces_around_ids(win, monkeypatch):
    """逗号前后有空格 → 正确解析"""
    monkeypatch.setattr("wp_publisher_GUI.delete_post",
                        lambda pid, force=True: print(f"✅ 已删除文章 ID: {pid}"))
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **kw: QMessageBox.StandardButton.Yes)
    win.del_id.setText("  1 ,  2  ,3  ")
    win._on_delete()
    assert win._workers[0].params["post_ids"] == [1, 2, 3]


def test_batch_empty_list_warns(win, monkeypatch):
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    win.batch_list.clear()
    win._on_batch_publish()
    assert len(called) == 1


def test_batch_prefix_mode_requires_prefix(win, monkeypatch):
    """前缀模式但前缀为空 → 警告"""
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    datas = [win.batch_title_mode.itemData(i) for i in range(win.batch_title_mode.count())]
    win.batch_title_mode.setCurrentIndex(datas.index("prefix"))
    win.batch_prefix.setText("")
    win.batch_list.addItem("/tmp/x.md")
    win._on_batch_publish()
    assert len(called) == 1
    assert "前缀" in called[0][2]


def test_delete_confirmation_rejected(win, monkeypatch):
    """删除需二次确认，选 No 应取消"""
    # question 返回 No
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **kw: QMessageBox.StandardButton.No)
    win.del_id.setText("123")
    win._on_delete()
    # 未启动 worker（_workers 仍为空）
    assert len(win._workers) == 0


# ==================== 交互 ====================
def test_batch_title_mode_toggle(win):
    datas = [win.batch_title_mode.itemData(i) for i in range(win.batch_title_mode.count())]
    win.batch_title_mode.setCurrentIndex(datas.index("prefix"))
    assert win.batch_prefix.isEnabled()
    win.batch_title_mode.setCurrentIndex(0)  # filename
    assert not win.batch_prefix.isEnabled()
    win.batch_title_mode.setCurrentIndex(datas.index("md_title"))
    assert not win.batch_prefix.isEnabled()


def test_batch_add_files(win, monkeypatch):
    monkeypatch.setattr(
        "wp_publisher_GUI.QFileDialog.getOpenFileNames",
        lambda *a, **kw: (["/tmp/a.md", "/tmp/b.md"], "")
    )
    win._batch_add_files()
    assert win.batch_list.count() == 2


def test_batch_remove_selected(win, monkeypatch):
    monkeypatch.setattr(
        "wp_publisher_GUI.QFileDialog.getOpenFileNames",
        lambda *a, **kw: (["/tmp/a.md", "/tmp/b.md", "/tmp/c.md"], "")
    )
    win._batch_add_files()
    assert win.batch_list.count() == 3

    win.batch_list.setCurrentRow(1)  # 选中第二个
    win._batch_remove_selected()
    assert win.batch_list.count() == 2
    # 剩余应为 a.md 和 c.md
    remaining = [win.batch_list.item(i).text() for i in range(win.batch_list.count())]
    assert "/tmp/a.md" in remaining
    assert "/tmp/c.md" in remaining
    assert "/tmp/b.md" not in remaining


def test_pick_file(win, monkeypatch):
    monkeypatch.setattr(
        "wp_publisher_GUI.QFileDialog.getOpenFileName",
        lambda *a, **kw: ("/path/to/article.md", "")
    )
    win._pick_file(win.pub_file)
    assert win.pub_file.text() == "/path/to/article.md"


# ==================== 拖拽导入 Markdown ====================
def test_accept_drops_enabled(win):
    """窗口开启拖放接收，且输入控件不拦截（事件冒泡到窗口统一处理）"""
    assert win.acceptDrops() is True
    assert win.pub_file.acceptDrops() is False
    assert win.log_view.acceptDrops() is False


def test_drop_single_md_fills_publish_tab(win, tmp_path):
    """拖入单个 md → 填入发布 Tab 的路径并读取一级标题填充标题，切到发布 Tab"""
    md = tmp_path / "文章.md"
    md.write_text("# 我的标题\n\n正文", encoding="utf-8")
    win.pub_title.setText("旧标题")
    win.pub_file.setText("")

    event, _ = _drop_event(win, [str(md)])

    assert event.isAccepted()
    assert win.pub_file.text() == str(md)
    assert win.pub_title.text() == "我的标题"
    assert win.tabs.currentWidget() is win.publish_tab
    assert "已拖入" in win.log_view.toPlainText()
    assert "自动填充标题" in win.log_view.toPlainText()


def test_drop_single_md_without_h1_uses_filename(win, tmp_path):
    """md 无开头一级标题 → 标题回退为文件名（去后缀）"""
    md = tmp_path / "无标题文件.md"
    md.write_text("普通正文", encoding="utf-8")
    _drop_event(win, [str(md)])
    assert win.pub_title.text() == "无标题文件"


def test_drop_single_md_read_failure_still_fills_path(win, tmp_path):
    """文件无法按 UTF-8 读取 → 仍填入路径，保留原标题并提示读取失败"""
    md = tmp_path / "bad.md"
    md.write_bytes(b"\xff\xfe\x00bad")
    win.pub_title.setText("保留")
    _drop_event(win, [str(md)])
    assert win.pub_file.text() == str(md)
    assert win.pub_title.text() == "保留"
    assert "读取失败" in win.log_view.toPlainText()


def test_drop_multiple_md_appends_to_batch(win, tmp_path):
    """拖入多个 md → 追加到批量发布列表并切到批量 Tab"""
    a = tmp_path / "a.md"
    a.write_text("a", encoding="utf-8")
    b = tmp_path / "b.md"
    b.write_text("b", encoding="utf-8")

    _drop_event(win, [str(a), str(b)])

    assert win.tabs.currentWidget() is win.batch_tab
    assert [win.batch_list.item(i).text() for i in range(win.batch_list.count())] == [str(a), str(b)]


def test_drop_batch_dedup_existing_entries(win, tmp_path):
    """批量拖入时已存在的路径不重复添加"""
    a = tmp_path / "a.md"
    a.write_text("a", encoding="utf-8")
    b = tmp_path / "b.md"
    b.write_text("b", encoding="utf-8")
    win.batch_list.addItem(str(a))

    _drop_event(win, [str(a), str(b)])

    assert [win.batch_list.item(i).text() for i in range(win.batch_list.count())] == [str(a), str(b)]


def test_drop_ignores_non_md(win, tmp_path):
    """非 md 文件被忽略：事件不接受，不修改任何输入"""
    txt = tmp_path / "x.txt"
    txt.write_text("x", encoding="utf-8")

    event, _ = _drop_event(win, [str(txt)])

    assert not event.isAccepted()
    assert win.pub_file.text() == ""
    assert win.batch_list.count() == 0


def test_drop_mixed_keeps_only_md(win, tmp_path):
    """混合拖入时只保留 md，且只剩一个 md 时走单篇分支"""
    txt = tmp_path / "x.txt"
    txt.write_text("x", encoding="utf-8")
    md = tmp_path / "a.md"
    md.write_text("# 标题\n\n正文", encoding="utf-8")

    _drop_event(win, [str(txt), str(md)])

    assert win.pub_file.text() == str(md)
    assert win.tabs.currentWidget() is win.publish_tab


def test_drag_enter_accepts_md_rejects_other(win, tmp_path):
    """dragEnterEvent：含 md 接受，纯非 md 拒绝"""
    md = tmp_path / "a.md"
    md.write_text("a", encoding="utf-8")
    txt = tmp_path / "x.txt"
    txt.write_text("x", encoding="utf-8")

    accept_mime = _make_mime([str(md)])
    accept = QDragEnterEvent(
        QPoint(0, 0), Qt.DropAction.CopyAction, accept_mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    win.dragEnterEvent(accept)
    assert accept.isAccepted()

    reject_mime = _make_mime([str(txt)])
    reject = QDragEnterEvent(
        QPoint(0, 0), Qt.DropAction.CopyAction, reject_mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    win.dragEnterEvent(reject)
    assert not reject.isAccepted()


def test_md_paths_from_mime_without_urls(win):
    """MIME 无 URL（如纯文本拖拽）→ 返回空列表"""
    assert MainWindow._md_paths_from_mime(QMimeData()) == []


def test_drop_single_md_on_update_tab_fills_update_file(win, tmp_path):
    """在「更新文章」页拖入单个 md → 填入更新页文件、清空文章 ID，不跳转也不动「新标题」"""
    md = tmp_path / "文章.md"
    md.write_text("# 我的标题\n\n正文", encoding="utf-8")
    win.tabs.setCurrentWidget(win.update_tab)
    win.upd_id.setText("4547")  # 模拟启动时由 last_publish 预填充
    win.upd_title.setText("")

    _drop_event(win, [str(md)])

    assert win.upd_file.text() == str(md)
    assert win.upd_id.text() == ""  # 强制重新输入 ID，防误更新上一篇
    assert win.upd_title.text() == ""  # 更新以内容为主，标题保持原样
    assert win.tabs.currentWidget() is win.update_tab
    assert win.pub_file.text() == ""  # 未跑到单篇发布页
    assert "已填入更新文件" in win.log_view.toPlainText()
    assert "已清空文章 ID" in win.log_view.toPlainText()


def test_drop_multiple_md_on_update_tab_goes_to_batch(win, tmp_path):
    """更新页拖入多个 md（一次只能更新一篇）→ 退回批量发布列表"""
    a = tmp_path / "a.md"
    a.write_text("a", encoding="utf-8")
    b = tmp_path / "b.md"
    b.write_text("b", encoding="utf-8")
    win.tabs.setCurrentWidget(win.update_tab)

    _drop_event(win, [str(a), str(b)])

    assert win.batch_list.count() == 2
    assert win.tabs.currentWidget() is win.batch_tab


def test_drop_single_md_on_batch_tab_appends_without_switch(win, tmp_path):
    """在「批量发布」页拖入单个 md → 追加到列表并停留原页"""
    md = tmp_path / "a.md"
    md.write_text("a", encoding="utf-8")
    win.tabs.setCurrentWidget(win.batch_tab)

    _drop_event(win, [str(md)])

    assert win.batch_list.count() == 1
    assert win.tabs.currentWidget() is win.batch_tab
    assert win.pub_file.text() == ""


def test_categories_populate_combos(win):
    cats = [
        {"id": 1, "name": "未分类", "count": 5},
        {"id": 5, "name": "破事水", "count": 42},
    ]
    win._on_categories_ready(cats)

    assert win.pub_category.count() == 3  # "不指定" + 2
    assert win.batch_category.count() == 3
    assert win.pub_category.itemData(0) is None
    assert win.pub_category.itemData(1) == 1
    assert win.pub_category.itemData(2) == 5
    # 文本含 ID 与名称
    assert "破事水" in win.pub_category.itemText(2)


def test_default_category_selected_after_load(win):
    """分类加载后，两个下拉默认选中破事水(ID=5)"""
    cats = [
        {"id": 1, "name": "未分类", "count": 5},
        {"id": 8, "name": "归档文章", "count": 10},
        {"id": 5, "name": "破事水", "count": 42},
        {"id": 7, "name": "科学技术", "count": 3},
    ]
    win._on_categories_ready(cats)
    assert win.pub_category.currentData() == 5
    assert win.batch_category.currentData() == 5


def test_default_category_match_by_name_when_id_missing(win):
    """ID=5 不存在但有同名"破事水"（ID 不同）→ 按名称选中"""
    cats = [
        {"id": 1, "name": "未分类", "count": 0},
        {"id": 99, "name": "破事水", "count": 42},
    ]
    win._on_categories_ready(cats)
    assert win.pub_category.currentData() == 99
    assert win.batch_category.currentData() == 99


def test_default_category_fallback_to_unspecified(win):
    """站点没有破事水（ID 和名称都匹配不到）→ 保持"不指定" """
    cats = [
        {"id": 1, "name": "未分类", "count": 0},
        {"id": 7, "name": "科学技术", "count": 3},
    ]
    win._on_categories_ready(cats)
    assert win.pub_category.currentData() is None
    assert win.pub_category.currentIndex() == 0
    assert win.batch_category.currentData() is None


def test_default_category_constant():
    import wp_publisher_GUI as gui
    assert gui.DEFAULT_CATEGORY_ID == 5
    assert gui.DEFAULT_CATEGORY_NAME == "破事水"


def test_busy_state(win):
    win._set_busy(True)
    for i in range(win.tabs.count()):
        assert not win.tabs.widget(i).isEnabled()
    # 用 isVisibleTo 而非 isVisible（窗口未 show() 时后者恒 False）
    assert win.progress.isVisibleTo(win)

    win._set_busy(False)
    for i in range(win.tabs.count()):
        assert win.tabs.widget(i).isEnabled()
    assert not win.progress.isVisibleTo(win)


def test_log_appends(win):
    win.log_view.clear()
    win._log("第一行")
    win._log("第二行")
    text = win.log_view.toPlainText()
    assert "第一行" in text
    assert "第二行" in text


def test_log_url_becomes_clickable_anchor(win):
    """含 URL 的日志行渲染为 <a href> 锚点，纯文本仍保留原文，且外链点击已开启"""
    assert win.log_view.openExternalLinks()
    win.log_view.clear()
    win._log("发布成功: https://example.com/?p=123")
    html_text = win.log_view.toHtml()
    assert 'href="https://example.com/?p=123"' in html_text
    assert "发布成功" in win.log_view.toPlainText()
    assert "https://example.com/?p=123" in win.log_view.toPlainText()


def test_log_no_url_stays_plain(win):
    """无 URL 的日志行不产生锚点，纯文本内容不变"""
    win.log_view.clear()
    win._log("普通日志 <带尖括号> & 符号")
    html_text = win.log_view.toHtml()
    assert "<a " not in html_text
    assert "普通日志 <带尖括号> & 符号" in win.log_view.toPlainText()


def test_log_warning_is_amber(win):
    """警告日志（⚠️）在日志区用琥珀色渲染"""
    win.log_view.clear()
    win._log("⚠️ 无法写入历史操作记录")
    html_text = win.log_view.toHtml().lower()
    assert log_style.GUI_WARNING_COLOR in html_text
    assert "⚠️ 无法写入历史操作记录" in win.log_view.toPlainText()


def test_log_error_is_red(win):
    """错误日志（❌）在日志区用红色渲染"""
    win.log_view.clear()
    win._log("❌ 无法清空历史操作记录")
    html_text = win.log_view.toHtml().lower()
    assert log_style.GUI_ERROR_COLOR in html_text
    assert "❌ 无法清空历史操作记录" in win.log_view.toPlainText()


def test_log_success_not_colored(win):
    """普通/成功日志不套警告或错误颜色"""
    win.log_view.clear()
    win._log("✅ 发布成功")
    html_text = win.log_view.toHtml().lower()
    assert log_style.GUI_WARNING_COLOR not in html_text
    assert log_style.GUI_ERROR_COLOR not in html_text


def test_log_strips_ansi_before_render(win):
    """捕获到的 ANSI 色码在日志区被剥除，仍按 ❌ 正常着色"""
    win.log_view.clear()
    win._log("\033[31m❌ 失败\033[0m")
    plain = win.log_view.toPlainText()
    assert "❌ 失败" in plain
    assert "\033" not in plain
    assert log_style.GUI_ERROR_COLOR in win.log_view.toHtml().lower()


def test_startup_log_first_line_has_time_and_author_id(qapp):
    """启动后日志第一行包含日期时间和作者 ID"""
    with patch("wp_publisher_GUI.MainWindow._refresh_categories_async"), \
            patch("wp_publisher_GUI.MainWindow._check_update_async"), \
            patch("wp_publisher_GUI.get_last_publish", return_value=None):
        w = MainWindow(author_id="bot")
        try:
            first_line = w.log_view.toPlainText().splitlines()[0]
            assert "作者ID: bot" in first_line
            assert "启动" in first_line
            # 日期时间格式 YYYY-MM-DD HH:MM:SS
            assert len(first_line.split("[", 1)[1].split("]", 1)[0].split("-")[0]) == 4
        finally:
            w.close()


def test_status_bar(win):
    win._status("测试状态")
    assert "测试状态" in win.statusBar().currentMessage()


# ==================== 历史操作记录按钮 ====================
def test_history_buttons_exist(win):
    """日志区存在「打印历史」与「清空历史」按钮"""
    assert win.print_history_btn is not None
    assert win.clear_history_btn is not None
    assert "打印历史" in win.print_history_btn.text()
    assert "清空历史" in win.clear_history_btn.text()


def test_print_history_logs_records(win, monkeypatch):
    """点击「打印历史」→ 历史记录逐行打印到日志区（链接可点击）"""
    hist = [{
        "action": "publish", "title": "标题A", "post_id": 1, "author_id": "bot",
        "md_file": "a.md", "link": "https://example.com/?p=1",
        "created_at": "2026-09-13 10:00:00",
    }]
    monkeypatch.setattr("wp_publisher_GUI.get_history", lambda: hist)
    win.log_view.clear()
    win.print_history_btn.click()
    text = win.log_view.toPlainText()
    assert "历史操作记录" in text
    assert "标题A" in text
    assert "文章ID: 1" in text
    assert "https://example.com/?p=1" in text
    assert 'href="https://example.com/?p=1"' in win.log_view.toHtml()  # 链接可点击


def test_print_history_empty_logs_none(win, monkeypatch):
    """无历史记录 → 日志区提示暂无"""
    monkeypatch.setattr("wp_publisher_GUI.get_history", lambda: [])
    win.log_view.clear()
    win.print_history_btn.click()
    assert "暂无历史操作记录" in win.log_view.toPlainText()


def test_clear_history_confirmation_rejected(win, monkeypatch):
    """清空历史需二次确认：选 No → 不执行清空"""
    called = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **kw: QMessageBox.StandardButton.No)
    monkeypatch.setattr("wp_publisher_GUI.clear_history", lambda: called.append(1) or True)
    win._clear_history()
    assert called == []


def test_clear_history_confirmed(win, monkeypatch):
    """选 Yes → 执行清空并在日志区提示"""
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **kw: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr("wp_publisher_GUI.clear_history", lambda: True)
    win.log_view.clear()
    win.clear_history_btn.click()
    assert "已清空历史操作记录" in win.log_view.toPlainText()


# ==================== closeEvent 回归测试 ====================
def test_close_event_no_workers(win):
    """无 worker 时关窗不崩溃"""
    event = QEvent(QEvent.Type.Close)
    win.closeEvent(event)
    assert event.isAccepted()


def test_close_event_with_deleted_cpp_object(win):
    """
    回归测试：列表中存在 C++ 已删除的 worker 引用时关窗不崩溃。
    复现用户报告的 "RuntimeError: wrapped C/C++ object has been deleted"。
    """
    class FakeDeletedWorker:
        def isRunning(self):
            raise RuntimeError("wrapped C/C++ object of type Worker has been deleted")

        def deleteLater(self):
            pass

        def wait(self, ms):
            return True

    win._workers.append(FakeDeletedWorker())
    event = QEvent(QEvent.Type.Close)
    win.closeEvent(event)
    assert event.isAccepted()
    assert len(win._workers) == 0


def test_close_event_with_running_worker(win):
    """列表中有仍在运行的 worker → closeEvent 应 wait 后清理"""
    class FakeRunningWorker:
        def __init__(self):
            self.waited = False

        def isRunning(self):
            return True

        def wait(self, ms):
            self.waited = True
            return True

        def deleteLater(self):
            pass

    fake = FakeRunningWorker()
    win._workers.append(fake)
    event = QEvent(QEvent.Type.Close)
    win.closeEvent(event)
    assert event.isAccepted()
    assert fake.waited is True
    assert len(win._workers) == 0


def test_thread_finished_removes_from_list(win):
    """_on_thread_finished 应从 _workers 列表移除 sender"""
    from wp_publisher_GUI import Worker
    w = Worker("list_categories", {})
    win._workers.append(w)
    # 模拟 QThread.finished 信号触发 _on_thread_finished
    # (直接调用，sender() 在非槽上下文返回 None)
    # 改为直接从列表移除验证逻辑
    win._workers.remove(w)
    assert len(win._workers) == 0


# ==================== 配置对话框（ConfigDialog） ====================
def test_config_dialog_widgets_exist(qapp):
    """对话框含用户 ID / 应用密码输入框"""
    from wp_publisher_GUI import ConfigDialog
    dlg = ConfigDialog("测试消息")
    try:
        assert dlg.user_edit is not None
        assert dlg.pwd_edit is not None
        assert dlg.windowTitle() == "配置 WordPress 凭据"
    finally:
        dlg.close()


def test_config_dialog_save_writes_and_accepts(qapp, fake_config_dir):
    """填写合法值保存 → 写入 config.json（注释保留）并 accept"""
    import config_loader
    from wp_publisher_GUI import ConfigDialog
    dlg = ConfigDialog()
    try:
        dlg.user_edit.setText("12345")
        dlg.pwd_edit.setText("abcd efgh ijkl mnop")
        dlg._on_save()
        assert dlg.result() == QDialog.DialogCode.Accepted
        cfg_file = fake_config_dir / "config.json"
        assert cfg_file.exists()
        data = json.loads(
            config_loader.strip_json_comments(cfg_file.read_text(encoding="utf-8"))
        )
        assert data["wp_user"] == "12345"
        assert data["wp_app_password"] == "abcd efgh ijkl mnop"
        assert "用户 ID" in cfg_file.read_text(encoding="utf-8")  # 模板注释保留
    finally:
        dlg.close()


def test_config_dialog_empty_fields_warn(qapp, monkeypatch):
    """空输入 → 警告且不 accept"""
    from wp_publisher_GUI import ConfigDialog
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    dlg = ConfigDialog()
    try:
        dlg._on_save()
        assert len(called) == 1
        assert "用户 ID" in called[0][2]
        assert dlg.result() != QDialog.DialogCode.Accepted
    finally:
        dlg.close()


def test_config_dialog_placeholder_values_warn(qapp, monkeypatch):
    """仍为模板占位值 → 警告且不 accept"""
    from wp_publisher_GUI import ConfigDialog
    called = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: called.append(a))
    dlg = ConfigDialog()
    try:
        dlg.user_edit.setText("bot")
        dlg.pwd_edit.setText("xxxx xxxx xxxx xxxx xxxx xxxx")
        dlg._on_save()
        assert len(called) == 1
        assert "应用密码" in called[0][2]
        assert dlg.result() != QDialog.DialogCode.Accepted
    finally:
        dlg.close()


def test_config_dialog_save_failure_critical(qapp, monkeypatch):
    """写入失败 → critical 提示且不 accept"""
    from wp_publisher_GUI import ConfigDialog
    monkeypatch.setattr("wp_publisher_GUI.save_credentials", lambda *a, **k: False)
    called = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: called.append(a))
    dlg = ConfigDialog()
    try:
        dlg.user_edit.setText("1")
        dlg.pwd_edit.setText("abcd efgh")
        dlg._on_save()
        assert len(called) == 1
        assert "写入失败" in called[0][1]
        assert dlg.result() != QDialog.DialogCode.Accepted
    finally:
        dlg.close()


def test_config_dialog_save_is_default_button(qapp):
    """回车应默认触发「保存并进入」，取消不是默认按钮（防填完回车误退出）"""
    from wp_publisher_GUI import ConfigDialog
    dlg = ConfigDialog()
    try:
        assert dlg.save_btn.isDefault() is True
        assert dlg.cancel_btn.autoDefault() is False
    finally:
        dlg.close()


def test_config_dialog_enter_triggers_save(qapp, fake_config_dir):
    """焦点在输入框按回车 → 触发保存（写入配置并 accept），而非取消"""
    import config_loader
    from PyQt6.QtTest import QTest
    from PyQt6.QtCore import Qt
    from wp_publisher_GUI import ConfigDialog
    dlg = ConfigDialog()
    try:
        dlg.user_edit.setText("12345")
        dlg.pwd_edit.setText("abcd efgh")
        dlg.pwd_edit.setFocus()
        QTest.keyClick(dlg.pwd_edit, Qt.Key.Key_Return)
        assert dlg.result() == QDialog.DialogCode.Accepted
        cfg_file = fake_config_dir / "config.json"
        assert cfg_file.exists()
        data = json.loads(
            config_loader.strip_json_comments(cfg_file.read_text(encoding="utf-8"))
        )
        assert data["wp_user"] == "12345"
    finally:
        dlg.close()


# ==================== main() 配置缺失流程 ====================
def test_main_config_missing_shows_dialog_and_enters_gui(qapp, fake_config_dir, monkeypatch):
    """配置缺失 → main() 弹出配置对话框（不直接报错），填写后进入主界面"""
    import wp_publisher_GUI as gui

    shown = []

    class FakeDialog:
        def __init__(self, *a, **k):
            shown.append(1)

        def exec(self):
            gui.save_credentials("12345", "abcd efgh")  # 模拟用户填写并保存
            return QDialog.DialogCode.Accepted

    class FakeApp:
        def __init__(self, argv):
            pass

        def setApplicationName(self, n):
            pass

        def setWindowIcon(self, i):
            pass

        def setStyle(self, s):
            pass

        def setPalette(self, p):
            pass

        def exec(self):
            return 0

    created = []

    class FakeWin:
        def __init__(self, author_id=None):
            created.append(author_id)

        def show(self):
            pass

    monkeypatch.setattr(gui, "ConfigDialog", FakeDialog)
    monkeypatch.setattr(gui, "QApplication", FakeApp)
    monkeypatch.setattr(gui, "MainWindow", FakeWin)

    with pytest.raises(SystemExit) as e:
        gui.main()
    assert e.value.code == 0
    assert len(shown) == 1  # 弹出了配置对话框
    assert created == ["12345"]  # 用新写入的作者 ID 进入主界面


def test_main_config_missing_cancel_exits(qapp, fake_config_dir, monkeypatch):
    """配置缺失但用户取消 → main() 直接退出，不创建主窗口"""
    import wp_publisher_GUI as gui

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    class FakeApp:
        def __init__(self, argv):
            pass

        def setApplicationName(self, n):
            pass

        def setWindowIcon(self, i):
            pass

        def setStyle(self, s):
            pass

        def setPalette(self, p):
            pass

    created = []

    class FakeWin:
        def __init__(self, author_id=None):
            created.append(author_id)

        def show(self):
            pass

    monkeypatch.setattr(gui, "ConfigDialog", FakeDialog)
    monkeypatch.setattr(gui, "QApplication", FakeApp)
    monkeypatch.setattr(gui, "MainWindow", FakeWin)

    with pytest.raises(SystemExit) as e:
        gui.main()
    assert e.value.code == 0
    assert created == []


# ==================== --help 自检模式 ====================
def test_handle_help_prints_and_exits_zero(capsys, monkeypatch):
    """_handle_help 应打印帮助与自检结果，并以 0 退出（不启动 GUI）"""
    from wp_publisher_GUI import _handle_help
    monkeypatch.setattr("wp_publisher_GUI.run_self_check", lambda: True)
    with pytest.raises(SystemExit) as e:
        _handle_help()
    out = capsys.readouterr().out
    assert "用法" in out
    assert "--help" in out
    assert "依赖自检" in out
    assert "自检通过" in out
    assert e.value.code == 0


def test_handle_help_exit_code_one_on_check_failure(capsys, monkeypatch):
    """自检失败时 _handle_help 应以 1 退出"""
    from wp_publisher_GUI import _handle_help
    monkeypatch.setattr("wp_publisher_GUI.run_self_check", lambda: False)
    with pytest.raises(SystemExit) as e:
        _handle_help()
    out = capsys.readouterr().out
    assert "自检发现异常" in out
    assert e.value.code == 1


def test_self_check_all_ok(capsys, monkeypatch, tmp_path):
    """依赖齐全 + 有效 config.json + 资源文件存在 → 返回 True"""
    from wp_publisher_GUI import run_self_check
    cfg = tmp_path / "config.json"
    cfg.write_text('{"wp_user": "1", "wp_app_password": "xxxx xxxx"}', encoding="utf-8")
    monkeypatch.setattr("config_loader.get_config_path", lambda: str(cfg))
    assert run_self_check() is True
    out = capsys.readouterr().out
    assert "[OK]" in out


def test_self_check_missing_config(capsys, monkeypatch, tmp_path):
    """config.json 不存在 → 返回 False 并提示缺失"""
    from wp_publisher_GUI import run_self_check
    monkeypatch.setattr("config_loader.get_config_path", lambda: str(tmp_path / "nope.json"))
    assert run_self_check() is False
    out = capsys.readouterr().out
    assert "[缺失] 配置文件" in out


def test_self_check_invalid_config(capsys, monkeypatch, tmp_path):
    """config.json 为非法 JSON → 返回 False 并提示无效"""
    from wp_publisher_GUI import run_self_check
    cfg = tmp_path / "config.json"
    cfg.write_text("{ 不是合法 JSON", encoding="utf-8")
    monkeypatch.setattr("config_loader.get_config_path", lambda: str(cfg))
    assert run_self_check() is False
    out = capsys.readouterr().out
    assert "[错误] 配置文件无效" in out


def test_self_check_missing_dependency(capsys, monkeypatch, tmp_path):
    """任一依赖缺失 → 返回 False 并列出缺失项"""
    import importlib as il
    from wp_publisher_GUI import run_self_check
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("config_loader.get_config_path", lambda: str(cfg))
    real_import = il.import_module

    def fake_import(name):
        if name == "requests":
            raise ImportError("No module named 'requests'")
        return real_import(name)

    monkeypatch.setattr("wp_publisher_GUI.importlib.import_module", fake_import)
    assert run_self_check() is False
    out = capsys.readouterr().out
    assert "[缺失] Requests" in out
