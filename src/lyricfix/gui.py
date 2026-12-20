"""Tkinter 图形界面入口：一体式无边框窗口、自绘标题栏、双语、日志与更新日志。"""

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

THEMES = {
    "dark": {
        "bg": "#12141C",
        "header": "#1A1D28",
        "surface": "#202432",
        "surface2": "#2A2F42",
        "border": "#3D4560",
        "text": "#F0F0F6",
        "muted": "#A8AEC2",
        "accent": "#8B6CFF",
        "accent_hover": "#9B82FF",
        "success": "#66BB6A",
        "error": "#EF5350",
        "warning": "#F5A524",
        "tab_active": "#8B6CFF",
        "close_hover": "#E05555",
    },
    "light": {
        "bg": "#F6F8FC",
        "header": "#FFFFFF",
        "surface": "#FFFFFF",
        "surface2": "#EDF1F8",
        "border": "#D8DEEC",
        "text": "#1E2130",
        "muted": "#5F6578",
        "accent": "#6D4AFF",
        "accent_hover": "#805FFF",
        "success": "#2E7D32",
        "error": "#C62828",
        "warning": "#A16207",
        "tab_active": "#6D4AFF",
        "close_hover": "#C62828",
    },
}

WIN_W, WIN_H = 1180, 820
MIN_W, MIN_H = 1020, 680
TITLE_H = 52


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
    """轻量悬浮提示。"""

    def __init__(self, widget: object, text: str, colors: Optional[Dict[str, str]] = None) -> None:
        if tk is None:
            return
        self.widget = widget
        self.text = text
        self.colors = colors or {"surface2": "#2A2F42", "text": "#F0F0F6"}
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
            background=self.colors.get("surface2", "#2A2F42"),
            foreground=self.colors.get("text", "#F0F0F6"),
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


class FlatNotebook(ttk.Frame if ttk is not None else object):
    """自绘页签容器，接口兼容 ttk.Notebook 的 add / tabs / tab / select / index。"""

    def __init__(self, master: object, app: "LyricFixApp", **kwargs: object) -> None:
        super().__init__(master, **kwargs)  # type: ignore[arg-type]
        self._app = app
        self._pages: list = []
        self._texts: Dict[object, str] = {}
        self._buttons: Dict[object, object] = {}
        self._current: object = None

        self._bar = ttk.Frame(self, style="TabBar.TFrame")
        self._bar.pack(fill=tk.X, side=tk.TOP)
        self._body = ttk.Frame(self, style="Root.TFrame")
        self._body.pack(fill=tk.BOTH, expand=True)
        self._accent_line = tk.Frame(self._bar, height=2, bd=0)

    def add(self, page: object, text: str = "") -> object:  # type: ignore[override]
        self._pages.append(page)
        self._texts[page] = text
        btn = tk.Label(
            self._bar,
            text=text,
            font=("Segoe UI", 11),
            bd=0,
            padx=18,
            pady=11,
            cursor="hand2",
        )
        btn.bind("<Button-1>", lambda _event, p=page: self.select(p))
        btn.bind("<Enter>", lambda _event, p=page: self._hover(p, True))
        btn.bind("<Leave>", lambda _event, p=page: self._hover(p, False))
        btn.pack(side=tk.LEFT)
        self._buttons[page] = btn
        if self._current is None:
            self.select(page)
        self._refresh()
        return page

    def tabs(self) -> list:  # type: ignore[override]
        return list(self._pages)

    def tab(self, tab: object, option: Optional[str] = None) -> str:  # type: ignore[override]
        if isinstance(tab, int) and 0 <= tab < len(self._pages):
            tab = self._pages[tab]
        if option == "text":
            return self._texts.get(tab, "")
        return ""

    def index(self, tab: object) -> int:  # type: ignore[override]
        try:
            return self._pages.index(tab)
        except ValueError:
            return -1

    def select(self, tab: object = None) -> object:  # type: ignore[override]
        if tab is None:
            return self._current
        if isinstance(tab, int):
            tab = self._pages[tab]
        if tab not in self._pages:
            return self._current
        for page in self._pages:
            page.pack_forget()
        tab.pack(fill=tk.BOTH, expand=True, in_=self._body)
        self._current = tab
        self._refresh()
        return tab

    def _hover(self, page: object, enter: bool) -> None:
        if page == self._current:
            return
        btn = self._buttons.get(page)
        if btn is None:
            return
        c = self._app.colors
        btn.configure(bg=c["surface2"] if enter else c["header"], fg=c["text"] if enter else c["muted"])

    def _refresh(self) -> None:
        c = self._app.colors
        for page, btn in self._buttons.items():
            active = page == self._current
            btn.configure(
                bg=c["header"] if active else c["header"],
                fg=c["tab_active"] if active else c["muted"],
                font=("Segoe UI", 11, "bold" if active else "normal"),
            )
        if self._current is not None:
            btn = self._buttons.get(self._current)
            if btn is not None:
                self._accent_line.place_forget()
                self._accent_line.place(in_=btn, relx=0, rely=1.0, relwidth=1.0, height=2)


class LyricFixApp(tk.Tk if tk is not None else object):
    def __init__(self) -> None:
        if tk is None:
            raise RuntimeError("Tkinter 不可用")
        super().__init__()
        self.title(f"{APP_NAME} v{VERSION}")
        self.overrideredirect(True)
        self.resizable(False, False)

        self.queue: queue.Queue = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.running = False
        self.current_lang = "zh"
        self.theme = "dark"
        self.style = ttk.Style(self)
        self.log_path = Path.cwd() / "lyricfix.log"
        self.log_lines: list[str] = []
        self.last_result_text = ""
        self.last_preview_text = ""
        self.last_before_text = ""
        self.last_after_text = ""
        self.last_detail_text = ""
        self._changelog_cache = ""
        self.preview_items: Dict[str, object] = {}
        self.report_path: Optional[Path] = None
        self.last_summary: Optional[RunSummary] = None
        self.status_key = "status_ready"
        self.status_suffix = ""
        self._drag_x = 0
        self._drag_y = 0
        self._resize_w = 0
        self._resize_h = 0
        self._resize_x = 0
        self._resize_y = 0
        self._maximized = False
        self._normal_geometry = ""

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

        icon_path = resource_path("app.ico")
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:  # noqa: BLE001
                pass

        self.ui: Dict[str, object] = {}
        self._build_ui()
        self._on_mode_change()
        self._center_window()
        self.bind_all("<Control-p>", lambda _event: self._start(True))
        self.bind_all("<Control-Return>", lambda _event: self._start(False))
        self.bind_all("<F1>", lambda _event: self._show_about())
        self.after(120, self._poll_queue)

    @property
    def colors(self) -> Dict[str, str]:
        return THEMES[self.theme]

    def tr(self, key: str) -> str:
        return tr(key, self.current_lang)

    def _center_window(self) -> None:
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = max(0, (sw - WIN_W) // 2)
        y = max(0, (sh - WIN_H) // 2)
        self.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")

    def _status_text(self) -> str:
        base = self.tr(self.status_key)
        return f"{base} · {self.status_suffix}" if self.status_suffix else base

    def _set_status(self, key: str, suffix: str = "") -> None:
        self.status_key = key
        self.status_suffix = suffix
        self.status_var.set(self._status_text())
        colors = self.colors
        mapping = {
            "status_processing": colors["accent"],
            "status_done": colors["success"],
            "status_failed": colors["error"],
            "self_test_ok": colors["success"],
            "self_test_failed": colors["error"],
        }
        label = self.ui.get("status_label")
        if label is not None:
            label.configure(foreground=mapping.get(key, colors["muted"]))

    def _apply_theme(self) -> None:
        c = self.colors
        self.configure(bg=c["border"])
        self.style.theme_use("clam")
        self.style.configure(".", font=("Segoe UI", 11), background=c["bg"], foreground=c["text"])
        self.style.configure("Root.TFrame", background=c["bg"])
        self.style.configure("Header.TFrame", background=c["header"])
        self.style.configure("TabBar.TFrame", background=c["header"])
        self.style.configure("Card.TLabelframe", background=c["surface"], foreground=c["text"], bordercolor=c["border"])
        self.style.configure("Card.TLabelframe.Label", background=c["surface"], foreground=c["text"])
        self.style.configure("TFrame", background=c["bg"])
        self.style.configure("TLabel", background=c["bg"], foreground=c["text"])
        self.style.configure("Header.TLabel", background=c["header"], foreground=c["text"])
        self.style.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"])
        self.style.configure("HeaderMuted.TLabel", background=c["header"], foreground=c["muted"])
        self.style.configure("TEntry", fieldbackground=c["surface2"], foreground=c["text"], bordercolor=c["border"], insertcolor=c["text"], padding=6)
        self.style.configure("TCombobox", fieldbackground=c["surface2"], foreground=c["text"], bordercolor=c["border"], padding=5)
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", c["surface2"]), ("disabled", c["surface2"])],
            foreground=[("readonly", c["text"]), ("disabled", c["muted"])],
        )
        self.option_add("*TCombobox*Listbox.background", c["surface2"])
        self.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        self.style.configure("TRadiobutton", background=c["bg"], foreground=c["text"])
        self.style.configure("TCheckbutton", background=c["bg"], foreground=c["text"])
        self.style.configure("TButton", background=c["surface2"], foreground=c["text"], bordercolor=c["border"], padding=(10, 6))
        self.style.map(
            "TButton",
            background=[("active", c["border"]), ("!disabled", c["surface2"])],
            foreground=[("disabled", c["muted"]), ("!disabled", c["text"])],
        )
        self.style.configure("Accent.TButton", background=c["accent"], foreground="#FFFFFF", bordercolor=c["accent"], padding=(12, 7))
        self.style.map("Accent.TButton", background=[("active", c["accent_hover"])])
        self.style.configure("Treeview", background=c["surface2"], fieldbackground=c["surface2"], foreground=c["text"], bordercolor=c["border"], rowheight=28)
        self.style.configure("Treeview.Heading", background=c["surface"], foreground=c["text"], bordercolor=c["border"], padding=(8, 6))
        self.style.map("Treeview", background=[("selected", c["accent"])], foreground=[("selected", "#FFFFFF")])
        self.style.configure("TProgressbar", background=c["accent"], troughcolor=c["surface2"], bordercolor=c["border"])

    def _rebuild_ui(self) -> None:
        root = self.ui.get("root")
        if root is not None:
            root.destroy()
        self._build_ui()
        self._on_mode_change()

    # ---------- 无边框窗口：拖动 / 缩放 / 最大化 / 关闭 ----------
    def _title_press(self, event: object) -> None:
        self._drag_x = event.x_root - self.winfo_x()  # type: ignore[attr-defined]
        self._drag_y = event.y_root - self.winfo_y()  # type: ignore[attr-defined]

    def _title_drag(self, event: object) -> None:
        if self._maximized:
            return
        x = event.x_root - self._drag_x  # type: ignore[attr-defined]
        y = event.y_root - self._drag_y  # type: ignore[attr-defined]
        self.geometry(f"+{x}+{y}")

    def _toggle_maximize(self) -> None:
        if self._maximized:
            self._maximized = False
            self.geometry(self._normal_geometry)
        else:
            self._normal_geometry = self.geometry()
            self._maximized = True
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry(f"{sw}x{sh - 48}+0+0")

    def _resize_press(self, event: object) -> None:
        self._resize_w = self.winfo_width()
        self._resize_h = self.winfo_height()
        self._resize_x = event.x_root  # type: ignore[attr-defined]
        self._resize_y = event.y_root  # type: ignore[attr-defined]

    def _resize_drag(self, event: object) -> None:
        if self._maximized:
            return
        w = max(MIN_W, self._resize_w + event.x_root - self._resize_x)  # type: ignore[attr-defined]
        h = max(MIN_H, self._resize_h + event.y_root - self._resize_y)  # type: ignore[attr-defined]
        self.geometry(f"{int(w)}x{int(h)}")

    def _make_title_button(self, parent: object, text: str, command: object, hover_key: str = "border") -> object:
        c = self.colors
        btn = tk.Label(
            parent,
            text=text,
            font=("Segoe UI", 14),
            bg=c["header"],
            fg=c["muted"],
            width=3,
            bd=0,
            cursor="hand2",
        )
        btn.bind("<Button-1>", lambda _event: command())  # type: ignore[operator]
        btn.bind("<Enter>", lambda _event: btn.configure(bg=c[hover_key], fg="#FFFFFF"))
        btn.bind("<Leave>", lambda _event: btn.configure(bg=c["header"], fg=c["muted"]))
        btn.pack(side=tk.RIGHT, fill=tk.Y)
        return btn

    def _build_titlebar(self, root: object) -> None:
        c = self.colors
        bar = tk.Frame(root, bg=c["header"], height=TITLE_H, bd=0)
        bar.pack(fill=tk.X, side=tk.TOP)
        bar.pack_propagate(False)

        for widget in (bar,):
            widget.bind("<ButtonPress-1>", self._title_press)
            widget.bind("<B1-Motion>", self._title_drag)
        bar.bind("<Double-Button-1>", lambda _event: self._toggle_maximize())

        logo_path = resource_path("logo.png")
        self.logo_photo = None
        if logo_path.exists():
            try:
                self.logo_photo = tk.PhotoImage(file=str(logo_path)).subsample(12, 12)
            except Exception:  # noqa: BLE001
                self.logo_photo = None

        left = tk.Frame(bar, bg=c["header"], bd=0)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(14, 0))
        if self.logo_photo is not None:
            logo_label = tk.Label(left, image=self.logo_photo, bg=c["header"], bd=0)
            logo_label.pack(side=tk.LEFT, pady=(5, 5))
            logo_label.bind("<ButtonPress-1>", self._title_press)
            logo_label.bind("<B1-Motion>", self._title_drag)
            logo_label.bind("<Double-Button-1>", lambda _event: self._toggle_maximize())

        texts = tk.Frame(bar, bg=c["header"], bd=0)
        texts.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
        title_label = tk.Label(
            texts, text=f"{self.tr('app_title')}  v{VERSION}",
            font=("Segoe UI", 12, "bold"), bg=c["header"], fg=c["text"], anchor="w",
        )
        title_label.pack(anchor="w", pady=(8, 0))
        sub_label = tk.Label(
            texts, text=self.tr("app_subtitle"),
            font=("Segoe UI", 9), bg=c["header"], fg=c["muted"], anchor="w",
        )
        sub_label.pack(anchor="w")
        for widget in (texts, title_label, sub_label):
            widget.bind("<ButtonPress-1>", self._title_press)
            widget.bind("<B1-Motion>", self._title_drag)
            widget.bind("<Double-Button-1>", lambda _event: self._toggle_maximize())

        right = tk.Frame(bar, bg=c["header"], bd=0)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 8))

        theme_text = self.tr("theme_light") if self.theme == "dark" else self.tr("theme_dark")
        theme_btn = tk.Label(
            right, text=theme_text, font=("Segoe UI", 10), bg=c["header"], fg=c["muted"],
            padx=10, bd=0, cursor="hand2",
        )
        theme_btn.bind("<Button-1>", lambda _event: self._toggle_theme())
        theme_btn.bind("<Enter>", lambda _event: theme_btn.configure(fg=c["accent"]))
        theme_btn.bind("<Leave>", lambda _event: theme_btn.configure(fg=c["muted"]))
        theme_btn.pack(side=tk.LEFT, padx=(0, 6))

        lang_combo = ttk.Combobox(
            right, textvariable=self.lang_var,
            values=[LANGUAGES["zh"], LANGUAGES["en"]], state="readonly", width=10,
        )
        lang_combo.set(LANGUAGES[self.current_lang])
        lang_combo.pack(side=tk.LEFT, padx=(0, 6))
        lang_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_language_change())
        self.ui["lang_combo"] = lang_combo

        self._make_title_button(right, "─", self.iconify)
        self._make_title_button(right, "▢", self._toggle_maximize)
        self._make_title_button(right, "✕", self.destroy, hover_key="close_hover")

    def _build_ui(self) -> None:
        self._apply_theme()
        c = self.colors
        self.ui.clear()

        root = tk.Frame(self, bg=c["bg"], bd=0)
        root.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        self.ui["root"] = root

        self._build_titlebar(root)

        main = ttk.Frame(root, style="Root.TFrame")
        main.pack(fill=tk.BOTH, expand=True)

        notebook = FlatNotebook(main, self)
        notebook.pack(fill=tk.BOTH, expand=True, padx=(12, 12), pady=(8, 4))
        self.ui["notebook"] = notebook

        self._build_settings_tab(notebook)
        self._build_preview_tab(notebook)
        self._build_results_tab(notebook)
        self._build_log_tab(notebook)
        self._build_about_tab(notebook)
        self._build_changelog_tab(notebook)

        footer = tk.Frame(root, bg=c["header"], bd=0, height=44)
        footer.pack(fill=tk.X, side=tk.BOTTOM)
        footer.pack_propagate(False)
        status_label = tk.Label(
            footer, textvariable=self.status_var, anchor="w",
            bg=c["header"], fg=c["muted"], font=("Segoe UI", 9), padx=16,
        )
        status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.ui["status_label"] = status_label

        progress = ttk.Progressbar(footer, mode="determinate")
        progress.pack(side=tk.LEFT, fill=tk.Y, padx=(8, 16), pady=10)
        progress.configure(length=180)
        self.ui["progress"] = progress

        grip = tk.Label(footer, text="◢", bg=c["header"], fg=c["muted"], cursor="sizing", font=("Segoe UI", 10))
        grip.pack(side=tk.RIGHT, padx=(4, 8))
        grip.bind("<ButtonPress-1>", self._resize_press)
        grip.bind("<B1-Motion>", self._resize_drag)

        self._restore_state()

    def _restore_state(self) -> None:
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
        self._write_text("changelog_text", self._changelog_cache)
        self._set_status(self.status_key, self.status_suffix)

    def _build_settings_tab(self, notebook: FlatNotebook) -> None:
        frame = ttk.Frame(notebook, padding=14)
        notebook.add(frame, text=self.tr("tab_settings"))
        frame.columnconfigure(0, weight=3)
        frame.columnconfigure(1, weight=2)
        frame.rowconfigure(0, weight=1)

        paths = ttk.LabelFrame(frame, text=self.tr("paths_title"), style="Card.TLabelframe", padding=14)
        paths.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        for row in range(5):
            paths.rowconfigure(row, weight=0)
        paths.columnconfigure(1, weight=1)

        ttk.Label(paths, text=self.tr("input_dir")).grid(row=0, column=0, sticky="w")
        ttk.Entry(paths, textvariable=self.input_var).grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(paths, text=self.tr("browse"), command=self._pick_input).grid(row=0, column=2)

        modes = ttk.Frame(paths)
        modes.grid(row=1, column=0, columnspan=3, sticky="w", pady=(12, 4))
        for text, value in (
            (self.tr("preview"), "preview"),
            (self.tr("inplace"), "inplace"),
            (self.tr("copy"), "copy"),
        ):
            ttk.Radiobutton(modes, text=text, value=value, variable=self.mode_var, command=self._on_mode_change).pack(
                side=tk.LEFT, padx=(0, 18)
            )

        ttk.Label(paths, text=self.tr("output_dir")).grid(row=2, column=0, sticky="w")
        output_entry = ttk.Entry(paths, textvariable=self.output_var)
        output_entry.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        self.ui["output_entry"] = output_entry
        output_button = ttk.Button(paths, text=self.tr("browse"), command=self._pick_output)
        output_button.grid(row=2, column=2)
        self.ui["output_button"] = output_button

        ttk.Label(paths, text=self.tr("backup_dir")).grid(row=3, column=0, sticky="w")
        ttk.Entry(paths, textvariable=self.backup_var).grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(paths, text=self.tr("browse"), command=self._pick_backup).grid(row=3, column=2)

        ttk.Label(paths, text=self.tr("about_desc"), style="Muted.TLabel", wraplength=520, justify=tk.LEFT).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(14, 0)
        )

        options = ttk.LabelFrame(frame, text=self.tr("options_title"), style="Card.TLabelframe", padding=14)
        options.grid(row=0, column=1, sticky="nsew")
        ttk.Label(options, text=self.tr("precision")).grid(row=0, column=0, sticky="w")
        ttk.Combobox(options, textvariable=self.precision_var, values=("2", "3"), state="readonly", width=6).grid(
            row=0, column=1, sticky="w", padx=(8, 16)
        )
        ttk.Label(options, text=self.tr("encoding")).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(
            options, textvariable=self.encoding_var,
            values=("utf-8", "utf-8-sig", "gb18030"), state="readonly", width=13,
        ).grid(row=1, column=1, sticky="w", padx=(8, 16), pady=(8, 0))
        ttk.Label(options, text=self.tr("line_ending")).grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(
            options, textvariable=self.line_ending_var,
            values=("lf", "crlf"), state="readonly", width=8,
        ).grid(row=2, column=1, sticky="w", padx=(8, 16), pady=(8, 0))
        ttk.Checkbutton(options, text=self.tr("drop_credits"), variable=self.drop_credits_var).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(14, 0)
        )
        ttk.Checkbutton(options, text=self.tr("keep_source_meta"), variable=self.keep_source_var).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )
        ttk.Checkbutton(options, text=self.tr("overwrite_output"), variable=self.overwrite_var).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )

        actions = ttk.Frame(frame)
        actions.grid(row=1, column=0, columnspan=2, sticky="w", pady=(14, 0))
        preview_button = ttk.Button(actions, text=self.tr("preview_button"), command=lambda: self._start(True), style="Accent.TButton")
        preview_button.pack(side=tk.LEFT)
        self.ui["preview_button"] = preview_button
        run_button = ttk.Button(actions, text=self.tr("run_button"), command=lambda: self._start(False))
        run_button.pack(side=tk.LEFT, padx=(8, 0))
        self.ui["run_button"] = run_button
        self_test_button = ttk.Button(actions, text=self.tr("self_test"), command=self._self_test)
        self_test_button.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(actions, text=self.tr("clear_output"), command=self._clear_output).pack(side=tk.LEFT, padx=(8, 0))
        Tooltip(preview_button, self.tr("tip_preview"), self.colors)
        Tooltip(run_button, self.tr("tip_run"), self.colors)
        Tooltip(self_test_button, self.tr("tip_self_test"), self.colors)

    def _build_preview_tab(self, notebook: FlatNotebook) -> None:
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text=self.tr("tab_preview"))
        panes = ttk.PanedWindow(frame, orient=tk.HORIZONTAL)
        panes.pack(fill=tk.BOTH, expand=True)

        before_pane = ttk.Frame(panes, padding=8)
        after_pane = ttk.Frame(panes, padding=8)
        panes.add(before_pane, weight=1)
        panes.add(after_pane, weight=1)

        ttk.Label(before_pane, text=self.tr("tab_before"), font=("Segoe UI", 11, "bold")).pack(anchor="w")
        before_text = tk.Text(
            before_pane, wrap=tk.NONE, height=10, bg=self.colors["surface2"], fg=self.colors["text"],
            insertbackground=self.colors["text"], relief=tk.FLAT, borderwidth=1,
        )
        before_text.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.ui["before_text"] = before_text

        ttk.Label(after_pane, text=self.tr("tab_after"), font=("Segoe UI", 11, "bold")).pack(anchor="w")
        after_text = tk.Text(
            after_pane, wrap=tk.NONE, height=10, bg=self.colors["surface2"], fg=self.colors["text"],
            insertbackground=self.colors["text"], relief=tk.FLAT, borderwidth=1,
        )
        after_text.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.ui["after_text"] = after_text

        ttk.Label(frame, text=self.tr("tab_diff"), font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10, 0))
        diff_text = tk.Text(
            frame, wrap=tk.NONE, height=7, bg=self.colors["surface2"], fg=self.colors["text"],
            insertbackground=self.colors["text"], relief=tk.FLAT, borderwidth=1,
        )
        diff_text.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.ui["preview_text"] = diff_text

    def _build_results_tab(self, notebook: FlatNotebook) -> None:
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text=self.tr("tab_result"))
        tools = ttk.Frame(frame)
        tools.pack(fill=tk.X)
        ttk.Label(tools, text=self.tr("result_files"), font=("Segoe UI", 11, "bold")).pack(side=tk.LEFT)
        open_report_button = ttk.Button(tools, text=self.tr("open_report"), command=self._open_report, state=tk.DISABLED)
        open_report_button.pack(side=tk.RIGHT)
        self.ui["open_report_button"] = open_report_button

        panes = ttk.PanedWindow(frame, orient=tk.VERTICAL)
        panes.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        tree_frame = ttk.Frame(panes)
        panes.add(tree_frame, weight=2)
        columns = ("path", "status", "format", "reason")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=8)
        for key, heading, width in (
            ("path", self.tr("col_path"), 420),
            ("status", self.tr("col_status"), 120),
            ("format", self.tr("col_format"), 80),
            ("reason", self.tr("col_reason"), 280),
        ):
            tree.heading(key, text=heading)
            tree.column(key, width=width, anchor=tk.W)
        scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        tree.bind("<<TreeviewSelect>>", lambda _event: self._on_result_select())
        tree.tag_configure("error", foreground=self.colors["error"])
        tree.tag_configure("fixed", foreground=self.colors["success"])
        tree.tag_configure("preview", foreground=self.colors["accent"])
        self.ui["result_tree"] = tree

        summary_frame = ttk.Frame(panes)
        panes.add(summary_frame, weight=1)
        result_text = tk.Text(
            summary_frame, wrap=tk.WORD, height=8, bg=self.colors["surface2"], fg=self.colors["text"],
            insertbackground=self.colors["text"], relief=tk.FLAT, borderwidth=1,
        )
        result_text.pack(fill=tk.BOTH, expand=True)
        self.ui["result_text"] = result_text

    def _build_log_tab(self, notebook: FlatNotebook) -> None:
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text=self.tr("tab_log"))
        tools = ttk.Frame(frame)
        tools.pack(fill=tk.X)
        ttk.Button(tools, text=self.tr("refresh_log"), command=self._refresh_log).pack(side=tk.LEFT)
        ttk.Button(tools, text=self.tr("open_log"), command=self._open_log).pack(side=tk.LEFT, padx=(8, 0))
        log_text = tk.Text(
            frame, wrap=tk.WORD, height=12, bg=self.colors["surface2"], fg=self.colors["text"],
            insertbackground=self.colors["text"], relief=tk.FLAT, borderwidth=1,
        )
        log_text.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self.ui["log_text"] = log_text

    def _build_about_tab(self, notebook: FlatNotebook) -> None:
        frame = ttk.Frame(notebook, padding=14)
        notebook.add(frame, text=self.tr("tab_about"))
        if self.logo_photo is not None:
            ttk.Label(frame, image=self.logo_photo).pack(pady=(8, 6))
        ttk.Label(
            frame, text=f"{self.tr('app_title')} v{VERSION}",
            font=("Segoe UI", 14, "bold"),
        ).pack()
        ttk.Label(frame, text=self.tr("app_subtitle"), style="Muted.TLabel").pack(pady=(4, 8))
        ttk.Label(frame, text=self.tr("about_desc"), wraplength=680, justify=tk.CENTER).pack(pady=(0, 12))
        environment = (
            f"Python {platform.python_version()} · {platform.system()} "
            f"{platform.machine()} · {struct.calcsize('P') * 8}-bit"
        )
        ttk.Label(frame, text=f"{self.tr('about_environment')}: {environment}").pack()
        ttk.Label(frame, text=f"{self.tr('about_features')}: {self.tr('about_features_text')}").pack(pady=(4, 12))
        links = ttk.LabelFrame(frame, text=self.tr("about_links"), style="Card.TLabelframe", padding=10)
        links.pack(fill=tk.X)
        for text, url in (
            (self.tr("about_project"), "https://github.com/JujuMLQwQ/LyricFix"),
            (self.tr("about_changelog"), "https://github.com/JujuMLQwQ/LyricFix/blob/main/CHANGELOG.md"),
            (self.tr("about_release"), "https://github.com/JujuMLQwQ/LyricFix/releases"),
            (self.tr("about_license"), "https://github.com/JujuMLQwQ/LyricFix/blob/main/LICENSE"),
        ):
            ttk.Button(links, text=text, command=lambda u=url: self._open_url(u)).pack(side=tk.LEFT, padx=(0, 8))

    def _build_changelog_tab(self, notebook: FlatNotebook) -> None:
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text=self.tr("tab_changelog"))
        changelog_text = tk.Text(
            frame, wrap=tk.WORD, height=12, bg=self.colors["surface2"], fg=self.colors["text"],
            insertbackground=self.colors["text"], relief=tk.FLAT, borderwidth=1,
        )
        changelog_text.pack(fill=tk.BOTH, expand=True)
        self.ui["changelog_text"] = changelog_text
        self._load_changelog()

    def _on_language_change(self) -> None:
        selected = self.lang_var.get()
        lang = "en" if selected == LANGUAGES["en"] else "zh"
        if lang == self.current_lang:
            return
        if self.running:
            self.lang_var.set(LANGUAGES[self.current_lang])
            return
        self.current_lang = lang
        self._rebuild_ui()

    def _toggle_theme(self) -> None:
        if self.running:
            return
        self.theme = "light" if self.theme == "dark" else "dark"
        self._rebuild_ui()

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
        except Exception as exc:  # noqa: BLE001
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
        self._changelog_cache = content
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
        before_blocks = [f"===== {item.path} =====\n{item.original}" for item in preview_items]
        after_blocks = [f"===== {item.path} =====\n{item.converted}" for item in preview_items]
        diffs = [f"===== {item.path} [{item.format}] =====\n{item.preview}" for item in preview_items]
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
