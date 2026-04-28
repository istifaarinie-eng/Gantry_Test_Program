import tkinter as tk

from app.theme import COLORS, FONT_TITLE


class Topbar(tk.Frame):
    def __init__(self, parent: tk.Misc, height: int) -> None:
        super().__init__(
            parent,
            height=height,
            bg=COLORS["bg"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )

        self.grid_columnconfigure(0, weight=1)

        self.title_label = tk.Label(
            self,
            text="",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONT_TITLE,
        )
        self.title_label.grid(row=0, column=0, sticky="w", padx=18)

    def set_title(self, value: str) -> None:
        self.title_label.configure(text=value)
