# -*- mode: python ; coding: utf-8 -*-
# =====================================================================
# wp_publisher_GUI.spec — 单独编译 GUI（onedir 模式）
#
# 产物: dist\wp_publisher_GUI\
#   wp_publisher_GUI.exe    GUI（无控制台，含 ico.png 窗口图标）
#   _internal\              依赖目录
# =====================================================================


a = Analysis(
    ['wp_publisher_GUI.py'],
    pathex=[],
    binaries=[],
    datas=[('ico.png', '.'), ('version.txt', '.')],
    hiddenimports=['pymdownx.superfences', 'pymdownx.highlight', 'pymdownx.tilde', 'pymdownx.mark', 'pygments.lexers', 'pygments.formatters'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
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
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='wp_publisher_GUI',
)