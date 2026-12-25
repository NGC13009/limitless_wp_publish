# -*- mode: python ; coding: utf-8 -*-
# =====================================================================
# wp_publisher.spec — 单独编译 CLI（onedir 模式）
#
# 产物: dist\wp_publisher\
#   wp_publisher.exe        CLI（控制台）
#   _internal\              依赖目录
# =====================================================================


a = Analysis(
    ['wp_publisher.py'],
    pathex=[],
    binaries=[],
    datas=[('version.txt', '.')],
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

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='wp_publisher',
)