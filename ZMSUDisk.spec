# -*- mode: python ; coding: utf-8 -*-
# 資料助秘行動碟管家線上版：兩個執行檔共用一個資料夾
#   ZMSUDisk.exe     — 視窗程式（行動碟總管、防駭、保險箱、壓縮、掃毒…）
#   ZMSUDiskMCP.exe  — MCP 伺服器（主控台程式，給 Claude 等 AI 助理用 stdio 連線）
# 建置：python tools\build_windows.py（會先準備 build/site、build/version.txt）
import os
import sys
MAC = sys.platform == 'darwin'
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

datas = [('build/site', 'site')]
if os.path.isfile('packaging/7zip/7z.exe'):
    datas.append(('packaging/7zip', 'engine/7zip'))
binaries = []
hiddenimports = ['pymysql', 'certifi', 'qrcode', 'qrcode.image.svg', 'zstandard', 'lz4.frame', 'rarfile', 'inflate64', 'pyppmd',
                 'pybcj', 'multivolumefile', 'brotli'] + collect_submodules('PIL') + collect_submodules('watchdog')
for pkg in (('webview',) if MAC else ('webview', 'clr_loader', 'pythonnet')) + ('py7zr', 'pyzipper', 'kicomav', 'imageio_ffmpeg', 'pikepdf', 'qrcode'):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
datas += collect_data_files('certifi')
EXCL = ['tkinter', 'test', 'matplotlib', 'IPython', 'numpy']
WINOPT = dict(icon=['build-mac/icon.icns']) if MAC else dict(version='build/version.txt', icon=['packaging/icon.ico'])

a = Analysis(['main.py'], pathex=[], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=EXCL, noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ZMSUDisk', debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=False, disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
          codesign_identity=None, entitlements_file=None, **WINOPT)

m = Analysis(['mcp_main.py'], pathex=[], binaries=[], datas=[], hiddenimports=[], hookspath=[], hooksconfig={},
             runtime_hooks=[], excludes=EXCL + ['webview', 'pymysql', 'PIL', 'kicomav', 'qrcode', 'py7zr', 'pikepdf', 'watchdog'],
             noarchive=False, optimize=0)
mpyz = PYZ(m.pure)
mexe = EXE(mpyz, m.scripts, [], exclude_binaries=True, name='ZMSUDiskMCP', debug=False, bootloader_ignore_signals=False,
           strip=False, upx=False, console=True, disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
           codesign_identity=None, entitlements_file=None, **WINOPT)

coll = COLLECT(exe, a.binaries, a.datas, mexe, m.binaries, m.datas, strip=False, upx=False, upx_exclude=[], name='ZMSUDisk')

if MAC:   # macOS：包成 .app，MCP 程式在 Contents/MacOS/ZMSUDiskMCP
    app = BUNDLE(coll, name='ZMSUDisk.app', icon='build-mac/icon.icns', bundle_identifier='com.achir.zmsudisk',
                 info_plist={'NSHighResolutionCapable': True, 'LSMinimumSystemVersion': '12.0'})
