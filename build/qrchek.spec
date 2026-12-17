# PyInstaller: Windows uchun QRchek.exe (papka ko'rinishida, Inno Setup o'rnatadi)
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas = [("../app/static", "app/static"), ("../core/extract.js", "core")]
binaries = []
hidden = ["app.main", "core.receipt", "core.exports", "core.store", "core.fetcher", "core.qrimage", "core.ocr", "core.kabinet", "core.tgbot", "multipart", "core.updater", "core.faktura", "core.fstore", "core.agent", "app.faktura_api", "app.server", "app.desktop_api", "pypdf", "bs4"]
for pkg in ("rapidocr_onnxruntime", "onnxruntime", "zxingcpp", "playwright"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h

a = Analysis(["../desktop.py"], pathex=[".."], binaries=binaries, datas=datas, hiddenimports=hidden, excludes=["tkinter", "matplotlib", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="QRchek", console=False, icon="icon.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="QRchek")
