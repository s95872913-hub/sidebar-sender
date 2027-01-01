import io
import json
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, simpledialog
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
        self.geometry("390x450")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.on_save = on_save
        self.initial = initial or {}
        self.image_path = self.initial.get("image", "")
        self.preview_img = None

        clean_groups = [g for g in groups if str(g or "").strip()]
        init_raw = str(self.initial.get("group") or default_group or "").strip()
        menu_keys = [""] + clean_groups
        if init_raw and init_raw not in menu_keys:
            menu_keys.append(init_raw)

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
        self.group_var = tk.StringVar(value=init_raw)
        tk.Menubutton(
            rg,
            textvariable=self.group_var,
            relief="groove",
            bg="#ffffff",
            anchor="w",
            padx=8,
            pady=2,
            menu=self._build_group_menu(rg, menu_keys),
        ).pack(side="left", fill="x", expand=True)
        if init_raw == "":
            self.group_var.set(UNGROUPED_LABEL)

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

    def _build_group_menu(self, parent, menu_keys):
        menu = tk.Menu(parent, tearoff=0)
        for k in menu_keys:
            label = UNGROUPED_LABEL if k == "" else k
            menu.add_command(label=label, command=lambda v=label: self.group_var.set(v))
        return menu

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
        disp = (self.group_var.get() or "").strip()
        grp = "" if disp in ("", UNGROUPED_LABEL) else disp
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
        self.current_group = None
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
        default = {"topmost": True, "auto_enter": True, "geometry": "340x680", "groups": []}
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

        wrap = tk.Frame(self.root)
        wrap.pack(fill="both", expand=True, padx=6, pady=4)
        self.canvas = tk.Canvas(wrap, highlightthickness=0, bg="#ffffff")
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg="#ffffff")
        self.list_frame.bind(
            "<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas_win = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width)
        )
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all(
            "<MouseWheel>",
            lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"),
        )

        self.status_lbl = tk.Label(
            self.root,
            text="永久置顶已开：点「发送」直接切回网页并发送",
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
                    if self.active_dialog is not None and self.active_dialog.winfo_exists():
                        time.sleep(0.8)
                        continue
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

    def add_group(self):
        name = simpledialog.askstring("新建分组", "请输入分组名称：", parent=self.root)
        if not name:
            return
        name = name.strip()
        if not name or name == UNGROUPED_LABEL or name in self.groups:
            return
        self.groups.append(name)
        self.save_settings()
        self.render_list()

    def rename_group(self, old_name: str):
        new_name = simpledialog.askstring(
            "重命名分组", "输入新名称：", initialvalue=old_name, parent=self.root
        )
        if not new_name:
            return
        new_name = new_name.strip()
        if not new_name or new_name in (old_name, UNGROUPED_LABEL) or new_name in self.groups:
            return
        self.groups = [new_name if g == old_name else g for g in self.groups]
        for it in self.items:
            if self._normalize_item_group(it.get("group")) == old_name:
                it["group"] = new_name
        if self.current_group == old_name:
            self.current_group = new_name
        self.save_settings()
        self.save_items()
        self.render_list()

    def delete_group(self, group_name: str):
        if not messagebox.askyesno(
            "确认", f"删除分组「{group_name}」？组内素材会变为未分组。", parent=self.root
        ):
            return
        self.groups = [g for g in self.groups if g != group_name]
        for it in self.items:
            if self._normalize_item_group(it.get("group")) == group_name:
                it["group"] = ""
        if self.current_group == group_name:
            self.current_group = None
        self.save_settings()
        self.save_items()
        self.render_list()

    def open_group(self, group_key: str):
        self.current_group = group_key
        self.render_list()

    def back_to_groups(self):
        self.current_group = None
        self.render_list()

    def _open_dialog(self, on_save, initial=None):
        if self.active_dialog is not None and self.active_dialog.winfo_exists():
            self.active_dialog.lift()
            return
        default_grp = "" if self.current_group is None else self.current_group
        dlg = CompactMaterialDialog(
            self.root, self.groups, on_save, initial=initial, default_group=default_grp
        )
        self.active_dialog = dlg
        dlg.bind("<Destroy>", lambda _e: setattr(self, "active_dialog", None))

    def open_add(self):
        self._open_dialog(self._on_add)

    def _on_add(self, item):
        try:
            item["image"] = self._copy_media(item["image"], item["id"])
            grp = self._normalize_item_group(item.get("group"))
            item["group"] = grp
            if grp and grp not in self.groups:
                self.groups.append(grp)
                self.save_settings()
            self.items.insert(0, item)
            self.save_items()
            self.current_group = grp
            self.render_list()
            self.status_lbl.config(text=f"已添加：{item.get('name', '')}")
        except Exception as e:
            messagebox.showerror("添加失败", f"保存素材出错：{e}", parent=self.root)

    def open_edit(self, item):
        self._open_dialog(self._on_edit, initial=item)

    def _on_edit(self, updated):
        try:
            updated["image"] = self._copy_media(updated["image"], updated["id"])
            grp = self._normalize_item_group(updated.get("group"))
            updated["group"] = grp
            if grp and grp not in self.groups:
                self.groups.append(grp)
                self.save_settings()
            for i, it in enumerate(self.items):
                if it["id"] == updated["id"]:
                    self.items[i] = updated
                    break
            self.save_items()
            self.render_list()
            self.status_lbl.config(text=f"已修改：{updated.get('name', '')}")
        except Exception as e:
            messagebox.showerror("修改失败", f"保存素材出错：{e}", parent=self.root)

    def delete_item(self, item_id):
        if not messagebox.askyesno("确认", "删除这个素材？", parent=self.root):
            return
        self.items = [it for it in self.items if it["id"] != item_id]
        self.save_items()
        self.render_list()

    def _group_count(self, group_key: str) -> int:
        return sum(
            1 for it in self.items if self._normalize_item_group(it.get("group")) == group_key
        )

    def render_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.thumb_refs.clear()

        kw = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        if kw:
            self.nav_lbl.config(text=f"搜索结果：{kw}")
            matched = [
                it
                for it in self.items
                if kw in it.get("name", "").lower()
                or kw in it.get("text", "").lower()
                or kw in (self._normalize_item_group(it.get("group")) or UNGROUPED_LABEL).lower()
            ]
            if not matched:
                tk.Label(
                    self.list_frame, text="没有匹配的素材", fg="#777", bg="#ffffff", pady=30
                ).pack()
                return
            for it in matched:
                self._render_material_card(it, show_group=True)
            return

        if self.current_group is None:
            self.nav_lbl.config(text="分组")
            entries = [(g, g) for g in self._normalize_groups(self.groups)]
            if self._group_count("") > 0:
                entries.append(("", UNGROUPED_LABEL))
            if not entries:
                tk.Label(
                    self.list_frame,
                    text="暂无分组，点右上角「+分组」或直接点「+新增」",
                    fg="#777",
                    bg="#ffffff",
                    pady=30,
                ).pack()
                return
            for grp_key, label in entries:
                cnt = self._group_count(grp_key)
                row_box = tk.Frame(self.list_frame, bg="#ffffff")
                row_box.pack(fill="x", pady=1)
                tk.Button(
                    row_box,
                    text=f"📁  {label}        ({cnt})  >",
                    anchor="w",
                    relief="flat",
                    bg="#ffffff",
                    font=("Microsoft YaHei", 10),
                    padx=8,
                    pady=10,
                    command=lambda k=grp_key: self.open_group(k),
                ).pack(side="left", fill="x", expand=True)
                if grp_key != "":
                    tk.Button(
                        row_box,
                        text="改",
                        width=2,
                        relief="flat",
                        bg="#ffffff",
                        command=lambda k=grp_key: self.rename_group(k),
                    ).pack(side="right", padx=(2, 0))
                    tk.Button(
                        row_box,
                        text="删",
                        width=2,
                        relief="flat",
                        bg="#ffffff",
                        fg="#c00",
                        command=lambda k=grp_key: self.delete_group(k),
                    ).pack(side="right")
                tk.Frame(self.list_frame, height=1, bg="#eceff3").pack(fill="x")
            return

        grp_key = self.current_group
        label = UNGROUPED_LABEL if grp_key == "" else grp_key
        self.nav_lbl.config(text=f"{label} ({self._group_count(grp_key)})")
        back_bar = tk.Frame(self.list_frame, bg="#f8fafc", pady=4, padx=4)
        back_bar.pack(fill="x", pady=(0, 4))
        tk.Button(
            back_bar,
            text="← 返回分组",
            relief="flat",
            bg="#f8fafc",
            fg="#1a73e8",
            font=("Microsoft YaHei", 9, "bold"),
            command=self.back_to_groups,
        ).pack(side="left")

        group_items = [
            it for it in self.items if self._normalize_item_group(it.get("group")) == grp_key
        ]
        if not group_items:
            tk.Label(
                self.list_frame,
                text="暂无素材，点左上角「+新增」",
                fg="#777",
                bg="#ffffff",
                pady=30,
            ).pack()
            return
        for it in group_items:
            self._render_material_card(it, show_group=False)

    def _render_material_card(self, it, show_group=False):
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
                tk.Label(row, image=photo, bg="#ffffff").pack(side="left", padx=(0, 6))
            except Exception:
                tk.Label(row, text="图损", fg="#c00", bg="#ffffff", width=6).pack(
                    side="left", padx=(0, 6)
                )

        info = tk.Frame(row, bg="#ffffff")
        info.pack(side="left", fill="both", expand=True)
        title_txt = it.get("name", "")
        if show_group:
            grp_label = self._normalize_item_group(it.get("group")) or UNGROUPED_LABEL
            title_txt = f"[{grp_label}] {title_txt}"
        tk.Label(
            info, text=title_txt, font=("Microsoft YaHei", 9, "bold"), bg="#ffffff", anchor="w"
        ).pack(fill="x")
        desc = (it.get("text") or "").replace("\n", " ")
        if len(desc) > 28:
            desc = desc[:28] + "…"
        tk.Label(
            info,
            text=desc or "（仅图）",
            fg="#555",
            font=("Microsoft YaHei", 8),
            bg="#ffffff",
            anchor="w",
        ).pack(fill="x")

        actions = tk.Frame(row, bg="#ffffff")
        actions.pack(side="right")
        tk.Button(
            actions,
            text="发送",
            bg="#1a73e8",
            fg="white",
            width=5,
            command=lambda item=it: self.send_direct(item),
        ).pack(side="top")
        sub = tk.Frame(actions, bg="#ffffff")
        sub.pack(side="top", pady=(2, 0))
        tk.Button(sub, text="改", width=2, command=lambda item=it: self.open_edit(item)).pack(
            side="left"
        )
        tk.Button(
            sub, text="X", width=2, command=lambda iid=it["id"]: self.delete_item(iid)
        ).pack(side="left", padx=(2, 0))

    def send_direct(self, item):
        if not self.sending_lock.acquire(blocking=False):
            return
        target_hwnd = self.last_target_hwnd
        threading.Thread(
            target=self._send_worker, args=(item, target_hwnd), daemon=True
        ).start()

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
                self.root.after(0, lambda: self.status_lbl.config(text="正在贴图..."))
                copy_image_to_clipboard(img_path)
                time.sleep(0.08)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.35)

            if text:
                self.root.after(0, lambda: self.status_lbl.config(text="正在贴字..."))
                pyperclip.copy(text)
                time.sleep(0.08)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.15)

            if self.auto_enter.get():
                pyautogui.press("enter")
                self.root.after(
                    0, lambda n=item.get("name", ""): self.status_lbl.config(text=f"已发送：{n}")
                )
            else:
                self.root.after(
                    0, lambda n=item.get("name", ""): self.status_lbl.config(text=f"已粘贴：{n}")
                )
        except Exception as e:
            self.root.after(0, lambda msg=str(e): self.status_lbl.config(text=f"失败：{msg}"))
        finally:
            self.sending_lock.release()


if __name__ == "__main__":
    root = tk.Tk()
    DirectTopmostSenderApp(root)
    root.mainloop()
