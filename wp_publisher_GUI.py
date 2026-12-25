# coding = utf-8
# Arch   = manyArch
#
# @File name:       wp_publisher_GUI.py
# @brief:           WordPress Markdown Publisher GUI
#                   基于 wp_publisher.py 的 PyQt6 图形界面
#                   支持单篇/批量发布、更新、删除、查看分类
#                   网络请求在 QThread 中执行，避免 UI 卡死
# @attention:       依赖 PyQt6（pip install PyQt6）
# @Author:          wyb
# @History:         2026-09-05          Create
# @History:         2026-09-12          配置缺失时弹出填写对话框（save_credentials 写入后进入 GUI）
# @History:         2026-09-12          古腾堡勾选框新增「什么是古腾堡？」说明按钮
# @History:         2026-09-13          日志区新增「打印历史 / 清空历史」按钮 + 操作历史记录写入
# @History:         2026-10-01          支持拖拽 Markdown 文件到窗口自动导入（单篇填入发布 Tab 并提取标题，多篇追加到批量列表）

import os
import sys
import json
import re
import html
import importlib
from datetime import datetime
from io import StringIO
from contextlib import redirect_stdout

from log_style import print_styled, html_color, strip_ansi

# ==================== --help 自检模式 ====================
# 必须放在第三方依赖（PyQt6 等）导入之前：
# 即使依赖缺失，也能正常输出帮助与诊断信息，方便自动化测试流程判断环境是否就绪。
HELP_TEXT = """\
WordPress Markdown Publisher GUI —— PyQt6 图形界面

用法:
    python wp_publisher_GUI.py [选项]

选项:
    -h, --help      打印本帮助并执行依赖自检，然后直接退出（不启动 GUI）

说明:
    不带参数运行时进入图形界面，支持单篇/批量发布、更新、删除文章、获取分类。
    首次运行若缺少 config.json 或配置为占位值，会自动弹出配置对话框，
    填写 wp_user 与 wp_app_password 后写入配置文件并直接进入界面。

自检内容（--help 时执行；全部通过退出码为 0，否则为 1）:
    1. 第三方依赖是否完整（PyQt6 / requests / beautifulsoup4 / Markdown
       / pymdown-extensions / Pygments）
    2. config.json 是否存在且为有效 JSON
    3. 资源文件 ico.png 是否完整
"""

# 需要自检的第三方依赖：(显示名, 导入模块名)
SELF_CHECK_DEPS = [
    ("PyQt6", "PyQt6"),
    ("Requests", "requests"),
    ("beautifulsoup4", "bs4"),
    ("Markdown", "markdown"),
    ("pymdown-extensions", "pymdownx"),
    ("Pygments", "pygments"),
]


def run_self_check() -> bool:
    """依赖与配置自检，逐项打印结果，全部通过返回 True。"""
    ok = True

    print_styled("--- 依赖自检 ---")
    for name, module in SELF_CHECK_DEPS:
        try:
            importlib.import_module(module)
            print_styled(f"  [OK]   {name}")
        except ImportError:
            ok = False
            print_styled(f"  [缺失] {name} (pip install {name})")
        except Exception as e:
            ok = False
            print_styled(f"  [异常] {name}: {e}")

    print_styled("--- 配置自检 ---")
    from config_loader import get_config_path, strip_json_comments
    cfg_path = get_config_path()
    if not os.path.exists(cfg_path):
        ok = False
        print_styled(f"  [缺失] 配置文件 {cfg_path}")
        print_styled("         首次运行 GUI 会自动弹出配置对话框引导填写，或手工复制 config_example.json")
    else:
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                json.loads(strip_json_comments(f.read()))
            print_styled(f"  [OK]   配置文件 {cfg_path}")
        except (OSError, json.JSONDecodeError) as e:
            ok = False
            print_styled(f"  [错误] 配置文件无效: {e}")

    print_styled("--- 资源自检 ---")
    if getattr(sys, "frozen", False):
        print_styled("  [--]   PyInstaller 打包态：资源内嵌于 exe，跳过检查")
    else:
        ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ico.png")
        if os.path.exists(ico):
            print_styled(f"  [OK]   资源文件 {ico}")
        else:
            ok = False
            print_styled(f"  [缺失] 资源文件 {ico}")

    return ok


def _handle_help():
    """--help/-h：打印帮助 + 自检，然后退出（不启动 GUI）。"""
    print_styled(HELP_TEXT)
    ok = run_self_check()
    print_styled()
    print_styled("✅ 自检通过" if ok else "❌ 自检发现异常，请修复后重试")
    sys.exit(0 if ok else 1)


if "--help" in sys.argv or "-h" in sys.argv:
    # 打包态下 stdout 默认为 GBK，先强制 UTF-8 再打印帮助/自检（含 ✅ 等 emoji）
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    _handle_help()

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QTextBrowser, QFileDialog,
    QTabWidget, QListWidget, QListWidgetItem, QProgressBar, QStatusBar, QMessageBox,
    QGroupBox, QHeaderView, QSplitter, QDialog,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QObject
from PyQt6.QtGui import QFont, QTextCursor, QPalette, QColor, QIcon

import requests

# 复用 wp_publisher.py 的发布逻辑与 md_converter.py 的转换器
from wp_publisher import publish_article, update_article, delete_post, get_auth, post_url
from md_converter import extract_leading_h1
from config_loader import (
    load_config, ConfigError, get_last_publish, save_last_publish,
    save_credentials, get_config_path,
    get_history, add_history, clear_history, make_history_record, format_history,
)
from version_checker import check_and_report as check_version

# 日志中可点击链接的 URL 识别正则（不含空白、尖括号与引号）
_URL_RE = re.compile(r'https?://[^\s<>"\']+')


# 默认分类：破事水（ID=5）。不知道该发哪个分区时统一发到这里，避免误发"未分类"
DEFAULT_CATEGORY_ID = 5
DEFAULT_CATEGORY_NAME = "破事水"


# 「使用古腾堡块转换」勾选框的说明弹窗文案
GUTENBERG_HELP_TEXT = """\
古腾堡（Gutenberg）是 WordPress 自 5.0 起内置的块（Block）编辑器。

传统编辑器把整篇文章当作一段连续文本，靠 HTML 标签排版；
古腾堡则把内容拆分成一个个「块」——段落、标题、列表、表格、图片、
代码等都是独立的块，可以整体拖动、复用、单独设置样式，编辑体验更直观。

本勾选框的含义：
· 勾选（推荐，默认开启）：发布前先把 Markdown 转换为古腾堡块格式
  （每段内容包裹在对应的块注释里），文章在 WordPress 编辑器里按块显示，
  排版稳定，可正常分块编辑。
· 取消勾选：Markdown 只转成普通 HTML 发布，前台显示通常正常，
  但在古腾堡编辑器里可能无法按段落/标题分块编辑。

什么情况适合取消勾选？
· 文章包含转换器不支持的复杂 HTML 结构，勾选后发布异常时，
  可以取消勾选试试，让 WordPress 直接接收原始 HTML。
绝大多数情况下请保持勾选。
"""


def resource_path(relative: str) -> str:
    """获取资源文件的绝对路径。
    开发态：返回相对脚本所在目录的路径；
    PyInstaller 打包态：返回 _MEIPASS 临时解压目录下的路径。
    """
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, relative)


# ==================== Worker 信号 ====================
class WorkerSignals(QObject):
    log = pyqtSignal(str)                  # 日志消息
    finished = pyqtSignal(bool, str)      # 完成 (成功, 摘要)
    progress = pyqtSignal(int, int)        # 进度 (当前, 总数)
    categories_ready = pyqtSignal(list)    # 分类列表数据


# ==================== Worker（后台任务） ====================
class Worker(QThread):
    """后台执行发布/更新/删除/获取分类任务"""

    def __init__(self, task_type, params=None):
        super().__init__()
        self.task_type = task_type
        self.params = params or {}
        self.signals = WorkerSignals()

    def log(self, msg):
        self.signals.log.emit(str(msg))

    def _capture(self, func, *args, **kwargs):
        """执行函数并捕获其 print 输出，转发到日志信号"""
        sio = StringIO()
        with redirect_stdout(sio):
            result = func(*args, **kwargs)
        output = sio.getvalue()
        if output:
            for line in output.splitlines():
                self.log(line)
        return result

    def run(self):
        try:
            if self.task_type == "publish":
                self._publish()
            elif self.task_type == "batch_publish":
                self._batch_publish()
            elif self.task_type == "update":
                self._update()
            elif self.task_type == "delete":
                self._delete()
            elif self.task_type == "list_categories":
                self._list_categories()
            elif self.task_type == "check_update":
                self._check_update()
            else:
                self.signals.finished.emit(False, f"未知任务: {self.task_type}")
        except Exception as e:
            self.signals.finished.emit(False, f"❌ 异常: {e}")

    # ---------- 单篇发布 ----------
    def _publish(self):
        p = self.params
        try:
            with open(p["file"], "r", encoding="utf-8") as f:
                md = f.read()
        except Exception as e:
            self.signals.finished.emit(False, f"❌ 读取文件失败: {e}")
            return

        # 未填标题：优先用 Markdown 开头的一级标题，没有则用文件名（去后缀）
        title = p["title"] or extract_leading_h1(md) or os.path.splitext(os.path.basename(p["file"]))[0]
        if not p["title"]:
            self.log(f"📝 未指定标题，自动使用: {title}")

        result = self._capture(
            publish_article,
            title, md,
            status=p["status"],
            gutenberg=p["gutenberg"],
            categories=p.get("categories"),
            strip_h1=p.get("strip_h1", True),
        )
        if result:
            save_last_publish(result["id"], p["file"], title)
            add_history(make_history_record("publish", title, result["id"],
                                            p.get("author_id", ""), p["file"],
                                            result.get("link", "")))
            self.signals.finished.emit(True, f"✅ 发布成功: {result['link']}")
        else:
            self.signals.finished.emit(False, "❌ 发布失败（详见日志）")

    # ---------- 批量发布 ----------
    def _batch_publish(self):
        files = self.params["files"]
        total = len(files)
        status = self.params["status"]
        gutenberg = self.params["gutenberg"]
        categories = self.params.get("categories")
        use_filename_as_title = self.params.get("use_filename_as_title", True)
        use_md_title = self.params.get("use_md_title", False)
        custom_title = self.params.get("custom_title")
        strip_h1 = self.params.get("strip_h1", True)

        success_count = 0
        for i, file in enumerate(files, 1):
            self.signals.progress.emit(i, total)
            self.log(f"--- [{i}/{total}] {os.path.basename(file)} ---")
            try:
                with open(file, "r", encoding="utf-8") as f:
                    md = f.read()
            except Exception as e:
                self.log(f"❌ 读取失败: {e}")
                continue

            if custom_title:
                title = f"{custom_title} ({i})"
            elif use_md_title:
                title = extract_leading_h1(md) or os.path.splitext(os.path.basename(file))[0]
            else:
                title = os.path.splitext(os.path.basename(file))[0]

            result = self._capture(
                publish_article, title, md,
                status=status,
                gutenberg=gutenberg,
                categories=categories,
                strip_h1=strip_h1,
            )
            if result:
                success_count += 1
                save_last_publish(result["id"], file, title)  # 批量：最后一个成功者覆盖
                add_history(make_history_record("publish", title, result["id"],
                                                self.params.get("author_id", ""), file,
                                                result.get("link", "")))
                self.log(f"✅ 成功: {result['link']}")
            else:
                self.log("❌ 失败")

        self.signals.finished.emit(True, f"批量完成: {success_count}/{total} 成功")

    # ---------- 更新文章 ----------
    def _update(self):
        p = self.params
        try:
            with open(p["file"], "r", encoding="utf-8") as f:
                md = f.read()
        except Exception as e:
            self.signals.finished.emit(False, f"❌ 读取文件失败: {e}")
            return

        result = self._capture(
            update_article,
            p["post_id"], md,
            title=p.get("title"),
            gutenberg=p["gutenberg"],
            strip_h1=p.get("strip_h1", True),
        )
        if result:
            new_title = result.get("title", p.get("title", ""))
            save_last_publish(p["post_id"], p["file"], new_title)
            add_history(make_history_record("update", new_title, p["post_id"],
                                            p.get("author_id", ""), p["file"],
                                            result.get("link", "")))
            self.signals.finished.emit(True, f"✅ 更新成功: {result['link']}")
        else:
            self.signals.finished.emit(False, "❌ 更新失败（详见日志）")

    # ---------- 删除文章（支持批量） ----------
    def _delete(self):
        p = self.params
        post_ids = p["post_ids"]  # list[int]
        total = len(post_ids)
        success_count = 0
        for i, pid in enumerate(post_ids, 1):
            self.signals.progress.emit(i, total)
            self.log(f"--- [{i}/{total}] 删除文章 ID: {pid} ---")
            # delete_post 不返回值，捕获 print 输出后判断
            sio = StringIO()
            try:
                with redirect_stdout(sio):
                    delete_post(pid, force=True)
            except Exception as e:
                self.log(f"❌ 异常: {e}")
                continue
            output = sio.getvalue()
            for line in output.splitlines():
                self.log(line)
            if "✅" in output:
                success_count += 1
                add_history(make_history_record("delete", "", pid, p.get("author_id", ""),
                                                "", post_url(pid)))
            else:
                self.log(f"❌ 文章 ID {pid} 删除失败")

        if success_count == total:
            self.signals.finished.emit(True, f"✅ 批量删除完成: {success_count}/{total}")
        elif success_count > 0:
            self.signals.finished.emit(True, f"⚠️ 部分删除成功: {success_count}/{total}（详见日志）")
        else:
            self.signals.finished.emit(False, f"❌ 删除失败: 0/{total}（详见日志）")

    # ---------- 获取分类列表 ----------
    def _list_categories(self):
        try:
            resp = requests.get(
                "https://limitless.net.cn/index.php?rest_route=/wp/v2/categories",
                auth=get_auth(),
                params={"per_page": 50},
                timeout=15,
            )
            if resp.status_code == 200:
                cats = resp.json()
                self.signals.categories_ready.emit(cats)
                self.signals.finished.emit(True, f"✅ 获取到 {len(cats)} 个分类")
            else:
                self.signals.finished.emit(False, f"❌ HTTP {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            self.signals.finished.emit(False, f"❌ 获取分类失败: {e}")

    # ---------- 版本检查 ----------
    def _check_update(self):
        """启动时的程序版本检查：结果打印到日志区（colored=False 只带 emoji，
        不含 ANSI 色码，避免污染 QTextEdit）。检查失败不影响使用。"""
        check_version(self.log, colored=False)
        self.signals.finished.emit(True, "版本检查完成")


# ==================== 配置对话框（首次运行/配置缺失时引导填写） ====================
class ConfigDialog(QDialog):
    """config.json 缺失或凭据为占位值时弹出，引导用户填写 wp_user 与
    wp_app_password；确认后经 save_credentials 写入配置文件（保留模板注释），
    由调用方重新加载配置进入主界面。取消则直接退出。"""

    def __init__(self, message="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("配置 WordPress 凭据")
        self.setWindowIcon(QIcon(resource_path("ico.png")))
        self.resize(560, 240)

        layout = QVBoxLayout(self)
        if message:
            tip = QLabel(message)
            tip.setWordWrap(True)
            layout.addWidget(tip)

        form = QGridLayout()
        form.addWidget(QLabel("用户 ID:"), 0, 0)
        self.user_edit = QLineEdit()
        self.user_edit.setPlaceholderText("WordPress 后台「用户 -> 个人资料」URL 中的 user_id")
        # 输入框按回车 = 保存（不依赖平台默认按钮机制，任何焦点下回车都确认）
        self.user_edit.returnPressed.connect(self._on_save)
        form.addWidget(self.user_edit, 0, 1)

        form.addWidget(QLabel("应用密码:"), 1, 0)
        self.pwd_edit = QLineEdit()
        self.pwd_edit.setPlaceholderText(
            "「用户 -> 个人资料 -> 应用程序密码」中生成，形如 xxxx xxxx xxxx xxxx xxxx xxxx"
        )
        self.pwd_edit.returnPressed.connect(self._on_save)
        form.addWidget(self.pwd_edit, 1, 1)
        layout.addLayout(form)

        hint = QLabel(f"凭据将写入配置文件：\n{get_config_path()}")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666666;")
        layout.addWidget(hint)

        btn_row = QHBoxLayout()
        self.cancel_btn = QPushButton("取消")
        # 取消不是默认按钮：避免焦点在输入框时按回车误触发退出
        self.cancel_btn.setAutoDefault(False)
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn = QPushButton("保存并进入")
        self.save_btn.setStyleSheet("font-weight: bold;")
        # 默认按钮 = 保存：填写完直接按回车确认写入并进入界面
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._on_save)
        btn_row.addStretch()
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

    def _on_save(self):
        user = self.user_edit.text().strip()
        pwd = self.pwd_edit.text().strip()
        if not user or user == "你的用户ID":
            QMessageBox.warning(self, "提示", "请填写用户 ID")
            return
        if not pwd or "xxxx" in pwd:
            QMessageBox.warning(
                self, "提示",
                "请填写应用密码（用户 -> 个人资料 -> 应用程序密码 中生成）",
            )
            return
        if save_credentials(user, pwd):
            self.accept()
        else:
            QMessageBox.critical(
                self, "写入失败",
                f"无法写入配置文件：\n{get_config_path()}\n请检查目录权限后重试。",
            )


# ==================== 主窗口 ====================
class MainWindow(QMainWindow):
    def __init__(self, author_id=None):
        super().__init__()
        # 窗口标题显示作者 ID（启动时从 config.json 读入）
        if author_id:
            self.setWindowTitle(f"WordPress Markdown Publisher GUI - 作者ID: {author_id}")
        else:
            self.setWindowTitle("WordPress Markdown Publisher GUI")
        self.setWindowIcon(QIcon(resource_path("ico.png")))
        self.resize(1280, 720)
        # 用列表持有所有 worker 引用，避免 Python GC 在 QThread 仍运行时回收对象
        # （PyQt 经典崩溃：QThread: Destroyed while thread is still running）
        self._workers = []
        self.categories = []  # [(id, name), ...]
        self.author_id = author_id  # 操作历史记录中的作者 ID

        self._build_ui()
        # 用上次发布/更新的记录预填充更新/删除 Tab（可手动覆盖）
        last = get_last_publish()
        if last:
            self.upd_id.setText(str(last["post_id"]))
            self.upd_file.setText(last["md_file"])
            self.del_id.setText(str(last["post_id"]))
            self._log(f"🔄 已用上次记录预填充: 文章ID {last['post_id']}，Markdown {last['md_file']}")
        self._refresh_categories_async()
        self._check_update_async()
        self._status("就绪")
        # 日志第一行：日期时间 + 作者 ID
        self._log(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 启动，作者ID: {author_id or '未知'}")

    # ---------- UI 构建 ----------
    def _build_ui(self):
        central = QWidget()
        main_layout = QVBoxLayout(central)

        # 左右分布：左侧操作区（Tab），右侧日志区
        splitter = QSplitter(Qt.Orientation.Horizontal)
        # 左侧：Tab + 进度条
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.publish_tab = self._build_publish_tab()
        self.tabs.addTab(self.publish_tab, "单篇发布")
        self.batch_tab = self._build_batch_tab()
        self.tabs.addTab(self.batch_tab, "批量发布")
        self.update_tab = self._build_update_tab()
        self.tabs.addTab(self.update_tab, "更新文章")
        self.tabs.addTab(self._build_delete_tab(), "删除文章")
        left_layout.addWidget(self.tabs)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        left_layout.addWidget(self.progress)
        splitter.addWidget(left_widget)

        # 右侧：日志输出
        log_group = QGroupBox("日志输出")
        log_layout = QVBoxLayout()
        self.log_view = QTextBrowser()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        # 日志中的链接（发布成功、下载地址等）可点击，用系统默认浏览器打开
        self.log_view.setOpenExternalLinks(True)
        self.log_view.document().setDefaultStyleSheet("a { color: #1e90ff; }")
        log_layout.addWidget(self.log_view)
        btn_row = QHBoxLayout()
        self.print_history_btn = QPushButton("打印历史")
        self.print_history_btn.clicked.connect(self._print_history)
        self.clear_history_btn = QPushButton("清空历史")
        self.clear_history_btn.clicked.connect(self._clear_history)
        clear_btn = QPushButton("清空日志")
        clear_btn.clicked.connect(self.log_view.clear)
        btn_row.addWidget(self.print_history_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.clear_history_btn)
        btn_row.addWidget(clear_btn)
        log_layout.addLayout(btn_row)
        log_group.setLayout(log_layout)
        splitter.addWidget(log_group)

        # 初始比例：左 60% / 右 40%
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([760, 500])

        main_layout.addWidget(splitter)

        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar())
        # 支持把本地 Markdown 文件直接拖进窗口导入（子控件不接受拖放时事件冒泡到此处）。
        # 输入框/日志框默认自带拖放（会把文件路径当文本插入），会拦截窗口的导入流程，
        # 这里统一关闭，让整个窗口任何位置拖入都走同一套导入逻辑。
        self.setAcceptDrops(True)
        for child in central.findChildren(QLineEdit) + central.findChildren(QTextBrowser):
            child.setAcceptDrops(False)

        # 配色：主背景 #efefef / 主文字 #1e1e1e
        #       输入区（日志/输入框/列表/下拉）白底 #ffffff + 暗字 #1e1e1e
        #       按钮：背景 #ffffff / 边框 #ccc / 文字 #1e1e1e
        self.setStyleSheet("""
            * { color: #1e1e1e; background: transparent; }
            QMainWindow, QWidget { background: #efefef; color: #1e1e1e; }
            QGroupBox {
                font-weight: bold;
                color: #1e1e1e;
                background: #efefef;
                border: 1px solid #ccc;
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 8px;
            }
            QGroupBox::title {
                color: #1e1e1e;
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QLabel { color: #1e1e1e; background: transparent; }
            /* 输入区：白底暗字 */
            QLineEdit, QTextEdit, QTextBrowser, QListWidget, QComboBox, QTableWidget,
            QPlainTextEdit, QSpinBox, QDoubleSpinBox {
                background: #ffffff;
                color: #1e1e1e;
                border: 1px solid #bbb;
                border-radius: 3px;
                selection-background-color: #3daee9;
                selection-color: #ffffff;
            }
            QLineEdit:disabled, QTextEdit:disabled, QTextBrowser:disabled, QListWidget:disabled { background: #e8e8e8; color: #999; }
            /* placeholder 文本颜色 */
            QLineEdit { placeholder-text-color: #888888; }
            /* 下拉视图白底暗字 */
            QComboBox QAbstractItemView {
                background: #ffffff;
                color: #1e1e1e;
                selection-background-color: #3daee9;
                selection-color: #ffffff;
                border: 1px solid #bbb;
                outline: 0;
            }
            /* 下拉箭头区 */
            QComboBox::drop-down {
                background: #ffffff;
                border: none;
                width: 20px;
            }
            QComboBox QAbstractItemView::item { padding: 4px 8px; }
            /* 按钮：白底 + #ccc 边框 + 暗字 */
            QPushButton {
                padding: 5px 14px;
                background: #ffffff;
                color: #1e1e1e;
                border: 1px solid #ccc;
                border-radius: 3px;
            }
            QPushButton:hover { background: #f5f5f5; border-color: #999; }
            QPushButton:pressed { background: #e8e8e8; }
            QPushButton:disabled { background: #f5f5f5; color: #999; border-color: #ddd; }
            QTabWidget::pane {
                border: 1px solid #ccc;
                background: #efefef;
            }
            QTabBar::tab {
                background: #dcdcdc;
                color: #1e1e1e;
                padding: 6px 16px;
                border: 1px solid #ccc;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected { background: #efefef; }
            QTabBar::tab:hover:!selected { background: #cfcfcf; }
            QProgressBar {
                background: #dcdcdc;
                color: #1e1e1e;
                border: 1px solid #ccc;
                border-radius: 3px;
                text-align: center;
            }
            QProgressBar::chunk { background-color: #3daee9; }
            QStatusBar { background: #efefef; color: #1e1e1e; }
            /* 滚动条：浅底（匹配白底输入区） */
            QScrollBar:vertical { background: #f0f0f0; width: 12px; margin: 0; }
            QScrollBar::handle:vertical {
                background: #b0b0b0;
                min-height: 24px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical:hover { background: #909090; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
            QScrollBar:horizontal { background: #f0f0f0; height: 12px; margin: 0; }
            QScrollBar::handle:horizontal {
                background: #b0b0b0;
                min-width: 24px;
                border-radius: 4px;
            }
            QScrollBar::handle:horizontal:hover { background: #909090; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
        """)

    def _build_publish_tab(self):
        w = QWidget()
        layout = QGridLayout(w)
        layout.setColumnStretch(1, 1)

        layout.addWidget(QLabel("标题:"), 0, 0)
        self.pub_title = QLineEdit()
        self.pub_title.setPlaceholderText("留空则自动使用 Markdown 开头的一级标题，没有则用文件名")
        layout.addWidget(self.pub_title, 0, 1)

        layout.addWidget(QLabel("Markdown 文件:"), 1, 0)
        fr = QHBoxLayout()
        self.pub_file = QLineEdit()
        self.pub_file.setPlaceholderText("选择 .md 文件")
        browse = QPushButton("浏览…")
        browse.clicked.connect(lambda: self._pick_file(self.pub_file))
        fr.addWidget(self.pub_file)
        fr.addWidget(browse)
        layout.addLayout(fr, 1, 1)

        layout.addWidget(QLabel("状态:"), 2, 0)
        self.pub_status = QComboBox()
        self.pub_status.addItem("正式发布", "publish")
        self.pub_status.addItem("草稿", "draft")
        layout.addWidget(self.pub_status, 2, 1)

        layout.addWidget(QLabel("分类:"), 3, 0)
        self.pub_category = QComboBox()
        self.pub_category.addItem("不指定", None)
        layout.addWidget(self.pub_category, 3, 1)

        self.pub_gutenberg, self.pub_gutenberg_help, gb_row = self._make_gutenberg_row()
        layout.addLayout(gb_row, 4, 1)

        self.pub_strip_title = self._make_strip_title_checkbox()
        layout.addWidget(self.pub_strip_title, 5, 0, 1, 2)

        btn = QPushButton("🚀 发布文章")
        btn.setStyleSheet("font-weight:bold;padding:8px;")
        btn.clicked.connect(self._on_publish)
        layout.addWidget(btn, 6, 0, 1, 2)
        layout.setRowStretch(7, 1)
        return w

    def _build_batch_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)

        layout.addWidget(QLabel("文件列表:"))
        self.batch_list = QListWidget()
        self.batch_list.setAlternatingRowColors(True)
        layout.addWidget(self.batch_list)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("添加文件")
        add_btn.clicked.connect(self._batch_add_files)
        rm_btn = QPushButton("移除选中")
        rm_btn.clicked.connect(self._batch_remove_selected)
        clear_btn = QPushButton("清空")
        clear_btn.clicked.connect(self.batch_list.clear)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(rm_btn)
        btn_row.addStretch()
        btn_row.addWidget(clear_btn)
        layout.addLayout(btn_row)

        opt = QGridLayout()
        opt.addWidget(QLabel("状态:"), 0, 0)
        self.batch_status = QComboBox()
        self.batch_status.addItem("正式发布", "publish")
        self.batch_status.addItem("草稿", "draft")
        opt.addWidget(self.batch_status, 0, 1)

        opt.addWidget(QLabel("分类:"), 0, 2)
        self.batch_category = QComboBox()
        self.batch_category.addItem("不指定", None)
        opt.addWidget(self.batch_category, 0, 3)

        opt.addWidget(QLabel("标题策略:"), 1, 0)
        self.batch_title_mode = QComboBox()
        self.batch_title_mode.addItem("使用文件名作为标题", "filename")
        self.batch_title_mode.addItem("使用 Markdown 内部标题（无则文件名）", "md_title")
        self.batch_title_mode.addItem("自定义前缀 + 序号", "prefix")
        self.batch_title_mode.currentIndexChanged.connect(self._on_batch_title_mode_changed)
        opt.addWidget(self.batch_title_mode, 1, 1)

        opt.addWidget(QLabel("前缀:"), 1, 2)
        self.batch_prefix = QLineEdit()
        self.batch_prefix.setPlaceholderText("如：系列文章")
        self.batch_prefix.setEnabled(False)
        opt.addWidget(self.batch_prefix, 1, 3)
        layout.addLayout(opt)

        self.batch_gutenberg, self.batch_gutenberg_help, gb_row = self._make_gutenberg_row()
        layout.addLayout(gb_row)

        self.batch_strip_title = self._make_strip_title_checkbox()
        layout.addWidget(self.batch_strip_title)

        btn = QPushButton("🚀 批量发布")
        btn.setStyleSheet("font-weight:bold;padding:8px;")
        btn.clicked.connect(self._on_batch_publish)
        layout.addWidget(btn)
        return w

    def _build_update_tab(self):
        w = QWidget()
        layout = QGridLayout(w)
        layout.setColumnStretch(1, 1)

        layout.addWidget(QLabel("文章 ID:"), 0, 0)
        self.upd_id = QLineEdit()
        self.upd_id.setPlaceholderText("数字，如 4547")
        layout.addWidget(self.upd_id, 0, 1)

        layout.addWidget(QLabel("Markdown 文件:"), 1, 0)
        fr = QHBoxLayout()
        self.upd_file = QLineEdit()
        browse = QPushButton("浏览…")
        browse.clicked.connect(lambda: self._pick_file(self.upd_file))
        fr.addWidget(self.upd_file)
        fr.addWidget(browse)
        layout.addLayout(fr, 1, 1)

        layout.addWidget(QLabel("新标题 (可选):"), 2, 0)
        self.upd_title = QLineEdit()
        layout.addWidget(self.upd_title, 2, 1)

        self.upd_gutenberg, self.upd_gutenberg_help, gb_row = self._make_gutenberg_row()
        layout.addLayout(gb_row, 3, 1)

        self.upd_strip_title = self._make_strip_title_checkbox()
        layout.addWidget(self.upd_strip_title, 4, 0, 1, 2)

        btn = QPushButton("🔄 更新文章")
        btn.setStyleSheet("font-weight:bold;padding:8px;")
        btn.clicked.connect(self._on_update)
        layout.addWidget(btn, 5, 0, 1, 2)
        layout.setRowStretch(6, 1)
        return w

    def _build_delete_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)

        form = QGridLayout()
        form.addWidget(QLabel("文章 ID:"), 0, 0)
        self.del_id = QLineEdit()
        self.del_id.setPlaceholderText("数字，多个用逗号分隔，如 123, 456, 789")
        form.addWidget(self.del_id, 0, 1)
        layout.addLayout(form)

        btn = QPushButton("🗑️  删除文章")
        btn.setStyleSheet("font-weight:bold;padding:8px;color:#c00;")
        btn.clicked.connect(self._on_delete)
        layout.addWidget(btn)
        layout.addStretch()
        return w

    # ---------- 工具方法 ----------
    def _make_gutenberg_row(self):
        """创建「使用古腾堡块转换」勾选框 + 「什么是古腾堡？」说明按钮，返回 (勾选框, 按钮, 行布局)。"""
        cb = QCheckBox("使用古腾堡块转换")
        cb.setChecked(True)
        btn = QPushButton("什么是古腾堡？")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self._show_gutenberg_help)
        row = QHBoxLayout()
        row.addWidget(cb)
        row.addWidget(btn)
        row.addStretch()
        return cb, btn, row

    def _show_gutenberg_help(self):
        """弹出说明对话框：介绍古腾堡编辑器概念与勾选框勾选/取消的含义。"""
        QMessageBox.information(self, "什么是古腾堡编辑器？", GUTENBERG_HELP_TEXT)

    def _make_strip_title_checkbox(self):
        """创建「移除正文中的一级标题」勾选框（默认勾选）。

        勾选：发布/更新时截断 Markdown 开头的一级标题行（及后随空行），
        避免正文与网页标题重复；取消：保留正文中的一级标题。
        """
        cb = QCheckBox("移除正文中的一级标题，防止正文中也出现一次标题和网页上的标题重复出现了")
        cb.setChecked(True)
        return cb

    def _pick_file(self, target_edit):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 Markdown 文件", "", "Markdown (*.md);;所有文件 (*)"
        )
        if path:
            target_edit.setText(path)

    # ---------- 拖拽导入 Markdown ----------
    @staticmethod
    def _md_paths_from_mime(mime):
        """从拖拽数据中提取本地 .md 文件路径（忽略其他类型），保持拖入顺序。"""
        paths = []
        if not mime.hasUrls():
            return paths
        for url in mime.urls():
            if url.isLocalFile():
                # toLocalFile() 在 Windows 上可能返回正斜杠，规范化为本机分隔符，
                # 才能与「浏览」选择得到的路径一致（去重、显示都依赖这一点）
                path = os.path.normpath(url.toLocalFile())
                if path.lower().endswith(".md"):
                    paths.append(path)
        return paths

    def dragEnterEvent(self, event):
        """仅当拖入内容含 .md 文件时才接受拖放。"""
        if self._md_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        """部分平台拖拽移动时会重复询问，需与 dragEnterEvent 判定保持一致。"""
        if self._md_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        """放下文件：按当前所在 Tab 决定去向（拖到哪个页面就填到哪个页面）。

        - 批量发布页：追加到列表并停留原页；
        - 更新文章页：单个文件填入更新页并清空「文章 ID」（强制重新输入，防误更新）、
          不动「新标题」，多个文件无法一次更新，退回批量发布页；
        - 其他页：单个文件填入单篇发布页（并提取标题），多个文件进入批量发布页。
        """
        paths = self._md_paths_from_mime(event.mimeData())
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        current = self.tabs.currentWidget()

        # 批量发布页：任何数量都追加到列表，不切页
        if current is self.batch_tab:
            self._append_batch_files(paths)
            self._log(f"📥 已拖入 {len(paths)} 个文件到批量发布列表"
                      f"（去重后共 {self.batch_list.count()} 个）")
            return

        # 更新文章页：单个文件填入更新页，保持原标题不变（更新以内容为主）。
        # 同时清空文章 ID：强制用户重新输入一次，防止误更新启动时预填充的上一篇
        if current is self.update_tab and len(paths) == 1:
            self.upd_file.setText(paths[0])
            self.upd_id.clear()
            self._log(f"📥 已填入更新文件: {paths[0]}")
            self._log("⚠️ 已清空文章 ID，请手动填写要更新的文章 ID，避免误更新")
            return

        # 其他页 / 更新页拖入多个：单个 → 单篇发布页，多个 → 批量发布页
        if len(paths) > 1:
            self._append_batch_files(paths)
            self.tabs.setCurrentWidget(self.batch_tab)
            self._log(f"📥 已拖入 {len(paths)} 个文件到批量发布列表"
                      f"（去重后共 {self.batch_list.count()} 个）")
            return
        path = paths[0]
        self.pub_file.setText(path)
        self.tabs.setCurrentWidget(self.publish_tab)
        try:
            with open(path, "r", encoding="utf-8") as f:
                md = f.read()
        except (OSError, UnicodeDecodeError) as e:
            self._log(f"📥 已填入文件: {path}")
            self._log(f"❌ 读取失败，未能自动填充标题: {e}")
            return
        title = extract_leading_h1(md) or os.path.splitext(os.path.basename(path))[0]
        self.pub_title.setText(title)
        self._log(f"📥 已拖入: {path}")
        self._log(f"📝 自动填充标题: {title}")

    def _log(self, msg):
        """追加一条日志。警告（⚠️）用琥珀色、错误（❌）用红色（见 log_style）；
        消息中的 http(s) URL 会被转为可点击链接，其余文本做 HTML 转义，
        避免被 append 的富文本判定误解析（ANSI 色码一并剥除，防止控制符显示为乱码）。"""
        msg = strip_ansi(msg)
        parts = _URL_RE.split(msg)
        if len(parts) == 1:
            html_text = html.escape(msg)
        else:
            # 用 finditer 精确取回每个 URL，逐段转义文本并包成锚点
            chunks = []
            last = 0
            for m in _URL_RE.finditer(msg):
                chunks.append(html.escape(msg[last:m.start()]))
                url = html.escape(m.group(0), quote=True)
                chunks.append(f'<a href="{url}">{url}</a>')
                last = m.end()
            chunks.append(html.escape(msg[last:]))
            html_text = "".join(chunks)
        color = html_color(msg)
        if color:
            html_text = f'<span style="color: {color};">{html_text}</span>'
        self.log_view.append(html_text)
        self.log_view.ensureCursorVisible()

    def _status(self, msg):
        self.statusBar().showMessage(msg)

    def _print_history(self):
        """把 config.json 中的历史操作记录逐行打印到日志区（链接自动可点击）。"""
        for line in format_history(get_history()):
            self._log(line)

    def _clear_history(self):
        """清空历史操作记录（带二次确认弹窗，防误清空）。"""
        if QMessageBox.question(
            self, "确认清空历史",
            "确认清空全部历史操作记录？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        if clear_history():
            self._log("🗑️ 已清空历史操作记录")
        else:
            self._log("❌ 无法清空历史操作记录（config.json 不可写）")

    def _set_busy(self, busy):
        """忙碌时禁用所有 Tab 内控件"""
        for i in range(self.tabs.count()):
            self.tabs.widget(i).setEnabled(not busy)
        self.progress.setVisible(busy)

    def _start_worker(self, worker):
        """
        统一启动 worker 并安全管理其生命周期。
        关键：用 self._workers 持有 Python 引用，防止 GC 在线程仍运行时回收；
        连接 QThread 自带 finished（run() 真正返回后触发）做清理。
        """
        worker.finished.connect(self._on_thread_finished)
        self._workers.append(worker)
        worker.start()

    def _on_thread_finished(self):
        """QThread 真正结束后从列表清理引用（由 QThread.finished 触发）"""
        sender = self.sender()
        if sender is None:
            return
        try:
            self._workers.remove(sender)
        except ValueError:
            pass  # 已不在列表中

    def _wire_worker(self, worker):
        """连接业务信号 + 启动 worker"""
        worker.signals.log.connect(self._log)
        worker.signals.finished.connect(self._on_worker_finished)
        self._start_worker(worker)

    def _refresh_categories_async(self):
        """后台获取分类列表（不阻塞界面，不触发 busy）"""
        worker = Worker("list_categories")
        worker.signals.log.connect(self._log)
        worker.signals.categories_ready.connect(self._on_categories_ready)
        worker.signals.finished.connect(self._on_categories_loaded)
        self._start_worker(worker)

    def _check_update_async(self):
        """后台执行启动时的程序版本检查（用户侧更新提示，不阻塞界面）：
        有新版本/警告时日志区显示 emoji 提示（🔵/⚠️），无更新则只显示普通文字。"""
        worker = Worker("check_update")
        worker.signals.log.connect(self._log)
        worker.signals.finished.connect(self._on_categories_loaded)
        self._start_worker(worker)

    # ---------- 事件回调 ----------
    def _on_categories_ready(self, cats):
        self.categories = [(c["id"], c["name"]) for c in cats]
        # 默认选中的分类 ID：优先破事水(ID=5)，按 ID 找不到则按名称匹配
        default_id = None
        for cid, name in self.categories:
            if cid == DEFAULT_CATEGORY_ID or name == DEFAULT_CATEGORY_NAME:
                default_id = cid
                break
        for combo in (self.pub_category, self.batch_category):
            combo.clear()
            combo.addItem("不指定", None)
            selected_index = 0  # 默认停在"不指定"
            for idx, (cid, name) in enumerate(self.categories, start=1):
                combo.addItem(f"[{cid}] {name}", cid)
                if cid == default_id:
                    selected_index = idx
            combo.setCurrentIndex(selected_index)

    def _on_categories_loaded(self, ok, msg):
        # 仅状态提示，不改 busy（初始加载不阻塞界面）
        self._status(msg)

    def _on_worker_finished(self, ok, msg):
        self._log(msg)
        self._status("完成" if ok else "失败")
        self._set_busy(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        # 注意：不在此处清理 self._workers，QThread 自带 finished 信号
        # 会触发 deleteLater 安全回收；列表中的引用在 closeEvent 时统一处理

    def closeEvent(self, event):
        """
        窗口关闭前等待所有仍在运行的后台线程。
        注意：QThread.finished -> _on_thread_finished 会自动从列表移除
        已结束的 worker；关闭时列表中只剩仍在运行的。用 try/except
        保护对底层 C++ 对象的访问（可能已被 Python GC 部分回收）。
        """
        for w in list(self._workers):
            try:
                if w.isRunning():
                    w.wait(20000)  # 最多等 20s（匹配请求 timeout 15s）
                w.deleteLater()
            except RuntimeError:
                # C++ 对象已被回收，无需处理
                continue
        self._workers.clear()
        event.accept()

    def _on_batch_title_mode_changed(self, _idx):
        self.batch_prefix.setEnabled(self.batch_title_mode.currentData() == "prefix")

    def _on_publish(self):
        title = self.pub_title.text().strip()
        file = self.pub_file.text().strip()
        if not file or not os.path.isfile(file):
            QMessageBox.warning(self, "提示", "请选择有效的 Markdown 文件")
            return

        self._set_busy(True)
        worker = Worker("publish", {
            "title": title,  # 可为空：Worker 自动用 Markdown 一级标题或文件名
            "file": file,
            "status": self.pub_status.currentData(),
            "gutenberg": self.pub_gutenberg.isChecked(),
            "categories": [self.pub_category.currentData()] if self.pub_category.currentData() else None,
            "strip_h1": self.pub_strip_title.isChecked(),
            "author_id": self.author_id,
        })
        self._wire_worker(worker)
        worker.start()

    def _on_batch_publish(self):
        files = [self.batch_list.item(i).text() for i in range(self.batch_list.count())]
        if not files:
            QMessageBox.warning(self, "提示", "请添加至少一个文件")
            return

        title_mode = self.batch_title_mode.currentData()
        prefix = self.batch_prefix.text().strip()
        if title_mode == "prefix" and not prefix:
            QMessageBox.warning(self, "提示", "请填写标题前缀")
            return

        self._set_busy(True)
        self.progress.setRange(0, len(files))
        self.progress.setValue(0)
        worker = Worker("batch_publish", {
            "files": files,
            "status": self.batch_status.currentData(),
            "gutenberg": self.batch_gutenberg.isChecked(),
            "categories": [self.batch_category.currentData()] if self.batch_category.currentData() else None,
            "use_filename_as_title": title_mode == "filename",
            "use_md_title": title_mode == "md_title",
            "custom_title": prefix if title_mode == "prefix" else None,
            "strip_h1": self.batch_strip_title.isChecked(),
            "author_id": self.author_id,
        })
        self._wire_worker(worker)
        worker.signals.progress.connect(lambda cur, total: self.progress.setValue(cur))
        worker.start()

    def _batch_add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择多个 Markdown 文件", "", "Markdown (*.md);;所有文件 (*)"
        )
        self._append_batch_files(paths)

    def _append_batch_files(self, paths):
        """把文件路径追加到批量发布列表（已存在的路径不重复添加）。"""
        existing = {self.batch_list.item(i).text() for i in range(self.batch_list.count())}
        for path in paths:
            if path not in existing:
                self.batch_list.addItem(path)
                existing.add(path)

    def _batch_remove_selected(self):
        for item in self.batch_list.selectedItems():
            self.batch_list.takeItem(self.batch_list.row(item))

    def _on_update(self):
        id_str = self.upd_id.text().strip()
        file = self.upd_file.text().strip()
        if not id_str.isdigit():
            QMessageBox.warning(self, "提示", "文章 ID 必须为数字")
            return
        if not file or not os.path.isfile(file):
            QMessageBox.warning(self, "提示", "请选择有效的 Markdown 文件")
            return

        self._set_busy(True)
        worker = Worker("update", {
            "post_id": int(id_str),
            "file": file,
            "title": self.upd_title.text().strip() or None,
            "gutenberg": self.upd_gutenberg.isChecked(),
            "strip_h1": self.upd_strip_title.isChecked(),
            "author_id": self.author_id,
        })
        self._wire_worker(worker)
        worker.start()

    def _on_delete(self):
        raw = self.del_id.text().strip()
        if not raw:
            QMessageBox.warning(self, "提示", "请输入文章 ID")
            return
        # 按逗号分隔解析多个 ID
        parts = [s.strip() for s in raw.split(",") if s.strip()]
        ids = []
        bad = []
        for s in parts:
            if s.isdigit():
                ids.append(int(s))
            else:
                bad.append(s)
        if bad:
            QMessageBox.warning(self, "提示", f"文章 ID 必须为数字，无效项: {', '.join(bad)}")
            return
        if not ids:
            QMessageBox.warning(self, "提示", "请输入至少一个有效的文章 ID")
            return

        # 二次确认（显示全部 ID，数量多时截断展示）
        shown = ", ".join(str(i) for i in ids[:10])
        more = f" 等 {len(ids)} 篇" if len(ids) > 10 else ""
        if QMessageBox.question(
            self, "确认删除",
            f"确认删除文章 ID: {shown}{more}？\n此操作不可撤销！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return

        self._set_busy(True)
        self.progress.setRange(0, len(ids))
        self.progress.setValue(0)
        worker = Worker("delete", {"post_ids": ids, "author_id": self.author_id})
        self._wire_worker(worker)
        worker.signals.progress.connect(lambda cur, total: self.progress.setValue(cur))
        worker.start()


# ==================== 强制亮色主题 ====================
def apply_light_theme(app):
    """
    统一强制亮色主题：背景 #efefef，文字 #1e1e1e。
    关键：必须同时设置 Fusion 风格 + QPalette，否则在 Windows
    系统暗色主题下，Qt 会自动给文字染成白色，导致白字白底不可见。
    """
    # 1) Fusion 风格不带平台原生主题，不会跟随系统暗色模式
    app.setStyle("Fusion")

    # 2) 显式 QPalette
    # 配色：主背景 #efefef / 主文字 #1e1e1e
    #       输入区（日志/输入框/列表/下拉）白底 #ffffff + 暗字 #1e1e1e
    #       按钮：背景 #ffffff / 边框 #ccc / 文字 #1e1e1e
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#efefef"))            # 主背景
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#1e1e1e"))       # 标签等文字
    pal.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))             # 输入区背景（白）
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#f5f5f5"))    # 隔行变色
    pal.setColor(QPalette.ColorRole.Text, QColor("#1e1e1e"))             # 输入区文字（暗）
    pal.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))           # 按钮背景
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#1e1e1e"))      # 按钮文字
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#ff0000"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1e1e1e"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#efefef"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#3daee9"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.Link, QColor("#0066cc"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#888888"))
    # 禁用态：在各自背景上可读的灰色
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor("#999999"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#999999"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#999999"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor("#e8e8e8"))
    app.setPalette(pal)


# ==================== 入口 ====================
def main():
    # 强制 UTF-8 输出，防止 Windows 控制台中文乱码
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("wp_publisher_GUI")
    # 设置应用图标（Windows 任务栏需要 app 级图标）
    app.setWindowIcon(QIcon(resource_path("ico.png")))
    apply_light_theme(app)

    # 配置预检查：缺失/无效时弹出配置对话框引导填写（而非直接报错退出）；
    # 填写成功写入 config.json 后重新加载，直接进入主界面
    try:
        cfg = load_config()
    except ConfigError as e:
        dlg = ConfigDialog(str(e))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            sys.exit(0)  # 用户取消配置：不进入主界面
        try:
            cfg = load_config()
        except ConfigError as e2:
            QMessageBox.critical(None, "配置错误", str(e2))
            sys.exit(1)

    # 窗口标题显示作者 ID
    win = MainWindow(author_id=cfg["wp_user"])
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
