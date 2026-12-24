# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包設定：雙擊 build_exe.bat 會依此檔產生 dist\HSV影像處理工具.exe
# （單一 exe、不開主控台視窗、內含 Python 與所有套件，免安裝即可執行）

a = Analysis(
    ["hsv_live_editor.py"],
    datas=[("app.ico", ".")],  # 視窗左上角圖示
    excludes=[],
)
# 本程式不讀寫影片，移除 OpenCV 的 FFmpeg 影片模組（約 28 MB）以縮小 exe
a.binaries = [b for b in a.binaries if "opencv_videoio_ffmpeg" not in b[0]]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="HSV影像處理工具",
    console=False,   # 不顯示黑色主控台視窗
    upx=False,
    icon=["app.ico"],
)
