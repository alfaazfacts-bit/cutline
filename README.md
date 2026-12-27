# Cutline — Local-First AI Video Clipping Studio

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/alfaazfacts-bit/cutline)

Turn long podcasts, interviews, and YouTube links into vertical shorts with animated word-by-word captions, smart reframing, waveform trimming, and watermark-free MP4 exports.

## Requirements

- **Python 3.10+**
- **Node.js 18+** (only needed if you rebuild or edit the frontend; a prebuilt `frontend/dist` is included)
- **ffmpeg** installed on your PATH:
  - **macOS:** `brew install ffmpeg`
  - **Ubuntu / Debian:** `sudo apt update && sudo apt install -y ffmpeg fonts-dejavu-core fonts-liberation`
  - **Windows:** `winget install Gyan.FFmpeg`

## Quick Start

1. Unzip `cutline-app.zip` and open a terminal inside the `cutline` folder.
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the app:
   - **macOS / Linux:**
     ```bash
     ./start.sh
     ```
   - **Windows (PowerShell):**
     ```powershell
     python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
     ```
4. Open `http://localhost:8000` in your browser.

## Optional AI API Keys

Cutline works offline out of the box using audio energy peaks and `ffmpeg`. To enable automatic cloud word-level transcription and LLM viral hook scoring, open **Settings** inside the app and add any of:
- OpenAI API Key (Whisper + GPT-4o mini)
- Google Gemini API Key (Gemini 2.0 Flash)
- Deepgram API Key (Nova-2 word timestamps)

Keys are saved locally in `data/settings.json` on your machine.
