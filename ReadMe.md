# ExtractFrames

A PyQt5 desktop app that captures frames from YouTube live streams.

I built it in 2019-2020, in my final university year, to gather dataset frames for a friend's thesis, [*Large-Scale Face Detection in the Wild*](https://qasimahmedsyed.github.io/#projects). The faces were labelled manually.

## Features

- Play one of four news channels (Geo, ARY, Samaa, Aaj) or paste a YouTube URL
- Capture a frame every N seconds
- See elapsed time and image count
- Choose where to save; images are sorted into per-channel folders

## Screenshots

![App playing a live stream](assets/screenshots/app.png)

![Capture in progress](assets/screenshots/capture.png)

![Saved frames](assets/screenshots/output.png)

## Run (Windows)

Needs Python 3.14 and VLC media player (64-bit).

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python streaming.py
```

## Notes

- To run today, `pafy` was replaced with `yt-dlp` and the channel links were updated.
- Only `streaming.py` has been run on the current setup.