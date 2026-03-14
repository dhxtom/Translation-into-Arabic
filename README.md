# 🎬 Tarjaman — AI Subtitle Translator

> **Real-time Arabic subtitle translator powered by Claude AI.**
> Paste a YouTube link, and the app downloads, translates, and plays the subtitles instantly — no manual work needed.

---

## 💡 How It Works

1. Get your **Claude API Key** from [console.anthropic.com](https://console.anthropic.com) and paste it in the app
2. Paste any **YouTube link** → the app downloads the subtitles and translates them to Arabic automatically
3. **Or** — drop an already-downloaded `.srt` file into the `Subtitles/Original/` folder and play it directly

---

## 📁 Project Files

```
youtube_subtitle_App.py     ← main application
requirements.txt            ← required libraries
Subtitles/                  ← auto-created on first run
├── Original/               ← downloaded English SRT files
└── Translated/             ← translated Arabic SRT files (_AR.srt)
```

> The `Subtitles/` folder and its subfolders are **created automatically** when you run the app for the first time.

---

## ⚙️ Requirements

- Python 3.10 or higher
- A Claude API Key → [get one here](https://console.anthropic.com)

---

## 🚀 Getting Started

**1. Install dependencies**

```bash
pip3 install -r requirements.txt
```

**2. Run the app**

```bash
python3 youtube_subtitle_App.py
```

**3. Set your API Key**

Click the **🔑 API Key** button in the top right and paste your key.

---

## 🖥️ App Features

| Feature | Description |
|---|---|
| ⬇️ Auto Download | Pulls subtitles from any YouTube video |
| 🌐 AI Translation | Translates to Arabic using Claude AI |
| ▶️ Built-in Player | Plays subtitles synced to video time |
| 📚 Subtitle Library | Saves and lists all your files for instant replay |
| 🔁 Dual View | Toggle between Arabic / English / Both |

---



