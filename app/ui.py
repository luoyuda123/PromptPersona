"""PromptPersona 图形界面（Tkinter）。

结构：
- 顶部：标题、当前界面语言、切换语言、关于
- 左侧：12 维问卷（上一题 / 下一题）
- 右侧：多模型挂载（自动检索、手动添加、列表操作、运行策略）
- 底部：私密备注与生成按钮
- 结果窗口：系统提示词 + 多模型输出（独立标签页）

所有网络请求都在后台线程执行，界面不会被卡住。
"""

from __future__ import annotations

import datetime
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from . import __version__, budget, i18n, memory, models, persona, providers, storage

FONT_BY_LANG = {
    "zh": "Microsoft YaHei UI",
    "zh-tw": "Microsoft JhengHei UI",
    "ja": "Yu Gothic UI",
    "ko": "Malgun Gothic",
    "ar": "Segoe UI",
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.config_data = storage.load_config()
        self.lang = str(self.config_data.get("lang") or "")

        self.entries = []
        for item in self.config_data.get("models", []):
            if isinstance(item, dict):
                self.entries.append(models.new_entry(**item))

        self.strategy = self.config_data.get("strategy", "primary")
        self.rotate_index = int(self.config_data.get("rotate_index") or 0)
        self.note = str(self.config_data.get("note") or "")
        self.include_note = bool(self.config_data.get("include_note", True))
        self.addon = str(self.config_data.get("addon") or "general")
        if self.addon not in persona.ADDONS:
            self.addon = "general"

        answers = self.config_data.get("answers") or {}
        self.answers = {key: str(answers.get(key, "") or "") for key in i18n.DIM_KEYS}
        self.memories = memory.clean_entries(storage.load_memory())

        self.q_index = 0
        self.built = False
        self.candidates = []
        self.prompt_text = ""
        self.status_var = tk.StringVar(value="")

        self.title("PromptPersona " + __version__)
        self.geometry("1160x840")
        self.minsize(1000, 780)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._setup_style()

        if self.lang:
            self.build_ui()
        else:
            self.withdraw()
            self.after(150, lambda: self.ask_language(first_run=True))

    # ------------------------------------------------------------------ 基础

    def _font_spec(self, size, bold=False):
        """返回 tkinter 字体元组：含空格的字体名作为整体元素，不会被 Tcl 按空格拆开。"""
        family = FONT_BY_LANG.get(self.lang, "Segoe UI")
        return (family, size, "bold") if bold else (family, size)

    def _setup_style(self):
        try:
            ttk.Style(self).theme_use("clam")
        except tk.TkError:
            pass
        style = ttk.Style(self)
        style.configure("TFrame", background="#ffffff")
        style.configure("Card.TFrame", background="#ffffff", relief="flat")
        style.configure("TLabel", background="#ffffff", foreground="#1f2430")
        style.configure("Muted.TLabel", foreground="#6b7280")
        style.configure("Warn.TLabel", foreground="#b45309")
        style.configure("Title.TLabel", font=self._font_spec(16, bold=True))
        style.configure("Section.TLabel", font=self._font_spec(12, bold=True))
        style.configure("Accent.TButton", font=self._font_spec(10, bold=True))
        style.configure("Q.TLabel", foreground="#111827", font=self._font_spec(12))
        style.configure("Treeview", rowheight=26)
        style.configure("Treeview.Heading", font=self._font_spec(10, bold=True))
        self.configure(background="#f3f5f9")
        self.option_add("*Font", self._font_spec(10))

    def _font_tuple(self, size):
        family = FONT_BY_LANG.get(self.lang, "Segoe UI")
        return (family, size)

    def _apply_fonts(self):
        family = FONT_BY_LANG.get(self.lang, "Segoe UI")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=family, size=10)
            except tk.TkError:
                pass
        try:
            tkfont.nametofont("TkDefaultFont").configure(family=family)
        except tk.TkError:
            pass

    def rtl(self) -> bool:
        return i18n.is_rtl(self.lang)

    def tr(self, key, **kwargs):
        return i18n.t(self.lang, key, **kwargs)

    def justify(self):
        return tk.RIGHT if self.rtl() else tk.LEFT

    def justify_text(self):
        """tk.Text 没有 justify 选项，只能通过 tag 设置对齐方式。"""
        return "right" if self.rtl() else "left"

    def prep_text(self, widget):
        widget.tag_configure("body", justify=self.justify_text())
        widget.bind(
            "<KeyRelease>",
            lambda event, w=widget: w.tag_add("body", "1.0", "end-1c"),
            add="+",
        )

    def anchor(self):
        return "e" if self.rtl() else "w"

    # ------------------------------------------------------------------ 界面

    def build_ui(self):
        self.built = True
        self._setup_style()
        self._apply_fonts()
        for child in self.winfo_children():
            child.destroy()

        header = ttk.Frame(self, padding=(20, 14, 20, 10))
        header.pack(fill="x")
        self._build_header(header)

        ttk.Separator(self, orient="horizontal").pack(fill="x")

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=16, pady=12)

        left = ttk.Frame(body, padding=8)
        right = ttk.Frame(body, padding=8)
        if self.rtl():
            # 阿拉伯语从右往左读，问卷放右侧、模型放左侧
            body.add(right, weight=4)
            body.add(left, weight=3)
        else:
            body.add(left, weight=3)
            body.add(right, weight=4)

        self._build_profile(left)
        self._build_models(right)

        footer = ttk.Frame(self, padding=(16, 0, 16, 14))
        footer.pack(fill="x")
        self._build_footer(footer)

        self._refresh_models()
        self._load_question()
        self.status_var.set(self.tr("ready"))
        self._update_count()

    def _build_header(self, parent):
        pack_brand = {"side": "right"} if self.rtl() else {"side": "left"}
        pack_actions = {"side": "left"} if self.rtl() else {"side": "right"}

        brand = ttk.Frame(parent)
        brand.pack(anchor="e" if self.rtl() else "w", **pack_brand)
        ttk.Label(brand, text=self.tr("app_title"), style="Title.TLabel").pack(anchor=self.anchor())
        ttk.Label(brand, text=self.tr("app_sub"), style="Muted.TLabel").pack(anchor=self.anchor())

        actions = ttk.Frame(parent)
        actions.pack(anchor="e" if not self.rtl() else "w", **pack_actions)
        button = ttk.Button(actions, text=self.tr("lang_switch") + "：" + i18n.lang_label(self.lang), command=self.ask_language)
        button.pack(side="right" if not self.rtl() else "left", padx=4)
        ttk.Button(actions, text=self.tr("about"), command=self.show_about).pack(
            side="right" if not self.rtl() else "left", padx=4
        )

    def _build_profile(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(3, weight=1)

        title = ttk.Frame(parent)
        title.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        title.columnconfigure(0, weight=1)
        ttk.Label(title, text=self.tr("profile"), style="Section.TLabel").grid(row=0, column=0, sticky=self.anchor())
        self.progress_label = ttk.Label(title, text="", style="Muted.TLabel")
        self.progress_label.grid(row=0, column=1, sticky="e")

        self.question_label = ttk.Label(parent, text="", style="Q.TLabel", wraplength=420, justify=self.justify())
        self.question_label.grid(row=1, column=0, sticky="ew", pady=(4, 8))
        parent.bind(
            "<Configure>",
            lambda event: self.question_label.configure(wraplength=max(240, event.width - 8)),
        )

        self.answer_text = tk.Text(
            parent, height=9, wrap="word", relief="solid", borderwidth=1,
            highlightthickness=1, highlightbackground="#d8dde8", highlightcolor="#2f6feb",
            font=self._font_tuple(11), undo=True,
        )
        self.prep_text(self.answer_text)
        self.answer_text.grid(row=3, column=0, sticky="nsew")

        nav = ttk.Frame(parent)
        nav.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        nav.columnconfigure(1, weight=1)
        self.prev_btn = ttk.Button(nav, text=self.tr("prev"), command=lambda: self.step_question(-1))
        self.prev_btn.grid(row=0, column=0, sticky="w")
        ttk.Label(nav, text=self.tr("answer_hint"), style="Muted.TLabel", wraplength=220, justify=self.justify()).grid(
            row=0, column=1, sticky="ew", padx=8
        )
        self.next_btn = ttk.Button(nav, text=self.tr("next"), command=lambda: self.step_question(1))
        self.next_btn.grid(row=0, column=2, sticky="e")

    def _build_models(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        head = ttk.Frame(parent)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        ttk.Label(head, text=self.tr("models"), style="Section.TLabel").grid(row=0, column=0, sticky=self.anchor())
        self.count_label = ttk.Label(head, text="", style="Muted.TLabel")
        self.count_label.grid(row=0, column=1, sticky="e")

        self.strategy_var = tk.StringVar(value=self.strategy)
        strategy_frame = ttk.Frame(parent)
        strategy_frame.grid(row=1, column=0, sticky="ew", pady=(6, 6))
        ttk.Label(strategy_frame, text=self.tr("strategy") + "：", style="Muted.TLabel").pack(
            side="right" if self.rtl() else "left"
        )
        for value, key in (("poll", "s_poll"), ("parallel", "s_parallel"), ("primary", "s_primary")):
            ttk.Radiobutton(
                strategy_frame, text=self.tr(key), value=value, variable=self.strategy_var,
                command=self._on_strategy_change,
            ).pack(side="right" if self.rtl() else "left", padx=(0, 10))

        tree_frame = ttk.Frame(parent)
        tree_frame.grid(row=2, column=0, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        columns = ("state", "name", "model", "kind")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=8, selectmode="browse")
        headings = {
            "state": (self.tr("c_state"), 50),
            "name": (self.tr("c_name"), 132),
            "model": (self.tr("c_model"), 132),
            "kind": (self.tr("c_kind"), 56),
        }
        for column, (text, width) in headings.items():
            self.tree.heading(column, text=text, anchor=self.anchor())
            self.tree.column(column, width=width, minwidth=48, anchor=self.anchor(), stretch=True)
        if self.rtl():
            self.tree.configure(displaycolumns=("kind", "model", "name", "state"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)

        # 自动检索
        search_row = ttk.Frame(parent)
        search_row.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        search_row.columnconfigure(1, weight=1)
        ttk.Button(search_row, text=self.tr("auto_search"), command=self.auto_search).grid(row=0, column=0, sticky="w")
        self.candidate_combo = ttk.Combobox(search_row, state="readonly", values=[])
        self.candidate_combo.grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(search_row, text=self.tr("add_candidate"), command=self.add_candidate).grid(row=0, column=2, sticky="e")

        # 列表操作（两行四列，避免按钮被窗口宽度挤掉）
        ops = ttk.Frame(parent)
        ops.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        actions = (
            ("add_manual", self.open_manual_dialog),
            ("delete", self.delete_model),
            ("up", lambda: self.move_model(-1)),
            ("down", lambda: self.move_model(1)),
            ("toggle", self.toggle_model),
            ("test", self.test_model),
            ("clear_all", self.clear_models),
        )
        columns = 4
        for index, (key, command) in enumerate(actions):
            column = columns - 1 - index % columns if self.rtl() else index % columns
            ttk.Button(ops, text=self.tr(key), command=command).grid(
                row=index // columns, column=column, sticky="ew", padx=2, pady=2
            )
        for column in range(columns):
            ops.columnconfigure(column, weight=1, uniform="ops")

    def _build_footer(self, parent):
        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=(0, 10))

        start_side = "right" if self.rtl() else "left"
        end_side = "left" if self.rtl() else "right"

        tools = ttk.Frame(parent)
        tools.pack(fill="x", pady=(0, 8))
        ttk.Label(tools, text=self.tr("addon") + "：", style="Muted.TLabel").pack(side=start_side)
        self.addon_combo = ttk.Combobox(
            tools, state="readonly", width=16,
            values=[self.tr("addon_" + key) for key in persona.ADDONS],
        )
        self.addon_combo.set(self.tr("addon_" + self.addon))
        self.addon_combo.pack(side=start_side, padx=(0, 14))
        self.addon_combo.bind("<<ComboboxSelected>>", self._on_addon_change)
        ttk.Button(tools, text=self.tr("import_pack"), command=self.import_pack).pack(side=end_side, padx=(6, 0))
        ttk.Button(tools, text=self.tr("export_pack"), command=self.export_pack).pack(side=end_side, padx=(6, 0))
        self.memory_btn = ttk.Button(
            tools, text=self.tr("memory_count", n=len(self.memories)), command=self.open_memory
        )
        self.memory_btn.pack(side=end_side, padx=(6, 0))

        note_head = ttk.Frame(parent)
        note_head.pack(fill="x")
        ttk.Label(note_head, text=self.tr("note"), style="Section.TLabel").pack(
            side="right" if self.rtl() else "left"
        )
        ttk.Label(note_head, text=self.tr("note_hint"), style="Muted.TLabel").pack(
            side="right" if self.rtl() else "left", padx=10
        )

        self.include_var = tk.BooleanVar(value=self.include_note)
        ttk.Checkbutton(note_head, text=self.tr("inject"), variable=self.include_var).pack(
            side="left" if self.rtl() else "right"
        )

        self.note_text = tk.Text(
            parent, height=2, wrap="word", relief="solid", borderwidth=1,
            highlightthickness=1, highlightbackground="#d8dde8", highlightcolor="#2f6feb",
            font=self._font_tuple(10),
        )
        self.prep_text(self.note_text)
        self.note_text.pack(fill="x", pady=(6, 10))
        self.note_text.insert("1.0", self.note, "body")

        actions = ttk.Frame(parent)
        actions.pack(fill="x")
        self.status_label = ttk.Label(actions, textvariable=self.status_var, style="Muted.TLabel")
        self.status_label.pack(side="right" if not self.rtl() else "left")

        ttk.Button(actions, text=self.tr("open_dir"), command=self.open_folder).pack(
            side="left" if not self.rtl() else "right", padx=(0, 6)
        )
        ttk.Button(actions, text=self.tr("copy_prompt"), command=self.copy_last_prompt).pack(
            side="left" if not self.rtl() else "right", padx=(0, 6)
        )
        self.generate_btn = ttk.Button(actions, text=self.tr("generate"), style="Accent.TButton", command=self.generate)
        self.generate_btn.pack(side="left" if not self.rtl() else "right")

    # ------------------------------------------------------------------ 语言

    def ask_language(self, first_run=False):
        top = tk.Toplevel(self)
        top.title(self.tr("lang_title"))
        # 首次启动时主窗口是 withdraw 的，transient 会让子窗口一起隐藏，所以只在之后再绑定
        if not first_run:
            top.transient(self)
        top.resizable(False, False)
        top.grab_set()

        frame = ttk.Frame(top, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=self.tr("lang_title"), style="Title.TLabel").pack(anchor=self.anchor())
        ttk.Label(frame, text=self.tr("lang_hint"), style="Muted.TLabel", wraplength=520, justify=self.justify()).pack(
            anchor=self.anchor(), pady=(6, 14)
        )

        grid = ttk.Frame(frame)
        grid.pack(fill="x")
        buttons = []
        for index, item in enumerate(i18n.LANGS):
            button = ttk.Button(grid, text=item["label"], width=18, command=lambda code=item["code"]: choose(code))
            button.grid(row=index // 5, column=index % 5, padx=4, pady=4, sticky="ew")
            buttons.append(button)
        for column in range(5):
            grid.columnconfigure(column, weight=1)

        def choose(code):
            self.lang = code
            self.config_data["lang"] = code
            storage.save_config(self.config_data)
            top.destroy()
            if first_run and not self.built:
                self.deiconify()
                self.build_ui()
            else:
                self.rebuild_ui()
            if i18n.is_rtl(code):
                self.after(200, self.show_rtl_hint)

        top.protocol("WM_DELETE_WINDOW", lambda: (top.destroy(), self._on_language_cancel(first_run)))
        top.update_idletasks()
        try:
            x = self.winfo_screenwidth() // 2 - top.winfo_width() // 2
            y = self.winfo_screenheight() // 3 - top.winfo_height() // 2
            top.geometry("+%d+%d" % (x, y))
        except tk.TkError:
            pass
        top.deiconify()
        top.lift()
        if first_run:
            top.wait_window()

    def _on_language_cancel(self, first_run):
        if first_run and not self.built:
            self.lang = self.config_data.get("lang") or "zh"
            self.deiconify()
            self.build_ui()

    def show_rtl_hint(self):
        messagebox.showinfo(self.tr("rtl_title"), self.tr("rtl_body"))

    def rebuild_ui(self):
        self._sync_answer()
        self.note = self.note_text.get("1.0", "end").strip()
        self.include_note = bool(self.include_var.get())
        self.build_ui()

    def show_about(self):
        messagebox.showinfo(self.tr("about"), self.tr("about_body") + "\n\nv" + __version__)

    # ------------------------------------------------------------------ 问卷

    def _load_question(self):
        key = i18n.DIM_KEYS[self.q_index]
        self.question_label.configure(text=i18n.question(self.lang, key))
        report = persona.coverage_from_answers(self.answers)
        self.progress_label.configure(text="%s · %s" % (
            self.tr("progress", n=self.q_index + 1, total=len(i18n.DIM_KEYS)),
            self.tr("coverage", n=report["filled"], total=report["total"]),
        ))
        self.answer_text.delete("1.0", "end")
        self.answer_text.insert("1.0", self.answers.get(key, ""), "body")
        self.prev_btn.configure(state="normal" if self.q_index > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.q_index < len(i18n.DIM_KEYS) - 1 else "disabled")

    def _sync_answer(self):
        if not self.built:
            return
        key = i18n.DIM_KEYS[self.q_index]
        self.answers[key] = self.answer_text.get("1.0", "end").strip()

    def step_question(self, delta):
        self._sync_answer()
        target = self.q_index + delta
        if 0 <= target < len(i18n.DIM_KEYS):
            self.q_index = target
            self._load_question()

    # ------------------------------------------------------------------ 模型

    def _refresh_models(self):
        if not self.built:
            return
        self.tree.delete(*self.tree.get_children())
        for entry in self.entries:
            self.tree.insert(
                "", "end", iid=entry["id"],
                values=(
                    self.tr("enabled") if entry.get("enabled") else self.tr("disabled"),
                    entry.get("name", ""),
                    entry.get("model", ""),
                    self.tr("src_auto") if entry.get("source") == models.SOURCE_AUTO else self.tr("src_manual"),
                ),
            )
        self._update_count()

    def _update_count(self):
        if self.built:
            self.count_label.configure(text=self.tr("count", n=len(self.entries)))

    def selected_entry(self):
        selection = self.tree.selection()
        if not selection:
            return None
        target = selection[0]
        for entry in self.entries:
            if entry["id"] == target:
                return entry
        return None

    def _on_strategy_change(self):
        self.strategy = self.strategy_var.get()
        self.config_data["strategy"] = self.strategy

    def auto_search(self):
        self.candidates = models.catalog_for(self.lang)
        if not self.candidates:
            self.candidate_combo.configure(values=[])
            self.candidate_combo.set("")
            self.status_var.set(self.tr("no_candidates"))
            return
        names = [item["name"] for item in self.candidates]
        self.candidate_combo.configure(values=names)
        self.candidate_combo.set(names[0])
        self.status_var.set(self.tr("auto_search") + "：" + self.tr("count", n=len(names)))

    def add_candidate(self):
        name = self.candidate_combo.get()
        if not name:
            self.status_var.set(self.tr("no_candidates"))
            return
        data = next((item for item in self.candidates if item["name"] == name), None)
        if not data:
            return
        entry = models.new_entry(
            name=data["name"],
            base_url=data["base_url"],
            model=data["model"],
            source=models.SOURCE_AUTO,
            langs=data.get("langs", []),
            enabled=True,
        )
        self._add_entry(entry)

    def _add_entry(self, entry):
        if models.is_duplicate(self.entries, entry):
            messagebox.showwarning(self.tr("models"), self.tr("duplicate"))
            return
        self.entries.append(entry)
        self._refresh_models()
        self.status_var.set(self.tr("added", name=entry["name"]))

    def open_manual_dialog(self):
        dialog = tk.Toplevel(self)
        dialog.title(self.tr("manual_title"))
        dialog.transient(self)
        dialog.grab_set()
        dialog.resizable(False, False)

        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=self.tr("manual_title"), style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky=self.anchor(), pady=(0, 10)
        )

        fields = {}
        labels = (("f_name", "name"), ("f_base", "base_url"), ("f_key", "api_key"), ("f_model", "model"), ("f_local", "local_path"))
        for row, (label_key, field) in enumerate(labels, start=1):
            ttk.Label(frame, text=self.tr(label_key)).grid(row=row, column=0, sticky=self.anchor(), pady=4, padx=(0, 8))
            widget = ttk.Entry(frame, width=44)
            widget.grid(row=row, column=1, sticky="ew", pady=4)
            fields[field] = widget

        hint = ttk.Label(frame, text=self.tr("local_only_hint"), style="Muted.TLabel", wraplength=380, justify=self.justify())
        hint.grid(row=len(labels) + 1, column=0, columnspan=2, sticky=self.anchor(), pady=(8, 4))

        def save():
            entry = models.new_entry(
                name=fields["name"].get().strip(),
                base_url=fields["base_url"].get().strip(),
                api_key=fields["api_key"].get().strip(),
                model=fields["model"].get().strip(),
                local_path=fields["local_path"].get().strip(),
                source=models.SOURCE_MANUAL,
                enabled=True,
            )
            ok, reason = models.validate(entry)
            if not ok:
                messages = {
                    "name_required": self.tr("f_name"),
                    "model_required": self.tr("f_model"),
                    "base_required": self.tr("f_base"),
                    "base_invalid": self.tr("base_invalid"),
                }
                if reason in ("name_required", "model_required", "base_required"):
                    text = messages[reason] + " " + self.tr("required")
                else:
                    text = messages.get(reason, reason)
                messagebox.showwarning(self.tr("err"), text)
                return
            self._add_entry(entry)
            dialog.destroy()

        actions = ttk.Frame(frame)
        actions.grid(row=len(labels) + 2, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(actions, text=self.tr("cancel"), command=dialog.destroy).pack(side="right", padx=4)
        ttk.Button(actions, text=self.tr("save"), command=save).pack(side="right", padx=4)

    def delete_model(self):
        entry = self.selected_entry()
        if not entry:
            self.status_var.set(self.tr("need_select"))
            return
        self.entries = [item for item in self.entries if item["id"] != entry["id"]]
        self._refresh_models()
        self.status_var.set(self.tr("deleted"))

    def move_model(self, delta):
        entry = self.selected_entry()
        if not entry:
            self.status_var.set(self.tr("need_select"))
            return
        index = next(i for i, item in enumerate(self.entries) if item["id"] == entry["id"])
        models.move(self.entries, index, delta)
        self._refresh_models()
        self.tree.selection_set(entry["id"])

    def toggle_model(self):
        entry = self.selected_entry()
        if not entry:
            self.status_var.set(self.tr("need_select"))
            return
        entry["enabled"] = not entry.get("enabled")
        self._refresh_models()
        self.tree.selection_set(entry["id"])

    def clear_models(self):
        if not self.entries:
            return
        if messagebox.askyesno(self.tr("models"), self.tr("clear_all") + "?"):
            self.entries = []
            self._refresh_models()

    def test_model(self):
        entry = self.selected_entry()
        if not entry:
            self.status_var.set(self.tr("need_select"))
            return
        self.status_var.set(self.tr("running"))

        def worker():
            result = providers.test_connection(entry)
            self.after(0, lambda: self._show_test_result(result))

        threading.Thread(target=worker, daemon=True).start()

    def _show_test_result(self, result):
        if not self.winfo_exists():
            return
        if result.get("ok"):
            text = str(result.get("text", ""))[:80].replace("\n", " ")
            self.status_var.set(self.tr("test_ok", text=text))
        else:
            self.status_var.set(self.tr("test_fail", error=result.get("error", "")))

    # ------------------------------------------------------------------ 生成

    def _collect_form(self):
        """把界面上的回答、备注、策略收进内存。"""
        self._sync_answer()
        try:
            self.note = self.note_text.get("1.0", "end").strip()
            self.include_note = bool(self.include_var.get())
        except tk.TkError:
            pass

    def generate(self):
        self._collect_form()
        if not any(value.strip() for value in self.answers.values()):
            messagebox.showwarning(self.tr("profile"), self.tr("no_answer"))
            return

        persona_data = persona.build_persona(self.answers, self.lang)
        storage.save_json(storage.PERSONA_FILE, persona_data)
        storage.save_json(storage.SECRET_FILE, persona.build_secret_note(self.note, self.include_note))
        self.prompt_text = persona.build_system_prompt(
            persona_data, self.note, self.include_note, self.addon, memories=self.memories
        )
        storage.save_text(storage.PROMPT_FILE, self.prompt_text)

        active = models.enabled(self.entries)
        if not active:
            self.status_var.set(self.tr("no_models"))
        else:
            self.status_var.set(self.tr("done") + " · " + self.tr("model_count", n=len(active)))

        self._persist()
        ResultWindow(self, self.prompt_text, active, self.strategy, self.rotate_index)

    def copy_last_prompt(self):
        if not self.prompt_text:
            self._collect_form()
            persona_data = persona.build_persona(self.answers, self.lang)
            self.prompt_text = persona.build_system_prompt(
                persona_data, self.note, self.include_note, self.addon, memories=self.memories
            )
        self.clipboard_clear()
        self.clipboard_append(self.prompt_text)
        self.status_var.set(self.tr("copy") + " ✓")

    # ------------------------------------------------------------------ 任务适配 / 画像包

    def _on_addon_change(self, event=None):
        index = self.addon_combo.current()
        if 0 <= index < len(persona.ADDONS):
            self.addon = persona.ADDONS[index]
        self.prompt_text = ""
        self.config_data["addon"] = self.addon
        self._persist()

    def _current_prompt(self):
        self._collect_form()
        persona_data = persona.build_persona(self.answers, self.lang)
        return persona_data, persona.build_system_prompt(
            persona_data, self.note, self.include_note, self.addon, memories=self.memories
        )

    def export_pack(self):
        self._collect_form()
        if not any(value.strip() for value in self.answers.values()):
            messagebox.showwarning(self.tr("profile"), self.tr("no_answer"))
            return
        if self.note.strip() and not messagebox.askyesno(self.tr("export_pack"), self.tr("pack_note_warn")):
            return

        persona_data, prompt = self._current_prompt()
        pack = persona.build_pack(persona_data, self.answers, self.note, self.include_note, prompt, memories=self.memories)
        default_name = "persona-%s.personapack" % datetime.datetime.now().strftime("%Y%m%d-%H%M")
        path = filedialog.asksaveasfilename(
            parent=self,
            title=self.tr("export_pack"),
            defaultextension=".personapack",
            initialfile=default_name,
            filetypes=[(self.tr("pack_filter"), "*.personapack"), ("JSON", "*.json")],
        )
        if not path:
            return
        try:
            storage.save_json_at(path, pack)
        except (OSError, TypeError) as error:
            messagebox.showwarning(self.tr("err"), str(error))
            return
        self.status_var.set(self.tr("pack_saved", path=os.path.basename(path)))

    def import_pack(self):
        path = filedialog.askopenfilename(
            parent=self,
            title=self.tr("import_pack"),
            filetypes=[(self.tr("pack_filter"), "*.personapack"), ("JSON", "*.json"), ("*", "*")],
        )
        if not path:
            return
        try:
            payload = persona.parse_pack(storage.load_json_at(path))
        except (OSError, ValueError):
            messagebox.showwarning(self.tr("import_pack"), self.tr("pack_invalid"))
            return

        self.answers = {key: payload["answers"].get(key, "") for key in i18n.DIM_KEYS}
        self.note = payload["note"]
        self.include_note = payload["include_note"]
        self.memories, added = memory.merge(self.memories, payload.get("memories") or [])
        if added:
            storage.save_memory(self.memories)
            self.update_memory_label()
        self.prompt_text = ""
        self._load_question()
        self.note_text.delete("1.0", "end")
        self.note_text.insert("1.0", self.note, "body")
        self.include_var.set(self.include_note)
        self._persist()
        self.status_var.set(self.tr("pack_loaded", n=len(payload["answers"])))

    def update_memory_label(self):
        if self.built and getattr(self, "memory_btn", None):
            self.memory_btn.configure(text=self.tr("memory_count", n=len(self.memories)))

    def open_memory(self):
        MemoryDialog(self)

    def open_folder(self):
        directory = storage.app_dir()
        try:
            if sys.platform.startswith("win"):
                os.startfile(directory)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", directory])
            else:
                subprocess.Popen(["xdg-open", directory])
        except OSError as error:
            messagebox.showwarning(self.tr("err"), str(error))

    # ------------------------------------------------------------------ 持久化

    def _persist(self):
        self.config_data.update({
            "lang": self.lang,
            "models": self.entries,
            "strategy": self.strategy,
            "rotate_index": self.rotate_index,
            "note": self.note,
            "include_note": self.include_note,
            "addon": self.addon,
            "answers": self.answers,
        })
        try:
            storage.save_config(self.config_data)
        except OSError as error:
            self.status_var.set(self.tr("err") + ": " + str(error))

    def on_close(self):
        self._collect_form()
        self._persist()
        self.destroy()


class ResultWindow(tk.Toplevel):
    """生成结果：系统提示词 + 多模型输出，模型调用在后台线程。"""

    def __init__(self, app: App, prompt: str, active: list, strategy: str, rotate_index: int):
        super().__init__(app)
        self.app = app
        self.prompt = prompt
        self.active = active
        self.strategy = strategy
        self.rotate_index = rotate_index
        self.queue = queue.Queue()

        self.title(app.tr("result_title"))
        self.geometry("900x700")
        self.transient(app)
        self.minsize(720, 560)

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=12, pady=10)

        prompt_tab = ttk.Frame(notebook, padding=8)
        output_tab = ttk.Frame(notebook, padding=8)
        notebook.add(prompt_tab, text=app.tr("tab_prompt"))
        notebook.add(output_tab, text=app.tr("tab_outputs"))

        prompt_text = tk.Text(
            prompt_tab, wrap="word", relief="solid", borderwidth=1,
            font=(FONT_BY_LANG.get(app.lang, "Segoe UI"), 10), padx=8, pady=8,
        )
        app.prep_text(prompt_text)
        prompt_text.pack(fill="both", expand=True)
        prompt_text.insert("1.0", prompt, "body")
        prompt_text.configure(state="disabled")
        self.prompt_text = prompt_text

        # 字符计数：对照 ChatGPT 免费版自定义指令的整段上限，超出时给一键精简
        self.budget_limit = budget.CLIENT_LIMITS["chatgpt"]
        size_row = ttk.Frame(prompt_tab)
        size_row.pack(fill="x", pady=(6, 0))
        self.budget_label = ttk.Label(size_row, text="", style="Muted.TLabel")
        self.budget_label.pack(side="right" if app.rtl() else "left")
        self.fit_button = ttk.Button(
            size_row, text=app.tr("budget_fit", limit=self.budget_limit), command=self._fit_budget
        )
        self._refresh_budget(prompt)

        buttons = ttk.Frame(prompt_tab)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text=app.tr("copy"), command=self._copy).pack(
            side="right" if app.rtl() else "left"
        )
        ttk.Button(buttons, text=app.tr("close"), command=self.destroy).pack(
            side="left" if app.rtl() else "right"
        )

        self.output_text = tk.Text(
            output_tab, wrap="word", relief="solid", borderwidth=1,
            font=(FONT_BY_LANG.get(app.lang, "Segoe UI"), 10), padx=8, pady=8,
        )
        app.prep_text(self.output_text)
        self.output_text.pack(fill="both", expand=True)
        self.output_text.insert("1.0", app.tr("running") if active else app.tr("no_models"), "body")
        self.output_text.configure(state="disabled")

        output_actions = ttk.Frame(output_tab)
        output_actions.pack(fill="x", pady=(8, 0))
        ttk.Button(output_actions, text=app.tr("history"), command=self._show_history).pack(
            side="right" if app.rtl() else "left"
        )

        if active:
            self.after(120, self._start)

    def _refresh_budget(self, text):
        """刷新字符计数标签；超出 ChatGPT 免费版上限时显示「精简」按钮。"""
        chars = budget.count_chars(text)
        limit = self.budget_limit
        if chars > limit:
            self.budget_label.configure(
                text=self.app.tr("budget_over", over=chars - limit, n=chars, limit=limit),
                style="Warn.TLabel",
            )
            self.fit_button.pack(side="left" if self.app.rtl() else "right", padx=4)
        else:
            self.budget_label.configure(
                text=self.app.tr("budget_count", n=chars, limit=limit), style="Muted.TLabel"
            )
            self.fit_button.pack_forget()

    def _fit_budget(self):
        """按优先级把提示词精简到上限以内，并把结果同步为可复制的版本。"""
        app = self.app
        before = budget.count_chars(self.prompt)
        persona_data = persona.build_persona(app.answers, app.lang)
        result = budget.fit_prompt(
            persona_data, app.note, app.include_note, app.addon, app.memories, limit=self.budget_limit
        )
        self.prompt = result["prompt"]
        app.prompt_text = self.prompt
        try:
            storage.save_text(storage.PROMPT_FILE, self.prompt)
        except OSError:
            pass
        self.prompt_text.configure(state="normal")
        self.prompt_text.delete("1.0", "end")
        self.prompt_text.insert("1.0", self.prompt, "body")
        self.prompt_text.configure(state="disabled")
        self.fit_button.pack_forget()
        if result["over"]:
            self.budget_label.configure(
                text=app.tr("budget_stuck", over=result["chars"] - self.budget_limit,
                            n=result["chars"], limit=self.budget_limit),
                style="Warn.TLabel",
            )
        else:
            self.budget_label.configure(
                text=app.tr("budget_fitted", before=before, now=result["chars"]),
                style="Muted.TLabel",
            )

    def _copy(self):
        self.app.clipboard_clear()
        self.app.clipboard_append(self.prompt)
        self.app.status_var.set(self.app.tr("copy") + " ✓")

    def _show_history(self):
        """把最近 15 轮记录摊成可读文本：谁快、谁贵、谁挂了。"""
        records = storage.load_history(15)
        if not records:
            messagebox.showinfo(self.app.tr("history"), self.app.tr("history_empty"))
            return
        lines = []
        for item in records:
            models = item.get("models") or []
            ok = sum(1 for entry in models if entry.get("ok"))
            lines.append("%s  %s · %s · %d/%d ok · %.1fs · %d tok" % (
                item.get("at", ""), item.get("strategy", ""), item.get("addon", ""),
                ok, len(models), int(item.get("total_ms") or 0) / 1000.0, int(item.get("tokens") or 0),
            ))
            for entry in models:
                lines.append("    %s %s  %.1fs  %d tok" % (
                    "✓" if entry.get("ok") else "✗",
                    entry.get("name") or entry.get("model") or "",
                    int(entry.get("elapsed_ms") or 0) / 1000.0,
                    int(entry.get("tokens") or 0),
                ))
        messagebox.showinfo(self.app.tr("history"), "\n".join(lines))

    def _start(self):
        messages = [
            {"role": "system", "content": self.prompt},
            {"role": "user", "content": self.app.tr("probe")},
        ]

        def worker():
            results, next_index = providers.run(messages, self.active, self.strategy, self.rotate_index)
            self.queue.put((results, next_index))

        threading.Thread(target=worker, daemon=True).start()
        self.after(200, self._poll)

    def _poll(self):
        if not self.winfo_exists():
            return
        try:
            results, next_index = self.queue.get_nowait()
        except queue.Empty:
            self.after(250, self._poll)
            return

        self.app.rotate_index = next_index
        self.app._persist()

        lines = []
        for item in results:
            header = self._header(item)
            body = item.get("text") if item.get("ok") else "✗ " + str(item.get("error"))
            lines.append(header + "\n" + str(body).strip())
        if not lines:
            lines.append(self.app.tr("no_models"))

        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", "end")
        self.output_text.insert("1.0", "\n\n".join(lines), "body")
        self.output_text.configure(state="disabled")

        stats = providers.summarize(results)
        summary = "%s · %d/%d ok · %.1fs" % (
            self.app.tr("done"), stats["ok"], len(results), stats["total_ms"] / 1000.0,
        )
        if stats["tokens"]:
            summary += " · %d tok" % stats["tokens"]
        self.app.status_var.set(summary)
        self._record(results, stats)

    def _header(self, item):
        """每个模型的小标题带上耗时与 token，方便横向比较谁快谁贵。"""
        bits = []
        elapsed = item.get("elapsed_ms")
        if isinstance(elapsed, int) and elapsed >= 0:
            bits.append("%.1fs" % (elapsed / 1000.0))
        tokens = (item.get("tokens") or {}).get("total_tokens")
        if tokens:
            bits.append("%d tok" % int(tokens))
        head = "== %s (%s) ==" % (item.get("name"), item.get("model"))
        return head + ("  ·  " + " · ".join(bits) if bits else "")

    def _record(self, results, stats):
        """把本轮结果写进 history.jsonl；写失败不影响结果展示。"""
        record = {
            "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "strategy": self.strategy,
            "lang": self.app.lang,
            "addon": self.app.addon,
            "total_ms": stats["total_ms"],
            "tokens": stats["tokens"],
            "models": [
                {
                    "name": item.get("name"),
                    "model": item.get("model"),
                    "ok": bool(item.get("ok")),
                    "elapsed_ms": int(item.get("elapsed_ms") or 0),
                    "tokens": int((item.get("tokens") or {}).get("total_tokens") or 0),
                }
                for item in results
            ],
        }
        try:
            storage.append_history(record)
        except (OSError, TypeError, ValueError):
            pass


class MemoryDialog(tk.Toplevel):
    """长期记忆编辑器：列表、新增、删除、置顶。

    记忆与画像分开存：画像回答的是「我是谁」，记忆记录的是「这段时间要记住的事」，
    可以随时增删，不需要重填问卷。
    """

    def __init__(self, app: App):
        super().__init__(app)
        self.app = app
        self.rows = []
        self.title(app.tr("memory_title"))
        self.geometry("620x480")
        self.minsize(520, 400)
        self.configure(background="#ffffff")
        self.transient(app)
        self.bind("<Escape>", lambda event: self.destroy())

        head = ttk.Frame(self, padding=(14, 12, 14, 6))
        head.pack(fill="x")
        ttk.Label(
            head, text=app.tr("memory_hint"), style="Muted.TLabel",
            wraplength=560, justify=app.justify(),
        ).pack(anchor=app.anchor())

        body = ttk.Frame(self, padding=(14, 4, 14, 4))
        body.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(body, activestyle="none", exportselection=False, font=app._font_tuple(10))
        self.listbox.pack(side="left", fill="both", expand=True)
        bar = ttk.Scrollbar(body, orient="vertical", command=self.listbox.yview)
        bar.pack(side="right", fill="y")
        self.listbox.configure(yscrollcommand=bar.set)
        self.listbox.bind("<Double-Button-1>", lambda event: self.toggle_pin())

        form = ttk.Frame(self, padding=(14, 6, 14, 6))
        form.pack(fill="x")
        self.entry = tk.Text(
            form, height=2, wrap="word", relief="solid", borderwidth=1,
            highlightthickness=1, highlightbackground="#d8dde8", highlightcolor="#2f6feb",
            font=app._font_tuple(10),
        )
        app.prep_text(self.entry)
        self.entry.pack(fill="x")

        row = ttk.Frame(self, padding=(14, 0, 14, 10))
        row.pack(fill="x")
        self.tag_var = tk.StringVar(value="")
        ttk.Combobox(row, textvariable=self.tag_var, width=10, values=memory.TAGS[1:]).pack(side="left")
        self.pin_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text=app.tr("memory_pin"), variable=self.pin_var).pack(side="left", padx=8)
        ttk.Button(row, text=app.tr("memory_add"), command=self.add).pack(side="right")
        ttk.Button(row, text=app.tr("memory_delete"), command=self.delete).pack(side="right", padx=6)
        ttk.Button(row, text=app.tr("memory_unpin"), command=self.toggle_pin).pack(side="right", padx=6)

        self.status = ttk.Label(self, text="", style="Muted.TLabel")
        self.status.pack(fill="x", padx=14, pady=(0, 10))
        self.refresh()

    def refresh(self):
        self.listbox.delete(0, "end")
        self.rows = memory.ordered(self.app.memories)
        if not self.rows:
            self.listbox.insert("end", "  " + self.app.tr("memory_empty"))
        for item in self.rows:
            prefix = "★ " if item.get("pinned") else "   "
            tag = "[%s] " % item["tag"] if item.get("tag") else ""
            self.listbox.insert("end", prefix + item.get("id", "") + "  " + tag + item.get("text", ""))
        self.status.configure(text="%d / %d" % (len(self.app.memories), memory.MAX_ENTRIES))

    def _save(self):
        storage.save_memory(self.app.memories)
        self.app.update_memory_label()
        # 记忆变了，缓存里的提示词就过期了；下次复制会重新拼一份
        self.app.prompt_text = ""

    def add(self):
        text = self.entry.get("1.0", "end").strip()
        if not text:
            return
        try:
            self.app.memories, _entry, created = memory.add(
                self.app.memories, text, self.tag_var.get(), self.pin_var.get()
            )
        except ValueError:
            return
        if created:
            self._save()
        self.entry.delete("1.0", "end")
        self.pin_var.set(False)
        self.refresh()

    def _selected_id(self) -> str:
        selection = self.listbox.curselection()
        if not selection or selection[0] >= len(self.rows):
            return ""
        return str(self.rows[selection[0]].get("id", ""))

    def delete(self):
        entry_id = self._selected_id()
        if not entry_id:
            return
        self.app.memories, removed = memory.remove(self.app.memories, entry_id)
        if removed:
            self._save()
            self.refresh()

    def toggle_pin(self):
        entry_id = self._selected_id()
        if not entry_id:
            return
        target = memory.find(self.app.memories, entry_id)
        self.app.memories, changed = memory.set_pinned(
            self.app.memories, entry_id, not bool(target and target.get("pinned"))
        )
        if changed:
            self._save()
            self.refresh()
