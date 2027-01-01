import io
import json
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import uuid

import pyautogui
from PIL import Image, ImageTk
import pyperclip
import win32clipboard
import win32con
import win32gui

pyautogui.PAUSE = 0.05
MAX_DESC_LEN = 1000
UNGROUPED_LABEL = "未分组"
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def copy_image_to_clipboard(image_path):
    image = Image.open(image_path).convert("RGB")
    buf = io.BytesIO()
    image.save(buf, "BMP")
    dib = buf.getvalue()[14:]
    buf.close()

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_DIB, dib)
    finally:
        win32clipboard.CloseClipboard()


def force_topmost(hwnd):
    try:
        if hwnd and win32gui.IsWindow(hwnd):
            win32gui.SetWindowPos(
                hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )
    except Exception:
        pass


class DirectTopmostSenderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("快捷素材")

        self.base_dir = get_app_dir()
        self.media_dir = os.path.join(self.base_dir, "materials_media")
        os.makedirs(self.media_dir, exist_ok=True)
        self.data_file = os.path.join(self.base_dir, "materials.json")
        self.settings_file = os.path.join(self.base_dir, "settings.json")

        self.cfg = self.load_settings()
        self.root.geometry(self.cfg.get("geometry", "340x680"))
        self.root.attributes("-topmost", bool(self.cfg.get("topmost", True)))
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.groups = self._normalize_groups(self.cfg.get("groups"))
        self.current_group = None
        self.items = self.load_items()
        self.thumb_refs = []
        self.preview_ref = None
        self.sending_lock = threading.Lock()
        self.last_target_hwnd = None

        self.editing_id = None
        self.draft_image_path = ""
        self.draft_group_choices = [""]
        self.draft_group_idx = 0
        self.editor_open = False

        self._build_ui()
        self.render_list()
        self._start_watchers()

    def _normalize_groups(self, raw):
        result = []
        if isinstance(raw, list):
            for g in raw:
                name = str(g or "").strip()
                if name and name != UNGROUPED_LABEL and name not in result:
                    result.append(name)
        return result

    def load_settings(self):
        default = {
            "topmost": True,
            "auto_enter": True,
            "geometry": "340x680",
            "groups": [],
        }
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    default.update(data)
            except Exception:
                pass
        return default

    def save_settings(self):
        payload = {
            "topmost": bool(self.topmost_var.get()),
            "auto_enter": bool(self.auto_enter.get()),
            "geometry": self.root.geometry(),
            "groups": self._normalize_groups(self.groups),
        }
        tmp = self.settings_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.settings_file)

    def _resolve_media_path(self, raw_path):
        if not raw_path:
            return ""
        candidate = os.path.join(self.media_dir, os.path.basename(raw_path))
        if os.path.exists(candidate):
            return candidate
        if os.path.isabs(raw_path) and os.path.exists(raw_path):
            return raw_path
        rel = os.path.join(self.base_dir, raw_path)
        return rel if os.path.exists(rel) else raw_path

    def _normalize_item_group(self, raw_group):
        grp = str(raw_group or "").strip()
        return "" if grp == UNGROUPED_LABEL else grp

    def load_items(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    cleaned = []
                    for it in data:
                        if not isinstance(it, dict):
                            continue
                        if it.get("image"):
                            it["image"] = self._resolve_media_path(it["image"])
                        grp = self._normalize_item_group(it.get("group"))
                        it["group"] = grp
                        if grp and grp not in self.groups:
                            self.groups.append(grp)
                        cleaned.append(it)
                    return cleaned
            except Exception:
                pass
        return []

    def save_items(self):
        export_items = []
        for it in self.items:
            copied = dict(it)
            copied["group"] = self._normalize_item_group(copied.get("group"))
            img = copied.get("image") or ""
            if img:
                copied["image"] = os.path.join("materials_media", os.path.basename(img))
            export_items.append(copied)
        tmp = self.data_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(export_items, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.data_file)

    def _on_close(self):
        try:
            self.save_settings()
            self.save_items()
        except Exception:
            pass
        self.root.destroy()

    def _build_ui(self):
        top = tk.Frame(self.root, padx=4, pady=6, bg="#f4f6f9")
        top.pack(fill="x")
        tk.Button(
            top, text="+新增", bg="#1a73e8", fg="white", padx=6, command=self.open_add
        ).pack(side="left")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.render_list())
        tk.Entry(top, textvariable=self.search_var, width=8).pack(side="left", padx=4)

        self.auto_enter = tk.BooleanVar(value=bool(self.cfg.get("auto_enter", True)))
        tk.Checkbutton(
            top,
            text="回车",
            variable=self.auto_enter,
            bg="#f4f6f9",
            padx=1,
            command=self.save_settings,
        ).pack(side="right")

        self.topmost_var = tk.BooleanVar(value=bool(self.cfg.get("topmost", True)))
        tk.Checkbutton(
            top,
            text="置顶",
            variable=self.topmost_var,
            bg="#f4f6f9",
            padx=1,
            command=self._apply_topmost,
        ).pack(side="right")

        sub_bar = tk.Frame(self.root, padx=6, pady=3, bg="#eef2f6")
        sub_bar.pack(fill="x")
        self.nav_lbl = tk.Label(
            sub_bar,
            text="分组",
            bg="#eef2f6",
            fg="#333",
            font=("Microsoft YaHei", 9, "bold"),
            anchor="w",
        )
        self.nav_lbl.pack(side="left", fill="x", expand=True)
        tk.Button(
            sub_bar,
            text="+分组",
            bg="#ffffff",
            fg="#1a73e8",
            relief="solid",
            bd=1,
            padx=6,
            command=self.add_group,
        ).pack(side="right")

        self.editor_panel = tk.Frame(
            self.root, bg="#f8fafc", bd=1, relief="solid", padx=8, pady=8
        )

        ed_title_row = tk.Frame(self.editor_panel, bg="#f8fafc")
        ed_title_row.pack(fill="x", pady=2)
        self.editor_title_lbl = tk.Label(
            ed_title_row,
            text="添加素材",
            bg="#f8fafc",
            fg="#1a73e8",
            font=("Microsoft YaHei", 9, "bold"),
        )
        self.editor_title_lbl.pack(side="left")

        r1 = tk.Frame(self.editor_panel, bg="#f8fafc", pady=2)
        r1.pack(fill="x")
        tk.Label(r1, text="*名称", fg="#d93025", bg="#f8fafc", width=5, anchor="w").pack(
            side="left"
        )
        self.ed_name_var = tk.StringVar()
        tk.Entry(r1, textvariable=self.ed_name_var, font=("Microsoft YaHei", 9)).pack(
            side="left", fill="x", expand=True
        )

        rg = tk.Frame(self.editor_panel, bg="#f8fafc", pady=2)
        rg.pack(fill="x")
        tk.Label(rg, text="分组", bg="#f8fafc", width=5, anchor="w").pack(side="left")
        self.ed_group_var = tk.StringVar(value=UNGROUPED_LABEL)
        tk.Label(
            rg,
            textvariable=self.ed_group_var,
            bg="#ffffff",
            relief="groove",
            padx=6,
            pady=2,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)
        tk.Button(rg, text="切换", width=4, command=self._cycle_draft_group).pack(
            side="left", padx=4
        )

        r2 = tk.Frame(self.editor_panel, bg="#f8fafc", pady=2)
        r2.pack(fill="x")
        tk.Label(r2, text="*图片", fg="#d93025", bg="#f8fafc", width=5, anchor="w").pack(
            side="left"
        )
        tk.Button(r2, text="选图", width=5, command=self._pick_draft_image).pack(side="left")
        tk.Button(r2, text="清图", width=4, command=self._clear_draft_image).pack(
            side="left", padx=4
        )
        self.ed_img_lbl = tk.Label(
            r2, text="未选图", fg="#777", bg="#f8fafc", font=("Microsoft YaHei", 8), anchor="w"
        )
        self.ed_img_lbl.pack(side="left", padx=4, fill="x", expand=True)

        self.ed_preview_lbl = tk.Label(
            self.editor_panel, text="无预览", bg="#eef2f6", height=4, relief="groove"
        )
        self.ed_preview_lbl.pack(fill="x", pady=3)

        r3 = tk.Frame(self.editor_panel, bg="#f8fafc", pady=2)
        r3.pack(fill="x")
        tk.Label(r3, text="描述", bg="#f8fafc", anchor="w").pack(side="left")
        self.ed_counter_lbl = tk.Label(
            r3, text="0/1000", fg="#888", bg="#f8fafc", font=("Microsoft YaHei", 8)
        )
        self.ed_counter_lbl.pack(side="right")

        self.ed_desc_box = tk.Text(
            self.editor_panel, height=5, wrap=tk.WORD, font=("Microsoft YaHei", 9)
        )
        self.ed_desc_box.pack(fill="x")
        self.ed_desc_box.bind
