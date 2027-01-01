import io
import json
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import traceback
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


def write_error_log(text):
    try:
        log_path = os.path.join(get_app_dir(), "error.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n" + time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
            f.write(text + "\n")
    except Exception:
        pass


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
        geom = str(self.cfg.get("geometry") or "360x760")
        try:
            self.root.geometry(geom)
        except Exception:
            self.root.geometry("360x760")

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
        self._closing = False

        self._build_ui()
        self.render_list()
        self.root.after(1000, self._tick_watchers)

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
            "geometry": "360x760",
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
        try:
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
        except Exception:
            write_error_log(traceback.format_exc())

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
                write_error_log(traceback.format_exc())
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
        self._closing = True
        try:
            self.save_settings()
            self.save_items()
        except Exception:
            write_error_log(traceback.format_exc())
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

        # 内嵌编辑面板：按钮放顶部，永远不被挤出屏幕
        self.editor_panel = tk.Frame(
            self.root, bg="#f8fafc", bd=1, relief="solid", padx=8, pady=6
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
        tk.Button(
            ed_title_row,
            text="确认添加",
            bg="#1a73e8",
            fg="white",
            padx=8,
            command=self._save_editor,
        ).pack(side="right")
        tk.Button(
            ed_title_row,
            text="取消",
            padx=6,
            command=self._close_editor,
        ).pack(side="right", padx=4)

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
            self.editor_panel, text="无预览", bg="#eef2f6", height=2, relief="groove"
        )
        self.ed_preview_lbl.pack(fill="x", pady=2)

        r3 = tk.Frame(self.editor_panel, bg="#f8fafc", pady=1)
        r3.pack(fill="x")
        tk.Label(r3, text="描述", bg="#f8fafc", anchor="w").pack(side="left")
        self.ed_counter_lbl = tk.Label(
            r3, text="0/1000", fg="#888", bg="#f8fafc", font=("Microsoft YaHei", 8)
        )
        self.ed_counter_lbl.pack(side="right")

        self.ed_desc_box = tk.Text(
            self.editor_panel, height=3, wrap=tk.WORD, font=("Microsoft YaHei", 9)
        )
        self.ed_desc_box.pack(fill="x")
        self.ed_desc_box.bind("<KeyRelease>", self._update_desc_counter)

        # 状态栏先 pack 在底部，保证永远可见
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
        self.status_lbl.pack(side="bottom", fill="x")

        # 列表区域占剩余空间
        wrap = tk.Frame(self.root)
        wrap.pack(fill="both", expand=True, padx=6, pady=4)
        self.canvas = tk.Canvas(wrap, highlightthickness=0, bg="#ffffff")
        sb = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg="#ffffff")
        self.list_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_win = self.canvas.create_window(
            (0, 0), window=self.list_frame, anchor="nw"
        )
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfig(self.canvas_win, width=e.width),
        )
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all(
            "<MouseWheel>",
            lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"),
        )

    def _apply_topmost(self):
        enabled = bool(self.topmost_var.get())
        self.root.attributes("-topmost", enabled)
        if enabled:
            force_topmost(self.root.winfo_id())
        self.save_settings()

    def _tick_watchers(self):
        if self._closing:
            return
        try:
            my_hwnd = self.root.winfo_id()
            if not self.editor_open:
                fg = win32gui.GetForegroundWindow()
                if fg and fg != my_hwnd and win32gui.IsWindowVisible(fg):
                    title = win32gui.GetWindowText(fg)
                    if title and title != self.root.title():
                        self.last_target_hwnd = fg
                if self.topmost_var.get():
                    force_topmost(my_hwnd)
        except Exception:
            pass
        if not self._closing:
            self.root.after(1000, self._tick_watchers)

    def _open_editor(self, item=None):
        self.editor_open = True
        self.editing_id = item["id"] if item else None
        self.editor_title_lbl.config(text="编辑素材" if item else "添加素材")

        self.ed_name_var.set(item.get("name", "") if item else "")
        init_grp = (
            self._normalize_item_group(item.get("group"))
            if item
            else ("" if self.current_group is None else self.current_group)
        )
        choices = [""] + self._normalize_groups(self.groups)
        if init_grp and init_grp not in choices:
            choices.append(init_grp)
        self.draft_group_choices = choices
        self.draft_group_idx = choices.index(init_grp) if init_grp in choices else 0
        self.ed_group_var.set(UNGROUPED_LABEL if not init_grp else init_grp)

        self.draft_image_path = item.get("image", "") if item else ""
        self._refresh_draft_preview()

        self.ed_desc_box.delete("1.0", tk.END)
        if item and item.get("text"):
            self.ed_desc_box.insert("1.0", item["text"])
        self._update_desc_counter()

        try:
            cur_w = self.root.winfo_width()
            cur_h = self.root.winfo_height()
            if cur_h < 760:
                self.root.geometry(f"{max(cur_w, 360)}x780")
        except Exception:
            pass

        self.editor_panel.pack(before=self.status_lbl, fill="x", padx=6, pady=4)
        self.editor_panel.lift()

    def _close_editor(self):
        self.editor_open = False
        self.editing_id = None
        self.draft_image_path = ""
        self.preview_ref = None
        self.editor_panel.pack_forget()

    def _cycle_draft_group(self):
        if not self.draft_group_choices:
            return
        self.draft_group_idx = (self.draft_group_idx + 1) % len(self.draft_group_choices)
        key = self.draft_group_choices[self.draft_group_idx]
        self.ed_group_var.set(UNGROUPED_LABEL if not key else key)

    def _pick_draft_image(self):
        p = filedialog.askopenfilename(
            title="选择素材图片",
            parent=self.root,
            filetypes=[("图片", "*.jpg;*.jpeg;*.png;*.gif"), ("所有文件", "*.*")],
        )
        if p:
            self.draft_image_path = p
            self._refresh_draft_preview()

    def _clear_draft_image(self):
        self.draft_image_path = ""
        self._refresh_draft_preview()

    def _refresh_draft_preview(self):
        if self.draft_image_path and os.path.exists(self.draft_image_path):
            try:
                im = Image.open(self.draft_image_path)
                im.thumbnail((150, 56))
                self.preview_ref = ImageTk.PhotoImage(im)
                self.ed_preview_lbl.config(image=self.preview_ref, text="", height=0)
                self.ed_img_lbl.config(
                    text=os.path.basename(self.draft_image_path), fg="#1a73e8"
                )
                return
            except Exception:
                pass
        self.preview_ref = None
        self.ed_preview_lbl.config(image="", text="无预览", height=2)
        self.ed_img_lbl.config(text="未选图", fg="#777")

    def _update_desc_counter(self, _e=None):
        txt = self.ed_desc_box.get("1.0", tk.END).rstrip("\r\n")
        if len(txt) > MAX_DESC_LEN:
            txt = txt[:MAX_DESC_LEN]
            self.ed_desc_box.delete("1.0", tk.END)
            self.ed_desc_box.insert("1.0", txt)
        self.ed_counter_lbl.config(text=f"{len(txt)}/{MAX_DESC_LEN}")

    def _copy_media(self, src, item_id):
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

    def _save_editor(self):
        name = self.ed_name_var.get().strip()
        text = self.ed_desc_box.get("1.0", tk.END).rstrip("\r\n")
        if not name:
            messagebox.showwarning("提示", "请填写素材名称。", parent=self.root)
            return
        if not self.draft_image_path and not text:
            messagebox.showwarning("提示", "请至少选图或填描述。", parent=self.root)
            return

        grp = (
            self.draft_group_choices[self.draft_group_idx]
            if self.draft_group_choices
            else ""
        )
        grp = self._normalize_item_group(grp)
        item_id = self.editing_id or uuid.uuid4().hex[:8]

        try:
            saved_img = self._copy_media(self.draft_image_path, item_id)
            record = {
                "id": item_id,
                "name": name,
                "group": grp,
                "image": saved_img,
                "text": text,
            }
            if grp and grp not in self.groups:
                self.groups.append(grp)
                self.save_settings()

            if self.editing_id:
                for i, it in enumerate(self.items):
                    if it["id"] == self.editing_id:
                        self.items[i] = record
                        break
                self.status_lbl.config(text=f"已修改：{name}")
            else:
                self.items.insert(0, record)
                self.status_lbl.config(text=f"已添加：{name}")

            self.save_items()
            self.current_group = grp
            self._close_editor()
            self.render_list()
        except Exception as e:
            write_error_log(traceback.format_exc())
            messagebox.showerror("保存失败", f"保存素材出错：{e}", parent=self.root)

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

    def rename_group(self, old_name):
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

    def delete_group(self, group_name):
        if not messagebox.askyesno(
            "确认",
            f"删除分组「{group_name}」？组内素材会变为未分组。",
            parent=self.root,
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

    def open_group(self, group_key):
        self.current_group = group_key
        self.render_list()

    def back_to_groups(self):
        self.current_group = None
        self.render_list()

    def open_add(self):
        self._open_editor(None)

    def open_edit(self, item):
        self._open_editor(item)

    def delete_item(self, item_id):
        if not messagebox.askyesno("确认", "删除这个素材？", parent=self.root):
            return
        self.items = [it for it in self.items if it["id"] != item_id]
        self.save_items()
        self.render_list()

    def _group_count(self, group_key):
        return sum(
            1
            for it in self.items
            if self._normalize_item_group(it.get("group")) == group_key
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
                or kw
                in (self._normalize_item_group(it.get("group")) or UNGROUPED_LABEL).lower()
            ]
            if not matched:
                tk.Label(
                    self.list_frame,
                    text="没有匹配的素材",
                    fg="#777",
                    bg="#ffffff",
                    pady=30,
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
                    ).pack(side="right", padx=2)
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
        back_bar.pack(fill="x", pady=4)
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
            it
            for it in self.items
            if self._normalize_item_group(it.get("group")) == grp_key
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
        card = tk.Frame(
            self.list_frame, bd=1, relief="solid", bg="#ffffff", padx=6, pady=5
        )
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
                tk.Label(row, text="图损", fg="#c00", bg="#ffffff", width=6).pack(
                    side="left", padx=4
                )

        info = tk.Frame(row, bg="#ffffff")
        info.pack(side="left", fill="both", expand=True)
        title_txt = it.get("name", "")
        if show_group:
            grp_label = self._normalize_item_group(it.get("group")) or UNGROUPED_LABEL
            title_txt = f"[{grp_label}] {title_txt}"
        tk.Label(
            info,
            text=title_txt,
            font=("Microsoft YaHei", 9, "bold"),
            bg="#ffffff",
            anchor="w",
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
        sub.pack(side="top", pady=2)
        tk.Button(
            sub, text="改", width=2, command=lambda item=it: self.open_edit(item)
        ).pack(side="left")
        tk.Button(
            sub, text="X", width=2, command=lambda iid=it["id"]: self.delete_item(iid)
        ).pack(side="left", padx=2)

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
                    0,
                    lambda n=item.get("name", ""): self.status_lbl.config(
                        text=f"已发送：{n}"
                    ),
                )
            else:
                self.root.after(
                    0,
                    lambda n=item.get("name", ""): self.status_lbl.config(
                        text=f"已粘贴：{n}"
                    ),
                )
        except Exception as e:
            write_error_log(traceback.format_exc())
            self.root.after(
                0, lambda msg=str(e): self.status_lbl.config(text=f"失败：{msg}")
            )
        finally:
            self.sending_lock.release()


def main():
    try:
        root = tk.Tk()
        DirectTopmostSenderApp(root)
        root.mainloop()
    except Exception:
        tb = traceback.format_exc()
        write_error_log(tb)
        try:
            messagebox.showerror("启动失败", tb[-800:])
        except Exception:
            pass


if __name__ == "__main__":
    main()
