# Hearken

*"He that hath ears to hear, let him hear."*

**[Download Hearken for Windows or Mac](DOWNLOAD.md)**

## What it is

A small app for Windows and Mac that turns Bible Student documents into audio. I drop in one or more PDFs or Word documents (or paste a link or the text itself), optionally pick the pages, and it gives me an MP3 for each that I can listen to.

It reads the text in the right order even on two- and three-column pages, skips page headers, footnotes and tables, and says references the way a person would. "Heb 10:35-38 KJV" becomes "Hebrews ten, thirty-five through thirty-eight, King James Version", and "R2792:3" becomes "Reprint twenty-seven ninety-two, paragraph three". It knows how to say about 500 Bible names the way we say them (Balaam is "BAY-lem").

I can pick a woman's or a man's voice. Each recording ends with a soft bell, so one doesn't run into the next. The app tells me when a newer version is out.

## Why I built it

I wanted to listen to study material, like the daily Manna comments and books such as The Life of Christ, when I can't sit and read. Ordinary read-aloud tools trip over this material: they read columns out of order and turn every citation into a string of letters and numbers. I built this for myself first, and I hope to share it with others in my group once the kinks are worked out.

## What it's built with

- Python, with PyMuPDF4LLM to read PDFs and python-docx to read Word files
- Kokoro (the `af_jessica` and `am_onyx` voices, picked to stay clear when sped up and to sound distinct from each other) for the speech, running entirely on your own computer, and ffmpeg to make the MP3
- One window for both Windows and Mac, made with pywebview, and packaged with PyInstaller
- Claude Code, which wrote the code with me

Setup steps, options and the full list of reading rules are in [SETUP.md](SETUP.md).
