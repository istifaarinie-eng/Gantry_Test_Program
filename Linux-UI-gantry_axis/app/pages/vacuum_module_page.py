import tkinter as tk

from app.theme import COLORS, FONT_BODY, FONT_TITLE


class VacuumModulePage(tk.Frame):
    title = "Vacuum Module"

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        tk.Label(self, text="VACUUM MODULE", bg=COLORS["bg"], fg=COLORS["text"], font=FONT_TITLE).pack(anchor="w", padx=8, pady=(14, 8))
        tk.Label(
            self,
            text="Place Vacuum controls here.",
            bg=COLORS["bg"],
            fg=COLORS["text_muted"],
            font=FONT_BODY,
        ).pack(anchor="w", padx=8)
