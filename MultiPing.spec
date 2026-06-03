# -*- mode: python ; coding: utf-8 -*-
import os

ctk_path = __import__('customtkinter').__path__[0]

a = Analysis(
    ['multiping.py'],
    pathex=[],
    binaries=[],
    datas=[
        (ctk_path, 'customtkinter'),
    ],
    hiddenimports=[
        'customtkinter',
        'tkinter',
        'tkinter.ttk',
        'tkinter.filedialog',
        'tkinter.messagebox',
        'openpyxl',
        'psutil',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MultiPing',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='MultiPing',
)

app = BUNDLE(
    coll,
    name='MultiPing.app',
    icon='multiping_icon.icns',
    bundle_identifier='com.sittichaitaykum.multiping',
    version='6.0.0',
    info_plist={
        'CFBundleName':               'MultiPing',
        'CFBundleDisplayName':        'MultiPing',
        'CFBundleVersion':            '6.0.0',
        'CFBundleShortVersionString': '6.0.0',
        'NSHighResolutionCapable':    True,
        'NSRequiresAquaSystemAppearance': True,
        'NSHumanReadableCopyright':   'Copyright 2025 Sittichai Taykum (CCIE #67220)',
        'LSMinimumSystemVersion':     '10.13.0',
    },
)
