def render_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.thumb_refs.clear()

        kw = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        filtered = [
            it
            for it in self.items
            if not kw or kw in it.get("name", "").lower() or kw in it.get("text", "").lower()
        ]

        if not filtered:
            tk.Label(
                self.list_frame,
                text="暂无素材，点左上角「+新增」",
                fg="#777",
                bg="#ffffff",
                pady=30,
            ).pack()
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
                    tk.Label(row, image=photo, bg="#ffffff").pack(side="left", padx=(0, 6))
                except Exception:
                    tk.Label(row, text="图损", fg="#c00", bg="#ffffff", width=6).pack(side="left", padx=(0, 6))

            info = tk.Frame(row, bg="#ffffff")
            info.pack(side="left", fill="both", expand=True)
            tk.Label(
                info,
                text=it.get("name", ""),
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
            sub.pack(side="top", pady=(2, 0))
            tk.Button(sub, text="改", width=2, command=lambda item=it: self.open_edit(item)).pack(side="left")
            tk.Button(sub, text="X", width=2, command=lambda iid=it["id"]: self.delete_item(iid)).pack(
                side="left", padx=(2, 0)
            )
