import tkinter as tk
from tkinter import ttk

from app.theme import COLORS, FONT_BODY, FONT_TITLE


class DashboardPage(ttk.Frame):
    title = "Dashboard"

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, style="TFrame", padding=4)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        tk.Label(
            self,
            text="Dashboard Overview",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=FONT_TITLE,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(10, 14))

        self._metric_card("Active Sessions", "128", row=1, column=0)
        self._metric_card("Conversion Rate", "4.7%", row=1, column=1)
        self._metric_card("Tickets Open", "23", row=2, column=0)
        self._metric_card("Uptime", "99.94%", row=2, column=1)

    def _metric_card(self, title: str, value: str, row: int, column: int) -> None:
        card = ttk.Frame(self, style="Card.TFrame", padding=16)
        card.grid(row=row, column=column, sticky="nsew", padx=6, pady=6)

        tk.Label(
            card,
            text=title,
            bg=COLORS["panel"],
            fg=COLORS["text_muted"],
            font=FONT_BODY,
        ).pack(anchor="w")

        tk.Label(
            card,
            text=value,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Helvetica", 22, "bold"),
        ).pack(anchor="w", pady=(8, 0))
