# coding = utf-8
# Arch   = manyArch
#
# @File name:       wp_publisher.py
# @brief:           WordPress Markdown Publisher
#                   通过 REST API 将 Markdown 文章发布到 WordPress
#                   使用 BeautifulSoup 解析器生成古腾堡兼容 HTML
#                   发布/更新成功后记录 last_publish 到 config.json，
#                   后续 update/delete 不带参数时自动复用上次记录
# @attention:       None
# @Author:          wyb
# @History:         2026-08-02          Create
# @History:         2026-09-12          Add last_publish reuse & delete confirm
# @History:         2026-09-13          Add history record (--history / --clean-history)

import os
import requests
import sys

from md_converter import convert as md_to_gutenberg_html
from md_converter import lint, normalize_markdown, extract_leading_h1, strip_leading_h1
from config_loader import (
    load_config, ConfigError, get_last_publish, save_last_publish, ensure_config_exists,
    get_history, add_history, clear_history, make_history_record, format_history,
)
from version_checker import check_and_report as check_version
from log_style import print_styled

# 凭据惰性加载：首次发起 API 请求时从 config.json 读取
# （这样 GUI 导入本模块时不会因配置缺失而崩溃，CLI 在执行命令时才报错退出）
WP_USER = None
WP_APP_PASSWORD = None


def _normalize_md_with_log(md_content: str) -> str:
    """
    解析前规范化 Markdown（2 空格嵌套列表自动对齐为 4 空格，不改源文件）。
    发生改动时打印提示；幂等，重复调用无副作用。
    """
    normalized = normalize_markdown(md_content)
    if normalized != md_content:
        n = sum(1 for a, b in zip(md_content.split('\n'), normalized.split('\n')) if a != b)
        print_styled(f"🛠️  已自动规范化 Markdown（{n} 处列表缩进，源文件未改动）")
    return normalized


def _ensure_config():
    """惰性加载 config.json，返回 (wp_user, wp_app_password)。"""
    global WP_USER, WP_APP_PASSWORD
    if WP_USER is None or WP_APP_PASSWORD is None:
        cfg = load_config()  # 配置缺失/无效时抛 ConfigError
        WP_USER = cfg["wp_user"]
        WP_APP_PASSWORD = cfg["wp_app_password"]
    return WP_USER, WP_APP_PASSWORD


def get_auth():
    """返回 requests 用的 auth 元组 (user, app_password)，供 CLI 与 GUI 复用。"""
    user, pwd = _ensure_config()
    return (user, pwd)


def publish_article(title, md_content, status="publish", gutenberg=True, categories=None, strip_h1=True):
    """发布文章到 WordPress"""
    # 移除开头一级标题（网页标题已由 title 字段展示，正文避免重复）；
    # 仅当开头存在独立 H1（后跟空行）时截断，不修改源文件
    if strip_h1:
        md_content = strip_leading_h1(md_content)
    # 发布前自动规范化（2 空格列表缩进 → 4 空格，不改源文件）
    md_content = _normalize_md_with_log(md_content)
    # 发布前 lint 检查
    issues = lint(md_content)
    errors = [e for e in issues if e.severity == "error"]
    warnings = [e for e in issues if e.severity == "warning"]

    if errors:
        print_styled("❌ Markdown 语法错误，取消发布：")
        for e in errors:
            print_styled(f"  {e}")
        return None

    if warnings:
        print_styled(f"⚠️  发现 {len(warnings)} 个语法警告：")
        for w in warnings:
            print_styled(f"  {w}")
        print_styled("（警告不影响发布，但建议修正）", level="warning")

    if gutenberg:
        html_content = md_to_gutenberg_html(md_content)
    else:
        import markdown
        html_content = markdown.markdown(md_content, extensions=['fenced_code', 'tables', 'toc', 'codehilite', 'sane_lists'])

    payload = {
        "title": title,
        "content": html_content,
        "status": status,
    }
    if categories:
        payload["categories"] = categories

    resp = requests.post("https://limitless.net.cn/index.php?rest_route=/wp/v2/posts", auth=get_auth(), headers={"Content-Type": "application/json"}, json=payload)

    if resp.status_code == 201:
        data = resp.json()
        print_styled(f"✅ 发布成功！")
        print_styled(f"   文章ID: {data['id']}")
        print_styled(f"   链接: {data['link']}")
        print_styled(f"   状态: {data['status']}")
        return data
    else:
        print_styled(f"❌ 发布失败: HTTP {resp.status_code}")
        print_styled(f"   {resp.text[:500]}", level="error")
        return None


def update_article(post_id, md_content, title=None, gutenberg=True, strip_h1=True):
    """更新已发布文章的内容（2026-09-04 新增，用于测试文迭代避免刷屏）"""
    # 与发布一致：默认移除开头一级标题，避免更新后正文标题重复出现
    if strip_h1:
        md_content = strip_leading_h1(md_content)
    # 更新前自动规范化（2 空格列表缩进 → 4 空格，不改源文件）
    md_content = _normalize_md_with_log(md_content)
    # 更新前 lint 检查（与发布同一道闸门）
    issues = lint(md_content)
    errors = [e for e in issues if e.severity == "error"]
    if errors:
        print_styled("❌ Markdown 语法错误，取消更新：")
        for e in errors:
            print_styled(f"  {e}")
        return None

    warnings = [e for e in issues if e.severity == "warning"]
    if warnings:
        print_styled(f"⚠️  发现 {len(warnings)} 个语法警告（不影响更新）：")
        for w in warnings:
            print_styled(f"  {w}")

    if gutenberg:
        html_content = md_to_gutenberg_html(md_content)
    else:
        import markdown
        html_content = markdown.markdown(md_content, extensions=['fenced_code', 'tables', 'toc', 'codehilite', 'sane_lists'])

    payload = {"content": html_content}
    if title:
        payload["title"] = title

    resp = requests.post(f"https://limitless.net.cn/index.php?rest_route=/wp/v2/posts/{post_id}",
                         auth=get_auth(),
                         headers={"Content-Type": "application/json"},
                         json=payload)

    if resp.status_code == 200:
        data = resp.json()
        print_styled("✅ 更新成功！")
        print_styled(f"   文章ID: {data['id']}")
        print_styled(f"   链接: {data['link']}")
        print_styled(f"   修改时间: {data['modified']}")
        return data
    else:
        print_styled(f"❌ 更新失败: HTTP {resp.status_code}")
        print_styled(f"   {resp.text[:500]}", level="error")
        return None


def list_categories():
    """列出所有分类"""
    resp = requests.get("https://limitless.net.cn/index.php?rest_route=/wp/v2/categories", auth=get_auth(), params={"per_page": 50})
    cats = resp.json()
    for c in cats:
        print_styled(f"  ID: {c['id']}  名称: {c['name']}  文章数: {c['count']}")


def post_url(post_id) -> str:
    """根据文章 ID 构造前台链接（删除操作无返回链接时用于历史记录）。"""
    return f"https://limitless.net.cn/?p={int(post_id)}"


def delete_post(post_id, force=True):
    """删除文章，成功返回 True，失败返回 False"""
    resp = requests.delete(f"https://limitless.net.cn/index.php?rest_route=/wp/v2/posts/{post_id}", auth=get_auth(), params={"force": "true" if force else "false"})
    if resp.status_code in (200, 201):
        print_styled(f"✅ 已删除文章 ID: {post_id}")
        return True
    else:
        print_styled(f"❌ 删除失败: {resp.status_code} {resp.text[:200]}")
        return False


# ==================== 命令行入口 ====================
def _print_article_context(md_file=None, title=None, post_id=None):
    """打印本次操作涉及的文章上下文（Markdown 文件、标题、文章 ID）。
    作者 ID 由命令入口统一打印，此处负责其余三项（有则显示）。"""
    if md_file:
        print_styled(f"📄 Markdown: {md_file}")
    if title:
        print_styled(f"📝 标题: {title}")
    if post_id is not None:
        print_styled(f"🆔 文章ID: {post_id}")


def _confirm_delete(post_id) -> bool:
    """删除前的二次确认：仅输入 y/Y 确认，默认 n 取消。
    待删文章上下文已由 _print_article_context 打印，此处只询问。"""
    try:
        ans = input(f"确认删除文章 ID {post_id} 吗？(y/N): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans == "y"


_VALUE_FLAGS = ("--title", "--md", "--category")
_BOOL_FLAGS = ("--draft", "--no-gutenberg", "--keep-title", "-y")


def _parse_flags(argv: list):
    """
    解析命令参数，返回 (位置参数列表, 旗标字典)。

    跳过值型旗标（--title/--md/--category）的值，避免把值误当位置参数。
    值型旗标缺少值时字典中记为 None。
    """
    positionals = []
    flags = {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in _VALUE_FLAGS:
            flags[a] = argv[i + 1] if i + 1 < len(argv) else None
            i += 2
        elif a in _BOOL_FLAGS:
            flags[a] = True
            i += 1
        else:
            positionals.append(a)
            i += 1
    return positionals, flags


def _resolve_md_file(positionals: list, flags: dict, usage: str) -> str:
    """确定 Markdown 文件路径：位置参数与 --md 二选一，冲突/缺失/过多时报错退出。"""
    md_file = flags.get("--md")
    if md_file:
        if positionals:
            print_styled("❌ 不要同时用位置参数和 --md 指定 Markdown 文件（二选一）")
            print_styled(f"   {usage}")
            sys.exit(1)
        return md_file
    if len(positionals) > 1:
        print_styled(f"❌ 位置参数过多（只接受一个 Markdown 文件路径）: {' '.join(positionals)}")
        print_styled(f"   {usage}")
        sys.exit(1)
    if not positionals:
        print_styled("❌ 缺少 Markdown 文件路径")
        print_styled(f"   {usage}")
        sys.exit(1)
    return positionals[0]


def _print_help():
    """打印命令行用法说明（--help / -h / 无参数时调用）。"""
    print_styled("用法: python wp_publisher.py <命令> [参数]")
    print_styled()
    print_styled("命令:")
    print_styled("  publish [<markdown_file>]   发布文章（成功后记录为 last_publish）")
    print_styled("    [--title <标题>]      指定文章标题；不指定则自动取 Markdown 开头")
    print_styled("                          一级标题，没有则用文件名（去后缀）")
    print_styled("    [--md <路径>]         显式指定 Markdown 文件路径（路径特殊时用）")
    print_styled("    [--keep-title]        保留正文开头的一级标题（默认自动移除，")
    print_styled("                          避免与网页标题重复）")
    print_styled("    [--draft]             保存为草稿而非直接发布")
    print_styled("    [--no-gutenberg]      使用标准 Markdown 而非古腾堡兼容 HTML")
    print_styled("    [--category <ID>]     指定文章分类 ID")
    print_styled("  update [<post_id>] [<markdown_file>]   更新已发布文章内容")
    print_styled("    不带参数：自动复用上次发布/更新的文章 ID 和 Markdown 文件")
    print_styled("    只给 <post_id>：Markdown 自动复用上次记录")
    print_styled("    [--title <标题>]      可选，同时修改标题")
    print_styled("    [--md <路径>]         显式指定 Markdown 文件路径")
    print_styled("    [--keep-title]        保留正文开头的一级标题（默认自动移除）")
    print_styled("  categories              列出所有分类")
    print_styled("  delete [<post_id>] [-y]   删除文章")
    print_styled("    不带参数：自动复用上次发布/更新的文章 ID")
    print_styled("    不带 -y 时要求输入 y 确认（默认 n 取消）")
    print_styled("  test <markdown_file>    只转换输出 HTML，不发布（调试用）")
    print_styled("  --history               格式化打印历史操作记录（标题/ID/作者/路径/时间/链接）")
    print_styled("  --clean-history         清空全部历史操作记录")
    print_styled("  -h, --help              显示本帮助信息")
    print_styled()
    print_styled("示例:")
    print_styled("  python wp_publisher.py publish article.md")
    print_styled("  python wp_publisher.py publish article.md --title '我的文章' --category 3")
    print_styled("  python wp_publisher.py publish --md article.md --keep-title")
    print_styled("  python wp_publisher.py update              # 用上次记录更新")
    print_styled("  python wp_publisher.py update 4547         # 用上次的 Markdown")
    print_styled("  python wp_publisher.py delete 4547 -y      # 跳过确认删除")
    print_styled("  python wp_publisher.py test article.md")
    print_styled("  python wp_publisher.py --history         # 查看历史操作记录")
    print_styled("  python wp_publisher.py --clean-history   # 清空历史操作记录")


def _main():
    # 打包后 Windows 控制台可能是 GBK，强制 UTF-8 防止 emoji 输出崩溃
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    # 启动即检查版本（含 --help/无参数分支）：有新版本蓝色提醒 + 下载链接，
    # 服务器版本低于本地/请求失败为黄色警告；无更新不着色。检查失败不影响主流程。
    check_version()

    if len(sys.argv) < 2 or sys.argv[1] in ("--help", "-h"):
        # 检查配置是否存在：不存在则生成模板并提醒用户配置（不校验内容是否已填写）
        created, config_path = ensure_config_exists()
        _print_help()
        if created:
            print_styled()
            print_styled(f"📝 检测到配置文件不存在，已生成模板：{config_path}", level="error")
            print_styled("   请填写 wp_user 和 wp_app_password 后，再使用 publish/update 等命令。", level="error")
        sys.exit(0 if sys.argv[1:] else 1)

    cmd = sys.argv[1]

    # 需要凭据的命令：日志中显示当前作者 ID（提前加载配置，便于及早发现配置错误）
    if cmd in ("publish", "update", "categories", "delete"):
        user, _ = get_auth()
        print_styled(f"👤 作者ID: {user}")

    if cmd == "publish":
        positionals, flags = _parse_flags(sys.argv[2:])
        usage = ("用法: python wp_publisher.py publish [<markdown_file>] "
                 "[--title <标题>] [--md <路径>] [--draft] [--no-gutenberg] "
                 "[--keep-title] [--category <ID>]")
        md_file = _resolve_md_file(positionals, flags, usage)
        title = flags.get("--title") or None
        status = "draft" if flags.get("--draft") else "publish"
        gutenberg = not flags.get("--no-gutenberg")
        keep_title = bool(flags.get("--keep-title"))

        categories = None
        if flags.get("--category"):
            try:
                categories = [int(flags["--category"])]
            except ValueError:
                print_styled(f"❌ 无效的分类 ID: {flags['--category']}")
                sys.exit(1)

        with open(md_file, 'r', encoding='utf-8') as f:
            md_content = f.read()

        # 未指定标题：优先用 Markdown 开头的一级标题，没有则用文件名（去后缀）
        if not title:
            title = extract_leading_h1(md_content) or os.path.splitext(os.path.basename(md_file))[0]
            print_styled(f"📝 未指定标题，自动使用: {title}")

        _print_article_context(md_file=md_file, title=title)

        result = publish_article(title, md_content, status=status, gutenberg=gutenberg,
                                 categories=categories, strip_h1=not keep_title)
        if result:
            if not save_last_publish(result["id"], md_file, title):
                print_styled("⚠️ 无法写入 last_publish 记录（config.json 不可写）")
            if not add_history(make_history_record("publish", title, result["id"], user, md_file,
                                                   result.get("link", ""))):
                print_styled("⚠️ 无法写入历史操作记录（config.json 不可写）")

    elif cmd == "test":
        # 只转换不发布，用于调试
        if len(sys.argv) < 3:
            print_styled("用法: python wp_publisher.py test <markdown_file>")
            sys.exit(1)
        with open(sys.argv[2], 'r', encoding='utf-8') as f:
            md_content = f.read()

        # 先自动规范化（2 空格列表缩进 → 4 空格，不改源文件）
        md_content = _normalize_md_with_log(md_content)

        # 再运行 lint
        issues = lint(md_content)
        if issues:
            print_styled("=== 语法检查 ===")
            for issue in issues:
                print_styled(f"  {issue}")
            print_styled()

        # 转换并输出
        html = md_to_gutenberg_html(md_content)
        print_styled("=== HTML 输出 ===")
        print(html)

    elif cmd == "update":
        positionals, flags = _parse_flags(sys.argv[2:])
        usage = ("用法: python wp_publisher.py update [<post_id>] [<markdown_file>] "
                 "[--md <路径>] [--title <标题>] [--keep-title]")
        if len(positionals) > 2:
            print_styled(f"❌ 位置参数过多: {' '.join(positionals)}")
            print_styled(f"   {usage}")
            sys.exit(1)

        # 参数省略：无参数全复用上次记录；只给 <post_id> 时 Markdown 复用上次记录
        last = get_last_publish()
        if positionals:
            if not positionals[0].isdigit():
                print_styled(f"❌ 无效的文章 ID: {positionals[0]}")
                sys.exit(1)
            post_id = int(positionals[0])
        else:
            if not last:
                print_styled("❌ 没有上次发布/更新记录，无法自动复用文章 ID。")
                print_styled(f"   {usage}")
                sys.exit(1)
            post_id = last["post_id"]
            print_styled(f"❄️ 使用上次发布的 post id = {post_id}")

        md_file = flags.get("--md")
        if len(positionals) == 2:
            if md_file:
                print_styled("❌ 不要同时用位置参数和 --md 指定 Markdown 文件（二选一）")
                print_styled(f"   {usage}")
                sys.exit(1)
            md_file = positionals[1]
        if not md_file:
            if not last:
                print_styled("❌ 没有上次发布/更新记录，无法自动复用 Markdown 文件。")
                print_styled(f"   {usage}")
                sys.exit(1)
            md_file = last["md_file"]
            print_styled(f"❄️ 使用上次发布的 Markdown文件 = {md_file}")

        title = flags.get("--title") or None
        keep_title = bool(flags.get("--keep-title"))

        _print_article_context(md_file=md_file, title=title or (last or {}).get("title"), post_id=post_id)

        with open(md_file, 'r', encoding='utf-8') as f:
            md_content = f.read()

        result = update_article(post_id, md_content, title=title, strip_h1=not keep_title)
        if result:
            new_title = result.get("title", title or "")
            if not save_last_publish(post_id, md_file, new_title):
                print_styled("⚠️ 无法写入 last_publish 记录（config.json 不可写）")
            if not add_history(make_history_record("update", new_title, post_id, user, md_file,
                                                   result.get("link", ""))):
                print_styled("⚠️ 无法写入历史操作记录（config.json 不可写）")

    elif cmd == "categories":
        print_styled("分类列表:")
        list_categories()

    elif cmd == "delete":
        # 无参数：自动复用上次发布/更新的文章 ID；-y 跳过二次确认（位置不限）
        args = [a for a in sys.argv[2:] if a != "-y"]
        force = len(args) != len(sys.argv[2:])
        md_file = title = None
        if not args:
            last = get_last_publish()
            if not last:
                print_styled("❌ 没有上次发布/更新记录，无法自动复用。")
                print_styled("   用法: python wp_publisher.py delete <post_id> [-y]")
                sys.exit(1)
            post_id = last["post_id"]
            md_file = last.get("md_file")
            title = last.get("title")
        else:
            raw_id = args[0]
            if not raw_id.isdigit():
                print_styled(f"❌ 无效的文章 ID: {raw_id}")
                sys.exit(1)
            post_id = int(raw_id)

        _print_article_context(md_file=md_file, title=title, post_id=post_id)
        if not force and not _confirm_delete(post_id):
            print_styled("已取消删除。")
            sys.exit(0)
        if delete_post(post_id):
            if not add_history(make_history_record("delete", title or "", post_id, user,
                                                   md_file or "", post_url(post_id))):
                print_styled("⚠️ 无法写入历史操作记录（config.json 不可写）")

    elif cmd == "--history":
        # 查看历史操作记录：无需凭据，先确保配置文件存在（缺失则生成模板）
        ensure_config_exists()
        for line in format_history(get_history()):
            print_styled(line)

    elif cmd == "--clean-history":
        # 清空历史操作记录：无需凭据
        ensure_config_exists()
        if clear_history():
            print_styled("🗑️ 已清空历史操作记录")
        else:
            print_styled("❌ 无法清空历史操作记录（config.json 不可写）")

    else:
        print_styled(f"未知命令: {cmd}", level="error")


if __name__ == "__main__":
    try:
        _main()
    except ConfigError as e:
        try:
            print_styled(f"❌ 配置错误：{e}")
        except Exception:
            # 极端情况下控制台连 emoji 都无法编码，退回纯文本
            print_styled(f"[配置错误] {e}", level="error")
        sys.exit(1)
