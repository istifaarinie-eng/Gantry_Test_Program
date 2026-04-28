import tkinter as tk
from pathlib import Path

from app.theme import COLORS, FONT_BODY, FONT_SMALL, FONT_TITLE
from app.viewmodels.gantry_module_page_viewmodel import GantryModulePageViewModel


class GantryModulePage(tk.Frame):
    title = "Gantry Module"
    _FACEPLATE_BG = "#1C222B"
    _FACEPLATE_HOVER_BG = "#243041"
    _FACEPLATE_PRESS_BG = "#2D3B4F"
    _FACEPLATE_BORDER = "#2E3A48"
    _FACEPLATE_READY = "#66BB6A"
    _FACEPLATE_FAULT = "#EF5350"
    _FACEPLATE_WARN = "#FFA726"
    _FACEPLATE_LED_OFF = "#3E4E60"
    _FACEPLATE_LABEL_OFF = "#556070"
    _FACEPLATE_SAFETY_OK_BG = "#0D1F10"
    _FACEPLATE_SAFETY_OK_BORDER = "#2E4A32"
    _FACEPLATE_SAFETY_ERR_BG = "#2D1B1B"
    _FACEPLATE_SAFETY_ERR_BORDER = "#7A2020"
    _FACEPLATE_BUSY_BG = "#1A2A3A"
    _FACEPLATE_CHIP_READY_BG = "#1A3A1A"
    _FACEPLATE_CHIP_FAULT_BG = "#3D1A1A"

    def __init__(self, parent: tk.Misc, view_model: GantryModulePageViewModel) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._vm = view_model
        self._bg_image_source: tk.PhotoImage | None = None
        self._bg_image_display: tk.PhotoImage | None = None
        self._faceplate_widgets: dict[str, dict[str, object]] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_body()
        self._build_footer()
        self._refresh_cards()

    def on_show(self) -> None:
        self._vm.refresh_status()
        self._refresh_cards()

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=COLORS["bg"])
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 6))
        header.grid_columnconfigure(0, weight=1)

        title_box = tk.Frame(
            header,
            bg="#1C222B",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=12,
            pady=8,
        )
        title_box.grid(row=0, column=0, sticky="w")

        tk.Label(title_box, text="Gantry Module", bg="#1C222B", fg=COLORS["text"], font=FONT_TITLE).pack(anchor="w")
        tk.Label(
            title_box,
            text="Select a gantry to open axis control",
            bg="#1C222B",
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        ).pack(anchor="w", pady=(2, 0))

        tk.Button(
            header,
            text="<- Module",
            command=self._vm.go_back,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_alt"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            padx=12,
            pady=8,
            cursor="hand2",
        ).grid(row=0, column=1, sticky="e")

    def _build_body(self) -> None:
        body = tk.Frame(self, bg=COLORS["panel"], highlightthickness=1, highlightbackground=COLORS["border"])
        body.grid(row=1, column=0, sticky="nsew", padx=12, pady=0)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(body, bg=COLORS["panel"], highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        self._load_background_image()
        self._create_faceplates()

    def _build_footer(self) -> None:
        footer = tk.Frame(
            self,
            bg="#1C222B",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=10,
            pady=6,
        )
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(6, 10))
        footer.grid_columnconfigure(1, weight=1)

        tk.Label(footer, text="●", bg="#1C222B", fg=COLORS["accent"], font=("Helvetica", 10, "bold")).grid(row=0, column=0, sticky="w")
        self.footer_status = tk.Label(
            footer,
            text=self._vm.page_status_text,
            bg="#1C222B",
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        )
        self.footer_status.grid(row=0, column=1, sticky="w", padx=(8, 0))
        tk.Label(footer, text="4 x Gantry", bg="#1C222B", fg=COLORS["text_muted"], font=FONT_SMALL).grid(row=0, column=2, sticky="e")

    def _create_faceplates(self) -> None:
        placement = {
            "LeftFront": (0.08, 0.18),
            "LeftRear": (0.08, 0.72),
            "RightFront": (0.73, 0.18),
            "RightRear": (0.73, 0.72),
        }

        for card in self._vm.faceplates:
            wrap = tk.Frame(
                self.canvas,
                bg=self._FACEPLATE_BG,
                highlightthickness=2,
                highlightbackground=self._FACEPLATE_BORDER,
                padx=14,
                pady=10,
                cursor="hand2",
            )
            wrap.grid_columnconfigure(0, weight=1)
            wrap.grid_rowconfigure(2, weight=1)

            header = tk.Frame(wrap, bg=self._FACEPLATE_BG)
            header.grid(row=0, column=0, sticky="ew")
            header.grid_columnconfigure(0, weight=1)

            title = tk.Label(
                header,
                text=card.title,
                bg=self._FACEPLATE_BG,
                fg="#FFFFFF",
                font=("Helvetica", 12, "bold"),
                anchor="w",
            )
            title.grid(row=0, column=0, sticky="w")

            badge = tk.Label(
                header,
                text=card.badge,
                bg="#1A3A5C",
                fg="#00BFFF",
                font=("Helvetica", 10, "bold"),
                padx=6,
                pady=2,
            )
            badge.grid(row=0, column=1, sticky="e", padx=(8, 0))

            indicators = tk.Frame(wrap, bg=self._FACEPLATE_BG)
            indicators.grid(row=1, column=0, sticky="ew", pady=(8, 8))
            indicators.grid_columnconfigure(0, weight=1)
            indicators.grid_columnconfigure(1, weight=1)

            ready_group = tk.Frame(indicators, bg=self._FACEPLATE_BG)
            ready_group.grid(row=0, column=0, sticky="w")
            ready_led = tk.Canvas(ready_group, width=12, height=12, bg=self._FACEPLATE_BG, highlightthickness=0, bd=0)
            ready_led.grid(row=0, column=0, padx=(0, 5))
            ready_led_id = ready_led.create_oval(1, 1, 11, 11, fill=self._FACEPLATE_LED_OFF, outline="")
            ready_label = tk.Label(ready_group, text="READY", bg=self._FACEPLATE_BG, fg=self._FACEPLATE_LABEL_OFF, font=("Helvetica", 11, "bold"))
            ready_label.grid(row=0, column=1, sticky="w")

            fault_group = tk.Frame(indicators, bg=self._FACEPLATE_BG)
            fault_group.grid(row=0, column=1, sticky="e")
            fault_led = tk.Canvas(fault_group, width=12, height=12, bg=self._FACEPLATE_BG, highlightthickness=0, bd=0)
            fault_led.grid(row=0, column=0, padx=(0, 5))
            fault_led_id = fault_led.create_oval(1, 1, 11, 11, fill=self._FACEPLATE_LED_OFF, outline="")
            fault_label = tk.Label(fault_group, text="FAULT", bg=self._FACEPLATE_BG, fg=self._FACEPLATE_LABEL_OFF, font=("Helvetica", 11))
            fault_label.grid(row=0, column=1, sticky="w")

            safety_box = tk.Frame(
                wrap,
                bg=self._FACEPLATE_SAFETY_OK_BG,
                highlightthickness=1,
                highlightbackground=self._FACEPLATE_SAFETY_OK_BORDER,
                padx=8,
                pady=6,
            )
            safety_box.grid(row=2, column=0, sticky="nsew")
            safety_row = tk.Frame(safety_box, bg=self._FACEPLATE_SAFETY_OK_BG)
            safety_row.pack(anchor="center")
            safety_label = tk.Label(safety_row, text="SAFETY:", bg=self._FACEPLATE_SAFETY_OK_BG, fg=self._FACEPLATE_READY, font=("Helvetica", 11, "bold"))
            safety_label.grid(row=0, column=0, padx=(0, 8))
            safety_led = tk.Canvas(safety_row, width=12, height=12, bg=self._FACEPLATE_SAFETY_OK_BG, highlightthickness=0, bd=0)
            safety_led.grid(row=0, column=1, padx=(0, 5))
            safety_led_id = safety_led.create_oval(1, 1, 11, 11, fill=self._FACEPLATE_READY, outline="")
            safety_status = tk.Label(safety_row, text="OK", bg=self._FACEPLATE_SAFETY_OK_BG, fg=self._FACEPLATE_READY, font=("Helvetica", 12, "bold"))
            safety_status.grid(row=0, column=2)

            footer = tk.Frame(wrap, bg=self._FACEPLATE_BG)
            footer.grid(row=3, column=0, sticky="ew", pady=(8, 0))
            footer.grid_columnconfigure(0, weight=1)

            gantry_index = tk.Label(footer, text=card.gantry_index, bg=self._FACEPLATE_BG, fg=self._FACEPLATE_LABEL_OFF, font=("Helvetica", 10))
            gantry_index.grid(row=0, column=0, sticky="w")

            status_chip = tk.Label(
                footer,
                text=card.status_text,
                bg=self._FACEPLATE_CHIP_READY_BG if card.is_ready else self._FACEPLATE_BG,
                fg=self._FACEPLATE_READY if card.is_ready else self._FACEPLATE_LABEL_OFF,
                font=("Helvetica", 9, "bold"),
                padx=6,
                pady=2,
            )
            status_chip.grid(row=0, column=1, sticky="e")

            self._bind_faceplate_click(wrap, card.route_key)
            for widget in (header, title, badge, indicators, ready_group, ready_led, ready_label, fault_group, fault_led, fault_label, safety_box, safety_row, safety_label, safety_led, safety_status, footer, gantry_index, status_chip):
                self._bind_faceplate_click(widget, card.route_key)

            item = self.canvas.create_window(0, 0, anchor="nw", window=wrap)
            self._faceplate_widgets[card.route_key] = {
                "item": item,
                "wrap": wrap,
                "header": header,
                "badge": badge,
                "title": title,
                "indicators": indicators,
                "ready_group": ready_group,
                "ready_led": ready_led,
                "ready_led_id": ready_led_id,
                "ready_label": ready_label,
                "fault_group": fault_group,
                "fault_led": fault_led,
                "fault_led_id": fault_led_id,
                "fault_label": fault_label,
                "safety_box": safety_box,
                "safety_row": safety_row,
                "safety_label": safety_label,
                "safety_led": safety_led,
                "safety_led_id": safety_led_id,
                "safety_status": safety_status,
                "footer": footer,
                "gantry_index": gantry_index,
                "status_chip": status_chip,
                "rx": placement[card.route_key][0],
                "ry": placement[card.route_key][1],
            }

    def _bind_faceplate_click(self, widget: tk.Widget, route_key: str) -> None:
        widget.bind("<Button-1>", lambda _event, key=route_key: self._on_open_axis(key), add="+")
        widget.bind("<Enter>", lambda _event, key=route_key: self._set_faceplate_hover(key, True), add="+")
        widget.bind("<Leave>", lambda _event, key=route_key: self._set_faceplate_hover(key, False), add="+")
        widget.bind("<ButtonPress-1>", lambda _event, key=route_key: self._set_faceplate_pressed(key, True), add="+")
        widget.bind("<ButtonRelease-1>", lambda _event, key=route_key: self._set_faceplate_pressed(key, False), add="+")

    def _set_faceplate_hover(self, route_key: str, is_hovered: bool) -> None:
        widgets = self._faceplate_widgets.get(route_key)
        if not widgets or widgets.get("pressed"):
            return
        widgets["hovered"] = is_hovered
        self._apply_faceplate_background(route_key)

    def _set_faceplate_pressed(self, route_key: str, is_pressed: bool) -> None:
        widgets = self._faceplate_widgets.get(route_key)
        if not widgets:
            return
        widgets["pressed"] = is_pressed
        self._apply_faceplate_background(route_key)

    def _apply_faceplate_background(self, route_key: str) -> None:
        widgets = self._faceplate_widgets.get(route_key)
        if not widgets:
            return
        bg = self._FACEPLATE_BG
        if widgets.get("pressed"):
            bg = self._FACEPLATE_PRESS_BG
        elif widgets.get("hovered"):
            bg = self._FACEPLATE_HOVER_BG

        for key in ("wrap", "header", "title", "indicators", "ready_group", "ready_label", "fault_group", "fault_label", "footer", "gantry_index"):
            widget = widgets.get(key)
            if isinstance(widget, (tk.Frame, tk.Label)):
                widget.configure(bg=bg)

        for key in ("ready_led", "fault_led"):
            widget = widgets.get(key)
            if isinstance(widget, tk.Canvas):
                widget.configure(bg=bg)

    def _on_open_axis(self, route_key: str) -> None:
        self._vm.navigate_faceplate(route_key)

    def _load_background_image(self) -> None:
        path = Path(__file__).resolve().parents[1] / "resources" / "TopViewCar.png"
        if not path.exists():
            return
        try:
            self._bg_image_source = tk.PhotoImage(file=str(path))
        except tk.TclError:
            self._bg_image_source = None

    def _on_canvas_resize(self, _event) -> None:
        self._draw_background()
        self._layout_faceplates()

    def _draw_background(self) -> None:
        self.canvas.delete("bg")
        if self._bg_image_source is None:
            return

        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)
        src_w = max(self._bg_image_source.width(), 1)
        src_h = max(self._bg_image_source.height(), 1)

        scale = max((src_w + width - 1) // width, (src_h + height - 1) // height, 1)
        self._bg_image_display = self._bg_image_source.subsample(scale, scale)
        self.canvas.create_image(width // 2, height // 2, image=self._bg_image_display, tags="bg")

    def _layout_faceplates(self) -> None:
        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)
        card_width = min(max(int(width * 0.2), 170), 250)
        card_height = min(max(int(height * 0.25), 145), 190)

        for values in self._faceplate_widgets.values():
            rx = values["rx"]
            ry = values["ry"]
            x = int(width * rx)
            y = int(height * ry)
            self.canvas.coords(values["item"], x, y)
            values["wrap"].configure(width=card_width, height=card_height)

    def _refresh_cards(self) -> None:
        self._vm.refresh_status()
        for card in self._vm.faceplates:
            widgets = self._faceplate_widgets.get(card.route_key)
            if not widgets:
                continue

            border_color = self._FACEPLATE_FAULT if card.has_fault else (self._FACEPLATE_WARN if not card.is_safety_ok else (self._FACEPLATE_READY if card.is_ready else self._FACEPLATE_BORDER))
            widgets["wrap"].configure(highlightbackground=border_color)

            ready_color = self._FACEPLATE_READY if card.is_ready and not card.has_fault else self._FACEPLATE_LED_OFF
            widgets["ready_led"].itemconfigure(widgets["ready_led_id"], fill=ready_color)
            widgets["ready_label"].configure(fg=self._FACEPLATE_READY if card.is_ready and not card.has_fault else self._FACEPLATE_LABEL_OFF)

            fault_color = self._FACEPLATE_FAULT if card.has_fault else self._FACEPLATE_LED_OFF
            widgets["fault_led"].itemconfigure(widgets["fault_led_id"], fill=fault_color)
            widgets["fault_label"].configure(fg=self._FACEPLATE_FAULT if card.has_fault else self._FACEPLATE_LABEL_OFF)

            safety_bg = self._FACEPLATE_SAFETY_OK_BG if card.is_safety_ok else self._FACEPLATE_SAFETY_ERR_BG
            safety_border = self._FACEPLATE_SAFETY_OK_BORDER if card.is_safety_ok else self._FACEPLATE_SAFETY_ERR_BORDER
            safety_fg = self._FACEPLATE_READY if card.is_safety_ok else self._FACEPLATE_FAULT
            widgets["safety_box"].configure(bg=safety_bg, highlightbackground=safety_border)
            widgets["safety_row"].configure(bg=safety_bg)
            widgets["safety_label"].configure(bg=safety_bg, fg=self._FACEPLATE_READY if card.is_safety_ok else self._FACEPLATE_WARN)
            widgets["safety_led"].configure(bg=safety_bg)
            widgets["safety_led"].itemconfigure(widgets["safety_led_id"], fill=safety_fg)
            widgets["safety_status"].configure(bg=safety_bg, fg=safety_fg, text="OK" if card.is_safety_ok else "NOT OK")

            chip_bg = self._FACEPLATE_CHIP_FAULT_BG if card.has_fault else (self._FACEPLATE_BUSY_BG if card.is_busy else (self._FACEPLATE_CHIP_READY_BG if card.is_ready else self._FACEPLATE_BG))
            chip_fg = self._FACEPLATE_FAULT if card.has_fault else (COLORS["accent"] if card.is_busy else (self._FACEPLATE_READY if card.is_ready else self._FACEPLATE_LABEL_OFF))
            widgets["status_chip"].configure(text=card.status_text, bg=chip_bg, fg=chip_fg)

            self._apply_faceplate_background(card.route_key)
        self.footer_status.configure(text=self._vm.page_status_text)
