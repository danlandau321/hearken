"""Hearken's window, written once for both Mac and Windows (pywebview).

The page in index.html is the whole interface; this file connects its buttons
to the same `listen.py` engine the Mac app uses."""
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import webview
from webview.dom import DOMEventHandler

FROZEN = getattr(sys, "frozen", False)          # True inside the packaged app
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
HERE = ROOT / "shared"
# The engine runs as a second copy of this program so it can be stopped cleanly.
ENGINE = [sys.executable, "--cli"] if FROZEN else [sys.executable, str(Path(__file__).resolve()), "--cli"]
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}
READABLE = (".pdf", ".docx", ".doc", ".rtf", ".txt")
MAC = sys.platform == "darwin"


def player_name(mp3: Path) -> str:
    """'Play in Apple Music' on a Mac; plain 'Play' where we can't tell."""
    if MAC:
        try:
            from AppKit import NSWorkspace
            from Foundation import NSURL, NSBundle
            app = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.fileURLWithPath_(str(mp3)))
            name = Path(app.path()).stem
            if (NSBundle.bundleWithURL_(app).bundleIdentifier() or "").startswith("com.apple.Music"):
                name = "Apple " + name
            return "Play in " + name
        except Exception:
            pass
    return "Play"


class Api:
    def __init__(self):
        self.window = None
        self.process = None
        self.result = None

    def js(self, call: str, *args):
        self.window.evaluate_js(f"{call}({', '.join(json.dumps(a) for a in args)})")

    def choose(self):
        picked = self.window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=("Documents (*.pdf;*.docx;*.doc;*.rtf;*.txt)",))
        return picked[0] if picked else None

    def start(self, source, pages):
        if not re.match(r"https?://", source, re.I):
            source = os.path.expanduser(source.strip("\"'"))
            if not os.path.isfile(source):
                return self.js("done", False, "That isn't a web address (URL) or a file on this computer.", "")
        threading.Thread(target=self._run, args=(source, pages), daemon=True).start()

    def start_text(self, text, title):
        """Pasted text: save it as a text file named for the audio, then read that."""
        import tempfile
        text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
        if len(text.split()) < 3:
            return self.js("done", False, "Paste some text first.", "")
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title).strip(" .")
        if not name:
            first = next(l for l in text.splitlines() if l.strip())
            name = re.sub(r"[^\w' -]+", " ", " ".join(first.split()[:7])).strip() or "Pasted text"
        source = Path(tempfile.mkdtemp(prefix="hearken-")) / (name[:80].strip() + ".txt")
        source.write_text(text, encoding="utf-8")
        threading.Thread(target=self._run, args=(str(source), ""), daemon=True).start()

    def _run(self, source, pages):
        desktop = Path.home() / "Desktop"
        cmd = ENGINE + [source, "--out", str(desktop if desktop.is_dir() else Path.home())]
        if pages:
            cmd += ["--pages", pages]
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        if MAC:
            env["PATH"] = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        env=env, text=True, encoding="utf-8", errors="replace",
                                        **NO_WINDOW)
        lines, buf = [], ""
        while True:
            ch = self.process.stdout.read(1)
            if not ch:
                break
            if ch in "\r\n":
                line, buf = buf.strip(), ""
                if not line:
                    continue
                lines.append(line)
                m = re.search(r"(\d+)%.*?(about\s+[\d.]+ min left)?\s*$", line)
                if "speaking:" in line and m:
                    self.js("progress", int(m.group(1)), "Speaking… " + (m.group(2) or ""))
                elif "words" in line:
                    self.js("progress", 0, "Loading the voice…")
            else:
                buf += ch
        code = self.process.wait()
        saved = next((l for l in reversed(lines) if l.startswith(("Saved ", "Replaced "))), None)
        if code == 0 and saved:
            self.result = Path(saved.split(" ", 1)[1])
            detail = next((l for l in reversed(lines) if "minutes of audio" in l), "").split(",")[0]
            self.js("done", True, f"Done. {detail} — saved to your Desktop.", player_name(self.result))
        elif code < 0 or code == 15:
            self.js("done", None, "Stopped.", "")
        else:
            last = next((l for l in reversed(lines) if "speaking:" not in l), "Something went wrong.")
            self.js("done", False, last, "")

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def play(self):
        if self.result:
            os.startfile(self.result) if os.name == "nt" else subprocess.run(["open", str(self.result)])

    def reveal(self):
        if self.result:
            if os.name == "nt":
                subprocess.run(["explorer", "/select,", str(self.result)])
            else:
                subprocess.run(["open", "-R", str(self.result)])


def come_forward():
    """Mac: open in front of other windows (must run on the main thread)."""
    if not MAC:
        return
    try:
        from AppKit import NSApp, NSRunningApplication
        from PyObjCTools import AppHelper

        def front():
            NSApp.activateIgnoringOtherApps_(True)
            NSRunningApplication.currentApplication().activateWithOptions_(3)
            for w in NSApp.windows():
                if w.isVisible() and w.canBecomeMainWindow():
                    w.makeKeyAndOrderFront_(None)
                    w.orderFrontRegardless()
        for delay in (0.0, 0.6, 1.5):
            AppHelper.callLater(delay, front)
    except Exception:
        pass


def main():
    if "--cli" in sys.argv:                      # engine mode: no window
        sys.argv = [sys.argv[0]] + sys.argv[sys.argv.index("--cli") + 1:]
        sys.path.insert(0, str(ROOT))
        import listen
        return listen.run()
    api = Api()
    window = webview.create_window("Hearken", str(HERE / "index.html"), js_api=api,
                                   width=420, height=740, resizable=False,
                                   background_color="#4a40c4")
    api.window = window
    window.events.shown += come_forward

    def on_drop(event):
        files = event["dataTransfer"]["files"]
        path = files[0].get("pywebviewFullPath") if files else None
        if path and path.lower().endswith(READABLE):
            api.js("setFile", path)
        elif path:
            api.js("done", False, f"{Path(path).name} is not a PDF or Word document.", "")

    def bind(win):
        come_forward()
        for name in ("dragenter", "dragstart", "dragover"):
            getattr(win.dom.document.events, name).__iadd__(DOMEventHandler(lambda e: None, True, True))
        win.dom.document.events.drop += DOMEventHandler(on_drop, True, True)

    webview.start(bind, window)


if __name__ == "__main__":
    main()
