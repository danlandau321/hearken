# PyInstaller recipe for the shared Mac/PC app.  Build:  pyinstaller shared/Hearken.spec
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
datas = [(str(root / "shared" / "index.html"), "shared"), (str(root / "shared" / "icon.png"), "shared"),
         (str(root / "models" / "kokoro-v1.0.int8.onnx"), "models"), (str(root / "models" / "voices-v1.0.bin"), "models")]
datas.append((str(root / "names.txt"), "."))
if (root / "shared" / "version.txt").is_file():        # written by the build; tells the app its own number
    datas.append((str(root / "shared" / "version.txt"), "shared"))
binaries, hidden = [], ["listen", "refs", "names"]
for pkg in ("misaki", "spacy", "en_core_web_sm", "espeakng_loader", "kokoro_onnx", "phonemizer",
            "num2words", "onnxruntime", "docx", "webview", "pymupdf", "pymupdf4llm",
            "language_tags", "imageio_ffmpeg", "thinc", "srsly", "cymem", "preshed", "blis"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception as e:
        print("skip", pkg, e)

a = Analysis([str(root / "shared" / "hearken_window.py")], pathex=[str(root)],
             binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["torch", "kokoro", "transformers", "tkinter", "matplotlib", "IPython", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Hearken", console=False,
          icon=str(root / "app" / "icon" / ("Hearken.icns" if sys.platform == "darwin" else "icon1024.png")))
coll = COLLECT(exe, a.binaries, a.datas, name="Hearken")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Hearken.app", icon=str(root / "app" / "icon" / "Hearken.icns"),
                 bundle_identifier="org.hearken.shared")
