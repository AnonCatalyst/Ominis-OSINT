# UTF-8
#
# PyInstaller spec for InsightHub (formerly Ominis Investigation Workstation).
#
#     pyinstaller --noconfirm --clean install/workstation.spec
#
# The result is dist\InsightHub\InsightHub.exe plus the _internal\ folder with
# the Qt runtime, Ominis engine, detection tables, case workspace and graph
# views (onedir layout; avoids one-file false positives). Build on Windows.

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

# Onedir build: a small launcher exe plus an _internal/ folder. Single-file
# PyInstaller executables are frequently false-positive flagged by endpoint
# security (e.g. Defender Trojan:Win32/Sabsik.EN.A!ml) because of the packed
# self-extracting stub; the onedir layout avoids that heuristic.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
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

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="InsightHub",
)
