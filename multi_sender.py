import io
import json
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
import uuid

import pyautogui
from PIL import Image, ImageTk
import pyperclip
import win32clipboard
import win32con
import win32gui

pyautogui.PAUSE = 0.05


def get_app_dir() -> str:
    if getattr(os, "frozen", False):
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


class SidebarTemplateEditor(tk.Toplevel):
    def __init__(self, parent, groups, default_group, on_save, initial=None):
        super().__init__(parent)
        self.title("编辑图文话术" if initial else "新增图文话术")
        self.geometry("460x480")
        self.attributes("-topmost", True)
        self.on_save = on_save
        self.initial = initial or {}
        self.image_path = self.initial.get("image", "")
        self.preview_img = None

        tk.Label(self, text="分组：").pack(anchor="w", padx=12, pady=(10, 2))
        self.group_var = tk.StringVar(value=self.initial.get("group") or default_group)
        ttk.Combobox(self, textvariable=self.group_var, values=groups).pack(fill="x", padx=12)

        tk.Label(self, text="话术内容（支持换行、多语言与 Emoji）：").pack(anchor="w", padx=12, pady=(10, 2))
        self.text_box = scrolledtext.ScrolledText(self, height=8, wrap=tk.WORD, font=("Microsoft YaHei", 10))
        self.text_box.pack(fill="both", expand=True, padx=12)
        if self.initial.get("text"):
            self.text_box.insert("1.0", self.initial["text"])

        img_bar = tk.Frame(self)
        img_bar.pack(fill="x", padx=12, pady=(10, 4))
        tk.Button(img_bar, text="上传/更换图片", command=self.pick_image).pack(side="left")
        tk.Button(img_bar, text="清除图片", command=self.clear_image).pack(side="left", padx=6)
        self.img_name = tk.Label(img_bar, text=os.path.basename(self.image_path) or "无配图", fg="#666")
        self.img_name.pack(side="left", padx=6)

        self.preview_lbl = tk.Label(self, text="缩略图预览", bg="#f3f3f3", height=6)
        self.preview_lbl.pack(fill="x", padx=12)
        self.refresh_preview()

        foot = tk.Frame(self)
        foot.pack(fill="x", padx=12, pady=12)
        tk.Button(foot, text="保存", bg="#1a73e8", fg="white", width=12, command=self.save).pack(side="right")
        tk.Button(foot, text="取消", width=10, command=self.destroy).pack(side="right", padx=8)

    def pick_image(self):
        p = filedialog.askopenfilename(
            title="选择配图",
            filetypes=[("图片", "*.png;*.jpg;*.jpeg;*.bmp;*.webp"), ("所有文件", "*.*")],
        )
        if p:
            self.image_path = p
            self.img_name.config(text=os.path.basename(p), fg="#1a73e8")
            self.refresh_preview()

    def clear_image(self):
        self.image_path = ""
        self.img_name.config(text="无配图", fg="#666")
        self.refresh_preview()

    def refresh_preview(self):
        if self.image_path and os.path.exists(self.image_path):
            try:
                im = Image.open(self.image_path)
                im.thumbnail((240, 110))
                self.preview_img = ImageTk.PhotoImage(im)
                self.preview_lbl.config(image=self.preview_img, text="")
                return
            except Exception:
                pass
        self.preview_img = None
        self.preview_lbl.config(image="", text="缩略图预览")

    def save(self):
        grp = self.group_var.get().strip() or "默认分组"
        txt = self.text_box.get("1.0", tk.END).rstrip("\r\n")
        if not grp and not txt and not self.image_path:
            messagebox.showwarning("提示", "至少填写话术或上传一张图片。")
            return
        item = {
            "id": self.initial.get("id") or uuid.uuid4().hex[:8],
            "group": grp,
            "text": txt,
            "image": self.image_path,
        }
        self.on_save(item)
        self.destroy()


class QuickSidebarSender:
    def __init__(self, root: tk.Tk):
        self.root
