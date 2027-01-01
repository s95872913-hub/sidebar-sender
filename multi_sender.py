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
MAX_DESC_LEN = 1000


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


class AddMaterialDialog(tk.Toplevel):
    """仿素材库弹窗：素材名称 + 图片 + 描述"""

    def __init__(self, parent, on_save, initial=None):
        super().__init__(parent)
        self.title("编辑素材" if initial else "添加素材")
        self.geometry("500x560")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.on_save = on_save
        self.initial = initial or {}
        self.image_path = self.initial.get("image", "")
        self.preview_img = None

        pad = {"padx": 20, "pady": (12, 4)}

        # 素材名称
        row_name = tk.Frame(self)
        row_name.pack(fill="x", **pad)
        tk.Label(row_name, text="* 素材名称", fg="#d93025", width=10, anchor="e").pack(side="left", padx=(0, 10))
        self.name_var = tk.StringVar(value=self.initial.get("name", ""))
        tk.Entry(row_name, textvariable=self.name_var, font=("Microsoft YaHei", 10)).pack(side="left", fill="x", expand=True)

        # 图片上传
        row_img = tk.Frame(self)
        row_img.pack(fill="x", **pad)
        tk.Label(row_img, text="* 图片", fg="#d93025", width=10, anchor="ne").pack(side="left", padx=(0, 10), pady=4)

        img_right = tk.Frame(row_img)
        img_right.pack(side="left", fill="x", expand=True)

        self.drop_box = tk.Label(
            img_right,
            text="+",
            font=("Microsoft YaHei", 26),
            fg="#888",
            bg="#fafafa",
            width=8,
            height=3,
            relief="groove",
            cursor="hand2",
        )
        self.drop_box.pack(anchor="w")
        self.drop_box.bind("<Button-1>", lambda _e: self.pick_image())

        btn_row = tk.Frame(img_right)
        btn_row.pack(fill="x", pady=(6, 0))
        tk.Button(btn_row, text="选择图片", command=self.pick_image).pack(side="left")
        tk.Button(btn_row, text="清除", command=self.clear_image).pack(side="left", padx=6)
        tk.Label(btn_row, text="只能上传 jpg、jpeg、png、gif 格式的图片", fg="#777", font=("Microsoft YaHei", 8)).pack(
            side="left", padx=6
        )
        self.refresh_preview()

        # 描述
        row_desc = tk.Frame(self)
        row_desc.pack(fill="both", expand=True, **pad)
        tk.Label(row_desc, text="描述", width=10, anchor="ne").pack(side="left", padx=(0, 10), pady=4)

        desc_wrap = tk.Frame(row_desc)
        desc_wrap.pack(side="left", fill="both", expand=True)
        self.desc_box = scrolledtext.ScrolledText(desc_wrap, height=8, wrap=tk.WORD, font=("Microsoft YaHei", 10))
        self.desc_box.pack(fill="both", expand=True)
        if self.initial.get("text"):
            self.desc_box.insert("1.0", self.initial["text"])
        self.desc_box.bind("<KeyRelease>", self._update_counter)

        self.counter_lbl = tk.Label(desc_wrap, text="0/1000", fg="#888", font=("Microsoft YaHei", 8), anchor="e")
        self.counter_lbl.pack(fill="x")
        self._update_counter()

        # 底部按钮
        foot = tk.Frame(self)
        foot.pack(fill="x", padx=20, pady=(6, 18))
        tk.Button(foot, text="添加" if not initial else "保存", bg="#1a73e8", fg="white", width=10, command=self.save).pack(
            side="left"
        )
        tk.Button(foot, text="取消", width=10, command=self.destroy).pack(side="left", padx=10)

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
                im.thumbnail((140, 110))
                self.preview_img = ImageTk.PhotoImage(im)
                self.drop_box.config(image=self.preview_img, text="", width=140, height=110)
                return
            except Exception:
                pass
        self.preview_img = None
        self.drop_box.config(image="", text="+", width=8, height=3)

    def save(self):
        name = self.name_var.get().strip()
        text = self.desc_box.get("1.0", tk.END).rstrip("\r\n")
        if not name:
            messagebox.showwarning("提示", "请填写素材名称。", parent=self)
            return
        if not self.image_path and not text:
            messagebox.showwarning("提示", "请至少上传图片或填写描述。", parent=self)
            return
        item = {
            "id": self.initial.get("id") or uuid.uuid4().hex[:8],
            "name": name,
            "image": self.image_path,
            "text": text,
        }
        self.on_save(item)
        self.destroy()


class MaterialSenderApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("图文素材发送器")
        self.root.geometry("920x640")

        self.base_dir = get_app_dir()
        self.media_dir = os.path.join(self.base_dir, "materials_media")
        os.makedirs(self.media_dir, exist_ok=True)
        self.data_file = os.path.join(self.base_dir, "materials.json")

        self.items = self.load_items()
        self.thumb_refs = []
        self.sending_lock = threading.Lock()
        self.aiming = False
        self.pending_item = None

        self._build_ui()
        self.render_grid()

    def load_items(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return data
            except Exception:
                pass
        return []

    def save_items(self):
        with open(self.data_file, "w", encoding="utf-8") as f:
            json.dump(self.items, f, ensure_ascii=False, indent=2)

    def _build_ui(self):
        top = tk.Frame(self.root, padx=14, pady=10, bg="#f5f7fa")
        top.pack(fill="x")

        tk.Button(top, text="+ 添加素材", bg="#1a73e8", fg="white", padx=12, command=self.open_add).pack(side="left")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.render_grid())
        tk.Label(top, text="搜索：", bg="#f5f7fa").pack(side="left", padx=(18, 4))
        tk.Entry(top, textvariable=self.search_var, width=24).pack(side="left")

        self.auto_enter = tk.BooleanVar(value=True)
        tk.Checkbutton(top, text="发送后自动回车", variable=self.auto_enter, bg="#f5f7fa").pack(side="right")

        self.topmost_var = tk.BooleanVar(value=False)
        tk.Checkbutton(top, text="窗口置顶", variable=self.topmost_var, bg="#f5f7fa", command=self._toggle_top).pack(
            side="right", padx=10
        )

        # 素材网格区域
        wrap = tk.Frame(self.root)
        wrap.pack(fill="both", expand=True, padx=12, pady=8)

        self.canvas = tk.Canvas(wrap, highlightthickness=0, bg="#ffffff")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.grid_frame = tk.Frame(self.canvas, bg="#ffffff")

        self.grid_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_win = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.configure(yscrollcommand=sb.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self.status_lbl = tk.Label(
            self.root,
            text="就绪：点击素材上的「对准发送」，然后在目标聊天窗口内点一下鼠标即可发送。",
            anchor="w",
            padx=12,
            pady=6,
            bg="#eef2f6",
            fg="#222",
        )
        self.status_lbl.pack(fill="x")

    def _toggle_top(self):
        self.root.attributes("-topmost", self.topmost_var.get())

    def _on_canvas_resize(self, e):
        self.canvas.itemconfig(self.canvas_win, width=e.width)
        self.render_grid()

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
        AddMaterialDialog(self.root, self._on_add)

    def _on_add(self, item):
        item["image"] = self._copy_media(item["image"], item["id"])
        self.items.insert(0, item)
        self.save_items()
        self.render_grid()

    def open_edit(self, item):
        AddMaterialDialog(self.root, self._on_edit, initial=item)

    def _on_edit(self, updated):
        updated["image"] = self._copy_media(updated["image"], updated["id"])
        for i, it in enumerate(self.items):
            if it["id"] == updated["id"]:
                self.items[i] = updated
                break
        self.save_items()
        self.render_grid()

    def delete_item(self, item_id):
        if not messagebox.askyesno("确认", "确定删除这个素材吗？"):
            return
        self.items = [it for it in self.items if it["id"] != item_id]
        self.save_items()
        self.render_grid()

    def render_grid(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.thumb_refs.clear()

        kw = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        filtered = [
            it for it in self.items if not kw or kw in it.get("name", "").lower() or kw in it.get("text", "").lower()
        ]

        if not filtered:
            tk.Label(self.grid_frame, text="暂无素材，点击左上角「+ 添加素材」。", fg="#777", bg="#ffffff", pady=40).pack()
            return

        width = max(self.canvas.winfo_width(), 600)
        cols = max(2, width // 230)

        for idx, it in enumerate(filtered):
            r, c = divmod(idx, cols)
            card = tk.Frame(self.grid_frame, bd=1, relief="solid", bg="#ffffff", padx=8, pady=8)
            card.grid(row=r, column=c, padx=8, pady=8, sticky="nsew")
            self.grid_frame.grid_columnconfigure(c, weight=1)

            img_path = it.get("image") or ""
            if img_path and os.path.exists(img_path):
                try:
                    im = Image.open(img_path)
                    im.thumbnail((190, 125))
                    photo = ImageTk.PhotoImage(im)
                    self.thumb_refs.append(photo)
                    tk.Label(card, image=photo, bg="#ffffff").pack()
                except Exception:
                    tk.Label(card, text="[图片缺失]", fg="#c00", bg="#ffffff", height=5).pack()
            else:
                tk.Label(card, text="[无图片]", fg="#888", bg="#f5f5f5", height=5).pack(fill="x")

            tk.Label(card, text=it.get("name", ""), font=("Microsoft YaHei", 10, "bold"), bg="#ffffff", anchor="w").pack(
                fill="x", pady=(6, 2)
            )
            desc = (it.get("text") or "").replace("\n", " ")
            if len(desc) > 42:
                desc = desc[:42] + "..."
            tk.Label(card, text=desc or "（无描述）", fg="#555", font=("Microsoft YaHei", 8), bg="#ffffff", anchor="w").pack(
                fill="x"
            )

            btns = tk.Frame(card, bg="#ffffff")
            btns.pack(fill="x", pady=(8, 0))
            tk.Button(
                btns,
                text="对准发送",
                bg="#1a73e8",
                fg="white",
                command=lambda item=it: self.start_aim_send(item),
            ).pack(side="left")
            tk.Button(btns, text="改", width=3, command=lambda item=it: self.open_edit(item)).pack(side="right")
            tk.Button(btns, text="删", width=3, command=lambda iid=it["id"]: self.delete_item(iid)).pack(
                side="right", padx=(0, 4)
            )

    def start_aim_send(self, item):
        """点击后进入瞄准模式：在目标聊天窗口点一下鼠标即触发发送"""
        if not self.sending_lock.acquire(blocking=False):
            return
        self.pending_item = item
        self.aiming = True
        self.status_lbl.config(text=f"瞄准中：【{item.get('name')}】——请直接点击目标聊天窗口输入框（按 Esc 取消）")
        self.root.bind_all("<Escape>", self._cancel_aim)
        threading.Thread(target=self._wait_click_worker, daemon=True).start()

    def _cancel_aim(self, _e=None):
        self.aiming = False
        self.pending_item = None
        self.root.unbind_all("<Escape>")
        self.status_lbl.config(text="已取消对准发送。")
        if self.sending_lock.locked():
            self.sending_lock.release()

    def _wait_click_worker(self):
        try:
            import ctypes

            user32 = ctypes.windll.user32
            # 等待鼠标左键按下并释放（跳过刚点按钮时的残留状态）
            time.sleep(0.25)
            while self.aiming:
                if user32.GetAsyncKeyState(0x01) & 0x8000:
                    hwnd = win32gui.GetForegroundWindow()
                    # 忽略点在自己程序窗口上的点击
                    if hwnd != self.root.winfo_id() and win32gui.GetWindowText(hwnd) != self.root.title():
                        time.sleep(0.15)
                        self._send_to_current_focus(self.pending_item)
                        return
                time.sleep(0.03)
        except Exception as e:
            self.root.after(0, lambda msg=str(e): self.status_lbl.config(text=f"发送失败：{msg}"))
        finally:
            self.aiming = False
            self.pending_item = None
            self.root.after(0, lambda: self.root.unbind_all("<Escape>"))
            if self.sending_lock.locked():
                self.sending_lock.release()

    def _send_to_current_focus(self, item):
        if not item:
            return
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
            self.root.after(0, lambda n=item.get("name", ""): self.status_lbl.config(text=f"已发送：{n}"))
        else:
            self.root.after(0, lambda n=item.get("name", ""): self.status_lbl.config(text=f"已粘贴（未回车）：{n}"))


if __name__ == "__main__":
    root = tk.Tk()
    MaterialSenderApp(root)
    root.mainloop()
