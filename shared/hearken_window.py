"""Hearken's window, written once for both Mac and Windows (pywebview).

The page in index.html is the whole interface; this file connects its buttons
to the same `listen.py` engine the Mac app uses."""
import json
import os
import re
import subprocess
import sys
import threading
import time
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
REPO = "danlandau321/hearken"
DOWNLOAD_PAGE = f"https://github.com/{REPO}/blob/main/DOWNLOAD.md"
VOICE_CHOICES = ("woman", "man")


def this_version() -> str:
    """The build's number, written into the app when it is packaged ("" when run from the code)."""
    try:
        return (HERE / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _numbers(version: str):
    return tuple(int(n) for n in re.findall(r"\d+", version))


def whats_new(notes: str) -> str:
    """The first sentence after "What is new:" on the download page, to show in
    the update notice. "" if the page has none or it is too long to fit."""
    m = re.search(r"^What is new:\s*(.+)$", notes or "", re.M | re.I)
    if not m:
        return ""
    line = re.sub(r"[*_`]", "", m.group(1)).strip()
    sentence = re.split(r"(?<=[a-z)])\.(?:\s|$)", line, maxsplit=1)[0].strip().rstrip(".")
    return sentence if 8 <= len(sentence) <= 120 else ""


def newest_version():
    """Ask GitHub for the newest published build: (version, what is new).
    ("", "") if it can't be reached.
    curl comes first because it trusts the same certificates the computer does."""
    url = f"https://api.github.com/repos/{REPO}/releases/latest"
    body = ""
    try:
        r = subprocess.run(["curl", "-fsSL", "--max-time", "8", "-A", "Hearken", url],
                           capture_output=True, text=True, **NO_WINDOW)
        body = r.stdout if r.returncode == 0 else ""
    except OSError:
        pass
    if not body:
        try:
            import urllib.request
            req = urllib.request.Request(url, headers={"User-Agent": "Hearken"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                body = resp.read().decode("utf-8", "replace")
        except Exception:
            return "", ""
    try:
        latest = json.loads(body)
        return str(latest.get("tag_name") or "").lstrip("v"), whats_new(str(latest.get("body") or ""))
    except (ValueError, AttributeError):
        return "", ""


def settings_file() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home())
    elif MAC:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".config"
    return base / "Hearken" / "settings.json"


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


PICKER = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
$d = New-Object Windows.Forms.OpenFileDialog
$d.Title = 'Choose documents for Hearken'
$d.Multiselect = $true
$d.Filter = 'Documents (*.pdf;*.docx;*.doc;*.rtf;*.txt)|*.pdf;*.docx;*.doc;*.rtf;*.txt|All files (*.*)|*.*'
if ($env:HEARKEN_PICKER_TEST) { $env:HEARKEN_PICKER_TEST; exit }
$front = New-Object Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }
if ($d.ShowDialog($front) -eq 'OK') { $d.FileNames }
"""


def log(text: str):
    """Keep a short diary beside the settings, so a tester can send it when something goes wrong."""
    try:
        f = settings_file().with_name("log.txt")
        f.parent.mkdir(parents=True, exist_ok=True)
        old = f.read_text(encoding="utf-8")[-20000:] if f.exists() else ""
        f.write_text(f"{old}{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}\n", encoding="utf-8")
    except OSError:
        pass


def windows_picker():
    """Windows: show the "choose files" window from a separate little program.

    Opening it from inside Hearken froze the whole window ("Not Responding") on one
    tester's PC, first from a background thread (pywebview issue 1823) and then, in
    build 7, from the window's own thread too. Windows loads other programs' add-ons
    into whatever shows that window, and one of them can lock it up. Shown from
    PowerShell, which is on every PC, nothing it does can freeze Hearken.
    Returns the chosen paths, [] if none, or None if PowerShell could not be started."""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-STA", "-Command", PICKER],
            capture_output=True, creationflags=0x08000000)      # no black window
    except OSError as e:
        log(f"file picker: could not start PowerShell: {e}")
        return None
    out = r.stdout.decode("utf-8", "replace")
    paths = [line.strip() for line in out.splitlines() if line.strip()]
    if r.returncode != 0 or r.stderr.strip():
        log(f"file picker: exit {r.returncode}: {r.stderr.decode('utf-8', 'replace').strip()[:500]}")
        if not paths:
            return None
    return paths


class Api:
    def __init__(self):
        self.window = None
        self.process = None
        self.result = None
        self.stopped = False
        self.voice = "woman"

    def js(self, call: str, *args):
        self.window.evaluate_js(f"{call}({', '.join(json.dumps(a) for a in args)})")

    def settings(self):
        """The voice picked last time, and this build's number."""
        saved = {}
        try:
            saved = json.loads(settings_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        voice = saved.get("voice")
        return {"voice": voice if voice in VOICE_CHOICES else "woman", "version": this_version()}

    def remember(self, voice):
        self.voice = voice if voice in VOICE_CHOICES else "woman"
        try:
            settings_file().parent.mkdir(parents=True, exist_ok=True)
            settings_file().write_text(json.dumps({"voice": self.voice}),
                                       encoding="utf-8")
        except OSError:
            pass

    def check_for_update(self):
        """Runs in the background when the window opens; says nothing unless there is one."""
        mine = this_version()
        if not mine:
            return
        newest, news = newest_version()
        if newest and _numbers(newest) > _numbers(mine):
            self.js("updateReady", newest, news)

    def get_update(self):
        import webbrowser
        webbrowser.open(DOWNLOAD_PAGE)

    def choose(self):
        if os.name == "nt":
            picked = windows_picker()
            if picked is not None:
                return picked
            self.js("done", False, "The file chooser would not open. Drag your document into "
                                   "the box instead, or paste its location in the line below.", "")
            return []
        picked = self.window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True,
            file_types=("Documents (*.pdf;*.docx;*.doc;*.rtf;*.txt)",))
        return list(picked) if picked else []

    def start(self, sources, pages):
        """sources: one web address or file path, or a list of files to do one after another."""
        if isinstance(sources, str):
            sources = [sources]
        checked = []
        for source in sources:
            if not re.match(r"https?://", source, re.I):
                source = os.path.expanduser(source.strip("\"'"))
                if not os.path.isfile(source):
                    return self.js("done", False, "That isn't a web address (URL) or a file on this computer.", "")
            checked.append(source)
        threading.Thread(target=self._run, args=(checked, pages if len(checked) == 1 else ""),
                         daemon=True).start()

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
        threading.Thread(target=self._run, args=([str(source)], ""), daemon=True).start()

    def _run(self, sources, pages):
        """Make one audio file per source, in order."""
        self.stopped = False
        n, saved, failed, detail = len(sources), [], [], ""
        for i, source in enumerate(sources):
            if self.stopped:
                break
            code, path, lines = self._run_one(source, pages, i, n)
            if code == 0 and path:
                saved.append(path)
                detail = next((l for l in reversed(lines) if "minutes of audio" in l), "").split(",")[0].strip()
            elif not self.stopped and not (code < 0 or code == 15):
                why = next((l for l in reversed(lines) if "speaking:" not in l), "Something went wrong.")
                failed.append((Path(source).name, why))
        if saved:
            self.result = saved[-1]
        if n == 1:
            if saved:
                self.js("done", True, f"Done. {detail} — saved to your Desktop.", player_name(self.result))
            elif failed:
                self.js("done", False, failed[0][1], "")
            else:
                self.js("done", None, "Stopped.", "")
            return
        text = f"{len(saved)} of {n} audio files saved to your Desktop."
        if len(saved) == n:
            text = f"Done. {'Both' if n == 2 else f'All {n}'} audio files are saved to your Desktop."
        elif self.stopped:
            text = "Stopped. " + text
        if failed:
            text += " Couldn't do: " + "; ".join(f"{name} ({why})" for name, why in failed)
        self.js("done", True if saved else (None if self.stopped else False), text, "")

    def _run_one(self, source, pages, index, total):
        desktop = Path.home() / "Desktop"
        cmd = ENGINE + [source, "--out", str(desktop if desktop.is_dir() else Path.home())]
        cmd += ["--voice", self.voice]
        if pages:
            cmd += ["--pages", pages]
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        if MAC:
            env["PATH"] = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        which = f"Document {index + 1} of {total}: " if total > 1 else ""

        def show(pct, text):
            self.js("progress", round((index + pct / 100) / total * 100), which + text)
        show(0, "Reading the document…")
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
                    show(int(m.group(1)), "Speaking… " + (m.group(2) or ""))
                elif "words" in line:
                    show(0, "Loading the voice…")
            else:
                buf += ch
        code = self.process.wait()
        saved = next((l for l in reversed(lines) if l.startswith(("Saved ", "Replaced "))), None)
        return code, (Path(saved.split(" ", 1)[1]) if saved else None), lines

    def stop(self):
        self.stopped = True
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
        paths = [f.get("pywebviewFullPath") for f in event["dataTransfer"]["files"]]
        paths = [p for p in paths if p]
        good = [p for p in paths if p.lower().endswith(READABLE)]
        if good:
            api.js("setFiles", good)
        elif paths:
            api.js("done", False, f"{Path(paths[0]).name} is not a PDF or Word document.", "")

    def bind(win):
        come_forward()
        for name in ("dragenter", "dragstart", "dragover"):
            getattr(win.dom.document.events, name).__iadd__(DOMEventHandler(lambda e: None, True, True))
        win.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
        threading.Thread(target=api.check_for_update, daemon=True).start()

    webview.start(bind, window)


if __name__ == "__main__":
    main()
