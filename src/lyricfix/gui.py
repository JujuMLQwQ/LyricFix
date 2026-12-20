"""CustomTkinter 图形界面：一体化现代外观、双语、日志与更新日志。

所有控件使用 CustomTkinter 自绘组件，避免系统原生控件的白边问题。
"""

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
    import customtkinter as ctk
    import tkinter as tk
    from tkinter import filedialog, messagebox
except ImportError:
    ctk = None
    tk = None
    filedialog = messagebox = None

from .constants import DEFAULT_EXTS, DEFAULT_INPUT
from .core import process_directory, self_check, validate_options
from .i18n import LANGUAGES, tr
from .logging_utils import configure_logging
from .models import RunOptions, RunSummary
from .version import APP_NAME, VERSION

THEMES = {
    "dark": {
        "appearance": "dark",
        "window": "#12141C",
        "frame": "#1A1D28",
        "surface": "#202432",
        "entry": "#2A2F42",
        "border": "#3D4560",
        "text": "#F0F0F6",
        "muted": "#A8AEC2",
        "accent": "#8B6CFF",
        "accent_hover": "#9B82FF",
        "success": "#66BB6A",
        "error": "#EF5350",
    },
    "light": {
        "appearance": "light",
        "window": "#F6F8FC",
        "frame": "#FFFFFF",
        "surface": "#FFFFFF",
        "entry": "#EDF1F8",
        "border": "#D8DEEC",
        "text": "#1E2130",
        "muted": "#5F6578",
        "accent": "#6D4AFF",
        "accent_hover": "#805FFF",
        "success": "#2E7D32",
        "error": "#C62828",
    },
}

WIN_W, WIN_H = 1180, 820
MIN_W, MIN_H = 1020, 680
TITLE_H = 56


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
        self.colors = colors or {"surface": "#202432", "text": "#F0F0F6"}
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
            background=self.colors.get("surface", "#202432"),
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


class CompatTabview(ctk.CTkTabview if ctk is not None else object):
    """基于 CTkTabview 的页签容器，保留 tabs/tab/select/index 接口。"""

    def __init__(self, master: object, app: "LyricFixApp", **kwargs: object) -> None:
        super().__init__(master, **kwargs)  # type: ignore[arg-type]
        self._app = app
        self._names: list[str] = []

    def add_page(self, text: str) -> object:
        self._names.append(text)
        return self.add(text)  # type: ignore[attr-defined]

    def tabs(self) -> list:  # type: ignore[override]
        return list(self._names)

    def tab(self, tab: object, option: Optional[str] = None) -> str:  # type: ignore[override]
        if isinstance(tab, int) and 0 <= tab < len(self._names):
            tab = self._names[tab]
        if option == "text":
            return str(tab) if tab in self._names else ""
        return ""

    def index(self, tab: object) -> int:  # type: ignore[override]
        try:
            return self._names.index(str(tab))
        except ValueError:
            return -1

    def select(self, tab: object = None) -> object:  # type: ignore[override]
        if tab is None:
            return self.get()  # type: ignore[attr-defined]
        if isinstance(tab, int):
            tab = self._names[tab]
        self.set(str(tab))  # type: ignore[attr-defined]
        return tab


class ResultList(ctk.CTkScrollableFrame if ctk is not None else object):
    """自绘文件结果列表，兼容 Treeview 的常用接口。"""

    def __init__(self, master: object, app: "LyricFixApp", **kwargs: object) -> None:
        super().__init__(master, **kwargs)  # type: ignore[arg-type]
        self._app = app
        self._rows: Dict[str, object] = {}
        self._order: list[str] = []
        self._data: Dict[str, tuple] = {}
        self._tags: Dict[str, tuple] = {}
        self._selected: Optional[str] = None
        self._callbacks: list = []
        self._counter = 0

    def bind_select(self, callback: object) -> None:
        self._callbacks.append(callback)

    def insert(self, parent: object, index: object, values: tuple = (), tags: tuple = ()) -> str:  # type: ignore[override]
        self._counter += 1
        iid = f"row{self._counter}"
        self._data[iid] = tuple(values)
        self._tags[iid] = tuple(tags)
        c = self._app.colors
        row = ctk.CTkFrame(self, fg_color=c["entry"], corner_radius=6, height=30)
        row.pack(fill="x", padx=4, pady=2)
        row.pack_propagate(False)
        widths = (400, 110, 70, 260)
        color = c["text"]
        if "error" in tags:
            color = c["error"]
        elif "fixed" in tags:
            color = c["success"]
        elif "preview" in tags:
            color = c["accent"]
        for col, (value, width) in enumerate(zip(values, widths)):
            label = ctk.CTkLabel(
                row, text=str(value), width=width, anchor="w",
                font=ctk.CTkFont(size=11), text_color=color if col == 1 else c["text"],
            )
            label.grid(row=0, column=col, sticky="w", padx=(8, 4))
            label.bind("<Button-1>", lambda _event, i=iid: self._select(i))
        row.bind("<Button-1>", lambda _event, i=iid: self._select(i))
        self._rows[iid] = row
        self._order.append(iid)
        return iid

    def _select(self, iid: str) -> None:
        self._selected = iid
        c = self._app.colors
        for key, row in self._rows.items():
            row.configure(fg_color=c["accent"] if key == iid else c["entry"])  # type: ignore[attr-defined]
        for callback in self._callbacks:
            callback(None)

    def selection(self) -> tuple:  # type: ignore[override]
        return (self._selected,) if self._selected else ()

    def selection_set(self, iid: str) -> None:  # type: ignore[override]
        self._select(iid)

    def get_children(self) -> tuple:  # type: ignore[override]
        return tuple(self._order)

    def delete(self, iid: str) -> None:  # type: ignore[override]
        row = self._rows.pop(iid, None)
        if row is not None:
            row.destroy()  # type: ignore[attr-defined]
        if iid in self._order:
            self._order.remove(iid)
        self._data.pop(iid, None)
        if self._selected == iid:
            self._selected = None

    def tag_configure(self, *args: object, **kwargs: object) -> None:  # type: ignore[override]
        return None

    def item_data(self, iid: str) -> tuple:
        return self._data.get(iid, ())


class LyricFixApp(ctk.CTk if ctk is not None else object):
    def __init__(self) -> None:
        if ctk is None:
            raise RuntimeError("CustomTkinter 不可用")
        super().__init__()
        self.title(f"{APP_NAME} v{VERSION}")
        self.geometry(f"{WIN_W}x{WIN_H}")
        self.minsize(MIN_W, MIN_H)
        self.overrideredirect(True)

        ctk.set_appearance_mode(THEMES["dark"]["appearance"])
        ctk.set_default_color_theme("blue")
        try:
            ctk.set_widget_scaling(1.0)
            ctk.set_window_scaling(1.0)
        except Exception:  # noqa: BLE001
            pass

        self.queue: queue.Queue = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.running = False
        self.current_lang = "zh"
        self.theme = "dark"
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
        self.geometry(f"+{x}+{y}")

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
            label.configure(text_color=mapping.get(key, colors["muted"]))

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

    def _bind_drag(self, widget: object) -> None:
        widget.bind("<ButtonPress-1>", self._title_press)  # type: ignore[attr-defined]
        widget.bind("<B1-Motion>", self._title_drag)  # type: ignore[attr-defined]
        widget.bind("<Double-Button-1>", lambda _event: self._toggle_maximize())  # type: ignore[attr-defined]

    def _build_titlebar(self, root: object) -> None:
        c = self.colors
        bar = ctk.CTkFrame(root, height=TITLE_H, corner_radius=0, fg_color=c["frame"])
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        self._bind_drag(bar)

        logo_path = resource_path("logo.png")
        self.logo_photo = None
        if logo_path.exists():
            try:
                self.logo_photo = ctk.CTkImage(
                    light_image=__import__("PIL.Image", fromlist=["Image"]).open(logo_path),
                    dark_image=__import__("PIL.Image", fromlist=["Image"]).open(logo_path),
                    size=(36, 36),
                )
            except Exception:  # noqa: BLE001
                self.logo_photo = None

        if self.logo_photo is not None:
            logo_label = ctk.CTkLabel(bar, image=self.logo_photo, text="", fg_color="transparent")
            logo_label.pack(side="left", padx=(16, 8), pady=8)
            self._bind_drag(logo_label)

        texts = ctk.CTkFrame(bar, fg_color="transparent")
        texts.pack(side="left", fill="y")
        title_label = ctk.CTkLabel(
            texts, text=f"{self.tr('app_title')}  v{VERSION}",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=c["text"], fg_color="transparent", anchor="w",
        )
        title_label.pack(anchor="w", pady=(8, 0))
        sub_label = ctk.CTkLabel(
            texts, text=self.tr("app_subtitle"),
            font=ctk.CTkFont(size=10), text_color=c["muted"], fg_color="transparent", anchor="w",
        )
        sub_label.pack(anchor="w")
        for widget in (texts, title_label, sub_label):
            self._bind_drag(widget)

        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", fill="y", padx=(0, 10))

        theme_text = self.tr("theme_light") if self.theme == "dark" else self.tr("theme_dark")
        theme_btn = ctk.CTkButton(
            right, text=theme_text, width=64, height=30, fg_color="transparent",
            text_color=c["muted"], hover_color=c["entry"], font=ctk.CTkFont(size=11),
            command=self._toggle_theme,
        )
        theme_btn.pack(side="left", padx=(0, 6))

        lang_combo = ctk.CTkComboBox(
            right, values=[LANGUAGES["zh"], LANGUAGES["en"]],
            variable=self.lang_var, width=96, height=30,
            fg_color=c["entry"], border_color=c["border"], button_color=c["accent"],
            text_color=c["text"], dropdown_fg_color=c["entry"], dropdown_text_color=c["text"],
            dropdown_hover_color=c["accent"], font=ctk.CTkFont(size=11), state="readonly",
            command=lambda _value: self._on_language_change(),
        )
        lang_combo.set(LANGUAGES[self.current_lang])
        lang_combo.pack(side="left", padx=(0, 6))
        self.ui["lang_combo"] = lang_combo

        ctk.CTkButton(
            right, text="─", width=32, height=30, fg_color="transparent",
            text_color=c["muted"], hover_color=c["entry"], font=ctk.CTkFont(size=15),
            command=self.iconify,
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            right, text="▢", width=32, height=30, fg_color="transparent",
            text_color=c["muted"], hover_color=c["entry"], font=ctk.CTkFont(size=14),
            command=self._toggle_maximize,
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            right, text="✕", width=32, height=30, fg_color="transparent",
            text_color=c["muted"], hover_color=c["error"], font=ctk.CTkFont(size=14),
            command=self.destroy,
        ).pack(side="left")

    def _build_ui(self) -> None:
        c = self.colors
        ctk.set_appearance_mode(c["appearance"])
        self.configure(fg_color=c["window"])
        self.ui.clear()

        root = ctk.CTkFrame(self, fg_color=c["window"], corner_radius=0)
        root.pack(fill="both", expand=True)
        self.ui["root"] = root

        self._build_titlebar(root)

        notebook = CompatTabview(
            root, self,
            fg_color=c["window"],
            segmented_button_fg_color=c["entry"],
            segmented_button_selected_color=c["accent"],
            segmented_button_selected_hover_color=c["accent_hover"],
            segmented_button_unselected_color=c["frame"],
            segmented_button_unselected_hover_color=c["entry"],
            text_color=c["muted"],
            corner_radius=10,
        )
        notebook.pack(fill="both", expand=True, padx=12, pady=(10, 6))
        self.ui["notebook"] = notebook

        self._build_settings_tab(notebook)
        self._build_preview_tab(notebook)
        self._build_results_tab(notebook)
        self._build_log_tab(notebook)
        self._build_about_tab(notebook)
        self._build_changelog_tab(notebook)

        footer = ctk.CTkFrame(root, height=42, corner_radius=0, fg_color=c["frame"])
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        status_label = ctk.CTkLabel(
            footer, textvariable=self.status_var, anchor="w",
            font=ctk.CTkFont(size=10), text_color=c["muted"], fg_color="transparent",
        )
        status_label.pack(side="left", fill="x", expand=True, padx=16)
        self.ui["status_label"] = status_label

        progress = ctk.CTkProgressBar(footer, width=160, fg_color=c["entry"], progress_color=c["accent"])
        progress.set(0)
        progress.pack(side="left", padx=(8, 16), pady=8)
        self.ui["progress"] = progress

        grip = ctk.CTkLabel(footer, text="◢", font=ctk.CTkFont(size=12), text_color=c["muted"], fg_color="transparent", cursor="sizing")
        grip.pack(side="right", padx=(2, 10))
        grip.bind("<ButtonPress-1>", self._resize_press)
        grip.bind("<B1-Motion>", self._resize_drag)

        self._restore_state()

    def _restore_state(self) -> None:
        if self.last_summary is not None:
            self._populate_result_tree(self.last_summary)
        report_button = self.ui.get("open_report_button")
        if report_button is not None:
            report_button.configure(state="normal" if self.report_path and self.report_path.exists() else "disabled")
        self._write_text("result_text", self.last_result_text)
        self._write_text("before_text", self.last_before_text)
        self._write_text("after_text", self.last_after_text)
        self._write_text("preview_text", self.last_preview_text)
        self._write_text("log_text", "\n".join(self.log_lines))
        self._write_text("changelog_text", self._changelog_cache)
        self._set_status(self.status_key, self.status_suffix)

    def _card(self, parent: object, title: str) -> object:
        c = self.colors
        card = ctk.CTkFrame(parent, fg_color=c["frame"], corner_radius=10, border_width=1, border_color=c["border"])
        label = ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=13, weight="bold"), text_color=c["text"], fg_color="transparent")
        label.grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 4))
        return card

    def _build_settings_tab(self, notebook: CompatTabview) -> None:
        c = self.colors
        tab = notebook.add_page(self.tr("tab_settings"))
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="both", expand=True, padx=6, pady=8)

        paths = self._card(top, self.tr("paths_title"))
        paths.pack(side="left", fill="both", expand=True, padx=(0, 6))

        for row, (label_key, var, picker) in enumerate((
            ("input_dir", self.input_var, self._pick_input),
            ("output_dir", self.output_var, self._pick_output),
            ("backup_dir", self.backup_var, self._pick_backup),
        ), start=1):
            ctk.CTkLabel(paths, text=self.tr(label_key), font=ctk.CTkFont(size=11), text_color=c["muted"], fg_color="transparent").grid(
                row=row, column=0, sticky="w", padx=14, pady=6
            )
            entry_widget = ctk.CTkEntry(paths, textvariable=var, fg_color=c["entry"], border_color=c["border"], text_color=c["text"], height=32)
            entry_widget.grid(row=row, column=1, sticky="ew", padx=6, pady=6)
            browse_button = ctk.CTkButton(paths, text=self.tr("browse"), width=64, height=32, fg_color=c["entry"], hover_color=c["border"], text_color=c["text"], command=picker)
            browse_button.grid(row=row, column=2, padx=(0, 14), pady=6)
            if label_key == "output_dir":
                self.ui["output_entry"] = entry_widget
                self.ui["output_button"] = browse_button
        paths.columnconfigure(1, weight=1)

        modes = ctk.CTkFrame(paths, fg_color="transparent")
        modes.grid(row=4, column=0, columnspan=3, sticky="w", padx=14, pady=(10, 4))
        for text, value in (
            (self.tr("preview"), "preview"),
            (self.tr("inplace"), "inplace"),
            (self.tr("copy"), "copy"),
        ):
            ctk.CTkRadioButton(
                modes, text=text, value=value, variable=self.mode_var,
                command=self._on_mode_change, fg_color=c["accent"], hover_color=c["accent_hover"],
                text_color=c["text"], font=ctk.CTkFont(size=11),
            ).pack(side="left", padx=(0, 16))

        ctk.CTkLabel(
            paths, text=self.tr("about_desc"), font=ctk.CTkFont(size=10),
            text_color=c["muted"], fg_color="transparent", wraplength=520, justify="left",
        ).grid(row=5, column=0, columnspan=3, sticky="w", padx=14, pady=(14, 12))

        options = self._card(top, self.tr("options_title"))
        options.pack(side="left", fill="both", padx=(0, 6))
        for row, (label_key, var, values) in enumerate((
            ("precision", self.precision_var, ("2", "3")),
            ("encoding", self.encoding_var, ("utf-8", "utf-8-sig", "gb18030")),
            ("line_ending", self.line_ending_var, ("lf", "crlf")),
        ), start=1):
            ctk.CTkLabel(options, text=self.tr(label_key), font=ctk.CTkFont(size=11), text_color=c["muted"], fg_color="transparent").grid(
                row=row, column=0, sticky="w", padx=14, pady=6
            )
            combo = ctk.CTkComboBox(
                options, values=values, variable=var, width=130, height=30,
                fg_color=c["entry"], border_color=c["border"], button_color=c["accent"],
                text_color=c["text"], dropdown_fg_color=c["entry"], dropdown_text_color=c["text"],
                dropdown_hover_color=c["accent"], font=ctk.CTkFont(size=11), state="readonly",
            )
            combo.grid(row=row, column=1, sticky="w", padx=6, pady=6)

        for row, (label_key, var) in enumerate((
            ("drop_credits", self.drop_credits_var),
            ("keep_source_meta", self.keep_source_var),
            ("overwrite_output", self.overwrite_var),
        )):
            ctk.CTkCheckBox(
                options, text=self.tr(label_key), variable=var, fg_color=c["accent"],
                hover_color=c["accent_hover"], border_color=c["border"], text_color=c["text"],
                font=ctk.CTkFont(size=11),
            ).grid(row=4 + row, column=0, columnspan=2, sticky="w", padx=14, pady=5)

        actions = ctk.CTkFrame(tab, fg_color="transparent")
        actions.pack(fill="x", padx=6, pady=(0, 6))
        preview_button = ctk.CTkButton(
            actions, text=self.tr("preview_button"), height=36, fg_color=c["accent"],
            hover_color=c["accent_hover"], text_color="#FFFFFF", font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._start(True),
        )
        preview_button.pack(side="left", padx=(0, 8))
        self.ui["preview_button"] = preview_button
        run_button = ctk.CTkButton(
            actions, text=self.tr("run_button"), height=36, fg_color=c["entry"],
            hover_color=c["border"], text_color=c["text"], font=ctk.CTkFont(size=12),
            command=lambda: self._start(False),
        )
        run_button.pack(side="left", padx=(0, 8))
        self.ui["run_button"] = run_button
        self_test_button = ctk.CTkButton(
            actions, text=self.tr("self_test"), height=36, fg_color=c["entry"],
            hover_color=c["border"], text_color=c["text"], font=ctk.CTkFont(size=12),
            command=self._self_test,
        )
        self_test_button.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text=self.tr("clear_output"), height=36, fg_color=c["entry"],
            hover_color=c["border"], text_color=c["text"], font=ctk.CTkFont(size=12),
            command=self._clear_output,
        ).pack(side="left")
        Tooltip(preview_button, self.tr("tip_preview"), c)
        Tooltip(run_button, self.tr("tip_run"), c)
        Tooltip(self_test_button, self.tr("tip_self_test"), c)

    def _build_preview_tab(self, notebook: CompatTabview) -> None:
        c = self.colors
        tab = notebook.add_page(self.tr("tab_preview"))
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="both", expand=True, padx=6, pady=8)
        for side, title_key, key in (
            ("left", "tab_before", "before_text"),
            ("right", "tab_after", "after_text"),
        ):
            pane = ctk.CTkFrame(top, fg_color=c["frame"], corner_radius=10)
            pane.pack(side=side, fill="both", expand=True, padx=4)
            ctk.CTkLabel(pane, text=self.tr(title_key), font=ctk.CTkFont(size=12, weight="bold"), text_color=c["text"], fg_color="transparent").pack(anchor="w", padx=12, pady=8)
            textbox = ctk.CTkTextbox(
                pane, fg_color=c["entry"], text_color=c["text"], border_color=c["border"],
                border_width=1, font=ctk.CTkFont(size=11, family="Consolas"),
            )
            textbox.pack(fill="both", expand=True, padx=10, pady=(0, 10))
            self.ui[key] = textbox

        bottom = ctk.CTkFrame(tab, fg_color=c["frame"], corner_radius=10)
        bottom.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        ctk.CTkLabel(bottom, text=self.tr("tab_diff"), font=ctk.CTkFont(size=12, weight="bold"), text_color=c["text"], fg_color="transparent").pack(anchor="w", padx=12, pady=8)
        diff_text = ctk.CTkTextbox(
            bottom, fg_color=c["entry"], text_color=c["text"], border_color=c["border"],
            border_width=1, font=ctk.CTkFont(size=11, family="Consolas"),
        )
        diff_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.ui["preview_text"] = diff_text

    def _build_results_tab(self, notebook: CompatTabview) -> None:
        c = self.colors
        tab = notebook.add_page(self.tr("tab_result"))
        tools = ctk.CTkFrame(tab, fg_color="transparent")
        tools.pack(fill="x", padx=6, pady=8)
        ctk.CTkLabel(tools, text=self.tr("result_files"), font=ctk.CTkFont(size=12, weight="bold"), text_color=c["text"], fg_color="transparent").pack(side="left")
        report_button = ctk.CTkButton(
            tools, text=self.tr("open_report"), width=100, height=30, fg_color=c["entry"],
            hover_color=c["border"], text_color=c["text"], font=ctk.CTkFont(size=11),
            command=self._open_report, state="disabled",
        )
        report_button.pack(side="right")
        self.ui["open_report_button"] = report_button

        body = ctk.CTkFrame(tab, fg_color=c["frame"], corner_radius=10)
        body.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        headers = ctk.CTkFrame(body, fg_color=c["entry"], corner_radius=6, height=30)
        headers.pack(fill="x", padx=4, pady=(6, 2))
        headers.pack_propagate(False)
        for col, (key, width) in enumerate((("col_path", 400), ("col_status", 110), ("col_format", 70), ("col_reason", 260))):
            ctk.CTkLabel(headers, text=self.tr(key), width=width, anchor="w", font=ctk.CTkFont(size=11, weight="bold"), text_color=c["muted"], fg_color="transparent").grid(row=0, column=col, sticky="w", padx=(8, 4))

        result_list = ResultList(body, self, fg_color=c["entry"], corner_radius=6)
        result_list.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        result_list.bind_select(lambda _event: self._on_result_select())
        self.ui["result_tree"] = result_list

        summary_frame = ctk.CTkFrame(body, fg_color=c["frame"], corner_radius=8, height=150)
        summary_frame.pack(fill="x", padx=4, pady=(0, 6))
        result_text = ctk.CTkTextbox(
            summary_frame, height=140, fg_color=c["entry"], text_color=c["text"],
            border_color=c["border"], border_width=1, font=ctk.CTkFont(size=10, family="Consolas"),
        )
        result_text.pack(fill="both", expand=True, padx=6, pady=6)
        self.ui["result_text"] = result_text

    def _build_log_tab(self, notebook: CompatTabview) -> None:
        c = self.colors
        tab = notebook.add_page(self.tr("tab_log"))
        tools = ctk.CTkFrame(tab, fg_color="transparent")
        tools.pack(fill="x", padx=6, pady=8)
        ctk.CTkButton(tools, text=self.tr("refresh_log"), height=30, fg_color=c["entry"], hover_color=c["border"], text_color=c["text"], font=ctk.CTkFont(size=11), command=self._refresh_log).pack(side="left", padx=(0, 8))
        ctk.CTkButton(tools, text=self.tr("open_log"), height=30, fg_color=c["entry"], hover_color=c["border"], text_color=c["text"], font=ctk.CTkFont(size=11), command=self._open_log).pack(side="left")
        log_text = ctk.CTkTextbox(
            tab, fg_color=c["entry"], text_color=c["text"], border_color=c["border"],
            border_width=1, font=ctk.CTkFont(size=10, family="Consolas"),
        )
        log_text.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        self.ui["log_text"] = log_text

    def _build_about_tab(self, notebook: CompatTabview) -> None:
        c = self.colors
        tab = notebook.add_page(self.tr("tab_about"))
        if self.logo_photo is not None:
            ctk.CTkLabel(tab, image=self.logo_photo, text="", fg_color="transparent").pack(pady=(16, 6))
        ctk.CTkLabel(tab, text=f"{self.tr('app_title')} v{VERSION}", font=ctk.CTkFont(size=16, weight="bold"), text_color=c["text"], fg_color="transparent").pack()
        ctk.CTkLabel(tab, text=self.tr("app_subtitle"), font=ctk.CTkFont(size=11), text_color=c["muted"], fg_color="transparent").pack(pady=(4, 10))
        ctk.CTkLabel(tab, text=self.tr("about_desc"), font=ctk.CTkFont(size=11), text_color=c["text"], fg_color="transparent", wraplength=720, justify="center").pack(pady=(0, 12))
        environment = f"Python {platform.python_version()} · {platform.system()} {platform.machine()} · {struct.calcsize('P') * 8}-bit"
        ctk.CTkLabel(tab, text=f"{self.tr('about_environment')}: {environment}", font=ctk.CTkFont(size=10), text_color=c["muted"], fg_color="transparent").pack()
        ctk.CTkLabel(tab, text=f"{self.tr('about_features')}: {self.tr('about_features_text')}", font=ctk.CTkFont(size=10), text_color=c["muted"], fg_color="transparent", wraplength=720).pack(pady=(4, 14))
        links = ctk.CTkFrame(tab, fg_color=c["frame"], corner_radius=10)
        links.pack(fill="x", padx=20)
        for text, url in (
            (self.tr("about_project"), "https://github.com/JujuMLQwQ/LyricFix"),
            (self.tr("about_changelog"), "https://github.com/JujuMLQwQ/LyricFix/blob/main/CHANGELOG.md"),
            (self.tr("about_release"), "https://github.com/JujuMLQwQ/LyricFix/releases"),
            (self.tr("about_license"), "https://github.com/JujuMLQwQ/LyricFix/blob/main/LICENSE"),
        ):
            ctk.CTkButton(links, text=text, height=30, fg_color=c["entry"], hover_color=c["accent"], text_color=c["text"], font=ctk.CTkFont(size=11), command=lambda u=url: self._open_url(u)).pack(side="left", padx=6, pady=10)

    def _build_changelog_tab(self, notebook: CompatTabview) -> None:
        c = self.colors
        tab = notebook.add_page(self.tr("tab_changelog"))
        changelog_text = ctk.CTkTextbox(
            tab, fg_color=c["entry"], text_color=c["text"], border_color=c["border"],
            border_width=1, font=ctk.CTkFont(size=11),
        )
        changelog_text.pack(fill="both", expand=True, padx=6, pady=8)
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
        state = "normal" if enabled else "disabled"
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
            report_button.configure(state="disabled")
        self.log_lines.clear()
        for key in ("result_text", "before_text", "after_text", "preview_text", "log_text"):
            self._write_text(key, "")
        progress = self.ui.get("progress")
        if progress is not None:
            progress.set(0)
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
                widget.configure(state="disabled")
        progress = self.ui.get("progress")
        if progress is not None:
            progress.set(0)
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
                    progress.set(index / max(total, 1))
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
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def _append_log(self, message: str) -> None:
        self.log_lines.append(message)
        if len(self.log_lines) > 3000:
            del self.log_lines[:-3000]
        widget = self.ui.get("log_text")
        if widget is None:
            return
        widget.configure(state="normal")
        widget.insert("end", message + "\n")
        widget.see("end")
        widget.configure(state="disabled")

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
        iid = selected[0]
        values = tree.item_data(iid)
        self.preview_items = getattr(self, "preview_items", {})
        item = self._result_map.get(iid) if hasattr(self, "_result_map") else None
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
        self._result_map: Dict[str, object] = {}
        for item in summary.results:
            tags = ()
            if item.status == "error":
                tags = ("error",)
            elif item.status in {"fixed_inplace", "fixed_copy"}:
                tags = ("fixed",)
            elif item.status == "preview":
                tags = ("preview",)
            iid = tree.insert(
                "", "end",
                values=(item.path, item.status, item.format, item.reason),
                tags=tags,
            )
            self.preview_items[iid] = item
            self._result_map[iid] = item

    def _on_done(self, summary: RunSummary) -> None:
        self.running = False
        for key in ("preview_button", "run_button"):
            widget = self.ui.get(key)
            if widget is not None:
                widget.configure(state="normal")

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
            report_button.configure(state="normal" if self.report_path and self.report_path.exists() else "disabled")
        self._set_status("status_done")

    def _on_error(self, message: str) -> None:
        self.running = False
        for key in ("preview_button", "run_button"):
            widget = self.ui.get(key)
            if widget is not None:
                widget.configure(state="normal")
        self._set_status("status_failed", message)
        messagebox.showerror(self.tr("run_failed_title"), message)


def main(argv: Optional[Sequence[str]] = None) -> int:
    if ctk is None:
        print("图形界面不可用：当前 Python 未包含 CustomTkinter")
        return 2
    LyricFixApp().mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
