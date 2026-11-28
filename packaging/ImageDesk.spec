# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import os
import re
import sys

spec_location = Path(SPECPATH).resolve()
spec_directory = spec_location if spec_location.is_dir() else spec_location.parent
project_root = spec_directory.parent
sys.path.insert(0, str(project_root))
from imagedesk._version import __version__ as product_version

project_metadata = (project_root / "pyproject.toml").read_text(encoding="utf-8")
description_match = re.search(r'(?m)^description\s*=\s*"([^"]+)"\s*$', project_metadata)
if not description_match:
    raise RuntimeError("Could not read the project description from pyproject.toml.")
version_parts = tuple(int(part) for part in product_version.split("."))
if not 1 <= len(version_parts) <= 4:
    raise RuntimeError(f"Unsupported Windows product version: {product_version}")
file_version = (version_parts + (0, 0, 0, 0))[:4]
product_description = description_match.group(1)

version_info = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable,
        VarFileInfo, VarStruct, VSVersionInfo,
    )

    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=file_version, prodvers=file_version),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("CompanyName", "ImageDesk"),
                StringStruct("FileDescription", product_description),
                StringStruct("FileVersion", product_version),
                StringStruct("InternalName", "ImageDesk"),
                StringStruct("OriginalFilename", "ImageDesk.exe"),
                StringStruct("ProductName", "ImageDesk"),
                StringStruct("ProductVersion", product_version),
            ])]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )

icon_path = project_root / "packaging" / "assets" / "icon.ico"
icon_png = project_root / "packaging" / "assets" / "icon.png"
icon_icns = project_root / "packaging" / "assets" / "icon.icns"
icon = str(icon_path) if sys.platform == "win32" and icon_path.is_file() else None
if sys.platform == "darwin" and icon_icns.is_file():
    icon = str(icon_icns)
taskbar_icons = tuple(
    project_root / "packaging" / "assets" / name
    for name in ("previous.ico", "pause.ico", "resume.ico", "next.ico")
)
bundle_datas = [
    (str(path), "assets")
    for path in (icon_path, icon_png, icon_icns, *taskbar_icons)
    if path.is_file()
]


a = Analysis(
    [str(project_root / 'run_app.py')],
    pathex=[str(project_root)],
    binaries=[],
    datas=bundle_datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DExtras",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DRender",
        "PySide6.QtAxContainer",
        "PySide6.QtBluetooth",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtGraphs",
        "PySide6.QtGraphsWidgets",
        "PySide6.QtLocation",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtNfc",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtPositioning",
        "PySide6.QtPrintSupport",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtQuickControls2",
        "PySide6.QtQuickWidgets",
        "PySide6.QtRemoteObjects",
        "PySide6.QtScxml",
        "PySide6.QtSensors",
        "PySide6.QtSerialBus",
        "PySide6.QtSerialPort",
        "PySide6.QtSpatialAudio",
        "PySide6.QtSql",
        "PySide6.QtStateMachine",
        "PySide6.QtSvg",
        "PySide6.QtSvgWidgets",
        "PySide6.QtTest",
        "PySide6.QtTextToSpeech",
        "PySide6.QtVirtualKeyboard",
        "PySide6.QtWebChannel",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebSockets",
        "PySide6.QtWebView",
        "PySide6.QtXml",
    ],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, name="ImageDesk", debug=False,
        bootloader_ignore_signals=False, strip=False, upx=False, console=False,
        icon=icon, version=version_info, disable_windowed_traceback=False,
        argv_emulation=False, target_arch=None, codesign_identity=None,
        entitlements_file=None,
    )
    app = BUNDLE(
        exe, name="ImageDesk.app", icon=icon_icns if icon_icns.is_file() else None,
        bundle_identifier="com.imagedesk.ImageDesk",
        info_plist={
            "CFBundleShortVersionString": product_version,
            "CFBundleVersion": product_version,
        },
    )
elif sys.platform == "win32" and os.environ.get("IMAGEDESK_ONEFILE") == "1":
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, name="ImageDesk", debug=False,
        bootloader_ignore_signals=False, strip=False, upx=False, console=False,
        icon=icon, version=version_info, disable_windowed_traceback=False,
        argv_emulation=False, target_arch=None, codesign_identity=None,
        entitlements_file=None,
    )
else:
    exe = EXE(
        pyz, a.scripts, [], exclude_binaries=True, name="ImageDesk", debug=False,
        bootloader_ignore_signals=False, strip=False, upx=False, console=False,
        icon=icon, version=version_info, disable_windowed_traceback=False,
        argv_emulation=False, target_arch=None, codesign_identity=None,
        entitlements_file=None,
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False,
                   upx_exclude=[], name="ImageDesk")
