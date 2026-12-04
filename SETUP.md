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

- **App:** open Hearken, drop in a PDF or Word document (or paste a web address or file path), optionally type pages, press Make Audio. The MP3 goes to the Desktop. Drop in several documents at once to get one MP3 for each. Or click "paste text instead" to hear text copied from a web page.
- **Terminal:** `hearken file.pdf`, `hearken book.pdf 3-5`, `hearken https://example.org/file.pdf "pages 10-12"`.

| Option | What it does |
| --- | --- |
| `--text` | Print the cleaned text and stop. Use it to check what will be read. |
| `--pages 3-5` | Only these pages, by the number printed on the page (also `1-4,9`). |
| `--file-pages` | Count pages from the start of the file instead. |
| `--speed 1.2` | Speak faster or slower. |
| `--voice af_bella` | Another Kokoro voice. |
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

These live in `refs.py` (references) and `listen.py` (everything else).

## Where things are

- `listen.py`, `refs.py`: the tool. `listen` is the launcher.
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
- `tests/smoke.py` is the check the build runs: a two-column PDF, a Word file and a short MP3.
- On Windows, old `.doc` and `.rtf` files are not supported; `.docx` and PDF are.
