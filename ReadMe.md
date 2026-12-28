# ExtractFrames

A PyQt5 desktop app that captures frames from YouTube live streams.

I built it in 2019-2020, in my final university year, to gather dataset frames for a friend's thesis, [*Large-Scale Face Detection in the Wild*](https://qasimahmedsyed.github.io/#projects). The faces were labelled manually.

## Features

### Done
- Play a saved channel (Geo, ARY, Samaa, Aaj by default) or paste a YouTube URL
- Manage channels: add, edit, delete and reset, with any playable `http`/`https` link
- Custom channel icons from a PNG/JPG file or image link
- Capture a frame every N seconds, with elapsed time and image count
- Choose where to save; images are sorted into per-channel folders
- Streams load in the background, so the window stays responsive
- Switching channels stops capture; the status bar shows what is happening
- A stream that ends or freezes is reloaded, and capture carries on
- Opens with a 16:9 video area

### Planned
- Show load errors on the video area
- Detection switch: when on, save only frames that contain a face
- Label faces as `mask_face` or `unmask_face`, with clean images and labels in separate files

## Screenshots

![App playing a live stream](assets/screenshots/app.png)

![Capture in progress](assets/screenshots/capture.png)

![Saved frames](assets/screenshots/output.png)

## Run (Windows)

Needs Python 3.14 and VLC media player (64-bit). Run from the project folder.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Images are saved in `saved_images/`. Use **Select Save Location** to pick another place, or set `EXTRACT_FRAMES_BASE_DIR` to change the default.

Your channel list is kept in `channels.db` in the project folder (not tracked by Git).

## Tests

```powershell
.venv\Scripts\python -m unittest -v
```

## Project layout

| Path | What it holds |
|---|---|
| `main.py` | Entry point |
| `streaming/config.py` | Default channels, paths and settings |
| `streaming/channels.py` | Saved channel list (SQLite) and its rules |
| `streaming/channel_bar.py` | Channel buttons and the "..." menu |
| `streaming/dialog.py` | Manage Channels window |
| `streaming/icons.py` | Custom channel icons |
| `streaming/stream.py` | Finds the stream URL with yt-dlp |
| `streaming/player.py` | VLC playback and its background worker |
| `streaming/capture.py` | Save folders and the capture thread |
| `streaming/ui.py` | The window |
| `tests/` | Unit tests |

## Notes

- The `v1.0` tag keeps the revived original, a single `streaming.py`.
- To run today, `pafy` was replaced with `yt-dlp` and the channel links were updated.
- PyQt5 is pinned to 5.15.11 because 5.15.12 crashed at startup.

