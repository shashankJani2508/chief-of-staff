# Laptop helper (agent/)

A small program that runs on your laptop. It reads only the folders you list, pulls the text out of
your files on the laptop itself, and sends that text (never the files) to your Chief of Staff app so
FIND can search them.

## Setup (Windows)

All commands run from the repo folder `C:\Users\Admin\Documents\chief-of-staff`.

1. **Create a device token.** In the app open Settings → Laptop helper → Add device. Copy the token
   (it is shown once).
2. **Save the token** in a new file `agent\device_token` (just the token on one line). This file is
   ignored by git. Alternatively set the environment variable `COS_DEVICE_TOKEN`.
3. **Choose folders.** Copy `agent\config.example.json` to `agent\config.json` and edit it:

   ```json
   {
     "folders": ["C:\\Users\\Admin\\Documents\\MESA"],
     "api_url": "http://localhost:8000",
     "label": "My laptop"
   }
   ```

   Use `https://...` for the deployed app. Plain `http://` is refused unless it is `localhost` or
   `127.0.0.1`. Optional settings: `max_file_mb` (50), `queue_max_items` (200), `queue_max_mb` (50),
   `rescan_minutes` (30), `debounce_seconds` (5).
4. **Check the connection:** `.venv\Scripts\python -m agent check`
5. **Run it:** `.venv\Scripts\python -m agent run` (leave the window open; Ctrl+C stops it).
   Starting it automatically at login comes in PROMPT 6.

Other commands: `python -m agent scan-once` (one scan and upload, then exit) and
`python -m agent status` (queue length, last successful upload, last error, folders).

## What it reads

- Only files inside the folders in `config.json`, of the types `.pdf .docx .pptx .xlsx .txt .md .csv`.
- It skips hidden files and folders, Office lock files (`~$...`, `.~lock...`), `*.tmp`, and files
  over the size limit (reported by name as unreadable).
- First run: a full scan. After that it watches the folders for changes and re-checks everything every
  30 minutes. Unchanged files are not re-read or re-sent (`agent\state\state.json` remembers size,
  modified time and a content hash). Deleted files are reported so they disappear from the app.

## What it never does

- Never uploads the files themselves: only extracted text with its location (page, slide, sheet, lines).
- Never changes, moves or deletes anything on your laptop.
- Never logs file text: logs contain counts and status codes only.
- If a file cannot be read, only its name and a short reason are sent.
- If the token is revoked in the app it stops sending and prints "Device token revoked or invalid".

## Offline

If the app cannot be reached, uploads wait in `agent\queue\` (on this laptop) and are retried with
growing waits (up to 15 minutes). When the queue is full the oldest upload is dropped with a warning,
and those files are sent again on the next scan.
