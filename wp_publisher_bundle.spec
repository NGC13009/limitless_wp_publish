# -*- mode: python ; coding: utf-8 -*-
# =====================================================================
# wp_publisher_bundle.spec — CLI + GUI 合并打包（共享同一个 _internal）
#
# onedir 模式下，EXE 只内嵌轻量 PYZ（各自的纯 Python 模块与入口脚本），
# 外部依赖（DLL、PyQt6 插件、数据文件等）由 COLLECT 统一收集进同一个
# _internal 目录，两个 exe 放同一目录即可自动共享，避免依赖存两份。
#
# 产物: dist\wp_publisher\
#   wp_publisher.exe        CLI（控制台）
#   wp_publisher_GUI.exe    GUI（无控制台）
#   _internal\              共享依赖目录
# =====================================================================

hidden_imports = [
    'pymdownx.superfences',
    'pymdownx.highlight',
    'pymdownx.tilde',
    'pymdownx.mark',
    'pygments.lexers',
    'pygments.formatters',
]

cli_a = Analysis(
    ['wp_publisher.py'],
    pathex=[],
    binaries=[],
    datas=[('version.txt', '.')],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
cli_pyz = PYZ(cli_a.pure)

gui_a = Analysis(
    ['wp_publisher_GUI.py'],
    pathex=[],
    binaries=[],
    datas=[('ico.png', '.'), ('version.txt', '.')],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
gui_pyz = PYZ(gui_a.pure)

cli_exe = EXE(
    cli_pyz,
    cli_a.scripts,
    [],
    exclude_binaries=True,
    name='wp_publisher',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['ico.ico'],
)

gui_exe = EXE(
    gui_pyz,
    gui_a.scripts,
    [],
    exclude_binaries=True,
    name='wp_publisher_GUI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['ico.ico'],
)

coll = COLLECT(
    cli_exe,
    gui_exe,
    cli_a.binaries,
    cli_a.datas,
    gui_a.binaries,
    gui_a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='wp_publisher',
)