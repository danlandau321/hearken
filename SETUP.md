# Hearken: setup and details

## Getting the app

Most people should just download it: see [DOWNLOAD.md](DOWNLOAD.md). The app in Applications on my own Mac is that same download.

## Working on the code (Apple Silicon Mac)

```
git clone https://github.com/danlandau321/hearken ~/listen
~/listen/setup.sh
```

That installs the tools and adds the `hearken` command for Terminal. To try the window from the code: `~/listen/.venv/bin/python ~/listen/shared/hearken_window.py`.

## Using it

- **App:** open Hearken, drop in a PDF or Word document (or paste a web address or file path), optionally type pages, pick a voice, press Make Audio. The MP3 goes to the Desktop. Drop in several documents at once to get one MP3 for each. Or click "paste text instead" to hear text copied from a web page.
- **Terminal:** `hearken file.pdf`, `hearken book.pdf 3-5`, `hearken https://example.org/file.pdf "pages 10-12"`.

| Option | What it does |
| --- | --- |
| `--text` | Print the cleaned text and stop. Use it to check what will be read. |
| `--pages 3-5` | Only these pages, by the number printed on the page (also `1-4,9`). |
| `--file-pages` | Count pages from the start of the file instead. |
| `--speed 1.2` | Speak faster or slower. |
| `--voice man` | `woman` (the default), `man`, or any Kokoro voice name such as `af_bella`. |
| `--no-chime` | Leave off the bell at the end of the recording. |
| `--keep-references` | Also read a reference list at the end of a paper. |
| `--out ~/Desktop` | Where to save. Without it, the MP3 goes to `My Drive/Listen` in Google Drive for desktop. |

## Reading rules

- Columns are read in order; running headers, page numbers, footnotes, `{1}` source notes, figures, tables and captions are skipped.
- Words hyphenated across lines, columns or pages are rejoined. Invisible hyphenation "spaces" (dis ci ples) are removed.
- A line break with no punctuation is read as a full stop. `--` is an em dash.
- Scripture: `Heb 10:35-38 KJV` is "Hebrews ten, thirty-five through thirty-eight, King James Version". Verse numbers like `(36)` inside an announced passage are dropped.
- `Z. '01-118` is "Zion's Watch Tower, nineteen oh one, page one eighteen".
- `R2792:3` is "Reprint twenty-seven ninety-two, paragraph three".
- `A124` to `F...` are "Volume one, page one twenty-four" through Volume six. `Q`, `T`, `CR`, `HG`, `NS`, `OV`, `PD`, `PT`, `SM` follow the standard legend.
- `G5281` is "Strong's Greek fifty-two eighty-one"; `H` numbers are Strong's Hebrew.

- Bible names and study words are said as listed in `names.txt` (about 500 so far: the commonest names in the King James Bible that the voice got wrong or had to guess). To fix a name, add or change its line there; the top of the file explains the letters. American usage wins over the textbook.
- A heading set in capitals is read as words, not spelled out.
- Every recording ends with a two-note bell.

These live in `refs.py` (references), `names.txt` (names) and `listen.py` (everything else).

## Where things are

- `listen.py`, `refs.py`, `names.py` and `names.txt`: the tool. `listen` is the launcher.
- `shared/`: the window (`index.html` is the screen, `hearken_window.py` connects it to the engine). `app/icon/draw.swift` draws the icon.
- The Kokoro voice model (about 330 MB) is cached in `~/.cache/huggingface`; after the first run no network is needed.

## Limits

- Scanned PDFs (pictures of pages) have no text to read.
- Word documents have no fixed page numbers, so page ranges apply to PDFs only.
- About 7 minutes of audio per minute of work on an M-series MacBook Air.

## How the apps are built

- `shared/` holds one window for both systems (`index.html` is the screen, `hearken_window.py` connects it to the engine).
- It uses the "lean" voice engine (`--engine lean`): the same Kokoro voice played by ONNX Runtime instead of PyTorch, which makes the app far smaller. The voice file is the compact one (`kokoro-v1.0.int8.onnx`, 92 MB), which on my Mac makes audio about 8 times faster than it plays. `requirements-lean.txt` lists what it needs.
- `shared/Hearken.spec` packages it with PyInstaller; `shared/hearken.iss` makes the Windows installer.
- GitHub builds, tests and publishes both apps: Actions tab > "Build apps" > Run workflow. The downloads appear on the Releases page, and the links in DOWNLOAD.md always point at the newest ones.
- Each build is stamped with its number (`shared/version.txt`, written by the build). When the app opens it asks GitHub for the newest release and, if that number is higher, shows "A newer Hearken is ready" with a button that opens DOWNLOAD.md. The notice also says what is new: the first sentence after "What is new:" in DOWNLOAD.md (which becomes the release notes), so rewrite that sentence for every release and keep it under 120 characters. It sends nothing about the person or their documents. The voice last chosen is kept in a small settings file (`Application Support/Hearken` on a Mac, `AppData/Roaming/Hearken` on Windows).
- On Windows the "choose files" window is shown by a small separate PowerShell program (`PICKER` in `shared/hearken_window.py`), not by Hearken itself. Shown from inside Hearken it froze the whole window on one tester's PC, in builds 6 and 7. If it cannot open, Hearken says so and points to drag and drop. Problems are noted in `log.txt` beside the settings file; ask a tester for that file when something goes wrong. The Windows build tests that the chooser really opens.
- `tests/smoke.py` is the check the build runs: a two-column PDF, a Word file and a short MP3.
- On Windows, old `.doc` and `.rtf` files are not supported; `.docx` and PDF are.
