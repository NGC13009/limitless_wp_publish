# AI 笔记（项目经验）

## CLI --help 配置预检（v1.2.2，2026-09-12）

- **做法**：`config_loader.ensure_config_exists()` 返回 `(是否新建, 路径)`，`load_config` 的缺失分支也复用它（避免重复写模板代码）；CLI `_main` 的 `--help`/`-h`/无参数分支先调它，新建时在帮助末尾追加「📝 检测到配置文件不存在，已生成模板…请填写 wp_user 和 wp_app_password」提醒。**只检查存在性不校验内容**——配置存在但未填写时 --help 静默，避免打扰；真正执行命令时仍由 `load_config` 报 ConfigError。
- **测试**：3 个新用例（test_cli.py）用 fake_config_dir 重定向：缺失时生成模板+提醒+退出 0、已存在时无提醒（即使占位值）、无参数时也生成但退出 1。

## build.ps1 发布 zip 打包（2026-09-12）

- **做法**：编译汇总后新增第 6 步生成 `dist\wp_publish.zip`（旧包先删后建）。程序文件夹用 `[System.IO.Compression.ZipFile]::CreateFromDirectory($distAbs, $zipPath, Optimal, $true)`（includeBaseDirectory=true → 文件夹本身在 zip 根目录）；源码用 `Open(..., Update)` + `CreateEntryFromFile` 追加（PowerShell 5.1 需先 `Add-Type -AssemblyName System.IO.Compression.FileSystem`）。
- **zip 内路径带 dist 前缀（v1.2.2 调整）**：程序文件夹不再位于 zip 根目录，而是 `dist\<文件夹名>\`（如 `dist\wp_publisher\`）。`CreateFromDirectory` 无法指定前缀，改为 `Open(zipPath, Create)` + 遍历 `$distAbs` 下所有文件，条目名 `"dist/$folderName/" + 相对路径`（相对路径取 `Substring($distAbs.Length).TrimStart('\')` 并转正斜杠），文件名大小写敏感解压时需注意；源码追加仍用 `Open(..., Update)`。**坑**：`ZipArchiveMode` 枚举在 `System.IO.Compression` 程序集（与 FileSystem 是两个 dll），脚本里必须先 `Add-Type -AssemblyName System.IO.Compression` 再 `...FileSystem`，否则 `[ZipArchiveMode]::Create` 报 TypeNotFound。
- **按 .gitignore 过滤源码**：`git ls-files`（已跟踪）+ `git ls-files --others --exclude-standard`（未跟踪且未被忽略）取并集去重，无需逐文件 spawn `git check-ignore`；`dist/`、`build/`、`*.json`（除两个例外）自动被排除。git 输出用正斜杠，Windows 上还原路径时 `$rel -replace '/', '\'`。
- **坑**：build.ps1 无末尾换行（CRLF 文件最后一行无 \n），read 工具显示正常但 edit 时注意；本次误操作把「汇总」的 ForEach-Object 循环改成了 foreach 又恢复，产生了重复块，改完必须 `git diff` 复查。

## config.json 架构注解 $schema（2026-09-12）

- **做法**：`CONFIG_TEMPLATE` 与 `config_example.json` 首行加 `"$schema": "./wp_publish_config_schema.json"`（带注释说明），同目录新增标准 JSON Schema draft-07 文件；VS Code 打开 config.json 时自动提供补全/校验。程序读取时 `$schema` 是多余字段，`load_config`/`get_last_publish`/`save_last_publish` 均不受影响（注释剥离+字段注入都绕开它）。
- **自动补齐**：`load_config` 校验通过后、`save_last_publish` 读取后都会调 `_ensure_schema_field(raw)`——正则查 `"$schema"\s*:`，缺失则在首个 `{` 后注入 `_SCHEMA_HEADER`（注释+字段），写失败静默。旧版/手写 config.json 首次运行即被补齐。
- **坑：.gitignore 的 `*.json` 规则会忽略新 schema 文件**，必须显式加 `!wp_publish_config_schema.json` 例外（与 `!config_example.json` 同理），否则 git 跟踪不到。
- **build.ps1 第 4 步**除 config_example.json 外也要把 schema 复制进 dist，模板引用才不落空。
- **行尾**：schema 新文件用 LF（与 config_example.json 一致）；build.ps1 仍是 BOM+CRLF，改完必须转回。

## PyInstaller onedir 多程序共享 _internal（2026-09-12）

- **目标/做法**：CLI + GUI 两个 exe 合并打包、共用一份 `_internal`。用**单 spec + shared COLLECT**（官方推荐，rokm 明确 onedir 不用 MERGE）：两个 `Analysis`/`PYZ`/`EXE` + 一个 `COLLECT(cli_exe, gui_exe, cli_a.binaries, cli_a.datas, gui_a.binaries, gui_a.datas, name='wp_publisher')`。EXE 必须 `exclude_binaries=True`，产物 `dist\wp_publisher\{两个exe, _internal\}`。COLLECT 对重复 DLL 去重（合并仅一份）。
- **收益实测**：CLI 单独 onedir `_internal` 68.3MB，GUI 单独 141.1MB，独立部署共 226MB；共享后 _internal 141.1MB、总 157.6MB，**省 ~68MB**（免去 python312.dll+标准库+requests 等重复拷贝）。注意 onedir 未压缩，总盘比 onefile 大，收益来自"不重复"。
- **每个 exe 内嵌各自 PYZ**：CLI 的 PYZ 不含 PyQt6（Analysis 独立），故两个 exe 都 ~8.2MB。onedir 下 `sys._MEIPASS` = 旁边的 `_internal`，`resource_path()` 兼容两种模式。
- **单编译保留**：`wp_publisher.spec`/`wp_publisher_GUI.spec` 改 onedir（`exclude_binaries=True`+COLLECT），build.ps1 用 `-Cli`/`-Gui` 时分别编译；bundle spec 与单 spec 输出目录同名（dist\wp_publisher\），先后构建会互相覆盖，脚本直接 `--noconfirm` 处理。
- **清理 hiddenimports**：`pymdownx.footnotes` 是无效项（pymdownx 无此模块，`footnotes` 是 markdown 内置扩展），删掉消除 "Hidden import not found" 日志。

## 打包态 GUI --help 的 GBK emoji 崩溃（2026-09-12）

- **坑**：GUI 的 `--help` 自检分支在**模块顶层**执行（PyQt6 import 之前），此时 `main()` 里的 `sys.stdout.reconfigure(encoding="utf-8")` 尚未运行；PyInstaller 打包态 stdout 编码是 GBK，`print("✅ 自检通过")` 直接 `UnicodeEncodeError`，且 `sys.exit()` 没走到 → 窗口模式继续弹 Qt 窗口挂死（命令行等待超时）。
- **修复**：顶层 `--help` 分支先 `try: sys.stdout.reconfigure(encoding="utf-8")`（含 stderr）再调 `_handle_help()`。
- **教训**：windowed 程序若带命令行自检分支，凡在 `main()` 之前打印的路径都要自行处理 UTF-8；测试环境 pytest stdout 是 utf-8 测不出此 bug，只能打包后冒烟发现。

## 仓库行尾约定（2026-09-12）

- `git config core.autocrlf=false`，HEAD 存储即工作区行尾：**README.md 是 LF**（无 BOM），**build.ps1 是 UTF-8 带 BOM + CRLF**。**.py 行尾是混合的，并非全部 CRLF**：实测 config_loader.py / test_config.py / wp_publisher.py / md_converter.py 为 LF，wp_publisher_GUI.py 为 CRLF。**改文件前先用 `git show HEAD:<file>` 查该文件行尾，改完按原行尾恢复**，否则 git diff 整文件假改动。
- write/edit 工具写入会得到 LF（可能丢 BOM），改 build.ps1/spec 后需转回 CRLF 保持 diff 干净（build.ps1 还要补 BOM），否则整个文件显示为假改动。可用临时脚本（PowerShell 多行 `-c` 会被 Invoke-Expression 吞）替换 `\r\n` 与 `\n`，BOM 用 `utf-8-sig` 保留。README 则保持 LF 不用动。
- 构建会重新生成 `ico.ico`（tracked），若 ico.png 未变而 ico.ico 被改，属构建副产物，记得 `git checkout -- ico.ico` 还原。

## 古腾堡表格对齐格式（2026-09-12）

- **坑**：python-markdown `tables` 扩展输出单元格对齐为 `style="text-align: center"`。
  而古腾堡 `core/table` 块（WP 6.x~7.x 全部版本及 deprecation）**只认 `data-align` 属性**
  作为 `align` 属性来源，save() 序列化输出 `class="has-text-align-X" data-align="X"`。
- **后果**：带对齐的表格发布后前端正常，但编辑器校验发现多出的 style 属性 →
  报「区块包含未预料的无效内容」，无法正常编辑。
- **修复**：`md_converter.py` 的 `process_table()` 调 `_convert_cell_alignment()`，
  把单元格 `style="text-align: X"`（及历史 `align="X"`）转为 `data-align="X"` + class `has-text-align-X`。
- **前端居中**：核心 block-library CSS 自带 `:root .has-text-align-center{text-align:center}` 全局规则，
  无需在主题里额外加样式。
- **校验兜底**：无 `has-fixed-layout` class 的表格靠 deprecation v4（hasFixedLayout 默认 false）通过校验，
  因此不要在表格 markup 里自己加 `has-fixed-layout` class，否则会和当前版本（默认 true）行为冲突。
- **迁移注意**：已发布的老文章标记不会自动更新，需重新发布/更新一次。

## 嵌套列表缩进：2 空格会被拍平（2026-09-12）

- **规则**：python-markdown 3.8.x 列表项判定（`blockprocessors.py` 的 `OListProcessor.get_items`）：
  - 0–3 空格 + 标记 → **同级项**（`CHILD_RE`）
  - 4–7 空格 + 标记 → **嵌套项**（`INDENT_RE`）；8+ 空格靠 ListIndentProcessor 递归剥 4 空格单位，也能正确嵌套
  - 结论：2 空格嵌套列表会被**拍平成同级项**（真实渲染 bug），lint 警告不是摆设
- **两个不可行的方案**（实测验证）：
  - `tab_length=2`：会把正常 4 空格列表打回 li 内裸文本，破坏面大
  - 无脑"2→4 空格"：孤儿 2 空格列表（无 0 缩进锚点）会变成代码块；多级 `- a\n  - b\n    - c` 中 c 会与 b 撞层级（应 4→8）
- **已实现方案**：`md_converter.normalize_markdown()`（幂等，不修改源文件，`convert()` 开头调用；wp_publisher 在 lint 前也调用一次并打印「🛠️ 已自动规范化」提示）：
  - 列表 run 从 0 缩进项开始，按块引用层级隔离（`> ` 前缀剥离/还原），镜像 python-markdown 的 block 切分（空行后新块结束 run）
  - run 内任一列表项缩进 `%4==2` → 判定 2 空格约定 → 整个 run 缩进 ×2（0→0、2→4、4→8、6→12）
  - 纯 4 空格列表、孤儿列表、围栏代码块（含缩进围栏/mermaid、含块引用内围栏）一律不动
- **调试坑**：PowerShell 的 Invoke-Expression 会吞掉命令中 `> - a` 里的 `>` 和 `-`，导致 `python -c "..."` 黑盒测试结果失真；含 `>`/`-` 的验证必须写进测试文件跑，不要用 -c 单行。

## last_publish 记忆机制（2026-09-12）

- **设计**：发布/更新成功后把 post_id、md_file、title、updated_at 写入 config.json 的 `last_publish` 字段；CLI 的 update/delete 无参数时复用，GUI 启动时预填充更新/删除 Tab。写入点在各调用方（CLI `_main` 分支、GUI Worker._publish/_batch_publish/_update）而非 publish_article/update_article 内部，因为文件路径只在调用方手里；批量发布由最后一个成功者覆盖。
- **保留注释的注入式写入**：config.json 是 JSONC（含注释），直接 json.dump 会丢注释。方案：读原始文本 → 定位已有 `"last_publish"` value 区间并整体替换 → 找不到则插入到 `"wp_app_password"` 字段后 → 兜底在最后一个 `}` 前插入。字段值用 json.dumps(ensure_ascii=False) 生成保证转义（Windows 路径反斜杠）。
- **重复叠加 bug（v1.1.8 修复）**：最初用正则 `_FIELD_RE = r'"last_publish"\s*:\s*(\{[^{}]*\}|null)'` 定位字段。一旦 title 等字符串含花括号（WP API 返回的 `"{'raw': 'test4', 'rendered': 'test4'}"` 被 str() 后写入），`[^{}]*` 无法穿过花括号 → 正则整体匹配失败 → 走「插入新字段」分支 → **每次保存都追加一个 last_publish**，旧记录永不覆盖，最终叠加多个。**坑的教训：不要用正则解析 JSON 值**；现改用 `_find_value_span()` tokenizer（跳过字符串含转义、按 `{}`/`[]` 括号深度找闭合），无论值含什么字符都能整体替换。后续定位 JSON 字段值一律用该函数，别再引入 `[^{}]*` 类正则。
- **delete 确认交互**：`input()` 用 `sys.argv[2:]` 过滤出 `-y`（位置不限）；确认仅接受 `y`/`Y`，EOFError/KeyboardInterrupt 均返回 False（默认 n）。取消用 `sys.exit(0)`，测试需 pytest.raises(SystemExit) 捕获。
- **上下文日志**：`_print_article_context(md_file, title, post_id)` 统一打印 📄/📝/🆔，作者 ID 由命令入口统一打印；delete 的确认提示不重复打印信息（上下文已打印）。
- **测试注意**：`update <post_id>` 部分省略时 update_article 的第二个参数是 md 内容而非路径，断言用 `mock.call_args.args[1] == 文件内容`；测试 CLI 需 monkeypatch sys.argv + 重置 wp_publisher.WP_USER/WP_APP_PASSWORD 缓存 + patch save_last_publish。
- **fake_config_dir fixture 已移到 conftest.py**（config_loader.get_config_dir 重定向到 tmp_path），test_config.py 与 test_cli.py 共用；GUI 测试须 patch wp_publisher_GUI.get_last_publish 避免读真实 config.json。
- **工作区可能有未提交 WIP**：git status 里 README.md / wp_publisher_GUI.py 等可能已有用户未提交的改动（如 GUI --help 自检模式），版本号按现有变更历史继续递增（v1.1.4 被占用则用 v1.1.5），改文档前先 git diff 对应文件避免冲突。

## GUI 配置缺失弹窗引导（v1.2.0，2026-09-12）

- **做法**：`config_loader.save_credentials(wp_user, pwd, path=None)` 供 GUI 使用——文件不存在先写模板，然后用 `_set_field()`（复用 `_find_value_span` tokenizer 整体替换/兜底插入）逐个写 `wp_user`/`wp_app_password`，保留注释与 `$schema`，不影响 `last_publish`。GUI 新增 `ConfigDialog`（QDialog，两个 QLineEdit + 提示路径 + 取消/保存并进入），`main()` 里 `ConfigError` 分支改为弹窗 → accept 后重新 `load_config()`，取消则 `sys.exit(0)`。
- **回车默认确认（防误退出）**：QDialog 里第一个创建的按钮会被 Qt 自动设为默认按钮（本例是「取消」），用户填完按回车就误退出了。修复：保存按钮 `setDefault(True)` + 取消按钮 `setAutoDefault(False)`；**并且**两个 QLineEdit 的 `returnPressed` 直接 `connect(self._on_save)`——offscreen/QTest 下实测 `QTest.keyClick(dlg, Key_Return)` 与 `keyClick(edit, Key_Return)` 都**不**触发 default 按钮机制（result 0），只有直接连接 returnPressed 才 100% 可靠，真实 Windows 上行为一致。属性断言用 `isDefault()` / `autoDefault()`（PyQt6 无 `isAutoDefault`）。
- **测试 main() 的技巧**：main() 会 `QApplication(sys.argv)` + `sys.exit(app.exec())`——不能直接用 qapp fixture（重复创建 QApplication 会崩），要把 `gui.QApplication` 整体替换成 FakeApp（提供 setApplicationName/setWindowIcon/setStyle/setPalette/exec），`MainWindow` 换成 FakeWin 记录构造参数，`ConfigDialog` 换成 FakeDialog（exec 里模拟 save_credentials 写入）。`pytest.raises(SystemExit)` 捕获退出码。
- **test_worker 分类测试依赖真实 config.json 的坑**：`_list_categories` 会求值 `get_auth()`（读真实 config.json），一旦用户删了 config.json 或模板占位（比如用户测试"无配置启动"后留下模板），3 个 list_categories 测试全挂、报「配置未填写完整」。已给三个测试 patch `wp_publisher_GUI.get_auth` 隔离真实配置。**凡是会触达 get_auth/load_config 的测试都要 patch 或 fake_config_dir**，别指望真实配置文件在场。
- **测试 main() 的技巧**：main() 会 `QApplication(sys.argv)` + `sys.exit(app.exec())`——不能直接用 qapp fixture（重复创建 QApplication 会崩），要把 `gui.QApplication` 整体替换成 FakeApp（提供 setApplicationName/setWindowIcon/setStyle/setPalette/exec），`MainWindow` 换成 FakeWin 记录构造参数，`ConfigDialog` 换成 FakeDialog（exec 里模拟 save_credentials 写入）。`pytest.raises(SystemExit)` 捕获退出码。
- **行尾实测修正**：edit 工具对既有 CRLF 文件做局部编辑会保留 CRLF（无需事后转换），写入的新行也是 CRLF；本次对 wp_publisher_GUI.py（CRLF）编辑后 diff 干净，没有再走 LF→CRLF 转换。**判断文件行尾不要用 `git show HEAD:<f> | python -c` 管道**——PowerShell 管道会把 git 字节流解码重编码（文本管线加 CRLF/BOM），检测结果失真；直接读工作区文件字节判断。
- **占位值校验的坑**：ConfigDialog 的保存校验顺序是先 user 后 pwd——测试"密码为占位值"场景时 user 必须填合法值，否则先触发 user 的警告；另外模板注释里也含 `"xxxx xxxx..."` 字样，断言"占位值已替换"不能 `"xxxx" not in raw`（注释里还有），要断言具体字段值（`'"wp_app_password": "secret 123"' in raw`）。

## 启动版本检查（v1.2.2，2026-09-12）

- **约定**：本地 version.txt 首行即版本号（程序只读不写，打包态由 spec datas 放进 _internal，开发态脚本目录）；远端 https://limitless.net.cn/forDown/wp_publisher/version.txt 同格式。比较规则：点号分段整数（1.0.11 > 1.0.8），见 version_checker.compare_versions。下载链接两个，均与 build.ps1 产物同名：程序包 `DOWNLOAD_URL` = `wp_publisher.zip`、源码包 `SRC_DOWNLOAD_URL` = `wp_publisher_src.zip`（见文末「zip 名统一为 wp_publisher」）。有新版本时两条链接都随提示输出（v1.2.8）。
- **渲染分层**：check_update() 返回 (status, 纯文本行)，_render(status, lines, colored) 统一加装饰——CLI colored=True 用 \033[34m 蓝（有更新）/\033[33m 黄（异常）且无更新不着色；GUI colored=False 只加 emoji（🔵/⚠️，无更新不带）。GUI 绝不能用 ANSI 码，QTextEdit 会显示乱码。
- **坑：from X import Y 是绑定引用**。CLI/GUI 都写 `from version_checker import check_and_report as check_version`，conftest patch `version_checker.check_and_report` 对调用点无效，必须 patch `wp_publisher.check_version` / `wp_publisher_GUI.check_version`（autouse fixture `_no_version_check` 已做）。
- **坑：MainWindow 新增启动 worker 会破坏 test_gui 的 `_workers` 计数断言**（delete 启动 worker 测试断言 len==1、确认取消断言 len==0）。新增启动任务（本次 _check_update_async）必须同步在 win fixture 和所有直接构造 MainWindow 的测试里 patch 掉。
- **version.txt 行尾是 CRLF**：write 工具写出 LF 导致整文件假 diff + 丢末尾换行，需用 python 字节级转回（`.replace(b'\n', b'\r\n')` + 确保末尾 CRLF）。
- **测试**：test_version.py 29 项（解析/比较/读取/抓取/全状态/渲染/入口）；conftest autouse 屏蔽网络。全量 192 项。

## 开头一级标题截断 + 标题缺省（v1.2.3，2026-09-13）

- **截断规则**：`strip_leading_h1` 仅当"开头独立 H1（后跟空行或文件结尾）"时删除该行及后随空行；`# 标题` 紧贴正文不截断；H2/围栏开头原样返回。`extract_leading_h1` 只认**文件开头**第一个 H1（允许前导空行、围栏开头返回 None），与截断对象是同一个标题。发布/更新默认截断（`publish_article`/`update_article` 的 `strip_h1=True`，在 normalize 之前执行）。
- **CLI 旗标化**：publish 只有文件路径是位置参数（最多 1 个）；`--title` 指定标题、`--md` 显式文件路径（与位置参数二选一，同给报错）、`--keep-title` 保留 H1、`--category` 值型。解析用 `_parse_flags` 统一跳过值型旗标的值——**别再手写 `sys.argv.index()` 找值**（会撞上其它旗标）。标题缺省：`extract_leading_h1(md) or 文件名(去后缀)`，在读取文件后解析，`_print_article_context`/`save_last_publish` 用解析后的标题。
- **GUI**：三个 Tab 各有一个「移除正文中的一级标题…」勾选框（`_make_strip_title_checkbox()` 统一创建，默认勾选）；单篇标题留空由 Worker 解析（日志提示「📝 未指定标题，自动使用: xxx」）；批量标题策略新增 `md_title`（Markdown 内部标题，无则文件名）。注意批量标题策略 combo 索引变化——`prefix` 不再是 index 1，测试里要用 `itemData` 找索引而不是硬编码。
- **测试坑**：CLI/Worker 测试 mock 掉 publish_article/update_article 后**截断不会发生**（截断在真实函数内部），此时只能断言传给 mock 的 `kwargs["strip_h1"]`，不要断言内容被截断；真实截断行为要写集成测试（test/test_publisher.py，mock requests.post 抓 payload content 断言无 `<h1`）。
- **测试弹窗坑**：GUI 测试若调 `_on_publish` 且文件路径不存在，会弹**真实模态 QMessageBox 阻塞测试**——必须给 `QMessageBox.warning` 打 monkeypatch 或改用真实存在的 tmp 文件（本次 test_publish_unchecked_strip_passes_false 就弹出过一次「请选择有效的 Markdown 文件」）。
- **test_version.py 的既有断言过时**：`test_check_update_available` 期望的「发现新版本」短文本与 version_checker.py 已提交的长文本（含手动更新提醒）不一致，属历史遗留失败，已改 `startswith` 前缀断言（对后续文案修改更鲁棒）。
- **行尾**：wp_publisher.py / md_converter.py / test*.py 为 LF，wp_publisher_GUI.py 为 CRLF（edit 局部编辑自动保留）；version.txt 字节级改首行（CRLF）。

## 两个发布 zip 拆分（v1.2.3，2026-09-13）

- **做法**：build.ps1 第 6 步 `wp_publish.zip` **只打程序文件夹**（`dist\<文件夹名>\` 前缀逻辑不变），删掉了原来的「追加源代码」块；新增第 7 步 `wp_publish_src.zip` **只打源代码**——复用同一套收集逻辑 `git ls-files` + `--others --exclude-standard` 去重，条目名即仓库根相对路径（正斜杠），同样先删旧包再 `Open(Create)` 逐文件写入。两个 zip 都独立 `Add-Type` 两个程序集即可（步骤开头已加载，全脚本共用）。
- **README 联动**：快速开始目录树去掉源码 `.py` 行、删除「解压到当前路径」注意（zip 只有 dist 不再需要），新增 `wp_publish_src.zip` 下载卡片；开发者下载路径补 `wp_publish_src.zip` 并把 `wp_publish.zip` 注释改为「仅 dist 文件夹，含 exe」（原 `wp_publisher.zip` 注释「打包好的源代码和exe」已过时）。**注意**：开发者区原 URL 是 `wp_publisher.zip`（用户指定的托管名，与产物名不同），本次为文档一致性改成了 `wp_publish.zip`，若实际托管名不同需还原。
- **行尾**：build.ps1 仍是 BOM+CRLF、README 仍 LF，edit 局部编辑后 git diff 干净（本次 build.ps1 只改了 39 行，无整文件假改动）。
- **上传脚本联动**：`update_to_limitless.ps1`（BOM+CRLF）新增一条 `scp dist\wp_publish_src.zip ...`，与 wp_publish.zip、version.txt 一起上传。
- **release_all.ps1（新增）**：一键全流程——第 0 步先探测/前置「装有 PyInstaller 的 python」到 PATH，再以子进程 `powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1 @开关` 编译、`-File update_to_limitless.ps1` 上传；`Stopwatch` 计时放在 try/finally，`finally` 在 `exit` 时也会执行（已验证），失败也能打印总耗时；`-SkipBuild`/`-SkipUpload` 可拆开用。**坑**：`Write-Host "…{0:hh\:mm\:ss}" -f $sw.Elapsed -ForegroundColor Cyan` 会因 `-f` 与 `-ForegroundColor` 参数绑定冲突报错，须先算好字符串再 Write-Host。
- **子进程与 python 探测注意**：子进程一律用 `-NoProfile` 启动；判 python 可用性先排除 `*WindowsApps\*` 占位 stub（会弹商店）。

## GUI 日志链接可点击（v1.2.3，2026-09-13）

- **坑（重要）**：PyQt6 的 `QTextEdit` **没有** `setOpenExternalLinks` 也**没有** `anchorClicked` 信号（`dir()` 实测无此两成员，Qt6 把链接导航能力放在子类 `QTextBrowser` 上）——想在日志区做可点击链接，必须把控件换成 `QTextBrowser`。用法：`setOpenExternalLinks(True)`（http/https 自动用系统默认浏览器打开）+ `document().setDefaultStyleSheet("a { color: #1e90ff; }")` 控制链接颜色。
- **做法**：`_build_ui` 里 `self.log_view = QTextBrowser()`；`_log(msg)` 用 `_URL_RE = re.compile(r'https?://[^\s<>"\']+')` 切分，非 URL 片段 `html.escape()`，URL 片段包成 `<a href="{url}">{url}</a>`，最后 `append()`（QTextEdit/QTextBrowser 的 append 按 `Qt::mightBeRichText` 自动判富文本，含 `<a>` 就按 HTML 渲染，因此必须转义其余文本防误解析）。所有日志行都走 `_log`，一处改即可全局生效（发布成功链接、版本检查下载地址都能点）。
- **QSS 注意**：`QTextBrowser` 不是 `QTextEdit` 的样式别名，QSS 按精确类名匹配，原 `QLineEdit, QTextEdit, ...` 白底样式对 QTextBrowser 不生效，需在两条选择器（含 `:disabled`）里显式补 `QTextBrowser`，否则日志区背景变透明。
- **测试**：test_gui.py 新增 3 用例——URL 日志 `toHtml()` 含 `href="..."` 且 `toPlainText()` 保留原文、`openExternalLinks()` 为 True、无 URL 日志不产生 `<a` 且普通文本不变（防回归）。

## GUI 拖拽导入 Markdown（v1.2.7，2026-10-01）

- **做法**：`MainWindow.setAcceptDrops(True)` + `dragEnterEvent`/`dragMoveEvent`/`dropEvent`，从 `event.mimeData().urls()` 取 `isLocalFile()` 的 `.md` 路径。**按当前所在 Tab 分流**（用 `self.tabs.currentWidget()` 比对存好的 `self.publish_tab`/`self.batch_tab`/`self.update_tab` 引用，别用数字索引）：批量页 → 追加列表且不跳页；更新页 → 单个填 `upd_file` 并**清空 `upd_id`**（强制重新输入，防止误更新启动时由 last_publish 预填充的上一篇），**不动 `upd_title`**（更新以内容为主避免误改标题），多文件退回批量；其他页 → 单个填单篇发布页（按 `extract_leading_h1`，无则文件名，填 `pub_title`），多个进批量页。批量追加抽成 `_append_batch_files()` 与「添加文件」按钮共用（满足「不写单调用私有 helper」规则）。
- **坑：`QUrl.toLocalFile()` 在 Windows 上返回正斜杠**（Qt 6.11 实测）→ 必须 `os.path.normpath()` 规范化，否则与 QFileDialog 返回的反斜杠路径不一致，批量去重失效、显示也不统一。
- **坑：`QLineEdit` / `QTextBrowser` 默认 `acceptDrops()` 为 True**（QListWidget/QComboBox 为 False）。拖文件到输入框会被其自带逻辑把路径当文本插入、绕过窗口导入流程 → 需对窗口内这些子控件 `setAcceptDrops(False)`（`central.findChildren(QLineEdit) + findChildren(QTextBrowser)`），拖放事件才会冒泡到 MainWindow，实现「窗口任意位置拖入」。
- **坑：`QDropEvent` / `QDragEnterEvent` 不持有 `QMimeData` 的所有权**。测试里若用临时 `_make_mime(...)` 直接当构造参数，mime 会在 `win.dropEvent()` 期间被 GC → `event.mimeData()` 访问已释放对象 → **Windows 访问违例（退出码 -1073741819 / 0xC0000005）整进程崩溃，pytest 只留一堆点**。helper 必须把 mime 存成局部变量并随事件一起返回（`return event, mime`），调用方用 `event, _ = _drop_event(...)` 解包。这是排查耗时最长的一条。

## zip 名统一为 wp_publisher（2026-10-01）

- **命名约定**：build.ps1 产物与服务器托管名一致，统一带 `er`——程序包 `wp_publisher.zip`、源码包 `wp_publisher_src.zip`（旧名 `wp_publish.zip` / `wp_publish_src.zip` 废弃）。version_checker.DOWNLOAD_URL 已经是 `wp_publisher.zip`，此前与产物名不一致的隐患至此消除。
- **联动文件**：build.ps1（$zipName/$srcZipName 及注释）、update_to_limitless.ps1（scp 两处）、release_all.ps1（注释）、README.md（下载卡片/开发者路径/产物清单）四处必须同步改名，否则上传 404。

## 提示块（> [!NOTE]）与 Gutenberg 类名（2026-11-03）

- **语法/实现**：`md_converter._convert_alerts(soup)` 在任务列表/脚注之后、块遍历之前执行。只认 blockquote 首个段落的段首标记 `[!TYPE]`（大小写不敏感），支持可选标题与 `-`/`+` 折叠；非折叠输出 `wp:quote` + `md-alert md-alert-TYPE`，标题拆成带 `md-alert-title` 类的 `wp:paragraph`；折叠输出 `wp:details`，`summary` 放标题。列表/表格内的引用不处理（`find_parent(['li','table','td','th'])`）。
- **标题拆分**：`> [!TIP] 标题\n> 正文` 解析后标题和正文在同一个 `<p>`（软换行），必须在 DOM 里按第一个 `\n` 拆节点，不能按 Markdown 行预处理（会踩围栏/懒续行）。`_extract_alert_title` 只处理顶层文本节点；标题里的行内标签跨换行（如 `**标题\n正文**`）属误用，不拆。
- **Gutenberg 类名规则（重要）**：
  - `core/quote` / `core/details` 的 `className` 属性默认支持（`customClassName` 默认 true），必须**同时**写进块注释 JSON 和实际 class，且 class 顺序与 save 一致（`wp-block-quote` / `wp-block-details` 在前），否则编辑器报「区块包含未预料的内容」。
  - `core/paragraph` 的 `block.json` 里 `"className": false` **只表示不输出默认的 `wp-block-paragraph`**；自定义类由 `customClassName`（默认 true）控制，标题段落可以写 `<!-- wp:paragraph {"className":"md-alert-title"} -->` + `<p class="md-alert-title">`。
  - `core/details` 的 `summary` 是 `source: rich-text, selector: summary`，**不能写进块注释 JSON**；只能写 `className`，展开时再写 `"showContent":true` + 标记里的 `open`。官方 README 示例里的 `{"summary":"..."}` 是过时的，别照抄。
- **样式**：站点主题 `fox009-wisdom` 的 `style.css` 有 `blockquote { border-left: 4px solid #1e1e1e !important; }` 和 `.wp-block-quote { background:#efefef; border-radius:0 10px 10px 0; }`，自定义 CSS 必须用更高特异性 + `!important` 才能覆盖左边框颜色。经典主题的 Customizer Additional CSS 不会加载进编辑器 iframe，编辑器里看到的是普通引用，前台才着色。
- **测试**：test_converter.py 新增 33 项（116 → 149）——第 13 节提示块 23 项，第 14 节顶层引用块分隔 6 项，第 7 节 lint 空行分隔警告 4 项。全量 pytest 仍 262。
- **顶层引用块分隔（重要）**：python-markdown 会把「`> 引用` + 普通空行 + `> 引用`」合并成一个 blockquote（引用块可跨空行继续），导致合并后只有第一个 `[!TYPE]` 被转换，后面的标记变成字面文本。修复：`_split_blockquotes()` 在解析前把顶层引用块之间的普通空行替换成 `<!-- MD_BQ_SPLIT -->` 分隔注释，解析后 `_remove_blockquote_separators()` 删除；同一引用块内的多段落必须用 `>` 空行（不会被分割）。只处理行首就是 `>` 的顶层引用，围栏代码块（含引用内围栏）跳过。
- **lint 空行分隔警告（v1.2.10 追加）**：`_find_blockquote_gaps(lines)` 是唯一判定源（返回 `(引用行索引, 下一个引用行索引)`），`_split_blockquotes()` 与 `lint()` 共用它——保证「警告的位置」与「实际被拆开的位置」严格一致，不要另写一套正则。lint 对每处 gap 报一条 warning（行号取前一个引用行），文案明确「CommonMark 会合并为一个引用块，渲染效果可能不一致」。
- **段首多空格不转换**：`>  [!NOTE]` 在 python-markdown 输出里会被归一化成段首 `[!NOTE]`，仅靠 DOM 无法区分。修复：`_escape_leading_space_alerts()` 在这类行的内容前插入 `<!-- MD_ALERT_ESCAPE -->`，DOM 首节点不是文本 → `_match_alert_marker` 跳过；`_remove_alert_escape_comments()` 在转换后删除注释。`_ALERT_RE` 必须严格 `^\[!`，不能允许前导空白。
- **文档**：提示块语法与输出说明已并入 `Markdown语法支持说明.md`；原 `提示块使用说明.md` 在 commit 6789cb5 被主动删除，README 链接已改指向新文档。

## 警告/错误着色（log_style.py，2026-11-03）

- **统一判定**：新增 `log_style.py`——`severity()` 按行首 `⚠️/⚠`、`❌/🛑` 与文本中的 `[WARNING]/[警告]`、`[ERROR]/[错误]/[缺失]/[异常]` 判定级别（错误优先）；CLI 与 GUI 共用，避免两边规则漂移。`strip_ansi()` 用于判定前与 GUI 渲染前剥离 ANSI。
- **CLI**：`wp_publisher.py` 的所有人类可读输出改走 `print_styled()`（导入自 log_style），按级别套 ANSI（警告 `\033[33m` 琥珀、错误 `\033[31m`）。**仅 `sys.stdout.isatty()` 为真时着色**（`NO_COLOR` 也关闭），因此 GUI `_capture` 用 StringIO 捕获时天然是纯文本；新增输出请用 `print_styled`，无 emoji/标签的行用 `level=` 显式指定。`test` 命令的原始 HTML 输出（`print(html)`）保持普通 print，避免 HTML 里恰好出现标签被着色污染。
- **GUI**：`MainWindow._log()` 先 `strip_ansi`，再在现有 URL 锚点逻辑外层套 `<span style="color: ...">`（警告 `#b45309` amber-700、错误 `#c62828` red-800，白底可读）。`QTextBrowser.toHtml()` 保留小写 hex，测试断言用 `toHtml().lower()`。`--help` 自检输出也走 `print_styled`。
- **测试**：新增 `test/test_log_style.py` 12 项、test_cli 3 项、test_gui 4 项、test_version 1 项；全量 pytest 282。`version_checker.check_and_report(colored=None)` 也按 `log_style.color_enabled()` 自动决定是否着色（GUI 显式传 False）。
- **README**：功能特性、CLI 说明、测试清单计数已同步。

## Markdown 语法支持说明文档（2026-11-07）

- **新增** `Markdown语法支持说明.md`：集中列出块级/行内语法、古腾堡块输出、自动处理与已知限制；README 的提示块章节与「古腾堡块转换策略」均链接到它。
- **实测修正**：独立 Markdown 图片实际输出 `wp:paragraph` 内嵌 `<img>`，不是 `wp:image`；README 表格已改。
- **易错点**：`[TOC]` 能生成目录，但标题 `id` 在 `process_element` 中被剥离，目录锚点无效；`$...$` 数学公式不支持；`~~~mermaid` 不识别；`^x^` 上标不支持（`H~2~O` 下标支持）；`!!! note` 输出 `wp:html`；列表项内的引用/表格会以原始 HTML 内嵌。
- **文档链接**：原 `提示块使用说明.md` 已被删除（commit 6789cb5），不要再引用。

## 术语区分与 dev/ 脚本目录（2026-12-25）

- **术语**：`上传` = 开发者（维护者）把本地修改编译打包后的发布产物（`wp_publisher.zip`、`wp_publisher_src.zip`、`version.txt`）上传到 limitless 服务器；`更新` = 用户侧程序启动检查服务器 `version.txt` 有新版本后，提示用户下载新版并替换本地旧文件。CLI/GUI 的 `update` 子命令/「更新文章」页是「更新已发布文章内容」，属于文章编辑操作，不要和版本更新混淆。
- **脚本迁移**（全部移到 `dev/`，根目录不再有这些 `.ps1`）：`build.ps1` → `dev/build.ps1`；`release_all.ps1` → `dev/build_and_upload.ps1`（明确是编译 + 开发者上传）；`update_to_limitless.ps1` → `dev/upload_to_limitless.ps1`（原名 update 实为 upload）；`0runGUI.ps1` → `dev/run_gui.ps1`。每个脚本开头用 `$root = Split-Path -Parent $PSScriptRoot` + `Set-Location $root`（脚本在 `dev\`，仓库根是上一级），保证从任意目录运行相对路径（spec、dist、`git ls-files`）都指向仓库根。
- **行尾/BOM**：`dev/build.ps1`、`dev/build_and_upload.ps1`、`dev/upload_to_limitless.ps1` 为 UTF-8 BOM + CRLF；`dev/run_gui.ps1` 为无 BOM + CRLF。用 write 工具重写会变 LF，需按原样转回。
- **version_checker 文案**：面向用户的提示改为「程序更新可用：本地 X → 服务器 Y，请下载新版压缩包并替换本地旧版文件」「服务器版本号格式异常」「本地版本高于服务器（用户勿改 version.txt；开发者确认是否已上传最新 version.txt）」等；README 增加「术语约定」，开发者章节改为「上传发布流程」并列出 `dev/` 脚本用法；`test_version.py` 断言同步。
- **打包中文文件名的坑（2026-12-25 修复）**：Windows PowerShell 5.1 下 `git ls-files` 默认 `core.quotepath=true` 会把非 ASCII 路径输出为带引号的八进制转义（如 `"Markdown\350..."`），且控制台按系统代码页解码，导致 `Test-Path` 报「路径中具有非法字符」。修复：`git -c core.quotepath=false ls-files`，并在调用 git 前后用 try/finally 临时将 `[Console]::OutputEncoding` 与 `$OutputEncoding` 设为 UTF-8，事后还原。
- **上传脚本健壮性（2026-12-25）**：`dev/upload_to_limitless.ps1` 直接 `python .\wp_publisher.py update ...`（`dev/build_and_upload.ps1` 已把装有依赖的 python 前置到 PATH），并在每条 `scp` 与 python 调用后用 `$LASTEXITCODE` 判断失败即 `exit 1`，避免上传失败被静默忽略。




