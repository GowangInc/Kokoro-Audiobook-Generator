# Kokoro Audiobook Generator

This tool converts PDF novels into high-quality MP3 audiobooks using the local **Kokoro TTS** model. It is optimized for NVIDIA GPUs (RTX 3090/4090) on Windows 11.

## 🚀 How to Run

1.  **Drop your PDFs** into the `inputs` folder.
2.  Open your terminal (PowerShell) in the project folder.
3.  Run the script:
    ```powershell
    uv run main.py
    ```

**What happens next?**
* The script cleans the text and chunks it by sentence.
* It generates audio (visualized by a progress bar).
* It converts the audio to MP3.
* The final MP3 + original PDF are moved to the `completed` folder.
* **Bonus:** A copy of the MP3 is automatically sent to `F:\My Drive\books`.

---

## 🛠️ One-Time Installation

If you are setting this up on a new machine, follow these steps strictly to avoid "DLL Hell" or CPU-only errors.

### 1. System Requirements
* **Windows 11**
* **NVIDIA GPU** (RTX 30 series or newer recommended)
* **[uv](https://github.com/astral-sh/uv)** (Python package manager)

### 2. Install External Tools
Run these commands in PowerShell (Administrator) to install audio backends:

1.  **FFmpeg** (Required for MP3 conversion):
    ```powershell
    winget install -e --id Gyan.FFmpeg
    ```
    *Restart your terminal after installing this.*

2.  **eSpeak NG** (Required for Kokoro phonemes):
    * Download the [MSI Installer here](https://github.com/espeak-ng/espeak-ng/releases).
    * Install it.
    * **Important:** Add `C:\Program Files\eSpeak NG` to your System PATH variable if it isn't added automatically.

### 3. Project Setup
1.  Create a folder (e.g., `audio-book-maker`) and navigate to it.
2.  Create a file named `pyproject.toml` and paste this content. **Do not skip this.** It forces the correct GPU drivers:

    ```toml
    [project]
    name = "audio-book-maker"
    version = "0.1.0"
    description = "Kokoro Audiobook Generator"
    requires-python = ">=3.10"
    dependencies = [
        "kokoro",
        "pypdf",
        "nltk",
        "soundfile",
        "numpy",
        "scipy",
        "tqdm",
        "hf_transfer",
        "torch==2.5.1+cu121",
        "torchvision==0.20.1+cu121",
        "torchaudio==2.5.1+cu121",
        "pydub>=0.25.1",
        "pip>=25.3",
        "pillow>=12.1.0",
        "ebooklib>=0.18",
        "beautifulsoup4>=4.12.3",
        "lxml>=5.1.0",
    ]

    [[tool.uv.index]]
    name = "pytorch"
    url = "https://download.pytorch.org/whl/cu121"
    explicit = true

    [tool.uv.sources]
    torch = { index = "pytorch" }
    torchvision = { index = "pytorch" }
    torchaudio = { index = "pytorch" }
    ```

3.  Initialize the environment:
    ```powershell
    uv sync
    ```

---

## ⚙️ Configuration

You can customize the following variables at the top of `main.py`:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VOICE_NAME` | `"am_michael"` | The voice ID. Options: `af_bella`, `af_sarah`, `am_adam`, etc. |
| `MP3_BITRATE` | `"192k"` | Audio quality. Lower (e.g., "128k") = smaller file size. |
| `MAX_CHUNK_CHARS` | `450` | Safe sentence length for the model. |

### ☁️ Optional: Google Drive Sync
To automatically copy the final MP3 to Google Drive (or any other folder), set the `DRIVE_FOLDER` environment variable:

**PowerShell:**
```powershell
$env:DRIVE_FOLDER = "F:\My Drive\books"
uv run main.py
```

**Command Prompt:**
```cmd
set DRIVE_FOLDER=F:\My Drive\books
uv run main.py
```

If this variable is not set, the file will simply remain in the `completed` folder.

### 🎙️ Available Voices

| Code | Gender | Accent | Style Description |
| :--- | :--- | :--- | :--- |
| `am_michael` | Male | American | Clear, professional (The default) |
| `am_adam` | Male | American | Deep, narrator-style |
| `am_echo` | Male | American | Softer, conversational |
| `am_eric` | Male | American | Energetic |
| `af_bella` | Female | American | Smooth, calm |
| `af_sarah` | Female | American | Professional, slightly higher pitch |
| `af_nicole` | Female | American | Whispery / Soft |
| `af_sky` | Female | American | Bright, clear |
| `bf_emma` | Female | British | Standard RP British |
| `bf_isabella` | Female | British | Slightly deeper British |
| `bm_george` | Male | British | Standard RP British |
| `bm_lewis` | Male | British | Older, distinguished |

## ❓ Troubleshooting

**Error: `WinError 1114` or `c10.dll not found`**
* You are likely missing the **Visual C++ Redistributable**. [Download it here](https://aka.ms/vs/17/release/vc_redist.x64.exe).
* Ensure you are **not** running inside a Conda environment (`(base)`). Run `conda deactivate`.

**Error: `FFmpeg not found`**
* Did you restart your terminal after `winget install`?
* Type `ffmpeg -version` in your terminal. If it fails, add FFmpeg to your System PATH manually.

**Warning: `Symlink support...`**
* Enable **Developer Mode** in Windows Settings to allow faster model caching.
