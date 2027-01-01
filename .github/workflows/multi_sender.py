import io
import json
import os
import shutil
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
    return (
        os.path.dirname(os.path.abspath(__file__))
        if not getattr(os, "frozen", False)
        else os.path.dirname(os.sys.executable)
    )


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
        self.root = root
        self.root.title("快捷图文侧边栏")
        self.root.geometry("340x760")
        self.root.attributes("-topmost", True)

        self.base_dir = get_app_dir()
        self.media_dir = os.path.join(self.base_dir, "templates_media")
        os.makedirs(self.media_dir, exist_ok=True)
        self.data_file = os.path.join(self.base_dir, "templates.json")

        self.target_hwnd = None
        self.thumb_refs = []
        self.data = self.load_data()
        self.current_group = self.data["groups"][0] if self.data["groups"] else "意大利回访"
        self.sending_lock = threading.Lock()

        self._build_ui()
        self.render_list()

    def load_data(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                if "groups" in d and "items" in d:
                    return d
            except Exception:
                pass
        return {
            "groups": ["意大利回访", "日常跟进"],
            "items": [
                {
                    "id": "demo1",
                    "group": "意大利回访",
                    "text": "Salve! 😊 La ricontatto per sapere se ha ancora interesse per la nostra opportunità di lavoro artigianale da svolgere comodamente da casa.",
                    "image": "",
                }
            ],
        }

    def save_data(self):
        with open(self.data_file, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def _build_ui(self):
        top = tk.Frame(self.root, padx=6, pady=6)
        top.pack(fill="x")

        tk.Button(top, text="+ 新增", bg="#1a73e8", fg="white", command=self.add_item).pack(side="left")
        tk.Button(top, text="+ 分组", command=self.add_group).pack(side="left", padx=4)
        tk.Button(top, text="绑定窗口", command=self.bind_window).pack(side="left")

        self.topmost_var = tk.BooleanVar(value=True)
        tk.Checkbutton(top, text="置顶", variable=self.topmost_var, command=self._toggle_top).pack(side="right")

        bar2 = tk.Frame(self.root, padx=6, pady=(0, 4))
        bar2.pack(fill="x")
        tk.Label(bar2, text="分组：").pack(side="left")
        self.group_combo = ttk.Combobox(bar2, state="readonly", width=16)
        self.group_combo.pack(side="left")
        self.group_combo.bind("<<ComboboxSelected>>", self._on_group_change)

        self.auto_enter = tk.BooleanVar(value=True)
        tk.Checkbutton(bar2, text="自动回车", variable=self.auto_enter).pack(side="right")

        bar3 = tk.Frame(self.root, padx=6, pady=(0, 4))
        bar3.pack(fill="x")
        tk.Label(bar3, text="切窗延迟(秒):").pack(side="left")
        self.delay_var = tk.DoubleVar(value=1.2)
        tk.Spinbox(bar3, from_=0.2, to=5.0, increment=0.1, textvariable=self.delay_var, width=5).pack(side="left", padx=4)
        self.bind_lbl = tk.Label(bar3, text="未绑定窗口", fg="#666", anchor="e")
        self.bind_lbl.pack(side="right", fill="x", expand=True)

        wrap = tk.Frame(self.root)
        wrap.pack(fill="both", expand=True, padx=6, pady=4)
        self.canvas = tk.Canvas(wrap, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas)

        self.list_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_win = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self.status_lbl = tk.Label(self.root, text="就绪：点任意卡片右侧「发送」即可发送一次", fg="#333", anchor="w", padx=8, pady=4)
        self.status_lbl.pack(fill="x")

    def _toggle_top(self):
        self.root.attributes("-topmost", self.topmost_var.get())

    def _on_group_change(self, _evt=None):
        self.current_group = self.group_combo.get()
        self.render_list()

    def add_group(self):
        win = tk.Toplevel(self.root)
        win.title("新建分组")
        win.geometry("260x110")
        win.attributes("-topmost", True)
        tk.Label(win, text="分组名称：").pack(pady=(12, 2))
        entry = tk.Entry(win)
        entry.pack(fill="x", padx=16)
        entry.focus()

        def ok():
            name = entry.get().strip()
            if name and name not in self.data["groups"]:
                self.data["groups"].append(name)
                self.current_group = name
                self.save_data()
                self.render_list()
            win.destroy()

        tk.Button(win, text="确定", command=ok).pack(pady=10)

    def _copy_media(self, src: str, item_id: str) -> str:
        if not src or not os.path.exists(src):
            return ""
        abs_media = os.path.abspath(self.media_dir)
        if os.path.abspath(src).startswith(abs_media):
            return src
        ext = os.path.splitext(src)[1].lower() or ".png"
        dst = os.path.join(self.media_dir, f"{item_id}{ext}")
        shutil.copy2(src, dst)
        return dst

    def add_item(self):
        SidebarTemplateEditor(self.root, self.data["groups"], self.current_group, self._on_save_new)

    def _on_save_new(self, item):
        item["image"] = self._copy_media(item["image"], item["id"])
        if item["group"] not in self.data["groups"]:
            self.data["groups"].append(item["group"])
        self.current_group = item["group"]
        self.data["items"].append(item)
        self.save_data()
        self.render_list()

    def edit_item(self, item):
        SidebarTemplateEditor(self.root, self.data["groups"], item["group"], self._on_save_edit, initial=item)

    def _on_save_edit(self, updated):
        updated["image"] = self._copy_media(updated["image"], updated["id"])
        if updated["group"] not in self.data["groups"]:
            self.data["groups"].append(updated["group"])
        for idx, it in enumerate(self.data["items"]):
            if it["id"] == updated["id"]:
                self.data["items"][idx] = updated
                break
        self.current_group = updated["group"]
        self.save_data()
        self.render_list()

    def delete_item(self, item_id):
        if not messagebox.askyesno("确认", "删除这条图文话术？"):
            return
        self.data["items"] = [it for it in self.data["items"] if it["id"] != item_id]
        self.save_data()
        self.render_list()

    def bind_window(self):
        def worker():
            for s in (3, 2, 1):
                self.root.after(0, lambda n=s: self.status_lbl.config(text=f"{n} 秒内点击目标聊天窗口..."))
                time.sleep(1)
            hwnd = win32gui.GetForegroundWindow()
            title = win32gui.GetWindowText(hwnd) or f"HWND {hwnd}"
            self.target_hwnd = hwnd
            self.root.after(0, lambda: self.bind_lbl.config(text=f"已绑:{title[:10]}", fg="#0a7d32"))
            self.root.after(0, lambda: self.status_lbl.config(text=f"已绑定窗口：{title}"))

        threading.Thread(target=worker, daemon=True).start()

    def render_list(self):
        self.group_combo["values"] = self.data["groups"]
        if self.current_group not in self.data["groups"] and self.data["groups"]:
            self.current_group = self.data["groups"][0]
        self.group_combo.set(self.current_group)

        for w in self.list_frame.winfo_children():
            w.destroy()
        self.thumb_refs.clear()

        items = [it for it in self.data["items"] if it.get("group") == self.current_group]
        if not items:
            tk.Label(self.list_frame, text="该分组暂无话术，点上方「+ 新增」添加。", fg="#777", pady=24).pack()
            return

        for it in items:
            card = tk.Frame(self.list_frame, bd=1, relief="solid", padx=8, pady=6, bg="white")
            card.pack(fill="x", pady=4)

            row = tk.Frame(card, bg="white")
            row.pack(fill="x")

            left = tk.Frame(row, bg="white")
            left.pack(side="left", fill="both", expand=True)

            txt = it.get("text") or "（仅图片）"
            tk.Label(left, text=txt, justify="left", anchor="w", wraplength=215, bg="white", font=("Microsoft YaHei", 9)).pack(anchor="w")

            img_path = it.get("image") or ""
            if img_path and os.path.exists(img_path):
                try:
                    im = Image.open(img_path)
                    im.thumbnail((110, 75))
                    photo = ImageTk.PhotoImage(im)
                    self.thumb_refs.append(photo)
                    tk.Label(left, image=photo, bg="white").pack(anchor="w", pady=(4, 0))
                except Exception:
                    tk.Label(left, text="[图片丢失]", fg="#c00", bg="white").pack(anchor="w")

            right = tk.Frame(row, bg="white")
            right.pack(side="right", padx=(6, 0))

            send_btn = tk.Button(
                right,
                text="发送",
                fg="#1a73e8",
                relief="flat",
                font=("Microsoft YaHei", 10, "bold"),
                command=lambda item=it: self.send_once(item),
            )
            send_btn.pack(anchor="ne")
            tk.Button(right, text="改", width=3, command=lambda item=it: self.edit_item(item)).pack(pady=(6, 0))
            tk.Button(right, text="删", width=3, command=lambda iid=it["id"]: self.delete_item(iid)).pack(pady=(2, 0))

    def send_once(self, item):
        if not self.sending_lock.acquire(blocking=False):
            return
        threading.Thread(target=self._send_worker, args=(item,), daemon=True).start()

    def _send_worker(self, item):
        try:
            delay = float(self.delay_var.get())
            if self.target_hwnd and win32gui.IsWindow(self.target_hwnd):
                win32gui.SetForegroundWindow(self.target_hwnd)
                time.sleep(0.2)
            else:
                self.root.after(0, lambda: self.status_lbl.config(text=f"{delay:.1f} 秒内点进聊天输入框..."))
                time.sleep(delay)

            img_path = item.get("image") or ""
            text = item.get("text") or ""

            if img_path and os.path.exists(img_path):
                self.root.after(0, lambda: self.status_lbl.config(text="正在贴图..."))
                copy_image_to_clipboard(img_path)
                time.sleep(0.1)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.45)

            if text:
                self.root.after(0, lambda: self.status_lbl.config(text="正在贴字..."))
                pyperclip.copy(text)
                time.sleep(0.1)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.2)

            if self.auto_enter.get():
                pyautogui.press("enter")
                self.root.after(0, lambda: self.status_lbl.config(text="已发送一次"))
            else:
                self.root.after(0, lambda: self.status_lbl.config(text="已粘贴（未自动回车）"))
        except Exception as e:
            self.root.after(0, lambda msg=str(e): self.status_lbl.config(text=f"失败：{msg}"))
        finally:
            self.sending_lock.release()


if __name__ == "__main__":
    root = tk.Tk()
    QuickSidebarSender(root)
    root.mainloop()
