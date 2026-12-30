# Build settings for PyInstaller. Creates dist/Video Uploader with the exe inside.
import re

analysis = Analysis(
    ["main.py"],
    datas=[("assets", "assets")],
    excludes=["tkinter", "numpy", "PIL", "PySide6.QtNetwork", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.QtOpenGL"],
)

# Leave out large parts that the program doesn't use, and files Windows already has.
unused = re.compile(r"(api-ms-win-|ucrtbase|opengl32sw|translations|QtNetwork"
                    r"|Qt6(Qml|Quick|Pdf|Network|OpenGL|VirtualKeyboard))", re.I)


def needed(entry):
    name = entry[0].replace("\\", "/")
    if "discovery_cache/documents/" in name:  # descriptions of all other Google services
        return name.endswith("/youtube.v3.json")
    return not unused.search(name)


exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="Video Uploader",
          console=False, upx=False, icon="assets/app.ico", contents_directory="libs")
COLLECT(exe, [e for e in analysis.binaries if needed(e)],
        [e for e in analysis.datas if needed(e)], upx=False, name="Video Uploader")
