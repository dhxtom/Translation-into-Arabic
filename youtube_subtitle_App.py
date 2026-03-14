#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YouTube Subtitle Translator Player - v2
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
نظام ملفات منظم:
  Subtitles/
  ├── Original/     ← ملفات SRT الأصلية (إنجليزي)
  └── Translated/   ← ملفات SRT المترجمة (عربي)

pip install yt-dlp anthropic
"""

import os, re, sys, time, shutil, threading, subprocess, json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

# ══════════════════════════════════════════════════════════
#  ثوابت
# ══════════════════════════════════════════════════════════
BG     = "#0a0a12"
PANEL  = "#12121e"
PANEL2 = "#16162a"
BORDER = "#1e1e30"
ACCENT = "#e8b84b"
ACC2   = "#c9963a"
TEXT   = "#f0ead6"
MUTED  = "#5a5470"
GREEN  = "#4ecb71"
RED    = "#e85c5c"
BLUE   = "#5b9cf6"

FS     = ("Courier New", 10)
FSB    = ("Courier New", 10, "bold")
FG     = ("Georgia", 11)
FGB    = ("Georgia", 12, "bold")


# ══════════════════════════════════════════════════════════
#  مجلدات المشروع
# ══════════════════════════════════════════════════════════

def get_dirs() -> tuple[Path, Path, Path]:
    base = Path(__file__).resolve().parent / "Subtitles"
    orig = base / "Original"
    tran = base / "Translated"
    orig.mkdir(parents=True, exist_ok=True)
    tran.mkdir(parents=True, exist_ok=True)
    return base, orig, tran


# ══════════════════════════════════════════════════════════
#  SRT Helpers
# ══════════════════════════════════════════════════════════

def parse_srt_time(t: str) -> float:
    t = t.strip()
    h, m, rest = t.split(":")
    s, ms = rest.replace(",", ".").split(".")
    return int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000

def fmt_time(sec: float) -> str:
    sec = max(0, sec)
    ms = int((sec % 1) * 1000)
    s  = int(sec)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def fmt_clock(sec: float) -> str:
    sec = max(0, int(sec))
    h, sec = divmod(sec, 3600)
    m, s   = divmod(sec, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

def parse_srt(text: str) -> list:
    subs = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        tl = next((l for l in lines if "-->" in l), None)
        if not tl:
            continue
        parts = tl.split("-->")
        try:
            start = parse_srt_time(parts[0])
            end   = parse_srt_time(parts[1])
        except Exception:
            continue
        idx  = lines.index(tl)
        body = " ".join(lines[idx+1:]).strip()
        subs.append({"start": start, "end": end, "text": body})
    subs.sort(key=lambda x: x["start"])
    return subs

def merge_srt(subs: list, max_words=18, max_dur=8.0) -> list:
    if not subs:
        return []
    result, cur = [], dict(subs[0])
    for nxt in subs[1:]:
        ends = bool(re.search(r'[.!?]\s*$', cur["text"]))
        dur  = nxt["end"] - cur["start"]
        if not ends and len(cur["text"].split()) < max_words and dur <= max_dur:
            cur["end"]  = nxt["end"]
            cur["text"] = cur["text"].rstrip() + " " + nxt["text"].lstrip()
        else:
            result.append(cur)
            cur = dict(nxt)
    result.append(cur)
    return result

def subs_to_srt(subs: list) -> str:
    parts = []
    for i, s in enumerate(subs, 1):
        parts.append(f"{i}\n{fmt_time(s['start'])} --> {fmt_time(s['end'])}\n{s['text']}\n")
    return "\n".join(parts)

def load_srt_file(path: Path) -> list:
    with open(path, encoding="utf-8-sig") as f:
        raw = f.read()
    return merge_srt(parse_srt(raw))


# ══════════════════════════════════════════════════════════
#  yt-dlp
# ══════════════════════════════════════════════════════════

def run_cmd(cmd, on_line=None) -> int:
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    for line in p.stdout:
        if on_line: on_line(line.rstrip())
    return p.wait()

def newest_srt(folder: Path):
    srts = list(folder.glob("*.srt"))
    return max(srts, key=lambda p: p.stat().st_mtime) if srts else None

def download_srt(url: str, orig_dir: Path, log) -> Path | None:
    tmp = orig_dir / "_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    tmpl = str(tmp / "%(title)s [%(id)s].%(ext)s")

    for label, flag in [("تلقائية (Auto)", "--write-auto-sub"),
                        ("يدوية (Manual)", "--write-sub")]:
        log(f"🔎 أجرب الترجمة الـ{label}...")
        run_cmd(["yt-dlp", "--skip-download", flag,
                 "--sub-format", "srt", "--convert-subs", "srt",
                 "-o", tmpl, url], on_line=log)
        p = newest_srt(tmp)
        if p:
            dst = orig_dir / p.name
            if dst.exists():
                dst = orig_dir / f"{p.stem}_{int(time.time())}.srt"
            shutil.move(str(p), str(dst))
            shutil.rmtree(tmp, ignore_errors=True)
            log(f"✅ حُفظ الأصلي: {dst.name}")
            return dst

    shutil.rmtree(tmp, ignore_errors=True)
    return None


# ══════════════════════════════════════════════════════════
#  Claude Translator
# ══════════════════════════════════════════════════════════

def translate_batch_claude(texts: list, api_key: str) -> list:
    numbered = "\n".join(f"{i+1}. {t}" for i, t in enumerate(texts))
    prompt = (
        "أنت مترجم محترف. ترجم هذه النصوص من الإنجليزية إلى العربية الفصحى البسيطة.\n"
        "حافظ على المصطلحات التقنية (Python, API, YOLO....) كما هي.\n"
        "أعد فقط الأرقام مع النصوص المترجمة بدون أي مقدمة:\n\n"
        f"{numbered}"
    )
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = msg.content[0].text
    except ImportError:
        import urllib.request
        body = json.dumps({
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}]
        }).encode()
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages", data=body,
            headers={"Content-Type": "application/json",
                     "x-api-key": api_key,
                     "anthropic-version": "2023-06-01"}
        )
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = json.loads(r.read())["content"][0]["text"]

    result = [""] * len(texts)
    for line in raw.strip().splitlines():
        m = re.match(r"^(\d+)\.\s+(.+)$", line.strip())
        if m:
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(texts):
                result[idx] = m.group(2).strip()
    for i, t in enumerate(texts):
        if not result[i]:
            result[i] = t
    return result

def translate_subs(subs: list, api_key: str, log, progress_cb=None) -> list:
    batch_size = 20
    translated = [dict(s) for s in subs]
    total = len(subs)
    for start in range(0, total, batch_size):
        batch = subs[start:start+batch_size]
        texts = [s["text"] for s in batch]
        bn    = start // batch_size + 1
        bt    = (total - 1) // batch_size + 1
        log(f"🌐 دفعة {bn}/{bt} ({len(texts)} كتلة)...")
        try:
            ar = translate_batch_claude(texts, api_key)
            for i, t in enumerate(ar):
                translated[start+i]["text"] = t
            log(f"   ✓ تمت الدفعة {bn}")
        except Exception as e:
            log(f"   ✗ فشلت الدفعة {bn}: {e}")
        if progress_cb:
            progress_cb(min(start+batch_size, total) / total)
    return translated


# ══════════════════════════════════════════════════════════
#  Progress Bar
# ══════════════════════════════════════════════════════════

class ProgressBar(tk.Canvas):
    def __init__(self, master, **kw):
        kw.setdefault("bg", BG)
        super().__init__(master, height=4, highlightthickness=0, **kw)
        self._r = 0.0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, r: float):
        self._r = max(0.0, min(1.0, r))
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        self.create_rectangle(0, 0, w, 4, fill=BORDER, outline="")
        if self._r > 0:
            self.create_rectangle(0, 0, int(w * self._r), 4, fill=ACCENT, outline="")


# ══════════════════════════════════════════════════════════
#  Library Panel  (اللوحة اليسرى)
# ══════════════════════════════════════════════════════════

class LibraryPanel(tk.Frame):
    """
    لوحة تعرض:
      - قائمة الترجمات الأصلية (Original)
      - قائمة الترجمات المترجمة (Translated)
    مع أزرار تحميل / فتح مجلد
    """

    def __init__(self, master, orig_dir: Path, tran_dir: Path,
                 on_load_original, on_load_translated, **kw):
        super().__init__(master, bg=PANEL2, **kw)
        self.orig_dir = orig_dir
        self.tran_dir = tran_dir
        self.on_load_original   = on_load_original
        self.on_load_translated = on_load_translated
        self._build()

    def _build(self):
        # ── عنوان
        tk.Label(self, text="📚  مكتبة الترجمات",
                 font=FGB, fg=ACCENT, bg=PANEL2).pack(pady=(10,6), padx=10, anchor="w")

        # ── قسم الأصلية
        self._section("🌐 الأصلية (EN)", self.orig_dir,
                      self.on_load_original, GREEN)

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=8, pady=6)

        # ── قسم المترجمة
        self._section("🇸🇦 المترجمة (AR)", self.tran_dir,
                      self.on_load_translated, ACCENT)

        # ── أزرار المجلدات
        btn_frame = tk.Frame(self, bg=PANEL2)
        btn_frame.pack(fill="x", padx=8, pady=8)

        self._mini_btn(btn_frame, "📂 مجلد الأصلية",
                       lambda: self._open_folder(self.orig_dir)).pack(fill="x", pady=2)
        self._mini_btn(btn_frame, "📂 مجلد المترجمة",
                       lambda: self._open_folder(self.tran_dir)).pack(fill="x", pady=2)

        # ── زر تحديث
        self._mini_btn(btn_frame, "🔄 تحديث القائمة",
                       self.refresh, BLUE).pack(fill="x", pady=(6,2))

    def _section(self, title: str, folder: Path, on_select, color: str):
        tk.Label(self, text=title, font=FSB, fg=color, bg=PANEL2).pack(
            anchor="w", padx=10, pady=(4,2))

        frame = tk.Frame(self, bg=PANEL2)
        frame.pack(fill="x", padx=6, pady=(0,4))

        lb_frame = tk.Frame(frame, bg=PANEL2)
        lb_frame.pack(fill="x")

        scrollbar = tk.Scrollbar(lb_frame, orient="vertical", bg=PANEL2)
        lb = tk.Listbox(lb_frame, font=("Courier New", 9),
                        bg=BORDER, fg=TEXT, selectbackground=ACCENT,
                        selectforeground="black", relief="flat",
                        height=6, yscrollcommand=scrollbar.set,
                        activestyle="none")
        scrollbar.config(command=lb.yview)
        scrollbar.pack(side="right", fill="y")
        lb.pack(side="left", fill="x", expand=True)

        # حفظ مرجع للقائمة
        if "Original" in str(folder):
            self._lb_orig = lb
            self._folder_orig = folder
        else:
            self._lb_tran = lb
            self._folder_tran = folder

        # زر فتح المحدد
        def _load():
            sel = lb.curselection()
            if not sel:
                messagebox.showwarning("اختر ملفاً", "اختر ملفاً من القائمة أولاً.")
                return
            name = lb.get(sel[0])
            path = folder / name
            on_select(path)

        self._mini_btn(frame, "▶ فتح المحدد", _load, ACCENT).pack(fill="x", pady=2)

        # تعبئة أولية
        self._fill_lb(lb, folder)

    def _fill_lb(self, lb: tk.Listbox, folder: Path):
        lb.delete(0, "end")
        files = sorted(folder.glob("*.srt"), key=lambda p: p.stat().st_mtime, reverse=True)
        for f in files:
            lb.insert("end", f.name)
        if not files:
            lb.insert("end", "— لا توجد ملفات —")

    def refresh(self):
        self._fill_lb(self._lb_orig, self._folder_orig)
        self._fill_lb(self._lb_tran, self._folder_tran)

    def _open_folder(self, folder: Path):
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            elif os.name == "nt":
                os.startfile(str(folder))
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as e:
            messagebox.showerror("خطأ", str(e))

    def _mini_btn(self, parent, text, cmd, bg=PANEL):
        b = tk.Button(parent, text=text, command=cmd,
                      font=("Courier New", 9), fg=TEXT, bg=bg,
                      activebackground=ACC2, activeforeground="black",
                      relief="flat", bd=0, padx=8, pady=4, cursor="hand2")
        return b


# ══════════════════════════════════════════════════════════
#  Main Application
# ══════════════════════════════════════════════════════════

class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("ترجمان v2 — مشغّل ترجمة يوتيوب ذكي")
        self.geometry("1100x680")
        self.minsize(900, 580)
        self.configure(bg=BG)

        self._, self.orig_dir, self.tran_dir = get_dirs()

        # حالة المشغّل
        self.subs_en:    list = []
        self.subs_ar:    list = []
        self.playing:    bool = False
        self._start_wall: float = 0.0
        self._offset:    float = 0.0
        self._duration:  float = 0.0
        self._after_id         = None

        # API Key (من env أو يُدخله المستخدم)
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")

        self._build_ui()

        if not shutil.which("yt-dlp"):
            self._log("⚠️  yt-dlp غير مثبت. ثبّته: pip3 install yt-dlp")

    # ──────────────────────────────────────────────────────
    #  UI
    # ──────────────────────────────────────────────────────

    def _build_ui(self):
        # ═══ رأس الصفحة
        hdr = tk.Frame(self, bg=PANEL, pady=10)
        hdr.pack(fill="x")
        tk.Label(hdr, text="▶  ترجمان",
                 font=("Georgia", 15, "bold"), fg=ACCENT, bg=PANEL).pack(side="left", padx=16)
        tk.Label(hdr, text="مشغّل ترجمة يوتيوب الذكي  v2",
                 font=FS, fg=MUTED, bg=PANEL).pack(side="left")

        self._hbtn(hdr, "🔑 API Key",  self._set_api_key,    "right", (12,0))
        self._hbtn(hdr, "📋 سجل",      self._toggle_log,      "right", (4,0))

        # ═══ جسم الصفحة (يسار = مكتبة | يمين = مشغّل)
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)

        # ── اللوحة اليسرى (المكتبة)
        self.lib = LibraryPanel(
            body,
            orig_dir=self.orig_dir,
            tran_dir=self.tran_dir,
            on_load_original=self._load_original_file,
            on_load_translated=self._load_translated_file,
            width=240
        )
        self.lib.pack(side="left", fill="y", padx=(0,0))

        # فاصل
        tk.Frame(body, bg=BORDER, width=1).pack(side="left", fill="y")

        # ── اللوحة اليمنى (المشغّل)
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        self._build_player(right)

        # ═══ السجل (مخفي افتراضياً)
        self.log_frame = tk.Frame(self, bg=PANEL)
        self.log_text  = tk.Text(self.log_frame, height=6, font=("Courier New", 9),
                                  bg=PANEL, fg="#777", relief="flat", state="disabled")
        sb = ttk.Scrollbar(self.log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log_text.pack(fill="both", expand=True, padx=8, pady=4)
        self.log_visible = False

        # ═══ شريط الحالة
        self.status_var = tk.StringVar(value="جاهز.")
        tk.Label(self, textvariable=self.status_var,
                 font=FS, fg=MUTED, bg=BG, anchor="w").pack(fill="x", padx=16, pady=(0,6))

    def _build_player(self, parent):
        # ── حقل الرابط
        url_row = tk.Frame(parent, bg=BG)
        url_row.pack(fill="x", padx=16, pady=(12,6))

        tk.Label(url_row, text="رابط يوتيوب:", font=FS, fg=MUTED, bg=BG).pack(side="left", padx=(0,6))

        self.url_var = tk.StringVar()
        entry = tk.Entry(url_row, textvariable=self.url_var,
                         font=FS, bg=PANEL, fg=TEXT, insertbackground=TEXT,
                         relief="flat", bd=6)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: self._on_fetch())

        self._btn_fetch = self._abtn(url_row, "⬇ تحميل + ترجمة", self._on_fetch, padx=(8,0))

        # ── خيار: بدون ترجمة (تحميل فقط)
        opts_row = tk.Frame(parent, bg=BG)
        opts_row.pack(fill="x", padx=16, pady=(0,4))

        self.only_dl_var = tk.BooleanVar(value=False)
        tk.Checkbutton(opts_row, text="تحميل فقط (بدون ترجمة)",
                       variable=self.only_dl_var,
                       font=("Courier New", 9), fg=MUTED, bg=BG,
                       selectcolor=BG, activebackground=BG).pack(side="left")

        # ── شريط التقدم
        self.progress = ProgressBar(parent)
        self.progress.pack(fill="x", padx=16, pady=(0,2))

        # ── منطقة الترجمة (الوسط)
        mid = tk.Frame(parent, bg=BG)
        mid.pack(fill="both", expand=True, padx=16)

        # اسم الملف المحمّل
        self.file_label = tk.Label(mid, text="", font=("Courier New", 9),
                                   fg=MUTED, bg=BG)
        self.file_label.pack(anchor="w")

        # نص الترجمة الكبير
        self.sub_label = tk.Label(mid, text="",
                                  font=("Georgia", 22),
                                  fg=ACCENT, bg=BG,
                                  wraplength=700, justify="center", anchor="center")
        self.sub_label.pack(expand=True)

        # نص إنجليزي صغير
        self.sub_en_label = tk.Label(mid, text="",
                                     font=("Courier New", 11),
                                     fg=MUTED, bg=BG,
                                     wraplength=700, justify="center")
        self.sub_en_label.pack()

        # ── شريط التحكم
        ctrl = tk.Frame(parent, bg=PANEL, pady=10)
        ctrl.pack(fill="x")

        self._btn_play  = self._abtn(ctrl, "▶  تشغيل",       self._play,  padx=(14,4))
        self._btn_pause = self._abtn(ctrl, "⏸  إيقاف مؤقت",  self._pause, padx=(4,4))
        self._btn_stop  = self._abtn(ctrl, "⏹  توقف",        self._stop,  padx=(4,4))

        tk.Label(ctrl, text="│", fg=MUTED, bg=PANEL,
                 font=("Courier New",14)).pack(side="left", padx=8)

        tk.Label(ctrl, text="ابدأ من (ث):", fg=MUTED, bg=PANEL, font=FS).pack(side="left")
        self.start_entry = tk.Entry(ctrl, width=6, font=FS,
                                    bg=BORDER, fg=TEXT, insertbackground=TEXT,
                                    relief="flat", bd=4)
        self.start_entry.insert(0, "0")
        self.start_entry.pack(side="left", padx=6)

        tk.Label(ctrl, text="│", fg=MUTED, bg=PANEL,
                 font=("Courier New",14)).pack(side="left", padx=8)

        tk.Label(ctrl, text="عرض:", fg=MUTED, bg=PANEL, font=FS).pack(side="left")
        self.view_var = tk.StringVar(value="AR")
        for val, lbl in [("AR","عربي"), ("EN","إنجليزي"), ("BOTH","الاثنين")]:
            tk.Radiobutton(ctrl, text=lbl, variable=self.view_var, value=val,
                           font=FS, fg=TEXT, bg=PANEL,
                           selectcolor=PANEL, activebackground=PANEL).pack(side="left", padx=3)

        self.time_label = tk.Label(ctrl, text="--:-- / --:--",
                                   font=FS, fg=MUTED, bg=PANEL)
        self.time_label.pack(side="right", padx=16)

    # ──────────────────────────────────────────────────────
    #  Button helpers
    # ──────────────────────────────────────────────────────

    def _abtn(self, parent, text, cmd, side="left", padx=(4,4)):
        b = tk.Button(parent, text=text, command=cmd,
                      font=FS, fg="black", bg=ACCENT,
                      activebackground=ACC2, activeforeground="black",
                      relief="flat", bd=0, padx=12, pady=6, cursor="hand2")
        b.pack(side=side, padx=padx)
        b.bind("<Enter>", lambda e: b.config(bg=ACC2))
        b.bind("<Leave>", lambda e: b.config(bg=ACCENT))
        return b

    def _hbtn(self, parent, text, cmd, side="right", padx=(4,4)):
        b = tk.Button(parent, text=text, command=cmd,
                      font=FS, fg=MUTED, bg=PANEL,
                      activebackground=BORDER, activeforeground=TEXT,
                      relief="flat", bd=0, padx=10, pady=4, cursor="hand2")
        b.pack(side=side, padx=padx)
        return b

    # ──────────────────────────────────────────────────────
    #  Log
    # ──────────────────────────────────────────────────────

    def _log(self, msg: str):
        def _do():
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(0, _do)

    def _toggle_log(self):
        if self.log_visible:
            self.log_frame.pack_forget()
        else:
            # أدرج السجل قبل شريط الحالة
            self.log_frame.pack(fill="x", padx=0, pady=0,
                                before=self.nametowidget(
                                    str(self.status_var).replace("PY_VAR","") or "."))
            self.log_frame.pack(fill="x")
        self.log_visible = not self.log_visible

    # ──────────────────────────────────────────────────────
    #  API Key
    # ──────────────────────────────────────────────────────

    def _set_api_key(self):
        key = simpledialog.askstring(
            "مفتاح Claude API",
            "أدخل Anthropic API Key:\n(اتركه فارغاً للتحميل بدون ترجمة)",
            initialvalue=self.api_key, show="*"
        )
        if key is not None:
            self.api_key = key.strip()
            n = len(self.api_key)
            self._log(f"✅ API Key: {'مضبوط' if n else 'فارغ'} ({n} حرف)")
            self.status_var.set("✅ تم تعيين API Key" if n else "⚠️  API Key فارغ")

    # ──────────────────────────────────────────────────────
    #  تحميل ملف من المكتبة
    # ──────────────────────────────────────────────────────

    def _load_original_file(self, path: Path):
        """تحميل ملف أصلي (EN) من المكتبة."""
        if not path.exists():
            messagebox.showerror("خطأ", f"الملف غير موجود:\n{path.name}")
            return
        self._stop()
        try:
            self.subs_en = load_srt_file(path)
            self.subs_ar = []
            self._duration = self.subs_en[-1]["end"] if self.subs_en else 0
            self.file_label.config(text=f"📄 {path.name}  ({len(self.subs_en)} كتلة — إنجليزي)")
            self.sub_label.config(text="✅ اضغط تشغيل  (ترجمة إنجليزية)")
            self.sub_en_label.config(text="")
            self.time_label.config(text=f"00:00 / {fmt_clock(self._duration)}")
            self.progress.set(0)
            self.status_var.set(f"✅ محمّل: {path.name}")
            self._log(f"📂 فتح الأصلي: {path.name}")

            # عرض تلقائي
            self.view_var.set("EN")

            # هل نترجم؟
            if self.api_key and not self.only_dl_var.get():
                if messagebox.askyesno("ترجمة؟",
                    f"هل تريد ترجمة هذا الملف للعربية؟\n{path.name}"):
                    self._translate_loaded()
        except Exception as e:
            messagebox.showerror("خطأ", str(e))

    def _load_translated_file(self, path: Path):
        """تحميل ملف مترجم (AR) من المكتبة."""
        if not path.exists():
            messagebox.showerror("خطأ", f"الملف غير موجود:\n{path.name}")
            return
        self._stop()
        try:
            self.subs_ar = load_srt_file(path)
            # حاول تحميل الأصلي المقابل
            orig_name = path.name.replace("_AR.srt", ".srt")
            orig_path = self.orig_dir / orig_name
            if orig_path.exists():
                self.subs_en = load_srt_file(orig_path)
                self._log(f"📂 وجدت الأصلي المقابل: {orig_name}")
            else:
                self.subs_en = []

            self._duration = self.subs_ar[-1]["end"] if self.subs_ar else 0
            self.file_label.config(text=f"📄 {path.name}  ({len(self.subs_ar)} كتلة — عربي)")
            self.sub_label.config(text="✅ اضغط تشغيل  (ترجمة عربية)")
            self.sub_en_label.config(text="")
            self.time_label.config(text=f"00:00 / {fmt_clock(self._duration)}")
            self.progress.set(0)
            self.status_var.set(f"✅ محمّل: {path.name}")
            self._log(f"📂 فتح المترجم: {path.name}")
            self.view_var.set("AR")
        except Exception as e:
            messagebox.showerror("خطأ", str(e))

    def _translate_loaded(self):
        """ترجم الملف الأصلي المحمّل حالياً."""
        if not self.subs_en:
            return
        self._set_busy(True)
        self.status_var.set("🌐 جاري الترجمة...")

        def worker():
            try:
                def prog(r):
                    self.after(0, lambda: self.progress.set(r))
                ar = translate_subs(self.subs_en, self.api_key, self._log, prog)
                # احفظ
                # ابحث عن اسم الأصلي
                orig_name = self.file_label.cget("text").split("📄 ")[-1].split("  ")[0]
                ar_name   = Path(orig_name).stem + "_AR.srt"
                ar_path   = self.tran_dir / ar_name
                with open(ar_path, "w", encoding="utf-8") as f:
                    f.write(subs_to_srt(ar))
                self.subs_ar = ar
                self.after(0, lambda: self._after_translate(ar_path))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("خطأ الترجمة", str(e)))
            finally:
                self.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def _after_translate(self, ar_path: Path):
        self.progress.set(1.0)
        self._duration = self.subs_ar[-1]["end"] if self.subs_ar else self._duration
        self.sub_label.config(text="✅ الترجمة جاهزة — اضغط تشغيل")
        self.status_var.set(f"✅ حُفظت الترجمة: {ar_path.name}")
        self.view_var.set("AR")
        self.lib.refresh()
        messagebox.showinfo("تم ✅", f"تم حفظ الترجمة:\n{ar_path.name}")

    # ──────────────────────────────────────────────────────
    #  تحميل من يوتيوب
    # ──────────────────────────────────────────────────────

    def _on_fetch(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("ناقص", "حط رابط يوتيوب أولاً.")
            return
        if not shutil.which("yt-dlp"):
            messagebox.showerror("yt-dlp", "ثبّت yt-dlp:\n\npip3 install yt-dlp")
            return
        if not self.api_key and not self.only_dl_var.get():
            if not messagebox.askyesno("بدون ترجمة",
                "ما في API Key.\nسيتم التحميل فقط. تكمل؟"):
                return

        self._stop()
        self._set_busy(True)
        self.progress.set(0)
        self.sub_label.config(text="⬇ جاري التحميل...")
        self.sub_en_label.config(text="")
        self.status_var.set("⬇ تحميل الترجمة...")

        threading.Thread(target=self._fetch_worker, args=(url,), daemon=True).start()

    def _fetch_worker(self, url: str):
        try:
            self._log("=" * 48)
            self._log(f"🔗 {url}")

            # 1) تحميل SRT → Original/
            srt_path = download_srt(url, self.orig_dir, self._log)
            if not srt_path:
                self.after(0, lambda: self._err("ما وُجدت ترجمة لهذا الفيديو."))
                return

            self.after(0, lambda: self.progress.set(0.25))

            # 2) تحليل
            self.subs_en = load_srt_file(srt_path)
            self._log(f"📝 {len(self.subs_en)} كتلة")
            self.after(0, lambda: self.progress.set(0.30))

            # 3) ترجمة
            only_dl = self.only_dl_var.get()
            if self.api_key and not only_dl:
                self.after(0, lambda: self.status_var.set("🌐 الترجمة جارية..."))

                def prog(r):
                    self.after(0, lambda: self.progress.set(0.30 + r * 0.65))

                ar_subs = translate_subs(self.subs_en, self.api_key, self._log, prog)

                # احفظ في Translated/
                ar_name = srt_path.stem + "_AR.srt"
                ar_path = self.tran_dir / ar_name
                with open(ar_path, "w", encoding="utf-8") as f:
                    f.write(subs_to_srt(ar_subs))
                self.subs_ar = ar_subs
                self._log(f"💾 حُفظت المترجمة: {ar_name}")
                lang_msg = "عربي + إنجليزي"
            else:
                self.subs_ar = []
                lang_msg = "إنجليزي فقط"

            self._duration = (
                (self.subs_ar or self.subs_en)[-1]["end"]
                if (self.subs_ar or self.subs_en) else 0
            )

            self.after(0, lambda: self._fetch_done(srt_path, lang_msg))

        except Exception as e:
            import traceback; traceback.print_exc()
            self.after(0, lambda: self._err(str(e)))
        finally:
            self.after(0, lambda: self._set_busy(False))

    def _fetch_done(self, srt_path: Path, lang_msg: str):
        self.progress.set(1.0)
        cnt = len(self.subs_ar or self.subs_en)
        self.file_label.config(text=f"📄 {srt_path.name}  ({cnt} كتلة — {lang_msg})")
        self.sub_label.config(text="✅ اضغط تشغيل")
        self.sub_en_label.config(text="")
        self.time_label.config(text=f"00:00 / {fmt_clock(self._duration)}")
        self.status_var.set(f"✅ جاهز — {cnt} كتلة ({lang_msg})")
        self.view_var.set("AR" if self.subs_ar else "EN")
        self.lib.refresh()

    # ──────────────────────────────────────────────────────
    #  Player
    # ──────────────────────────────────────────────────────

    def _play(self):
        active = self.subs_ar or self.subs_en
        if not active:
            messagebox.showwarning("لا يوجد محتوى", "حمّل ترجمة أولاً.")
            return
        if self.playing:
            return
        try:
            off = float(self.start_entry.get())
        except ValueError:
            off = 0.0
        self._offset     = max(0.0, off)
        self._start_wall = time.time() - self._offset
        self.playing     = True
        self._tick()

    def _pause(self):
        if self.playing:
            self._offset = time.time() - self._start_wall
            self.playing = False
            if self._after_id:
                self.after_cancel(self._after_id)

    def _stop(self):
        self.playing = False
        if self._after_id:
            self.after_cancel(self._after_id)
            self._after_id = None
        self._offset = 0.0
        self.start_entry.delete(0, "end")
        self.start_entry.insert(0, "0")
        self.sub_label.config(text="", fg=ACCENT)
        self.sub_en_label.config(text="")
        self.progress.set(0)
        if self._duration:
            self.time_label.config(text=f"00:00 / {fmt_clock(self._duration)}")

    def _tick(self):
        if not self.playing:
            return

        now   = time.time() - self._start_wall
        ratio = (now / self._duration) if self._duration > 0 else 0
        self.progress.set(ratio)
        self.time_label.config(text=f"{fmt_clock(now)} / {fmt_clock(self._duration)}")

        v = self.view_var.get()

        ar_s = en_s = None
        for s in (self.subs_ar or []):
            if s["start"] <= now < s["end"]:
                ar_s = s; break
        for s in (self.subs_en or []):
            if s["start"] <= now < s["end"]:
                en_s = s; break

        if v == "AR":
            main = (ar_s or en_s or {}).get("text", "")
            sec  = ""
        elif v == "EN":
            main = (en_s or {}).get("text", "")
            sec  = ""
        else:  # BOTH
            main = (ar_s or {}).get("text", "")
            sec  = (en_s or {}).get("text", "")

        self.sub_label.config(text=main, fg=ACCENT)
        self.sub_en_label.config(text=sec)

        if now >= self._duration > 0:
            self.sub_label.config(text="— انتهى —", fg=MUTED)
            self.playing = False
            self.progress.set(1.0)
            return

        self._after_id = self.after(40, self._tick)

    # ──────────────────────────────────────────────────────
    #  Helpers
    # ──────────────────────────────────────────────────────

    def _set_busy(self, busy: bool):
        s = "disabled" if busy else "normal"
        for b in (self._btn_fetch, self._btn_play):
            b.config(state=s)

    def _err(self, msg: str):
        self.sub_label.config(text=f"❌ {msg}")
        self.status_var.set(f"❌ {msg}")
        messagebox.showerror("خطأ", msg)


# ══════════════════════════════════════════════════════════

if __name__ == "__main__":
    App().mainloop()
