# coding = utf-8
# Arch   = manyArch
#
# @File name:       test_converter.py
# @brief:           Markdown → Gutenberg HTML 转换器自测试
#                   测试策略：
#                       1. 结构正确性测试：每个 Markdown 元素生成的 HTML 结构是否正确
#                       2. 嵌套测试：嵌套列表、引用内的段落等
#                       3. 边界条件：空输入、只有标题、代码块内含特殊字符等
#                       4. 古腾堡块完整性：每个块注释是否正确配对
#                       5. HTML 合法性：生成的 HTML 是否有标签嵌套错误
#                   运行：python3 test_converter.py
# @attention:       None
# @Author:          wyb
# @History:         2026-08-02          Create

import sys
import re
from md_converter import convert, lint, normalize_markdown, extract_leading_h1, strip_leading_h1


class TestResult:

    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []

    def ok(self, name):
        self.passed += 1
        print(f"  ✅ {name}")

    def fail(self, name, reason):
        self.failed += 1
        self.errors.append((name, reason))
        print(f"  ❌ {name}")
        print(f"     {reason}")

    def summary(self):
        total = self.passed + self.failed
        print(f"\n{'='*50}")
        print(f"总计: {total} | 通过: {self.passed} | 失败: {self.failed}")
        if self.errors:
            print(f"\n失败详情:")
            for name, reason in self.errors:
                print(f"  - {name}: {reason[:100]}")
        return self.failed == 0


def validate_block_balance(html: str) -> bool:
    """检查古腾堡块注释是否成对配对（用栈验证嵌套合法性）"""
    stack = []
    tokens = re.findall(r'<!-- (/?wp:[\w-]+)[^>]*-->', html)
    for token in tokens:
        if token.startswith('/'):
            block_name = token[1:] # /wp:xxx -> wp:xxx
            if not stack or stack[-1] != block_name:
                return False
            stack.pop()
        else:
            stack.append(token)

    return len(stack) == 0


def validate_html_tags(html: str) -> bool:
    """基本的 HTML 标签嵌套检查"""
    # 去掉注释
    clean = re.sub(r'<!--.*?-->', '', html, flags=re.S)

    # 收集所有标签
    tag_pattern = re.compile(r'<(/?)(\w+)[^>]*/?>')
    void_tags = {'br', 'hr', 'img', 'input', 'meta', 'link', 'area', 'base', 'col', 'embed', 'source', 'track', 'wbr'}

    stack = []
    for m in tag_pattern.finditer(clean):
        is_close = m.group(1) == '/'
        tag_name = m.group(2).lower()
        is_self_close = clean[m.start():m.end()].endswith('/>')

        if tag_name in void_tags:
            continue

        if is_close:
            if not stack or stack[-1] != tag_name:
                return False
            stack.pop()
        elif not is_self_close:
            stack.append(tag_name)

    return len(stack) == 0


def run_tests():
    r = TestResult()

    # ========== 1. 基础元素测试 ==========
    print("\n📌 1. 基础元素测试")

    # 1.1 标题
    html = convert("## 二级标题")
    if '<h2 class="wp-block-heading">' in html and 'wp:heading' in html:
        r.ok("二级标题")
    else:
        r.fail("二级标题", html)

    html = convert("# 一级标题")
    if '<h1 class="wp-block-heading">' in html:
        r.ok("一级标题")
    else:
        r.fail("一级标题", html)

    html = convert("### 三级标题")
    if '<h3 class="wp-block-heading">' in html:
        r.ok("三级标题")
    else:
        r.fail("三级标题", html)

    # 1.2 段落
    html = convert("这是一段普通文字。")
    if 'wp:paragraph' in html and '<p>' in html:
        r.ok("段落")
    else:
        r.fail("段落", html)

    # 1.3 段落含内联格式
    html = convert("这是 **加粗** 和 *斜体* 和 `代码`。")
    if '<strong>' in html and '<em>' in html and '<code>' in html:
        r.ok("段落内联格式")
    else:
        r.fail("段落内联格式", html)

    # 1.4 代码块
    html = convert("```python\nprint('hello')\n```")
    if 'wp:code' in html and 'wp-block-code' in html and 'print' in html:
        r.ok("代码块")
    else:
        r.fail("代码块", html)

    # 1.5 无序列表
    html = convert("- 项目1\n- 项目2\n- 项目3")
    if 'wp:list' in html and 'wp:list-item' in html and '<ul' in html:
        r.ok("无序列表")
    else:
        r.fail("无序列表", html)

    # 1.6 有序列表（原生 wp:list 块，2026-09-04 起可编辑）
    html = convert("1. 第一步\n2. 第二步\n3. 第三步")
    if 'wp:list {"ordered":true}' in html and '<ol class="wp-block-list">' in html and '<li>' in html:
        r.ok("有序列表")
    else:
        r.fail("有序列表", html)

    # 1.7 引用
    html = convert("> 这是一段引用。")
    if 'wp:quote' in html and 'wp-block-quote' in html and 'wp:paragraph' in html:
        r.ok("引用")
    else:
        r.fail("引用", html)

    # 1.8 表格
    html = convert("| A | B |\n|---|---|\n| 1 | 2 |")
    if 'wp:table' in html and 'wp-block-table' in html and '<table>' in html:
        r.ok("表格")
    else:
        r.fail("表格", html)

    # 1.8b 表格居中对齐（:---: → data-align + has-text-align-center）
    # 古腾堡只认 data-align / has-text-align-X class，不认 style="text-align"
    html = convert("| 名称 | 数值 |\n|:----:|:----:|\n| alpha | 1 |")
    if (html.count('data-align="center"') == 4
            and html.count('has-text-align-center') == 4
            and 'style="text-align:' not in html):
        r.ok("表格居中对齐")
    else:
        r.fail("表格居中对齐", html)

    # 1.8c 表格混合对齐（左/中/右各列独立）
    html = convert("| 左 | 中 | 右 |\n|:---|:---:|---:|\n| a | 1 | 2 |")
    if ('data-align="left"' in html and 'data-align="center"' in html
            and 'data-align="right"' in html
            and 'has-text-align-left' in html and 'has-text-align-center' in html
            and 'has-text-align-right' in html
            and 'style="text-align:' not in html):
        r.ok("表格混合对齐")
    else:
        r.fail("表格混合对齐", html)

    # 1.9 水平线
    html = convert("---")
    if 'wp:separator' in html:
        r.ok("水平线")
    else:
        r.fail("水平线", html)

    # ========== 2. 嵌套结构测试 ==========
    print("\n📌 2. 嵌套结构测试")

    # 2.1 嵌套列表（4空格缩进是 Markdown 标准）
    html = convert("- 外层1\n    - 内层1\n    - 内层2\n- 外层2")
    if validate_block_balance(html) and '<ul' in html and html.count('wp:list-item') >= 4:
        r.ok("嵌套列表")
    else:
        r.fail("嵌套列表", f"block_balance={validate_block_balance(html)}, list_items={html.count('wp:list-item')}")

    # 2.2 引用内多段落
    html = convert("> 第一段引用。\n>\n> 第二段引用。")
    if validate_block_balance(html) and html.count('wp:paragraph') >= 2:
        r.ok("引用多段落")
    else:
        r.fail("引用多段落", f"block_balance={validate_block_balance(html)}, paragraphs={html.count('wp:paragraph')}")

    # 2.3 有序列表后接无序列表（不合并）
    html = convert("1. 有序项1\n2. 有序项2\n\n- 无序项1\n- 无序项2")
    if '<ol' in html and '<ul' in html and validate_block_balance(html):
        r.ok("有序+无序列表不合并")
    else:
        r.fail("有序+无序列表不合并", f"ol={'<ol' in html}, ul={'<ul' in html}")

    # 2.4 列表项含内联格式（strong/code/em），li 必须单行
    # Bug 历史：li 内联元素间换行导致古腾堡报"无效内容"
    html = convert("1. 登录后台\n2. 进入 **用户 → 个人资料**\n3. 输入 `bot-publish` 名称")
    import re as _re
    li_blocks = _re.findall(r'<li>.*?</li>', html, re.S)
    all_single_line = all('\n' not in li for li in li_blocks) and len(li_blocks) == 3
    has_strong = '<strong>' in html
    has_code = '<code>' in html
    if all_single_line and has_strong and has_code and validate_block_balance(html):
        r.ok("列表项含内联格式(li单行)")
    else:
        r.fail("列表项含内联格式(li单行)", f"li_count={len(li_blocks)}, single_line={all_single_line}, strong={has_strong}, code={has_code}")

    # 2.5 列表项含多个内联元素（文本+strong+code混合）
    html = convert("- 前文字 **加粗** 后文字 `code` 尾文字")
    li_blocks = _re.findall(r'<li>.*?</li>', html, re.S)
    if len(li_blocks) == 1 and '\n' not in li_blocks[0] and '<strong>' in li_blocks[0] and '<code>' in li_blocks[0]:
        r.ok("列表项多内联元素(li单行)")
    else:
        r.fail("列表项多内联元素(li单行)", li_blocks[0] if li_blocks else "no li found")

    # 2.6 有序列表使用原生 wp:list 块（2026-09-04 第三轮修复）
    # Bug 历史：wp:html 包裹曾绕过兼容问题；根因是 <ol> 未带
    # {"ordered":true} 块属性与 wp-block-list class，编辑器校验失败。
    # 现在 ordered + class + start 同步进块 JSON，恢复可编辑性。
    html = convert("1. 第一项\n2. 第二项")
    has_ol_list = '<!-- wp:list {"ordered":true} -->' in html
    has_ol_class = '<ol class="wp-block-list">' in html
    no_wp_html = '<!-- wp:html -->' not in html
    has_list_item = '<!-- wp:list-item -->' in html
    if has_ol_list and has_ol_class and no_wp_html and has_list_item and validate_block_balance(html):
        r.ok("有序列表用wp:list原生块")
    else:
        r.fail("有序列表用wp:list原生块", f"ordered_json={has_ol_list}, class={has_ol_class}, no_html={no_wp_html}, item={has_list_item}")

    # 2.6b 有序列表 start 属性同步进块 JSON（数字跳跃场景）
    html = convert("5. 第五项\n6. 第六项")
    has_start_json = '{"ordered":true,"start":5}' in html
    has_start_attr = '<ol start="5" class="wp-block-list">' in html or '<ol class="wp-block-list" start="5">' in html
    if has_start_json and has_start_attr and validate_block_balance(html):
        r.ok("有序列表start属性同步")
    else:
        r.fail("有序列表start属性同步", f"json={has_start_json}, attr={has_start_attr}")

    # 2.7 无序列表仍使用 wp:list（正常工作）
    html = convert("- 第一项\n- 第二项")
    has_wp_list = '<!-- wp:list' in html
    has_ul = '<ul' in html
    no_wp_html = '<!-- wp:html -->' not in html
    if has_wp_list and has_ul and no_wp_html and validate_block_balance(html):
        r.ok("无序列表用wp:list")
    else:
        r.fail("无序列表用wp:list", f"wp:list={has_wp_list}, ul={has_ul}, no_wp_html={no_wp_html}")

    # ========== 3. 边界条件测试 ==========
    print("\n📌 3. 边界条件测试")

    # 3.1 空输入
    html = convert("")
    if html.strip() == "":
        r.ok("空输入")
    else:
        r.fail("空输入", f"output: {repr(html[:100])}")

    # 3.2 只有标题
    html = convert("# 标题")
    if validate_block_balance(html) and validate_html_tags(html):
        r.ok("只有标题")
    else:
        r.fail("只有标题", html)

    # 3.3 代码块内含 HTML 标签
    html = convert("```\n<div>test</div>\n<p>hello</p>\n```")
    # 代码块内的 HTML 应被转义，不应出现为真实标签
    if 'wp:code' in html and '&lt;div&gt;test&lt;/div&gt;' in html and '<div>test</div>' not in html:
        r.ok("代码块含HTML标签")
    else:
        r.fail("代码块含HTML标签", html)

    # 3.4 代码块内含引号和尖括号
    html = convert("```python\nx = \"hello > world\"\ny = a < b\n```")
    if 'wp:code' in html and 'hello' in html and 'world' in html:
        r.ok("代码块含特殊字符")
    else:
        r.fail("代码块含特殊字符", html)

    # 3.5 代码块内含引用语法
    html = convert("```python\n# > This looks like a quote\nprint('hi')\n```")
    if 'wp:code' in html and 'wp-block-quote' not in html:
        r.ok("代码块内引用语法不误判")
    else:
        r.fail("代码块内引用语法误判", html)

    # 3.6 代码块内含列表语法
    html = convert("```\n- not a list\n- not a list\n```")
    if 'wp:code' in html and 'wp:list' not in html:
        r.ok("代码块内列表语法不误判")
    else:
        r.fail("代码块内列表语法误判", html)

    # 3.7 多个代码块连续
    html = convert("```python\na=1\n```\n\n中间文字\n\n```python\nb=2\n```")
    # count('wp:code') returns 4 (2 open + 2 close), so check for 2 opens
    if html.count('<!-- wp:code -->') == 2 and '中间文字' in html:
        r.ok("连续代码块")
    else:
        r.fail("连续代码块", f"code_blocks={html.count('<!-- wp:code -->')}")

    # 3.8 代码块内含 HTML 标签（关键测试：HTML 不应被当作真实标签）
    html = convert("```html\n<p>这是段落</p>\n<h2>标题</h2>\n```")
    if ('wp:code' in html and '&lt;p&gt;' in html and '&lt;h2&gt;' in html and 'wp:heading' not in html and 'wp:paragraph' not in html.replace('wp:code', '')):
        r.ok("代码块内HTML不被误判为真实标签")
    else:
        r.fail("代码块内HTML不被误判为真实标签", f"has &lt;p&gt;={'&lt;p&gt;' in html}, has &lt;h2&gt;={'&lt;h2&gt;' in html}")

    # 3.9 代码块内含古腾堡块注释（不应被当作真实块注释）
    html = convert("```html\n<!-- wp:paragraph -->\n<p>test</p>\n<!-- /wp:paragraph -->\n```")
    if ('wp:code' in html and html.count('<!-- wp:code') == 1 and # 只有代码块自身的 wp:code
            html.count('<!-- wp:paragraph') == 0 and              # 不应有 paragraph 块
            '&lt;!-- wp:paragraph --&gt;' in html):
        r.ok("代码块内块注释不被误判")
    else:
        r.fail("代码块内块注释不被误判", f"wp:code_count={html.count('<!-- wp:code')}, wp:paragraph_count={html.count('<!-- wp:paragraph')}")

    # 3.10 代码块内含 Python 三引号字符串
    html = convert('```python\ndef foo():\n    """docstring"""\n    pass\n```')
    if 'wp:code' in html and 'docstring' in html and 'wp:paragraph' not in html:
        r.ok("代码块内Python三引号字符串")
    else:
        r.fail("代码块内Python三引号字符串", html[:200])

    # ========== 4. 古腾堡块完整性测试 ==========
    print("\n📌 4. 古腾堡块完整性测试")

    # 4.1 所有块注释配对
    test_cases = [
        ("标题+段落", "## 标题\n\n段落文字。"),
        ("完整文章", "## 标题\n\n段落1。\n\n```python\nprint(1)\n```\n\n- 列表项\n\n> 引用\n\n| A | B |\n|---|---|\n| 1 | 2 |"),
        ("嵌套列表", "- a\n    - b\n    - c\n- d"),
        ("多级标题", "# H1\n\n## H2\n\n### H3"),
        ("多段引用", "> 段1\n>\n> 段2"),
    ]

    for name, md in test_cases:
        html = convert(md)
        if validate_block_balance(html):
            r.ok(f"块配对: {name}")
        else:
            r.fail(f"块配对: {name}", "块注释不配对")

    # ========== 5. HTML 合法性测试 ==========
    print("\n📌 5. HTML 标签合法性测试")

    for name, md in test_cases:
        html = convert(md)
        if validate_html_tags(html):
            r.ok(f"标签合法: {name}")
        else:
            r.fail(f"标签合法: {name}", "HTML 标签嵌套错误")

    # ========== 6. 综合测试 ==========
    print("\n📌 6. 综合测试")

    full_article = r'''# 文章标题

## 第一节

这是一段普通文字，包含 **加粗**、*斜体* 和 `行内代码`。

### 代码示例

```python
def hello(name: str) -> None:
    """Say hello"""
    print(f"Hello, {name}!")
    # > This is not a quote
    return None
```

### 列表

无序列表：

- 项目一
- 项目二
  - 嵌套项 A
  - 嵌套项 B
- 项目三

有序列表：

1. 第一步
2. 第二步
3. 第三步

### 引用

> 这是一段引用。
>
> 引用的第二段。

### 表格

| 功能 | 状态 | 说明 |
|------|------|------|
| 解析 | ✅ | 正常 |
| 渲染 | ✅ | 正常 |
| 编辑 | ✅ | 可编辑 |

---

## 结束

以上就是全部内容。
'''

    html = convert(full_article)

    # 综合检查
    checks = {
        "标题 wp:heading": 'wp:heading' in html,
        "段落 wp:paragraph": 'wp:paragraph' in html,
        "代码块 wp:code": 'wp:code' in html,
        "列表 wp:list": 'wp:list' in html,
        "列表项 wp:list-item": 'wp:list-item' in html,
        "引用 wp:quote": 'wp:quote' in html,
        "表格 wp:table": 'wp:table' in html,
        "分隔线 wp:separator": 'wp:separator' in html,
        "代码块内不含 wp:quote": html.count('<!-- wp:quote') == 1, # 只有真正的引用块
        "代码块内不含 span 标签": '<span' not in html,               # codehilite span 被剥离
    }

    for name, result in checks.items():
        if result:
            r.ok(f"综合: {name}")
        else:
            r.fail(f"综合: {name}", f"检查失败")

    # 最终整体检查
    if validate_block_balance(html) and validate_html_tags(html):
        r.ok("综合: 整体结构和标签合法")
    else:
        r.fail("综合: 整体结构和标签合法", f"balance={validate_block_balance(html)}, tags={validate_html_tags(html)}")

    # ========== 7. Markdown 语法检查（lint）测试 ==========
    print("\n📌 7. Markdown 语法检查测试")

    # 7.1 正常 Markdown 无报错
    issues = lint("## 标题\n\n正常段落。\n\n- 列表项")
    if len(issues) == 0:
        r.ok("正常Markdown无报错")
    else:
        r.fail("正常Markdown无报错", f"发现 {len(issues)} 个问题: {[str(i) for i in issues]}")

    # 7.2 代码块未闭合
    issues = lint("```python\nprint(1)")
    errors = [e for e in issues if e.severity == "error"]
    if len(errors) == 1 and "未闭合" in errors[0].message:
        r.ok("代码块未闭合检测")
    else:
        r.fail("代码块未闭合检测", f"errors={len(errors)}")

    # 7.3 标题#后无空格
    issues = lint("##标题无空格\n\n段落。")
    warnings = [e for e in issues if "缺少空格" in e.message]
    if len(warnings) >= 1:
        r.ok("标题#后无空格检测")
    else:
        r.fail("标题#后无空格检测", f"warnings={len(warnings)}")

    # 7.4 标题超过6级
    issues = lint("####### 七级标题\n\n段落。")
    errors = [e for e in issues if e.severity == "error" and "超过" in e.message]
    if len(errors) >= 1:
        r.ok("标题层级超过6检测")
    else:
        r.fail("标题层级超过6检测", f"errors={len(errors)}")

    # 7.5 空链接
    issues = lint("[链接文本]()")
    warnings = [e for e in issues if "空链接" in e.message]
    if len(warnings) >= 1:
        r.ok("空链接检测")
    else:
        r.fail("空链接检测", f"warnings={len(warnings)}")

    # 7.6 空图片
    issues = lint("![alt text]()")
    warnings = [e for e in issues if "空图片" in e.message]
    if len(warnings) >= 1:
        r.ok("空图片检测")
    else:
        r.fail("空图片检测", f"warnings={len(warnings)}")

    # 7.7 嵌套列表2空格缩进
    issues = lint("- 外层\n  - 内层")
    warnings = [e for e in issues if "2 空格" in e.message]
    if len(warnings) >= 1:
        r.ok("嵌套列表2空格缩进检测")
    else:
        r.fail("嵌套列表2空格缩进检测", f"warnings={len(warnings)}")

    # 7.8 正常嵌套列表4空格无报错
    issues = lint("- 外层\n    - 内层")
    indent_issues = [e for e in issues if "2 空格" in e.message]
    if len(indent_issues) == 0:
        r.ok("4空格缩进不报错")
    else:
        r.fail("4空格缩进不报错", f"issues={len(indent_issues)}")

    # 7.9 代码块内 # 不被误判为标题
    issues = lint("```python\n# comment\nprint(1)\n```")
    heading_issues = [e for e in issues if "标题" in e.message]
    if len(heading_issues) == 0:
        r.ok("代码块内#不误判为标题")
    else:
        r.fail("代码块内#不误判为标题", f"issues={len(heading_issues)}")

    # 7.10 代码块未闭合时 convert 抛出异常
    try:
        convert("```python\nprint(1)")
        r.fail("未闭合代码块应报错", "convert 未抛出异常")
    except ValueError as e:
        if "语法错误" in str(e):
            r.ok("未闭合代码块convert抛异常")
        else:
            r.fail("未闭合代码块convert抛异常", f"异常消息不对: {e}")

    # 7.11 行内代码反引号不配对
    issues = lint("这是 `未闭合的行内代码")
    backtick_issues = [e for e in issues if "反引号" in e.message]
    if len(backtick_issues) >= 1:
        r.ok("行内代码反引号不配对检测")
    else:
        r.fail("行内代码反引号不配对检测", f"issues={len(backtick_issues)}")

    # 7.12 正常行内代码不报错
    issues = lint("这是 `正常的行内代码` 文字。")
    backtick_issues = [e for e in issues if "反引号" in e.message]
    if len(backtick_issues) == 0:
        r.ok("正常行内代码不报错")
    else:
        r.fail("正常行内代码不报错", f"issues={len(backtick_issues)}")

    # 7.13 引用块之间用空行分隔 → 警告（CommonMark 会合并，渲染可能不一致）
    issues = lint("> 引用一\n\n> 引用二")
    bq_issues = [e for e in issues if "引用块之间用空行分隔" in e.message]
    if (len(bq_issues) == 1
            and bq_issues[0].severity == "warning"
            and bq_issues[0].line == 1):
        r.ok("引用块间空行警告")
    else:
        r.fail("引用块间空行警告", f"issues={[str(e) for e in issues]}")

    # 7.14 引用块内用 > 空行表示多段落 → 不警告
    issues = lint("> 第一段\n>\n> 第二段")
    bq_issues = [e for e in issues if "引用块之间用空行分隔" in e.message]
    if len(bq_issues) == 0:
        r.ok("引用块内>空行不警告")
    else:
        r.fail("引用块内>空行不警告", f"issues={[str(e) for e in issues]}")

    # 7.15 代码块内的引用空行 → 不警告
    issues = lint("```\n> 引用一\n\n> 引用二\n```")
    bq_issues = [e for e in issues if "引用块之间用空行分隔" in e.message]
    if len(bq_issues) == 0:
        r.ok("代码块内引用空行不警告")
    else:
        r.fail("代码块内引用空行不警告", f"issues={[str(e) for e in issues]}")

    # 7.16 连续三个引用块（两处空行）→ 两条警告，行号准确
    issues = lint("> 引用一\n\n> 引用二\n\n> 引用三")
    bq_issues = [e for e in issues if "引用块之间用空行分隔" in e.message]
    lines = [e.line for e in bq_issues]
    if len(bq_issues) == 2 and lines == [1, 3]:
        r.ok("多处引用块空行逐处警告")
    else:
        r.fail("多处引用块空行逐处警告", f"issues={[str(e) for e in issues]}")

    # ========== 8. mermaid 测试 ==========
    print("\n📌 8. mermaid 测试")

    # 8.1 基础 mermaid 代码块
    html = convert("```mermaid\ngraph TD\n  A-->B\n```")
    if ('<div class="mermaid">' in html and '<!-- wp:html -->' in html and '<!-- wp:code -->' not in html and 'graph TD' in html):
        r.ok("基础mermaid块")
    else:
        r.fail("基础mermaid块", html)

    # 8.2 mermaid 含尖括号转义（->> 不应被解析为 HTML 标签）
    # 输出中 > 应转义为 > 实体（& 字符用 chr(38) 构造）
    html = convert("```mermaid\nsequenceDiagram\n  A->>B: hello\n```")
    gt_entity = chr(38) + 'gt;'
    escaped_arrow = 'A-' + gt_entity + gt_entity + 'B: hello'
    if escaped_arrow in html and 'A->>B' not in html:
        r.ok("mermaid尖括号转义")
    else:
        r.fail("mermaid尖括号转义", html)

    # 8.3 多个 mermaid 与普通代码块混合
    html = convert("```python\nx=1\n```\n\n```mermaid\ngraph LR\n  A-->B\n```\n\n```plain\nplain text\n```")
    if ('<div class="mermaid">' in html and html.count('<!-- wp:code -->') == 2 and 'graph LR' in html and 'A--' + chr(38) + 'gt;B' in html):
        r.ok("mermaid与普通代码块混合")
    else:
        r.fail("mermaid与普通代码块混合", html)

    # 8.4 mermaid 块配对与标签合法
    html = convert("## 标题\n\n```mermaid\ngraph TD\n  A[开始] --> B{判断}\n```\n\n正文")
    if validate_block_balance(html) and validate_html_tags(html):
        r.ok("mermaid块配对与标签合法")
    else:
        r.fail("mermaid块配对与标签合法", f"balance={validate_block_balance(html)}, tags={validate_html_tags(html)}")

    # 8.5 mermaid 内容不被误判为 markdown 结构
    html = convert("```mermaid\ngraph TD\n  A --> B\n  B --> C\n```")
    if ('A --' + chr(38) + 'gt; B' in html and 'wp:list' not in html and '<!-- wp:code -->' not in html):
        r.ok("mermaid内容不被误判")
    else:
        r.fail("mermaid内容不被误判", html)

    # 8.6 mermaid 中文内容
    html = convert("```mermaid\ngraph TD\n  A[开始] --> B{判断}\n  B -->|是| C[结束]\n```")
    if ('A[开始]' in html and 'B{判断}' in html and 'B --' + chr(38) + 'gt;|是| C[结束]' in html):
        r.ok("mermaid中文内容")
    else:
        r.fail("mermaid中文内容", html)

    # ========== 9. 数学公式测试 ==========
    # 背景：python-markdown 会把 \( \) 的反斜杠当转义符消费掉，
    # 导致 MathJax 分隔符丢失、公式退化为裸括号（2026-09-04 实测发布 bug）
    print("\n📌 9. 数学公式测试")

    amp = chr(38)
    bs = chr(92)  # 反斜杠

    # 9.1 单反斜杠行内公式（MathJax 标准写法）——核心回归测试
    html = convert("质能方程 \\( E = mc^2 \\) 表达式。")
    expected = amp + '#92;( E = mc^2 ' + amp + '#92;)'
    if expected in html:
        r.ok("单反斜杠行内公式保留")
    else:
        r.fail("单反斜杠行内公式保留", html)

    # 9.2 双反斜杠行内公式（历史写法，见 4432 号文章）
    html = convert("力 \\( F = ma \\) 方程。")
    expected = amp + '#92;( F = ma ' + amp + '#92;)'
    if expected in html:
        r.ok("双反斜杠行内公式兼容")
    else:
        r.fail("双反斜杠行内公式兼容", html)

    # 9.3 行间公式（跨行）
    html = convert("行间：\n\n\\[\n\\int_{-\\infty}^{\\infty} e^{-x^2} \\, dx = \\sqrt{\\pi}\n\\]\n\n结束。")
    expected_open = amp + '#92;['
    expected_close = amp + '#92;]'
    if (expected_open in html and expected_close in html
            and 'int_' in html and 'sqrt' in html
            and html.count(expected_open) >= 1):
        r.ok("行间公式跨行保留")
    else:
        r.fail("行间公式跨行保留", html)

    # 9.4 公式内特殊字符 < 转义（不等式场景）
    html = convert("若 \\( x < y \\) 则成立。")
    lt_entity = amp + 'lt;'
    if (amp + '#92;( x ' + lt_entity + ' y ' + amp + '#92;)' in html):
        r.ok("公式内尖括号转义")
    else:
        r.fail("公式内尖括号转义", html)

    # 9.5 公式内 & 转义（LaTeX 对齐符）
    html = convert("对齐 \\( a & b \\) 测试。")
    amp_entity = amp + 'amp;'
    if (amp + '#92;( a ' + amp_entity + ' b ' + amp + '#92;)' in html):
        r.ok("公式内and符转义")
    else:
        r.fail("公式内and符转义", html)

    # 9.6 表格单元格内的公式
    html = convert("| 参数 | 值 |\n|------|----|\n| \\( P_{fa} \\) | 1e-6 |")
    if (amp + '#92;( P_{fa} ' + amp + '#92;)' in html and 'wp:table' in html):
        r.ok("表格内公式保留")
    else:
        r.fail("表格内公式保留", html)

    # 9.7 公式与反斜杠命令（LaTeX 命令的 \ 不被吃）
    html = convert("欧拉 \\( e^{i\\pi} + 1 = 0 \\) 公式。")
    if (amp + '#92;( e^{i' + bs + 'pi} + 1 = 0 ' + amp + '#92;)' in html):
        r.ok("LaTeX命令反斜杠保留")
    else:
        r.fail("LaTeX命令反斜杠保留", html)

    # 9.8 同一段多个公式
    html = convert("\\( a \\) 与 \\( b \\) 与 \\( c \\)。")
    expected = (amp + '#92;( a ' + amp + '#92;)' in html
                and amp + '#92;( b ' + amp + '#92;)' in html
                and amp + '#92;( c ' + amp + '#92;)' in html)
    if expected:
        r.ok("段落内多公式")
    else:
        r.fail("段落内多公式", html)

    # ========== 10. GFM 扩展语法测试（2026-09-04 修复批次） ==========
    print("\n📌 10. GFM 扩展语法测试")

    # 10.1 删除线 ~~xx~~ → <del>
    html = convert("~~已废弃~~ 的功能。")
    if ('<del>已废弃</del>' in html):
        r.ok("删除线渲染")
    else:
        r.fail("删除线渲染", html)

    # 10.2 高亮 ==xx== → <mark>
    html = convert("==重点内容== 标记。")
    if ('<mark>重点内容</mark>' in html):
        r.ok("高亮渲染")
    else:
        r.fail("高亮渲染", html)

    # 10.3 任务列表 [x] → checked checkbox
    html = convert("- [x] 已完成\n- [ ] 待办")
    if ('type="checkbox"' in html and 'checked="checked"' in html
            and '[x]' not in html and '[ ]' not in html):
        r.ok("任务列表勾选框")
    else:
        r.fail("任务列表勾选框", html)

    # 10.4 任务列表走 wp:html 块（古腾堡 list 块会剥 input）
    html = convert("- [ ] 任务A\n- [ ] 任务B")
    if ('<!-- wp:html -->' in html and 'wp:list' not in html and 'task-list' in html):
        r.ok("任务列表wp:html包裹")
    else:
        r.fail("任务列表wp:html包裹", html)

    # 10.5 普通列表不受任务列表转换影响
    html = convert("- 普通项A\n- 普通项B")
    if ('wp:list' in html and 'checkbox' not in html and 'task-list' not in html):
        r.ok("普通列表不受影响")
    else:
        r.fail("普通列表不受影响", html)

    # 10.6 列表项内嵌代码块（superfences 嵌套能力）
    md = "- 说明：\n\n    ```python\n    print(1)\n    ```\n\n- 后项\n"
    html = convert(md)
    if ('wp:list' in html and 'wp:code' in html and 'print(1)' in html
            and '<p><code>' not in html):
        r.ok("列表项内嵌代码块")
    else:
        r.fail("列表项内嵌代码块", html)

    # 10.7 脚注角标无链接（去跳转）
    html = convert("正文[^1]。\n\n[^1]: 脚注内容。")
    if ('<sup' in html and 'footnote-ref' not in html
            and 'href="#fn:' not in html and '>1</sup>' in html):
        r.ok("脚注角标去链接")
    else:
        r.fail("脚注角标去链接", html)

    # 10.8 脚注返回箭头删除
    html = convert("正文[^1]。\n\n[^1]: 脚注内容。")
    if ('footnote-backref' not in html and 'href="#fnref:' not in html
            and '↩' not in html and '脚注内容' in html):
        r.ok("脚注返回箭头删除")
    else:
        r.fail("脚注返回箭头删除", html)

    # 10.9 松散列表段落剥壳（li 内 p → 内联）
    html = convert("- 项一\n\n- 项二\n")
    if ('<li>项二</li>' in html and '<li><p>' not in html):
        r.ok("松散列表段落剥壳")
    else:
        r.fail("松散列表段落剥壳", html)

    # ========== 11. 解析前规范化测试（2026-09-12 新增） ==========
    # 背景：python-markdown 把 0-3 空格 + 标记判为同级项、4-7 空格判为嵌套项，
    # 2 空格嵌套列表会被拍平为同级项（渲染 bug）。normalize_markdown 在解析前
    # 按"2 空格 = 一级"约定把列表项缩进 ×2 对齐为 4 空格单位（不改源文件）。
    print("\n📌 11. 解析前规范化测试")

    # 11.1 基本 2 空格嵌套 → 4 空格
    md = "- 外层1\n  - 内层1\n  - 内层2\n- 外层2"
    expected = "- 外层1\n    - 内层1\n    - 内层2\n- 外层2"
    if normalize_markdown(md) == expected:
        r.ok("基本2空格嵌套对齐")
    else:
        r.fail("基本2空格嵌套对齐", repr(normalize_markdown(md)))

    # 11.2 多级 2 空格（0/2/4 → 0/4/8）
    md = "- a\n  - b\n    - c\n- d"
    expected = "- a\n    - b\n        - c\n- d"
    if normalize_markdown(md) == expected:
        r.ok("多级2空格嵌套对齐")
    else:
        r.fail("多级2空格嵌套对齐", repr(normalize_markdown(md)))

    # 11.3 纯 4 空格列表不动（正确列表保护）
    md = "- a\n    - b\n    - c\n- d"
    if normalize_markdown(md) == md:
        r.ok("纯4空格列表不动")
    else:
        r.fail("纯4空格列表不动", repr(normalize_markdown(md)))

    # 11.4 孤儿 2 空格列表不动（无 0 缩进锚点，避免变代码块）
    md = "  - orphan1\n  - orphan2"
    if normalize_markdown(md) == md:
        r.ok("孤儿2空格列表不动")
    else:
        r.fail("孤儿2空格列表不动", repr(normalize_markdown(md)))

    # 11.5 混合 2/4 空格 → 整个 run 按 2 空格约定 ×2
    md = "- a\n    - b\n  - c\n- d"
    expected = "- a\n        - b\n    - c\n- d"
    if normalize_markdown(md) == expected:
        r.ok("混合2/4空格按2空格约定×2")
    else:
        r.fail("混合2/4空格按2空格约定×2", repr(normalize_markdown(md)))

    # 11.6 围栏代码块内 2 空格列表不动
    md = "```python\n  - not a list\n```"
    if normalize_markdown(md) == md:
        r.ok("围栏代码块内不动")
    else:
        r.fail("围栏代码块内不动", repr(normalize_markdown(md)))

    # 11.7 mermaid 围栏内不动
    md = "```mermaid\ngraph TD\n  A-->B\n```"
    if normalize_markdown(md) == md:
        r.ok("mermaid围栏内不动")
    else:
        r.fail("mermaid围栏内不动", repr(normalize_markdown(md)))

    # 11.8 块引用内 2 空格嵌套 → 修正并保留前缀
    md = "> - 外层\n>   - 内层"
    expected = "> - 外层\n>     - 内层"
    if normalize_markdown(md) == expected:
        r.ok("块引用内嵌套对齐")
    else:
        r.fail("块引用内嵌套对齐", repr(normalize_markdown(md)))

    # 11.9 有序列表 2 空格嵌套
    md = "1. 第一步\n  1. 子项A\n  2. 子项B\n2. 第二步"
    expected = "1. 第一步\n    1. 子项A\n    2. 子项B\n2. 第二步"
    if normalize_markdown(md) == expected:
        r.ok("有序列表2空格嵌套对齐")
    else:
        r.fail("有序列表2空格嵌套对齐", repr(normalize_markdown(md)))

    # 11.10 任务列表 2 空格嵌套
    md = "- [x] 外层\n  - [ ] 内层"
    expected = "- [x] 外层\n    - [ ] 内层"
    if normalize_markdown(md) == expected:
        r.ok("任务列表2空格嵌套对齐")
    else:
        r.fail("任务列表2空格嵌套对齐", repr(normalize_markdown(md)))

    # 11.11 幂等性（重复规范化无变化）
    md = "- a\n  - b\n    - c\n- d"
    once = normalize_markdown(md)
    if normalize_markdown(once) == once:
        r.ok("规范化幂等")
    else:
        r.fail("规范化幂等", repr(normalize_markdown(once)))

    # 11.12 段落续行不动（非列表项行不参与重排）
    md = "- 项一\n  续行文字\n- 项二"
    if normalize_markdown(md) == md:
        r.ok("段落续行不动")
    else:
        r.fail("段落续行不动", repr(normalize_markdown(md)))

    # 11.13 空行分隔的松散续接（2 空格项仍按约定对齐）
    md = "- a\n\n  - b"
    expected = "- a\n\n    - b"
    if normalize_markdown(md) == expected:
        r.ok("松散列表空行续接对齐")
    else:
        r.fail("松散列表空行续接对齐", repr(normalize_markdown(md)))

    # 11.14 空行后的新段落中断 run（后续 2 空格列表不误改）
    md = "- a\n\n段落\n\n  - b"
    if normalize_markdown(md) == md:
        r.ok("空行后新段落中断run")
    else:
        r.fail("空行后新段落中断run", repr(normalize_markdown(md)))

    # 11.15 convert 集成：2 空格嵌套文章输出真正的嵌套 ul
    html = convert("- 外层1\n  - 内层1\n  - 内层2\n- 外层2")
    if html.count('<ul class="wp-block-list">') == 2 and validate_block_balance(html):
        r.ok("convert集成：2空格嵌套输出嵌套ul")
    else:
        r.fail("convert集成：2空格嵌套输出嵌套ul", f"ul_count={html.count('<ul class=\"wp-block-list\">')}, balance={validate_block_balance(html)}")

    # 11.16 lint 仍能警告原始 2 空格文本（回归：lint 独立于规范化）
    issues = lint("- 外层\n  - 内层")
    indent_issues = [e for e in issues if "2 空格" in e.message]
    if len(indent_issues) >= 1:
        r.ok("lint仍警告原始2空格文本")
    else:
        r.fail("lint仍警告原始2空格文本", f"issues={len(indent_issues)}")

    # ========== 12. 开头一级标题提取/截断测试（2026-09-13 新增） ==========
    # 背景：网页标题由 post title 展示，正文再出现一次一级标题会重复。
    # extract_leading_h1 提取开头 H1 作为缺省标题；strip_leading_h1 在
    # "开头独立 H1（后跟空行或 EOF）"时截断该行及后随空行。
    print("\n📌 12. 开头一级标题提取/截断测试")

    # 12.1 提取：标准开头 H1
    if extract_leading_h1("# 我的标题\n\n正文") == "我的标题":
        r.ok("提取开头H1文本")
    else:
        r.fail("提取开头H1文本", repr(extract_leading_h1("# 我的标题\n\n正文")))

    # 12.2 提取：H2 不是 H1 → None
    if extract_leading_h1("## 二级标题\n\n正文") is None:
        r.ok("H2不算一级标题")
    else:
        r.fail("H2不算一级标题", repr(extract_leading_h1("## 二级标题\n\n正文")))

    # 12.3 提取：允许前导空行
    if extract_leading_h1("\n\n# 标题\n\n正文") == "标题":
        r.ok("前导空行后提取H1")
    else:
        r.fail("前导空行后提取H1", repr(extract_leading_h1("\n\n# 标题\n\n正文")))

    # 12.4 提取：开头是代码围栏 → None（避免把代码内 # 当标题）
    if extract_leading_h1("```\n# not a title\n```\n\n正文") is None:
        r.ok("围栏开头不算标题")
    else:
        r.fail("围栏开头不算标题", repr(extract_leading_h1("```\n# not a title\n```\n\n正文")))

    # 12.5 提取：正文在前 → None（只认开头标题）
    if extract_leading_h1("正文开头\n\n# 后文标题") is None:
        r.ok("非开头H1不提取")
    else:
        r.fail("非开头H1不提取", repr(extract_leading_h1("正文开头\n\n# 后文标题")))

    # 12.6 提取：全空文本 → None
    if extract_leading_h1("\n\n  ") is None:
        r.ok("空文本返回None")
    else:
        r.fail("空文本返回None", repr(extract_leading_h1("\n\n  ")))

    # 12.7 截断：标准「H1 + 空行 + 正文」
    if strip_leading_h1("# 我的标题\n\n正文内容。") == "正文内容。":
        r.ok("标准H1+空行截断")
    else:
        r.fail("标准H1+空行截断", repr(strip_leading_h1("# 我的标题\n\n正文内容。")))

    # 12.8 截断：H1 后无空行（正文紧贴）→ 不截断
    md = "# 标题\n正文紧贴。"
    if strip_leading_h1(md) == md:
        r.ok("无空行不截断")
    else:
        r.fail("无空行不截断", repr(strip_leading_h1(md)))

    # 12.9 截断：只有标题 → 空串
    if strip_leading_h1("# 标题") == "":
        r.ok("仅标题截断为空")
    else:
        r.fail("仅标题截断为空", repr(strip_leading_h1("# 标题")))

    # 12.10 截断：H2 开头 → 原样
    md = "## 二级标题\n\n正文"
    if strip_leading_h1(md) == md:
        r.ok("H2开头不动")
    else:
        r.fail("H2开头不动", repr(strip_leading_h1(md)))

    # 12.11 截断：围栏开头 → 原样
    md = "```python\n# comment\n```\n\n正文"
    if strip_leading_h1(md) == md:
        r.ok("围栏开头不动")
    else:
        r.fail("围栏开头不动", repr(strip_leading_h1(md)))

    # 12.12 截断：前导空行保留、标题与多个空行一并移除
    if strip_leading_h1("\n\n# 标题\n\n\n正文") == "\n\n正文":
        r.ok("前导空行保留+多空行移除")
    else:
        r.fail("前导空行保留+多空行移除", repr(strip_leading_h1("\n\n# 标题\n\n\n正文")))

    # 12.13 截断：幂等（二次截断无变化）
    once = strip_leading_h1("# 标题\n\n正文")
    if strip_leading_h1(once) == once:
        r.ok("截断幂等")
    else:
        r.fail("截断幂等", repr(strip_leading_h1(once)))

    # ========== 13. 提示块（alert）测试（2026-11-03 新增） ==========
    # 语法：> [!NOTE] 可选标题 / > [!TIP]- 折叠标题
    # 非折叠输出 wp:quote + md-alert 类；折叠输出原生 wp:details。
    print("\n📌 13. 提示块（alert）测试")

    # 13.1 NOTE 无标题 → 默认标题
    html = convert("> [!NOTE]\n> 内容")
    if ('<!-- wp:quote {"className":"md-alert md-alert-note"} -->' in html
            and '<blockquote class="wp-block-quote md-alert md-alert-note">' in html
            and '<p class="md-alert-title">ℹ️ 注意</p>' in html
            and '[!NOTE]' not in html
            and '内容' in html):
        r.ok("NOTE默认标题")
    else:
        r.fail("NOTE默认标题", html)

    # 13.2 TIP 自定义标题 + 正文行内 Markdown
    md = "> [!TIP] 点击展开更多\n> 这部分内容默认收起。\n> 支持 **Markdown** 格式。"
    html = convert(md)
    if ('<p class="md-alert-title">💡 点击展开更多</p>' in html
            and '<strong>Markdown</strong>' in html
            and '[!TIP]' not in html):
        r.ok("TIP自定义标题")
    else:
        r.fail("TIP自定义标题", html)

    # 13.3 标题里的行内格式保留
    html = convert("> [!TIP] **重点**标题\n> 正文")
    if ('<p class="md-alert-title">💡 <strong>重点</strong>标题</p>' in html
            and '<p>正文</p>' in html):
        r.ok("标题行内格式保留")
    else:
        r.fail("标题行内格式保留", html)

    # 13.4 五种类型各自的 class 与默认标题
    for type_key, suffix, label in [
        ("NOTE", "note", "ℹ️ 注意"),
        ("TIP", "tip", "💡 提示"),
        ("IMPORTANT", "important", "❗ 重要"),
        ("WARNING", "warning", "⚠️ 警告"),
        ("CAUTION", "caution", "🛑 危险"),
    ]:
        html = convert(f"> [!{type_key}]\n> 内容")
        ok = (f'<!-- wp:quote {{"className":"md-alert md-alert-{suffix}"}} -->' in html
              and f'<blockquote class="wp-block-quote md-alert md-alert-{suffix}">' in html
              and f'<p class="md-alert-title">{label}</p>' in html)
        if ok:
            r.ok(f"类型{type_key}")
        else:
            r.fail(f"类型{type_key}", html)

    # 13.5 空引用行分隔多段落
    md = "> [!NOTE] 标题\n>\n> 第一段\n>\n> 第二段"
    html = convert(md)
    if (html.count('<!-- wp:paragraph') == 3
            and '<p class="md-alert-title">ℹ️ 标题</p>' in html):
        r.ok("提示块多段落")
    else:
        r.fail("提示块多段落", html)

    # 13.6 折叠块（默认收起）
    html = convert("> [!TIP]- 点击展开更多\n> 这部分内容默认收起。")
    if ('<!-- wp:details {"className":"md-alert md-alert-tip"} -->' in html
            and '<details class="wp-block-details md-alert md-alert-tip"><summary>💡 点击展开更多</summary>' in html
            and ' open' not in html
            and '"showContent"' not in html
            and '<!-- wp:paragraph -->' in html):
        r.ok("折叠块默认收起")
    else:
        r.fail("折叠块默认收起", html)

    # 13.7 折叠块（默认展开，可选语法）
    html = convert("> [!TIP]+ 展开标题\n> 内容")
    if ('"showContent":true' in html
            and ' open=""' in html
            and '<summary>💡 展开标题</summary>' in html):
        r.ok("折叠块默认展开")
    else:
        r.fail("折叠块默认展开", html)

    # 13.8 未知类型保持原样
    html = convert("> [!DANGER] unknown")
    if 'md-alert' not in html and '[!DANGER]' in html:
        r.ok("未知类型不转换")
    else:
        r.fail("未知类型不转换", html)

    # 13.9 标记不在段首不转换
    html = convert("> 前面 [!NOTE] 后面\n> 内容")
    if 'md-alert' not in html and '[!NOTE]' in html:
        r.ok("标记不在段首不转换")
    else:
        r.fail("标记不在段首不转换", html)

    # 13.10 代码块内的标记不转换
    html = convert("```\n> [!NOTE]\n> 内容\n```")
    if 'md-alert' not in html and '[!NOTE]' in html:
        r.ok("代码块内标记不转换")
    else:
        r.fail("代码块内标记不转换", html)

    # 13.11 普通引用输出不变
    html = convert("> 普通引用。")
    if ('<!-- wp:quote -->' in html
            and '<blockquote class="wp-block-quote">' in html
            and 'md-alert' not in html):
        r.ok("普通引用不受影响")
    else:
        r.fail("普通引用不受影响", html)

    # 13.12 类型大小写不敏感
    html = convert("> [!tip] 小写类型\n> 内容")
    if 'md-alert md-alert-tip' in html and '💡 小写类型' in html:
        r.ok("类型大小写不敏感")
    else:
        r.fail("类型大小写不敏感", html)

    # 13.13 提示块内列表走原生 wp:list
    md = "> [!NOTE] 标题\n>\n> - 项目一\n> - 项目二"
    html = convert(md)
    if ('<!-- wp:list -->' in html
            and '<ul class="wp-block-list">' in html
            and '项目一' in html):
        r.ok("提示块内列表原生块")
    else:
        r.fail("提示块内列表原生块", html)

    # 13.14 只有标题没有正文
    html = convert("> [!WARNING] 只有标题")
    if '<p class="md-alert-title">⚠️ 只有标题</p>' in html and 'md-alert-warning' in html:
        r.ok("仅标题提示块")
    else:
        r.fail("仅标题提示块", html)

    # 13.15 块注释与 HTML 标签合法性
    cases = [
        "> [!NOTE]\n> 内容",
        "> [!TIP] 标题\n>\n> **粗体**\n>\n> - 列表",
        "> [!TIP]-\n> 折叠内容",
        "> [!WARNING]+\n> 展开内容",
    ]
    all_ok = True
    bad_case = ""
    for md in cases:
        html = convert(md)
        if not (validate_block_balance(html) and validate_html_tags(html)):
            all_ok = False
            bad_case = html
            break
    if all_ok:
        r.ok("提示块块/标签合法")
    else:
        r.fail("提示块块/标签合法", bad_case)

    # 13.16 转换后不残留 [!TYPE] 标记
    html = convert("> [!CAUTION] 危险\n> 内容")
    if '[!CAUTION]' not in html:
        r.ok("标记已移除")
    else:
        r.fail("标记已移除", html)

    # 13.17 折叠块内多段落
    md = "> [!NOTE]- 标题\n>\n> 第一段\n>\n> 第二段"
    html = convert(md)
    if ('<!-- wp:details' in html
            and html.count('<!-- wp:paragraph') == 2
            and '<summary>ℹ️ 标题</summary>' in html):
        r.ok("折叠块多段落")
    else:
        r.fail("折叠块多段落", html)

    # 13.18 标题中的链接保留
    html = convert("> [!NOTE] [文档](https://example.com)\n> 内容")
    if '<a href="https://example.com">文档</a>' in html and 'ℹ️ <a' in html:
        r.ok("标题链接保留")
    else:
        r.fail("标题链接保留", html)

    # 13.19 折叠块内列表
    md = "> [!TIP]- 标题\n>\n> - 项目"
    html = convert(md)
    if '<!-- wp:details' in html and '<!-- wp:list -->' in html:
        r.ok("折叠块内列表")
    else:
        r.fail("折叠块内列表", html)

    # ========== 14. 顶层引用块分隔测试（2026-11-03 新增） ==========
    # python-markdown 会把「引用块 + 未加引号的空行 + 引用块」合并成一个
    # blockquote；本站约定空行分隔表示两个独立引用块，解析前插入分隔注释。
    print("\n📌 14. 顶层引用块分隔测试")

    # 14.1 空行分隔的两个提示块
    md = "> [!NOTE]\n> 第一段\n\n> [!TIP]\n> 第二段"
    html = convert(md)
    if (html.count('<!-- wp:quote') == 2
            and 'md-alert-note' in html
            and 'md-alert-tip' in html
            and '[!TIP]' not in html
            and 'MD_BQ_SPLIT' not in html):
        r.ok("空行分隔的两个提示块")
    else:
        r.fail("空行分隔的两个提示块", html)

    # 14.2 普通引用 + 空行 + 提示块
    md = "> 普通引用\n\n> [!NOTE]\n> 内容"
    html = convert(md)
    if html.count('<!-- wp:quote') == 2 and 'md-alert-note' in html:
        r.ok("普通引用与提示块分隔")
    else:
        r.fail("普通引用与提示块分隔", html)

    # 14.3 空行分隔的两个普通引用
    md = "> 引用一\n\n> 引用二"
    html = convert(md)
    if html.count('<!-- wp:quote') == 2 and 'md-alert' not in html:
        r.ok("空行分隔的两个普通引用")
    else:
        r.fail("空行分隔的两个普通引用", html)

    # 14.4 引用块内用 > 空行表示多段落，不分割
    md = "> 第一段\n>\n> 第二段"
    html = convert(md)
    if html.count('<!-- wp:quote') == 1 and html.count('<!-- wp:paragraph') == 2:
        r.ok("引用块内>空行不分割")
    else:
        r.fail("引用块内>空行不分割", html)

    # 14.5 段首多空格的 [!TYPE] 不转换
    md = ">  [!NOTE]\n> 内容"
    html = convert(md)
    if ('md-alert' not in html
            and 'MD_ALERT_ESCAPE' not in html
            and '[!NOTE]' in html):
        r.ok("段首多空格不转换")
    else:
        r.fail("段首多空格不转换", html)

    # 14.6 代码块内的引用行不参与分割
    md = "```\n> [!NOTE]\n> 内容\n\n> [!TIP]\n> 内容\n```"
    html = convert(md)
    if ('md-alert' not in html
            and 'wp:code' in html
            and 'MD_BQ_SPLIT' not in html):
        r.ok("代码块内不分割")
    else:
        r.fail("代码块内不分割", html)

    return r.summary()


if __name__ == "__main__":
    print("=" * 50)
    print("Markdown → Gutenberg HTML 转换器自测试")
    print("=" * 50)
    success = run_tests()
    sys.exit(0 if success else 1)
