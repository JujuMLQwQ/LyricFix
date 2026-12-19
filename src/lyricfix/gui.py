"""Tkinter 图形界面入口：中英双语 + 日志页。"""

from __future__ import annotations

import os
import platform
import queue
import struct
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Dict, Optional, Sequence

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    tk = None
    filedialog = messagebox = ttk = None

from .constants import DEFAULT_EXTS, DEFAULT_INPUT
from .core import process_directory, self_check, validate_options
from .i18n import LANGUAGES, tr
from .logging_utils import configure_logging
from .models import RunOptions, RunSummary
from .version import APP_NAME, VERSION


def resource_path(name: str) -> Path:
    """返回包内资源路径，兼容源码运行与 PyInstaller 冻结运行。"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        packaged = Path(sys._MEIPASS) / "assets" / name
        if packaged.exists():
            return packaged
    local = Path(__file__).resolve().parent / "assets" / name
    if local.exists():
        return local
    return Path(__file__).resolve().parents[2] / "assets" / name


class Tooltip:
    """轻量悬浮提示，避免增加第三方依赖。"""

    def __init__(self, widget: object, text: str) -> None:
        if tk is None:
            return
        self.widget = widget
        self.text = text
        self.window = None
        widget.bind("<Enter>", lambda _event: self.show())
        widget.bind("<Leave>", lambda _event: self.hide())

    def show(self) -> None:
        if self.window is not None or tk is None:
            return
        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        label = tk.Label(
            self.window,
            text=self.text,
            background="#2B2B36",
            foreground="#F5F5F7",
            padx=8,
            pady=4,
            justify=tk.LEFT,
        )
        label.pack()
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.window.wm_geometry(f"+{x}+{y}")

    def hide(self) -> None:
        if self.window is not None:
            self.window.destroy()
            self.window = None


class LyricFixApp(tk.Tk if tk is not None else object):
    def __init__(self) -> None:
        if tk is None:
            raise RuntimeError("Tkinter 不可用")
        super().__init__()
        icon_path = resource_path("app.ico")
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:  # noqa: BLE001 - 非 Windows 或缺图标时不影响启动
                pass
        self.geometry("1080x760")
        self.minsize(940, 640)

        self.queue: queue.Queue = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.running = False
        self.current_lang = "zh"
        self.log_path = Path.cwd() / "lyricfix.log"
        self.log_lines: list[str] = []
        self.last_result_text = ""
        self.last_preview_text = ""
        self.last_before_text = ""
        self.last_after_text = ""
        self.last_detail_text = ""
        self.preview_items: Dict[str, object] = {}
        self.report_path: Optional[Path] = None
        self.last_summary: Optional[RunSummary] = None
        self.status_key = "status_ready"
        self.status_suffix = ""

        self.input_var = tk.StringVar(value=DEFAULT_INPUT)
        self.output_var = tk.StringVar(value="")
        self.backup_var = tk.StringVar(value="")
        self.mode_var = tk.StringVar(value="preview")
        self.lang_var = tk.StringVar(value="zh")
        self.precision_var = tk.StringVar(value="2")
        self.encoding_var = tk.StringVar(value="utf-8")
        self.line_ending_var = tk.StringVar(value="lf")
        self.drop_credits_var = tk.BooleanVar(value=False)
        self.keep_source_var = tk.BooleanVar(value=False)
        self.overwrite_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value=self.tr("status_ready"))

        self.ui: dict[str, object] = {}
        self._build_ui()
        self._on_mode_change()
        self.bind_all("<Control-p>", lambda _event: self._start(True))
        self.bind_all("<Control-Return>", lambda _event: self._start(False))
        self.bind_all("<F1>", lambda _event: self._show_about())
        self.after(120, self._poll_queue)

    def tr(self, key: str) -> str:
        return tr(key, self.current_lang)

    def _status_text(self) -> str:
        base = self.tr(self.status_key)
        return f"{base} · {self.status_suffix}" if self.status_suffix else base

    def _set_status(self, key: str, suffix: str = "") -> None:
        self.status_key = key
        self.status_suffix = suffix
        self.status_var.set(self._status_text())
        colors = {
            "status_processing": "#7C5CFF",
            "status_done": "#66BB6A",
            "status_failed": "#EF5350",
            "self_test_ok": "#66BB6A",
            "self_test_failed": "#EF5350",
        }
        label = self.ui.get("status_label")
        if label is not None:
            label.configure(foreground=colors.get(key, "#B0B0BC"))

    def _build_ui(self) -> None:
        self.title(f"{self.tr('app_title')} v{VERSION}")
        self.ui.clear()
        root = ttk.Frame(self, padding=12)
        root.pack(fill=tk.BOTH, expand=True)
        self.ui["root"] = root

        logo_path = resource_path("logo.png")
        self.logo_photo = None
        if logo_path.exists():
            try:
                self.logo_photo = tk.PhotoImage(file=str(logo_path)).subsample(8, 8)
            except Exception:  # noqa: BLE001 - 图标异常不应阻止 GUI
                self.logo_photo = None

        header = ttk.Frame(root)
        header.pack(fill=tk.X, pady=(0, 8))
        if self.logo_photo is not None:
            ttk.Label(header, image=self.logo_photo).pack(side=tk.LEFT)
        header_text = ttk.Frame(header)
        header_text.pack(side=tk.LEFT, padx=8)
        ttk.Label(
            header_text,
            text=f"{self.tr('app_title')} v{VERSION}",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            header_text,
            text=self.tr("app_subtitle"),
            foreground="#8A8A9A",
        ).pack(anchor="w")

        paths = ttk.LabelFrame(root, text=self.tr("paths_title"), padding=10)
        paths.pack(fill=tk.X)
        self.ui["paths"] = paths

        ttk.Label(paths, text=self.tr("input_dir")).grid(row=0, column=0, sticky="w")
        ttk.Entry(paths, textvariable=self.input_var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(paths, text=self.tr("browse"), command=self._pick_input).grid(row=0, column=2)

        modes = ttk.Frame(paths)
        modes.grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 4))
        for text, value in (
            (self.tr("preview"), "preview"),
            (self.tr("inplace"), "inplace"),
            (self.tr("copy"), "copy"),
        ):
            ttk.Radiobutton(
                modes, text=text, value=value, variable=self.mode_var,
                command=self._on_mode_change,
            ).pack(side=tk.LEFT, padx=(0, 16))

        ttk.Label(paths, text=self.tr("output_dir")).grid(row=2, column=0, sticky="w")
        output_entry = ttk.Entry(paths, textvariable=self.output_var)
        output_entry.grid(row=2, column=1, sticky="ew", padx=6)
        self.ui["output_entry"] = output_entry
        output_button = ttk.Button(paths, text=self.tr("browse"), command=self._pick_output)
        output_button.grid(row=2, column=2)
        self.ui["output_button"] = output_button

        ttk.Label(paths, text=self.tr("backup_dir")).grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(paths, textvariable=self.backup_var).grid(row=3, column=1, sticky="ew", padx=6, pady=(6, 0))
        ttk.Button(paths, text=self.tr("browse"), command=self._pick_backup).grid(row=3, column=2, pady=(6, 0))

        ttk.Label(paths, text=self.tr("language")).grid(row=4, column=0, sticky="w", pady=(8, 0))
        lang_combo = ttk.Combobox(
            paths, textvariable=self.lang_var,
            values=[LANGUAGES["zh"], LANGUAGES["en"]],
            state="readonly", width=14,
        )
        lang_combo.set(LANGUAGES[self.current_lang])
        lang_combo.grid(row=4, column=1, sticky="w", padx=6, pady=(8, 0))
        lang_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_language_change())
        self.ui["lang_combo"] = lang_combo

        paths.columnconfigure(1, weight=1)

        options = ttk.LabelFrame(root, text=self.tr("options_title"), padding=10)
        options.pack(fill=tk.X, pady=(10, 0))

        ttk.Label(options, text=self.tr("precision")).grid(row=0, column=0, sticky="w")
        ttk.Combobox(options, textvariable=self.precision_var, values=("2", "3"), state="readonly", width=6).grid(
            row=0, column=1, sticky="w", padx=(6, 18)
        )
        ttk.Label(options, text=self.tr("encoding")).grid(row=0, column=2, sticky="w")
        ttk.Combobox(
            options, textvariable=self.encoding_var,
            values=("utf-8", "utf-8-sig", "gb18030"), state="readonly", width=12,
        ).grid(row=0, column=3, sticky="w", padx=(6, 18))
        ttk.Label(options, text=self.tr("line_ending")).grid(row=0, column=4, sticky="w")
        ttk.Combobox(
            options, textvariable=self.line_ending_var,
            values=("lf", "crlf"), state="readonly", width=8,
        ).grid(row=0, column=5, sticky="w", padx=6)

        ttk.Checkbutton(options, text=self.tr("drop_credits"), variable=self.drop_credits_var).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Checkbutton(options, text=self.tr("keep_source_meta"), variable=self.keep_source_var).grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Checkbutton(options, text=self.tr("overwrite_output"), variable=self.overwrite_var).grid(
            row=1, column=4, columnspan=2, sticky="w", pady=(8, 0)
        )

        actions = ttk.Frame(root)
        actions.pack(fill=tk.X, pady=(10, 0))
        preview_button = ttk.Button(actions, text=self.tr("preview_button"), command=lambda: self._start(True))
        preview_button.pack(side=tk.LEFT)
        self.ui["preview_button"] = preview_button
        run_button = ttk.Button(actions, text=self.tr("run_button"), command=lambda: self._start(False))
        run_button.pack(side=tk.LEFT, padx=(8, 0))
        self.ui["run_button"] = run_button
        self_test_button = ttk.Button(actions, text=self.tr("self_test"), command=self._self_test)
        self_test_button.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(actions, text=self.tr("clear_output"), command=self._clear_output).pack(side=tk.RIGHT)
        Tooltip(preview_button, self.tr("tip_preview"))
        Tooltip(run_button, self.tr("tip_run"))
        Tooltip(self_test_button, self.tr("tip_self_test"))

        status_label = tk.Label(root, textvariable=self.status_var, anchor="w", foreground="#B0B0BC")
        status_label.pack(fill=tk.X, pady=(8, 2))
        self.ui["status_label"] = status_label
        progress = ttk.Progressbar(root, mode="determinate")
        progress.pack(fill=tk.X)
        self.ui["progress"] = progress

        notebook = ttk.Notebook(root)
        notebook.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        self.ui["notebook"] = notebook

        result_frame = ttk.Frame(notebook, padding=6)
        notebook.add(result_frame, text=self.tr("tab_result"))

        result_tools = ttk.Frame(result_frame)
        result_tools.pack(fill=tk.X)
        ttk.Label(result_tools, text=self.tr("result_files")).pack(side=tk.LEFT)
        open_report_button = ttk.Button(
            result_tools, text=self.tr("open_report"), command=self._open_report, state=tk.DISABLED
        )
        open_report_button.pack(side=tk.RIGHT)
        self.ui["open_report_button"] = open_report_button

        result_panes = ttk.PanedWindow(result_frame, orient=tk.VERTICAL)
        result_panes.pack(fill=tk.BOTH, expand=True, pady=(6, 0))

        tree_frame = ttk.Frame(result_panes)
        result_panes.add(tree_frame, weight=2)
        columns = ("path", "status", "format", "reason")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=8)
        for key, heading, width in (
            ("path", self.tr("col_path"), 420),
            ("status", self.tr("col_status"), 110),
            ("format", self.tr("col_format"), 80),
            ("reason", self.tr("col_reason"), 300),
        ):
            tree.heading(key, text=heading)
            tree.column(key, width=width, anchor=tk.W)
        tree_scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=tree_scroll.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        tree.bind("<<TreeviewSelect>>", lambda _event: self._on_result_select())
        tree.tag_configure("error", foreground="#EF5350")
        tree.tag_configure("fixed", foreground="#66BB6A")
        tree.tag_configure("preview", foreground="#7C5CFF")
        self.ui["result_tree"] = tree

        summary_frame = ttk.Frame(result_panes)
        result_panes.add(summary_frame, weight=1)
        result_text = tk.Text(summary_frame, wrap=tk.WORD, height=8)
        result_text.pack(fill=tk.BOTH, expand=True)
        self.ui["result_text"] = result_text

        preview_frame = ttk.Frame(notebook, padding=6)
        notebook.add(preview_frame, text=self.tr("tab_preview"))

        panes = ttk.PanedWindow(preview_frame, orient=tk.HORIZONTAL)
        panes.pack(fill=tk.BOTH, expand=True)

        before_pane = ttk.Frame(panes)
        after_pane = ttk.Frame(panes)
        panes.add(before_pane, weight=1)
        panes.add(after_pane, weight=1)

        ttk.Label(before_pane, text=self.tr("tab_before")).pack(anchor="w")
        before_text = tk.Text(before_pane, wrap=tk.NONE, height=10)
        before_text.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.ui["before_text"] = before_text

        ttk.Label(after_pane, text=self.tr("tab_after")).pack(anchor="w")
        after_text = tk.Text(after_pane, wrap=tk.NONE, height=10)
        after_text.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.ui["after_text"] = after_text

        ttk.Label(preview_frame, text=self.tr("tab_diff")).pack(anchor="w", pady=(6, 0))
        preview_text = tk.Text(preview_frame, wrap=tk.NONE, height=8)
        preview_text.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.ui["preview_text"] = preview_text

        log_frame = ttk.Frame(notebook, padding=6)
        notebook.add(log_frame, text=self.tr("tab_log"))
        log_tools = ttk.Frame(log_frame)
        log_tools.pack(fill=tk.X)
        ttk.Button(log_tools, text=self.tr("refresh_log"), command=self._refresh_log).pack(side=tk.LEFT)
        ttk.Button(log_tools, text=self.tr("open_log"), command=self._open_log).pack(side=tk.LEFT, padx=(8, 0))
        log_text = tk.Text(log_frame, wrap=tk.WORD, height=12)
        log_text.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.ui["log_text"] = log_text

        about_frame = ttk.Frame(notebook, padding=10)
        notebook.add(about_frame, text=self.tr("tab_about"))
        if self.logo_photo is not None:
            ttk.Label(about_frame, image=self.logo_photo).pack(pady=(10, 4))
        ttk.Label(
            about_frame,
            text=f"{self.tr('app_title')} v{VERSION}",
            font=("Segoe UI", 13, "bold"),
        ).pack(pady=(4, 6))
        ttk.Label(
            about_frame,
            text=self.tr("about_desc"),
            wraplength=600,
            justify=tk.CENTER,
        ).pack(pady=(0, 10))

        environment = (
            f"Python {platform.python_version()} · {platform.system()} "
            f"{platform.machine()} · {struct.calcsize('P') * 8}-bit"
        )
        ttk.Label(about_frame, text=f"{self.tr('about_environment')}: {environment}").pack()
        ttk.Label(about_frame, text=f"{self.tr('about_features')}: {self.tr('about_features_text')}").pack(pady=(4, 10))

        links = ttk.LabelFrame(about_frame, text=self.tr("about_links"), padding=8)
        links.pack(fill=tk.X, pady=(4, 10))
        ttk.Button(
            links, text=self.tr("about_project"),
            command=lambda: self._open_url("https://github.com/JujuMLQwQ/LyricFix"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            links, text=self.tr("about_changelog"),
            command=lambda: self._open_url("https://github.com/JujuMLQwQ/LyricFix/blob/main/CHANGELOG.md"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            links, text=self.tr("about_release"),
            command=lambda: self._open_url("https://github.com/JujuMLQwQ/LyricFix/releases"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            links, text=self.tr("about_license"),
            command=lambda: self._open_url("https://github.com/JujuMLQwQ/LyricFix/blob/main/LICENSE"),
        ).pack(side=tk.LEFT)

        changelog_frame = ttk.Frame(notebook, padding=6)
        notebook.add(changelog_frame, text=self.tr("tab_changelog"))
        changelog_text = tk.Text(changelog_frame, wrap=tk.WORD, height=12)
        changelog_text.pack(fill=tk.BOTH, expand=True)
        self.ui["changelog_text"] = changelog_text
        self._load_changelog()

        if self.last_summary is not None:
            self._populate_result_tree(self.last_summary)
        report_button = self.ui.get("open_report_button")
        if report_button is not None:
            report_button.configure(state=tk.NORMAL if self.report_path and self.report_path.exists() else tk.DISABLED)
        self._write_text("result_text", self.last_result_text)
        self._write_text("before_text", self.last_before_text)
        self._write_text("after_text", self.last_after_text)
        self._write_text("preview_text", self.last_preview_text)
        self._write_text("log_text", "\n".join(self.log_lines))
        self._set_status(self.status_key, self.status_suffix)

    def _on_language_change(self) -> None:
        selected = self.lang_var.get()
        lang = "en" if selected == LANGUAGES["en"] else "zh"
        if lang == self.current_lang:
            return
        if self.running:
            self.lang_var.set(LANGUAGES[self.current_lang])
            return
        self.current_lang = lang
        root = self.ui.get("root")
        if root is not None:
            root.destroy()
        self._build_ui()
        self._on_mode_change()

    def _show_about(self) -> None:
        notebook = self.ui.get("notebook")
        if notebook is None:
            return
        for index, tab in enumerate(notebook.tabs()):
            if notebook.tab(tab, "text") in {self.tr("tab_about"), "About", "关于"}:
                notebook.select(index)
                return

    def _on_mode_change(self) -> None:
        enabled = self.mode_var.get() == "copy"
        state = tk.NORMAL if enabled else tk.DISABLED
        entry = self.ui.get("output_entry")
        button = self.ui.get("output_button")
        if entry is not None:
            entry.configure(state=state)
        if button is not None:
            button.configure(state=state)

    def _pick_input(self) -> None:
        path = filedialog.askdirectory(initialdir=self.input_var.get() or ".")
        if path:
            self.input_var.set(path)

    def _pick_output(self) -> None:
        path = filedialog.askdirectory(initialdir=self.output_var.get() or ".")
        if path:
            self.output_var.set(path)

    def _pick_backup(self) -> None:
        path = filedialog.askdirectory(initialdir=self.backup_var.get() or ".")
        if path:
            self.backup_var.set(path)

    def _self_test(self) -> None:
        ok = self_check()
        messagebox.showinfo(
            self.tr("self_test_title"),
            self.tr("self_test_ok") if ok else self.tr("self_test_failed"),
        )
        self._set_status("self_test_ok" if ok else "self_test_failed")

    def _clear_output(self) -> None:
        self.last_result_text = ""
        self.last_preview_text = ""
        self.last_before_text = ""
        self.last_after_text = ""
        self.last_detail_text = ""
        self.preview_items.clear()
        self.report_path = None
        self.last_summary = None
        tree = self.ui.get("result_tree")
        if tree is not None:
            for row in tree.get_children():
                tree.delete(row)
        report_button = self.ui.get("open_report_button")
        if report_button is not None:
            report_button.configure(state=tk.DISABLED)
        self.log_lines.clear()
        for key in ("result_text", "before_text", "after_text", "preview_text", "log_text"):
            self._write_text(key, "")
        progress = self.ui.get("progress")
        if progress is not None:
            progress["value"] = 0
        self._set_status("status_ready")

    def _build_options(self, preview: bool) -> RunOptions:
        mode = "preview" if preview else self.mode_var.get()
        output = Path(self.output_var.get()) if mode == "copy" else None
        backup = Path(self.backup_var.get()) if self.backup_var.get().strip() else None
        return RunOptions(
            input_dir=Path(self.input_var.get()),
            mode=mode,
            output_dir=output,
            backup_dir=backup,
            extensions=tuple(ext.strip().lower() for ext in DEFAULT_EXTS),
            precision=int(self.precision_var.get()),
            encoding=self.encoding_var.get(),
            line_ending=self.line_ending_var.get(),
            drop_credits=self.drop_credits_var.get(),
            keep_source_meta=self.keep_source_var.get(),
            overwrite_output=self.overwrite_var.get(),
            report_path=Path.cwd() / "lyricfix_report.json",
        )

    def _start(self, preview: bool) -> None:
        if self.running:
            return
        try:
            options = self._build_options(preview)
            validate_options(options)
            if options.mode == "inplace" and not messagebox.askyesno(
                self.tr("run_button"), self.tr("confirm_inplace")
            ):
                return
            if options.mode == "copy" and not messagebox.askyesno(
                self.tr("run_button"), self.tr("confirm_copy")
            ):
                return
        except (ValueError, OSError) as exc:
            messagebox.showerror(self.tr("param_error_title"), str(exc))
            return

        configure_logging(self.log_path, "INFO", console=False, log_queue=self.queue)
        self.log_lines.clear()
        self._write_text("log_text", "")

        self.running = True
        for key in ("preview_button", "run_button"):
            widget = self.ui.get(key)
            if widget is not None:
                widget.configure(state=tk.DISABLED)
        progress = self.ui.get("progress")
        if progress is not None:
            progress["value"] = 0
        self._set_status("status_processing")

        self.worker = threading.Thread(target=self._worker, args=(options,), daemon=True)
        self.worker.start()

    def _worker(self, options: RunOptions) -> None:
        def report_progress(index: int, total: int, path: Path, status: str) -> None:
            self.queue.put(("progress", index, total, str(path), status))

        try:
            summary = process_directory(options, progress=report_progress)
            self.queue.put(("done", summary))
        except Exception as exc:  # noqa: BLE001 - GUI 线程需回传错误
            self.queue.put(("error", repr(exc)))

    def _poll_queue(self) -> None:
        while True:
            try:
                event = self.queue.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "progress":
                _, index, total, path, status = event
                progress = self.ui.get("progress")
                if progress is not None:
                    progress["maximum"] = max(total, 1)
                    progress["value"] = index
                self._set_status("status_processing", f"{index}/{total} · {status} · {path}")
            elif kind == "log":
                self._append_log(event[1])
            elif kind == "done":
                self._on_done(event[1])
            elif kind == "error":
                self._on_error(event[1])
        self.after(120, self._poll_queue)

    def _write_text(self, key: str, value: str) -> None:
        widget = self.ui.get(key)
        if widget is None:
            return
        widget.configure(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, value)
        widget.configure(state=tk.DISABLED)

    def _append_log(self, message: str) -> None:
        self.log_lines.append(message)
        if len(self.log_lines) > 3000:
            del self.log_lines[:-3000]
        widget = self.ui.get("log_text")
        if widget is None:
            return
        widget.configure(state=tk.NORMAL)
        widget.insert(tk.END, message + "\n")
        widget.see(tk.END)
        widget.configure(state=tk.DISABLED)

    def _refresh_log(self) -> None:
        try:
            lines = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        self.log_lines = lines[-3000:]
        self._write_text("log_text", "\n".join(self.log_lines))

    def _open_log(self) -> None:
        if not self.log_path.exists():
            self.log_path.touch()
        if os.name == "nt":
            os.startfile(str(self.log_path))  # type: ignore[attr-defined]
        else:
            webbrowser.open(str(self.log_path))

    def _open_report(self) -> None:
        if self.report_path is None or not self.report_path.exists():
            return
        if os.name == "nt":
            os.startfile(str(self.report_path))  # type: ignore[attr-defined]
        else:
            webbrowser.open(str(self.report_path))

    @staticmethod
    def _open_url(url: str) -> None:
        webbrowser.open(url)

    def _load_changelog(self) -> None:
        name = "changelog.zh.txt" if self.current_lang == "zh" else "changelog.en.txt"
        path = resource_path(name)
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            content = self.tr("no_changelog")
        self._write_text("changelog_text", content)

    def _on_result_select(self) -> None:
        tree = self.ui.get("result_tree")
        if tree is None:
            return
        selected = tree.selection()
        if not selected:
            return
        item = self.preview_items.get(selected[0])
        if item is None:
            return
        original = getattr(item, "original", "")
        converted = getattr(item, "converted", "")
        preview = getattr(item, "preview", "")
        path = getattr(item, "path", "")
        no_preview = self.tr("no_preview")
        self.last_before_text = original
        self.last_after_text = converted
        self.last_preview_text = preview or no_preview
        self._write_text("before_text", self.last_before_text)
        self._write_text("after_text", self.last_after_text)
        self._write_text("preview_text", self.last_preview_text)
        self._set_status(self.status_key, path)

    def _populate_result_tree(self, summary: RunSummary) -> None:
        tree = self.ui.get("result_tree")
        if tree is None:
            return
        for row in tree.get_children():
            tree.delete(row)
        self.preview_items.clear()
        for item in summary.results:
            tags = ()
            if item.status == "error":
                tags = ("error",)
            elif item.status in {"fixed_inplace", "fixed_copy"}:
                tags = ("fixed",)
            elif item.status == "preview":
                tags = ("preview",)
            iid = tree.insert(
                "", tk.END,
                values=(item.path, item.status, item.format, item.reason),
                tags=tags,
            )
            self.preview_items[iid] = item

    def _on_done(self, summary: RunSummary) -> None:
        self.running = False
        for key in ("preview_button", "run_button"):
            widget = self.ui.get(key)
            if widget is not None:
                widget.configure(state=tk.NORMAL)

        self.last_result_text = summary.render_text(self.current_lang)
        self._write_text("result_text", self.last_result_text)

        preview_items = [item for item in summary.results if item.status == "preview"]
        before_blocks = [
            f"===== {item.path} =====\n{item.original}"
            for item in preview_items
        ]
        after_blocks = [
            f"===== {item.path} =====\n{item.converted}"
            for item in preview_items
        ]
        diffs = [
            f"===== {item.path} [{item.format}] =====\n{item.preview}"
            for item in preview_items
        ]
        no_preview = self.tr("no_preview")
        self.last_before_text = "\n\n".join(before_blocks) if before_blocks else no_preview
        self.last_after_text = "\n\n".join(after_blocks) if after_blocks else no_preview
        self.last_preview_text = "\n\n".join(diffs) if diffs else no_preview
        self._write_text("before_text", self.last_before_text)
        self._write_text("after_text", self.last_after_text)
        self._write_text("preview_text", self.last_preview_text)

        not_used = self.tr("not_used")
        details = [
            f"{self.tr('report')}: {summary.report_path}",
            f"{self.tr('mode')}: {summary.mode}",
            f"{self.tr('backup')}: {summary.backup_dir or not_used}",
            f"{self.tr('output')}: {summary.output_dir or not_used}",
        ]
        details.extend(
            f"{item.path} · {item.status}" + (f" · {item.reason}" if item.reason else "")
            for item in summary.results
        )
        self.last_detail_text = "\n".join(details)

        self.last_summary = summary
        self._populate_result_tree(summary)

        if summary.report_path:
            self.report_path = Path(summary.report_path)
        report_button = self.ui.get("open_report_button")
        if report_button is not None:
            report_button.configure(state=tk.NORMAL if self.report_path and self.report_path.exists() else tk.DISABLED)
        self._set_status("status_done")

    def _on_error(self, message: str) -> None:
        self.running = False
        for key in ("preview_button", "run_button"):
            widget = self.ui.get(key)
            if widget is not None:
                widget.configure(state=tk.NORMAL)
        self._set_status("status_failed", message)
        messagebox.showerror(self.tr("run_failed_title"), message)


def main(argv: Optional[Sequence[str]] = None) -> int:
    if tk is None:
        print("图形界面不可用：当前 Python 未包含 Tkinter")
        return 2
    LyricFixApp().mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
