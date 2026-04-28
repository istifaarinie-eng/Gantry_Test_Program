import tkinter as tk
from tkinter import ttk

from app.theme import COLORS, FONT_BODY, FONT_TITLE


class SettingsPage(ttk.Frame):
    title = "Settings"

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, style="TFrame", padding=4)
        self.grid_columnconfigure(0, weight=1)

        tk.Label(
            self,
            text="Settings",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONT_TITLE,
        ).grid(row=0, column=0, sticky="w", pady=(10, 14))

        card = ttk.Frame(self, style="Card.TFrame", padding=18)
        card.grid(row=1, column=0, sticky="ew")

        tk.Label(
            card,
            text="Service URL",
            bg=COLORS["panel"],
            fg=COLORS["text_muted"],
            font=FONT_BODY,
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        entry = tk.Entry(
            card,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
            font=FONT_BODY,
        )
        entry.insert(0, "https://api.example.com")
        entry.grid(row=1, column=0, sticky="ew")

        card.grid_columnconfigure(0, weight=1)
