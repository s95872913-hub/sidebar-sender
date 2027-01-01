import io
import json
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk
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


def get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def copy_image_to_clipboard(image_path: str) -> None:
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


def force_topmost(hwnd: int) -> None:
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


class CompactMaterialDialog(tk.Toplevel):
    def __init__(self, parent, groups, on_save, initial=None, default_group=""):
        super().__init__(parent)
        self.title("编辑素材" if initial else "添加素材")
        self.geometry("390x455")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.on_save = on_save
        self.initial = initial or {}
        self.image_path = self.initial.get("image", "")
        self.preview_img = None

        clean_groups = [g for g in groups if str(g or "").strip()]
        init_raw = str(self.initial.get("group") or default_group or "").strip()
        combo_values = [""] + clean_groups
        if init_raw and init_raw not in combo_values:
            combo_values.append(init_raw)

        self._combo_values = combo_values
        self._display_values = [
            UNGROUPED_LABEL if v == "" else v for v in combo_values
        ]

        r1 = tk.Frame(self, padx=10, pady=(10, 4))
        r1.pack(fill="x")
        tk.Label(r1, text="*名称", fg="#d93025", width=6, anchor="w").pack(side="left")
        self.name_var = tk.StringVar(value=self.initial.get("name", ""))
        tk.Entry(r1, textvariable=self.name_var, font=("Microsoft YaHei", 9)).pack(
            side="left", fill="x", expand=True
        )

        rg = tk.Frame(self, padx=10, pady=4)
        rg.pack(fill="x")
        tk.Label(rg, text="分组", width=6, anchor="w").pack(side="left")
        init_display = UNGROUPED_LABEL if init_raw == "" else init_raw
        self.group_display_var = tk.StringVar(value=init_display)
        ttk.Combobox(
            rg,
            textvariable=self.group_display_var,
            values=self._display_values,
            state="readonly",
            width=18,
        ).pack(side="left")

        r2 = tk.Frame(self, padx=10, pady=4)
        r2.pack(fill="x")
        tk.Label(r2, text="*图片", fg="#d93025", width=6, anchor="w").pack(side="left")
        tk.Button(r2, text="选图", width=6, command=self.pick_image).pack(side="left")
        tk.Button(r2, text="清图", width=5, command=self.clear_image).pack(side="left", padx=4)
        self.img_lbl = tk.Label(
            r2, text="jpg/png/gif", fg="#777", font=("Microsoft YaHei", 8), anchor="w"
        )
        self.img_lbl.pack(side="left", padx=6, fill="x", expand=True)

        self.preview_lbl = tk.Label(self, text="无预览", bg="#f4f5f7", height=5, relief="groove")
        self.preview_lbl.pack(fill="x", padx=10, pady=4)
        self.refresh_preview()

        r3 = tk.Frame(self, padx=10, pady=2)
        r3.pack(fill="both", expand=True)
        head = tk.Frame(r3)
        head.pack(fill="x")
        tk.Label(head, text="描述", anchor="w").pack(side="left")
        self.counter_lbl = tk.Label(head, text="0/1000", fg="#888", font=("Microsoft YaHei", 8))
        self.counter_lbl.pack(side="right")

        self.desc_box = scrolledtext.ScrolledText(
            r3, height=6, wrap=tk.WORD, font=("Microsoft YaHei", 9)
        )
        self.desc_box.pack(fill="both", expand=True)
        if self.initial.get("text"):
            self.desc_box.insert("1.0", self.initial["text"])
        self.desc_box.bind("<KeyRelease>", self._update_counter)
        self._update_counter()

        foot = tk.Frame(self, padx=10, pady=8)
        foot.pack(fill="x")
        tk.Button(foot, text="保存", bg="#1a73e8", fg="white", width=9, command=self.save).pack(
            side="right"
        )
        tk.Button(foot, text="取消", width=8, command=self.destroy).pack(side="right", padx=6)

        self.lift()

    def _update_counter(self, _e=None):
        txt = self.desc_box.get("1.0", tk.END).rstrip("\r\n")
        if len(txt) > MAX_DESC_LEN:
            txt = txt[:MAX_DESC_LEN]
            self.desc_box.delete("1.0", tk.END)
            self.desc_box.insert("1.0", txt)
        self.counter_lbl.config(text=f"{len(txt)}/{MAX_DESC_LEN}")

    def pick_image(self):
        p = filedialog.askopenfilename(
            title="选择素材图片",
            parent=self,
            filetypes=[("图片", "*.jpg;*.jpeg;*.png;*.gif"), ("所有文件", "*.*")],
        )
        if p:
            self.image_path = p
            self.refresh_preview()

    def clear_image(self):
        self.image_path = ""
        self.refresh_preview()

    def refresh_preview(self):
        if self.image_path and os.path.exists(self.image_path):
            try:
                im = Image.open(self.image_path)
                im.thumbnail((160, 82))
                self.preview_img = ImageTk.PhotoImage(im)
                self.preview_lbl.config(image=self.preview_img, text="", height=0)
                self.img_lbl.config(text=os.path.basename(self.image_path), fg="#1a73e8")
                return
            except Exception:
                pass
        self.preview_img = None
        self.preview_lbl.config(image="", text="无预览", height=5)
        self.img_lbl.config(text="jpg/png/gif", fg="#777")

    def save(self):
        name = self.name_var.get().strip()
        text = self.desc_box.get("1.0", tk.END).rstrip("\r\n")
        if not name:
            messagebox.showwarning("提示", "请填写素材名称。", parent=self)
            return
        if not self.image_path and not text:
            messagebox.showwarning("提示", "请至少选图或填描述。", parent=self)
            return

        disp = self.group_display_var.get()
        if disp == UNGROUPED_LABEL or not disp.strip():
            grp = ""
        else:
            grp = disp.strip()

        payload = {
            "id": self.initial.get("id") or uuid.uuid4().hex[:8],
            "name": name,
            "group": grp,
            "image": self.image_path,
            "text": text,
        }
        self.destroy()
        self.on_save(payload)


class DirectTopmostSenderApp:
    def __init__(self, root: tk.Tk):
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
        self.current_group = None  # None=分组页, ""=未分组, str=指定分组名
        self.items = self.load_items()
        self.thumb_refs = []
        self.sending_lock = threading.Lock()
        self.last_target_hwnd = None
        self.active_dialog = None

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

    def _resolve_media_path(self, raw_path: str) -> str:
        if not raw_path:
            return ""
        candidate = os.path.join(self.media_dir, os.path.basename(raw_path))
        if os.path.exists(candidate):
            return candidate
        if os.path.isabs(raw_path) and os.path.exists(raw_path):
            return raw_path
        rel = os.path.join(self.base_dir, raw_path)
        return rel if os.path.exists(rel) else raw_path

    def _normalize_item_group(self, raw_group) -> str:
        grp = str(raw_group or "").strip()
        if grp == UNGROUPED_LABEL:
            return ""
        return grp

    def load_items(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file,
