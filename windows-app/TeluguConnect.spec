# PyInstaller build:  .venv\Scripts\pyinstaller TeluguConnect.spec --noconfirm
# Output: dist\TeluguConnect\TeluguConnect.exe (one folder, starts fast, no Python needed)
a = Analysis(
    ["run_app.py"],
    datas=[("teluguconnect_desktop/assets", "assets")],
    excludes=["tkinter", "unittest", "pytest", "PIL", "numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="TeluguConnect",
    icon="teluguconnect_desktop/assets/icon.ico",
    console=False,          # windowed app (no console window)
    version="version_info.txt",
)
coll = COLLECT(exe, a.binaries, a.datas, name="TeluguConnect")
