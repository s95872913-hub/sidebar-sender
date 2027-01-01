import io
import json
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import uuid

import pyautogui
from PIL import Image, ImageTk
import pyperclip
import win32clipboard
import win32con
import win32gui

pyautogui.PAUSE = 0.05
MAX_DESC_LEN = 1000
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
    def __init__(self, parent, on_save, initial=None):
        super().__init__(parent)
        self.withdraw()
        self.title("\u7f16\u8f91\u7d20\u6750" if initial else "\u6dfb\u52a0\u7d20\u6750")
        self.geometry("390x420")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.on_save = on_save
        self.initial = initial or {}
        self.image_path = self.initial.get("image", "")
        self.preview_img = None

        r1 = tk.Frame(self, padx=10, pady=8)
        r1.pack(fill="x")
        tk.Label(r1, text="*\u540d\u79f0", fg="#d93025", width=6, anchor="w").pack(side="left")
        self.name_var = tk.StringVar(value=self.initial.get("name", ""))
        tk.Entry(r1, textvariable=self.name_var, font=("Microsoft YaHei", 9)).pack(side="left", fill="x", expand=True)

        r2 = tk.Frame(self, padx=10, pady=4)
        r2.pack(fill="x")
        tk.Label(r2, text="*\u56fe\u7247", fg="#d93025", width=6, anchor="w").pack(side="left")
        tk.Button(r2, text="\u9009\u56fe", width=6, command=self.pick_image).pack(side="left")
        tk.Button(r2, text="\u6e05\u56fe", width=5, command=self.clear_image).pack(side="left", padx=4)
        self.img_lbl = tk.Label(r2, text="jpg/png/gif", fg="#777", font=("Microsoft YaHei", 8), anchor="w")
        self.img_lbl.pack(side="left", padx=6, fill="x", expand=True)

        self.preview_lbl = tk.Label(self, text="\u65e0\u9884\u89c8", bg="#f4f5f7", height=5, relief="groove")
        self.preview_lbl.pack(fill="x", padx=10, pady=4)
        self.refresh_preview()

        r3 = tk.Frame(self, padx=10, pady=2)
        r3.pack(fill="both", expand=True)
        head = tk.Frame(r3)
        head.pack(fill="x")
        tk.Label(head, text="\u63cf\u8ff0", anchor="w").pack(side="left")
        self.counter_lbl = tk.Label(head, text="0/1000", fg="#888", font=("Microsoft YaHei", 8))
        self.counter_lbl.pack(side="right")

        self.desc_box = scrolledtext.ScrolledText(r3, height=6, wrap=tk.WORD, font=("Microsoft YaHei", 9))
        self.desc_box.pack(fill="both", expand=True)
        if self.initial.get("text"):
            self.desc_box.insert("1.0", self.initial["text"])
        self.desc_box.bind("<KeyRelease>", self._update_counter)
        self._update_counter()

        foot = tk.Frame(self, padx=10, pady=8)
        foot.pack(fill="x")
        tk.Button(foot, text="\u4fdd\u5b58", bg="#1a73e8", fg="white", width=9, command=self.save).pack(side="right")
        tk.Button(foot, text="\u53d6\u6d88", width=8, command=self.destroy).pack(side="right", padx=6)

        self.update_idletasks()
        self.deiconify()
        self.lift()
        self.focus_force()

    def _update_counter(self, _e=None):
        txt = self.desc_box.get("1.0", tk.END).rstrip("\r\n")
        if len(txt) > MAX_DESC_LEN:
            txt = txt[:MAX_DESC_LEN]
            self.desc_box.delete("1.0", tk.END)
            self.desc_box.insert("1.0", txt)
        self.counter_lbl.config(text=f"{len(txt)}/{MAX_DESC_LEN}")

    def pick_image(self):
        p = filedialog.askopenfilename(
            title="\u9009\u62e9\u7d20\u6750\u56fe\u7247",
            filetypes=[("\u56fe\u7247", "*.jpg;*.jpeg;*.png;*.gif"), ("\u6240\u6709\u6587\u4ef6", "*.*")],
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
        self.preview_lbl.config(image="", text="\u65e0\u9884\u89c8", height=5)
        self.img_lbl.config(text="jpg/png/gif", fg="#777")

    def save(self):
        name = self.name_var.get().strip()
        text = self.desc_box.get("1.0", tk.END).rstrip("\r\n")
        if not name:
            messagebox.showwarning("\u63d0\u793a", "\u8bf7\u586b\u5199\u7d20\u6750\u540d\u79f0\u3002", parent=self)
            return
        if not self.image_path and not text:
            messagebox.showwarning("\u63d0\u793a", "\u8bf7\u81f3\u5c11\u9009\u56fe\u6216\u586b\u63cf\u8ff0\u3002", parent=self)
            return
        self.on_save(
            {
                "id": self.initial.get("id") or uuid.uuid4().hex[:8],
                "name": name,
                "image": self.image_path,
                "text": text,
            }
        )
        self.destroy()


class DirectTopmostSenderApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("\u5feb\u6377\u7d20\u6750")

        self.base_dir = get_app_dir()
        self.media_dir = os.path.join(self.base_dir, "materials_media")
        os.makedirs(self.media_dir, exist_ok=True)
        self.data_file = os.path.join(self.base_dir, "materials.json")
        self.settings_file = os.path.join(self.base_dir, "settings.json")

        self.cfg = self.load_settings()
        self.root.geometry(self.cfg.get("geometry", "340x680"))
        self.root.attributes("-topmost", bool(self.cfg.get("topmost", True)))
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.items = self.load_items()
        self.thumb_refs = []
        self.sending_lock = threading.Lock()
        self.last_target_hwnd = None

        self._build_ui()
        self.render_list()
        self._start_watchers()

    def load_settings(self):
        default = {"topmost": True, "auto_enter": True, "geometry": "340x680"}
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
        try:
            payload = {
                "topmost": bool(self.topmost_var.get()),
                "auto_enter": bool(self.auto_enter.get()),
                "geometry": self.root.geometry(),
            }
            tmp = self.settings_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.settings_file)
        except Exception:
            pass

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

    def load_items(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    for it in data:
                        if isinstance(it, dict) and it.get("image"):
                            it["image"] = self._resolve_media_path(it["image"])
                    return data
            except Exception:
                pass
        return []

    def save_items(self):
        export_items = []
        for it in self.items:
            copied = dict(it)
            img = copied.get("image") or ""
            if img:
                copied["image"] = os.path.join("materials_media", os.path.basename(img))
            export_items.append(copied)
        tmp = self.data_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(export_items, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.data_file)

    def _on_close(self):
        self.save_settings()
        self.save_items()
        self.root.destroy()

    def _build_ui(self):
        top = tk.Frame(self.root, padx=4, pady=6, bg="#f4f6f9")
        top.pack(fill="x")

        tk.Button(top, text="+\u65b0\u589e", bg="#1a73e8", fg="white", padx=6, command=self.open_add).pack(side="left")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.render_list())
        tk.Entry(top, textvariable=self.search_var, width=8).pack(side="left", padx=4)

        self.auto_enter = tk.BooleanVar(value=bool(self.cfg.get("auto_enter", True)))
        tk.Checkbutton(top, text="\u56de\u8f66", variable=self.auto_enter, bg="#f4f6f9", padx=1, command=self.save_settings).pack(side="right")

        self.topmost_var = tk.BooleanVar(value=bool(self.cfg.get("topmost", True)))
        tk.Checkbutton(top, text="\u7f6e\u9876", variable=self.topmost_var, bg="#f4f6f9", padx=1, command=self._apply_topmost).pack(side="right")

        wrap = tk.Frame(self.root)
        wrap.pack(fill="both", expand=True, padx=6, pady=4)

        self.canvas = tk.Canvas(wrap, highlightthickness=0, bg="#ffffff")
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg="#ffffff")

        self.list_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_win = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self.status_lbl = tk.Label(
            self.root,
            text="\u6c38\u4e45\u7f6e\u9876\u5df2\u5f00\uff1a\u70b9\u300c\u53d1\u9001\u300d\u76f4\u63a5\u5207\u56de\u7f51\u9875\u5e76\u53d1\u9001",
            anchor="w",
            padx=8,
            pady=4,
            bg="#eef2f6",
            fg="#222",
            font=("Microsoft YaHei", 8),
        )
        self.status_lbl.pack(fill="x")

    def _apply_topmost(self):
        enabled = bool(self.topmost_var.get())
        self.root.attributes("-topmost", enabled)
        if enabled:
            force_topmost(self.root.winfo_id())
        self.save_settings()

    def _start_watchers(self):
        def track_foreground():
            my_hwnd = self.root.winfo_id()
            while True:
                try:
                    fg = win32gui.GetForegroundWindow()
                    if fg and fg != my_hwnd and win32gui.IsWindowVisible(fg):
                        title = win32gui.GetWindowText(fg)
                        if title and title != self.root.title():
                            self.last_target_hwnd = fg
                    if self.topmost_var.get():
                        self.root.after(0, lambda h=my_hwnd: force_topmost(h))
                except Exception:
                    pass
                time.sleep(0.8)

        threading.Thread(target=track_foreground, daemon=True).start()

    def _copy_media(self, src: str, item_id: str) -> str:
        if not src or not os.path.exists(src):
            return ""
        abs_media = os.path.abspath(self.media_dir)
        if os.path.abspath(src).startswith(abs_media):
            return src
        ext = os.path.splitext(src)[1].lower()
        if ext not in {".jpg", ".jpeg", ".png", ".gif"}:
            ext = ".png"
        dst = os.path.join(self.media_dir, f"{item_id}{ext}")
        shutil.copy2(src, dst)
        return dst

    def open_add(self):
        CompactMaterialDialog(self.root, self._on_add)

    def _on_add(self, item):
        item["image"] = self._copy_media(item["image"], item["id"])
        self.items.insert(0, item)
        self.save_items()
        self.render_list()

    def open_edit(self, item):
        CompactMaterialDialog(self.root, self._on_edit, initial=item)

    def _on_edit(self, updated):
        updated["image"] = self._copy_media(updated["image"], updated["id"])
        for i, it in enumerate(self.items):
            if it["id"] == updated["id"]:
                self.items[i] = updated
                break
        self.save_items()
        self.render_list()

    def delete_item(self, item_id):
        if not messagebox.askyesno("\u786e\u8ba4", "\u5220\u9664\u8fd9\u4e2a\u7d20\u6750\uff1f", parent=self.root):
            return
        self.items = [it for it in self.items if it["id"] != item_id]
        self.save_items()
        self.render_list()

    def render_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.thumb_refs.clear()

        kw = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        filtered = [it for it in self.items if not kw or kw in it.get("name", "").lower() or kw in it.get("text", "").lower()]

        if not filtered:
            tk.Label(self.list_frame, text="\u6682\u65e0\u7d20\u6750\uff0c\u70b9\u5de6\u4e0a\u89d2\u300c+\u65b0\u589e\u300d", fg="#777", bg="#ffffff", pady=30).pack()
            return

        for it in filtered:
            card = tk.Frame(self.list_frame, bd=1, relief="solid", bg="#ffffff", padx=6, pady=5)
            card.pack(fill="x", pady=3)

            row = tk.Frame(card, bg="#ffffff")
            row.pack(fill="x")

            img_path = it.get("image") or ""
            if img_path and os.path.exists(img_path):
                try:
                    im = Image.open(img_path)
                    im.thumbnail((56, 56))
                    photo = ImageTk.PhotoImage(im)
                    self.thumb_refs.append(photo)
                    tk.Label(row, image=photo, bg="#ffffff").pack(side="left", padx=4)
                except Exception:
                    tk.Label(row, text="\u56fe\u635f", fg="#c00", bg="#ffffff", width=6).pack(side="left", padx=4)

            info = tk.Frame(row, bg="#ffffff")
            info.pack(side="left", fill="both", expand=True)
            tk.Label(info, text=it.get("name", ""), font=("Microsoft YaHei", 9, "bold"), bg="#ffffff", anchor="w").pack(fill="x")
            desc = (it.get("text") or "").replace("\n", " ")
            if len(desc) > 28:
                desc = desc[:28] + "..."
            tk.Label(info, text=desc or "(\u4ec5\u56fe)", fg="#555", font=("Microsoft YaHei", 8), bg="#ffffff", anchor="w").pack(fill="x")

            actions = tk.Frame(row, bg="#ffffff")
            actions.pack(side="right")
            tk.Button(actions, text="\u53d1\u9001", bg="#1a73e8", fg="white", width=5, command=lambda item=it: self.send_direct(item)).pack(side="top")
            sub = tk.Frame(actions, bg="#ffffff")
            sub.pack(side="top", pady=2)
            tk.Button(sub, text="\u6539", width=2, command=lambda item=it: self.open_edit(item)).pack(side="left")
            tk.Button(sub, text="X", width=2, command=lambda iid=it["id"]: self.delete_item(iid)).pack(side="left", padx=2)

    def send_direct(self, item):
        if not self.sending_lock.acquire(blocking=False):
            return
        target_hwnd = self.last_target_hwnd
        threading.Thread(target=self._send_worker, args=(item, target_hwnd), daemon=True).start()

    def _send_worker(self, item, target_hwnd):
        try:
            if target_hwnd and win32gui.IsWindow(target_hwnd):
                try:
                    win32gui.SetForegroundWindow(target_hwnd)
                except Exception:
                    pass
                time.sleep(0.18)

            img_path = item.get("image") or ""
            text = item.get("text") or ""

            if img_path and os.path.exists(img_path):
                self.root.after(0, lambda: self.status_lbl.config(text="\u6b63\u5728\u8d34\u56fe..."))
                copy_image_to_clipboard(img_path)
                time.sleep(0.08)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.35)

            if text:
                self.root.after(0, lambda: self.status_lbl.config(text="\u6b63\u5728\u8d34\u5b57..."))
                pyperclip.copy(text)
                time.sleep(0.08)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.15)

            if self.auto_enter.get():
                pyautogui.press("enter")
                self.root.after(0, lambda n=item.get("name", ""): self.status_lbl.config(text=f"\u5df2\u53d1\u9001\uff1a{n}"))
            else:
                self.root.after(0, lambda n=item.get("name", ""): self.status_lbl.config(text=f"\u5df2\u7c98\u8d34\uff1a{n}"))
        except Exception as e:
            self.root.after(0, lambda msg=str(e): self.status_lbl.config(text=f"\u5931\u8d25\uff1a{msg}"))
        finally:
            self.sending_lock.release()


if __name__ == "__main__":
    root = tk.Tk()
    DirectTopmostSenderApp(root)
    root.mainloop()
