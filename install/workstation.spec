# UTF-8
#
# PyInstaller spec for InsightHub (formerly Ominis Investigation Workstation).
#
#     pyinstaller --noconfirm --clean install/workstation.spec
#
# The result is a single InsightHub.exe that contains the Qt runtime, the
# Ominis engine, detection tables, case workspace and graph views. Build on Windows.

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "ominis_src" / "urls.txt"), "ominis_src"),
    (str(ROOT / "ominis_src" / "social_platforms.json"), "ominis_src"),
    (str(ROOT / "ominis_src" / "platform_catalog.json"), "ominis_src"),
    (str(ROOT / "ominis_workstation" / "assets"), "ominis_workstation/assets"),
]

a = Analysis(
    [str(ROOT / "ominis_workstation.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "ominis_src.engine_queriers",
        "ominis_src.url_normalizer",
        "ominis_src.page_inspector",
        "ominis_src.proxy_manager",
        "ominis_src.report_writer",
        "ominis_src.orchestrator",
        "ominis_src.validation",
        "ominis_src.correlate",
        "ominis_src.case",
        "ominis_src.case_bundle",
        "ominis_src.case_graph_html",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="InsightHub",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "ominis_workstation" / "assets" / "icon.ico"),
    version=str(ROOT / "ominis_workstation" / "assets" / "version_info.txt"),
)
