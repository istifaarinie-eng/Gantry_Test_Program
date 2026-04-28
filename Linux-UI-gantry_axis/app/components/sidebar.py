import tkinter as tk
from typing import Callable

from app.theme import COLORS, FONT_BODY, FONT_SMALL


class Sidebar(tk.Frame):
    def __init__(self, parent: tk.Misc, width: int, on_select: Callable[[str], None]) -> None:
        super().__init__(
            parent,
            width=width,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self._on_select = on_select
        self._buttons: dict[str, tk.Button] = {}
        self._icons: dict[str, tk.PhotoImage] = {}
        self._active_page: str | None = None

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_logo_area()
        self._build_nav_buttons()

    def _build_logo_area(self) -> None:
        logo_wrap = tk.Frame(self, bg=COLORS["panel"])
        logo_wrap.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 10))
        logo_wrap.grid_columnconfigure(1, weight=1)

        logo_mark = tk.Canvas(
            logo_wrap,
            width=42,
            height=42,
            bg=COLORS["panel"],
            highlightthickness=0,
        )
        logo_mark.grid(row=0, column=0, sticky="w")
        logo_mark.create_oval(4, 4, 38, 38, fill=COLORS["accent"], outline="")
        logo_mark.create_text(21, 22, text="L", fill=COLORS["panel"], font=("Helvetica", 16, "bold"))

        logo_text = tk.Frame(logo_wrap, bg=COLORS["panel"])
        logo_text.grid(row=0, column=1, sticky="w", padx=(10, 0))

        tk.Label(
            logo_text,
            text="LINUX UI",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Helvetica", 12, "bold"),
        ).pack(anchor="w")

        tk.Label(
            logo_text,
            text="VCA",
            bg=COLORS["panel"],
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        ).pack(anchor="w")

        divider = tk.Frame(self, bg=COLORS["border"], height=1)
        divider.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))

    def _build_nav_buttons(self) -> None:
        nav = tk.Frame(self, bg=COLORS["panel"])
        nav.grid(row=2, column=0, sticky="nsew", padx=10, pady=(6, 10))
        nav.grid_columnconfigure(0, weight=1)

        pages = [
            ("home", "Home", "#4FA3E0"),
            ("dashboard", "Module", "#6BC27A"),
            ("settings", "Info", "#D2A85C"),
        ]

        for idx, (page_key, label, color) in enumerate(pages):
            icon = self._build_icon(color)
            self._icons[page_key] = icon
            button = tk.Button(
                nav,
                text=label,
                anchor="w",
                image=icon,
                compound="left",
                command=lambda key=page_key: self._on_select(key),
                bg=COLORS["panel"],
                fg=COLORS["text"],
                activebackground=COLORS["panel_alt"],
                activeforeground=COLORS["text"],
                relief="flat",
                bd=0,
                highlightthickness=0,
                font=FONT_BODY,
                padx=12,
                pady=10,
                cursor="hand2",
            )
            button.grid(row=idx, column=0, sticky="ew", pady=4)
            self._buttons[page_key] = button

    def set_active(self, page_name: str) -> None:
        self._active_page = page_name
        for key, button in self._buttons.items():
            if key == self._active_page:
                button.configure(
                    bg=COLORS["panel_alt"],
                    fg=COLORS["accent"],
                    activebackground=COLORS["panel_alt"],
                    activeforeground=COLORS["accent"],
                )
            else:
                button.configure(
                    bg=COLORS["panel"],
                    fg=COLORS["text"],
                    activebackground=COLORS["panel_alt"],
                    activeforeground=COLORS["text"],
                )

    def _build_icon(self, color: str) -> tk.PhotoImage:
        icon = tk.PhotoImage(width=14, height=14)
        icon.put(color, to=(1, 1, 13, 13))
        icon.put(COLORS["panel"], to=(0, 0, 1, 14))
        icon.put(COLORS["panel"], to=(13, 0, 14, 14))
        icon.put(COLORS["panel"], to=(0, 0, 14, 1))
        icon.put(COLORS["panel"], to=(0, 13, 14, 14))
        return icon
