import tkinter as tk
from pathlib import Path

from app.theme import COLORS, FONT_TITLE
from app.viewmodels.module_main_viewmodel import ModuleMainViewModel

_CARD_BG = "#272D38"


class HomePage(tk.Frame):
    title = "Module"

    def __init__(self, parent: tk.Misc, view_model: ModuleMainViewModel) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._vm = view_model
        self._card_widgets: dict[str, tk.Button] = {}
        self._card_images: dict[str, tk.PhotoImage] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_module_area()

    def _build_header(self) -> None:
        header_wrap = tk.Frame(self, bg=COLORS["bg"])
        header_wrap.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 8))
        header_wrap.grid_columnconfigure(0, weight=1)

        border = tk.Frame(
            header_wrap,
            bg=COLORS["panel"],
            highlightthickness=2,
            highlightbackground="#5A5A5A",
            padx=12,
            pady=8,
        )
        border.grid(row=0, column=0, sticky="ew")

        tk.Label(
            border,
            text="Module",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=FONT_TITLE,
        ).pack()

    def _build_module_area(self) -> None:
        self.module_area = tk.Frame(self, bg=COLORS["panel"])
        self.module_area.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 6))
        self.module_area.grid_rowconfigure(0, weight=0)
        self.module_area.grid_rowconfigure(1, weight=1)
        self.module_area.grid_columnconfigure(0, weight=1)

        self.cards_host = tk.Frame(self.module_area, bg=COLORS["panel"])
        self.cards_host.grid(row=0, column=0, sticky="ew", padx=8, pady=8)

        self._module_cards = [
            ("GANTRY", self._vm.navigate_gantry),
            ("VACUUM", self._vm.navigate_vacuum),
            ("ROBOT", self._vm.navigate_robot),
        ]
        self._build_cards_row()

    def _build_cards_row(self) -> None:
        for child in self.cards_host.winfo_children():
            child.destroy()
        self._card_widgets.clear()
        self._card_images.clear()

        columns = len(self._module_cards)
        for col in range(columns):
            self.cards_host.grid_columnconfigure(col, weight=1, uniform="module")

        for idx, (name, command) in enumerate(self._module_cards):
            btn = self._create_module_card(self.cards_host, name, command)
            btn.grid(row=0, column=idx, sticky="nsew", padx=8, pady=8)

    def _create_module_card(self, parent: tk.Misc, module_name: str, command) -> tk.Button:
        """Card as a single tk.Button directly in grid (no wrapper Frame)."""
        img = None
        if module_name == "GANTRY":
            img = self._load_module_image()

        btn = tk.Button(
            parent,
            text=module_name,
            image=img,
            compound="top" if img is not None else "none",
            bg=_CARD_BG,
            fg=COLORS["text"],
            activebackground=COLORS["panel_alt"],
            activeforeground=COLORS["text"],
            relief="solid",
            bd=1,
            padx=8,
            pady=8,
            font=("Helvetica", 12, "bold"),
            cursor="hand2",
            command=command,
        )

        # Keep strong reference to prevent garbage collection
        if img is not None:
            btn.image = img
            self._card_images[module_name] = img

        self._card_widgets[module_name] = btn
        return btn

    def _load_module_image(self) -> tk.PhotoImage | None:
        path = Path(__file__).resolve().parents[1] / "resources" / "GantryModule.png"
        if not path.exists():
            return None

        try:
            source = tk.PhotoImage(file=str(path))
            src_w = max(source.width(), 1)
            src_h = max(source.height(), 1)
            sample = max(max(src_w // 220, 1), max(src_h // 110, 1))
            fitted = source.subsample(sample, sample)
            return fitted
        except tk.TclError:
            return None
