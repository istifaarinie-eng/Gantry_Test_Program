import tkinter as tk

from app.theme import COLORS, FONT_BODY, FONT_SMALL, FONT_TITLE
from app.viewmodels.gantry_axis_viewmodel import GantryAxisViewModel


class GantryAxisPage(tk.Frame):
    title = "Gantry Axis"
    _REFRESH_MS = 750

    def __init__(self, parent: tk.Misc, view_model: GantryAxisViewModel) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._vm = view_model
        self._refresh_job: str | None = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._axis_buttons: list[tk.Button] = []

        self._build_header()
        self._build_content()
        self._build_status_bar()
        self._refresh_ui()

    def on_show(self) -> None:
        self._schedule_refresh()
        self._refresh_ui()

    def destroy(self) -> None:
        self._cancel_refresh()
        super().destroy()

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=10,
            pady=8,
        )
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 6))
        header.grid_columnconfigure(2, weight=1)

        tk.Button(
            header,
            text="<- Back",
            command=self._on_back,
            bg=COLORS["panel_alt"],
            fg=COLORS["accent"],
            activebackground=COLORS["panel_alt"],
            activeforeground=COLORS["accent"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            cursor="hand2",
            padx=10,
            pady=6,
        ).grid(row=0, column=0, sticky="w")

        self.badge = tk.Label(
            header,
            text="",
            bg=COLORS["accent"],
            fg=COLORS["panel"],
            font=("Helvetica", 10, "bold"),
            padx=8,
            pady=4,
        )
        self.badge.grid(row=0, column=1, sticky="w", padx=(10, 8))

        self.page_title = tk.Label(
            header,
            text="",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Helvetica", 13, "bold"),
        )
        self.page_title.grid(row=0, column=2, sticky="w")

        self.connection_label = tk.Label(
            header,
            text="",
            bg=COLORS["panel"],
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        )
        self.connection_label.grid(row=0, column=3, sticky="e")

    def _build_content(self) -> None:
        body = tk.Frame(self, bg=COLORS["bg"])
        body.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        body.grid_columnconfigure(0, weight=0, minsize=320)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self.left = tk.Frame(
            body,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        self.left.grid(row=0, column=0, sticky="nsew")
        self.left.grid_columnconfigure(0, weight=1)
        self.left.grid_rowconfigure(0, weight=1)

        self.left_canvas = tk.Canvas(
            self.left,
            bg=COLORS["panel"],
            highlightthickness=0,
            bd=0,
        )
        self.left_canvas.grid(row=0, column=0, sticky="nsew")

        self.left_scrollbar = tk.Scrollbar(self.left, orient="vertical", command=self.left_canvas.yview)
        self.left_scrollbar.grid(row=0, column=1, sticky="ns")
        self.left_canvas.configure(yscrollcommand=self.left_scrollbar.set)

        self.left_content = tk.Frame(
            self.left,
            bg=COLORS["panel"],
            padx=12,
            pady=12,
        )
        self.left_content.grid_columnconfigure(0, weight=1)
        self._left_canvas_window = self.left_canvas.create_window((0, 0), window=self.left_content, anchor="nw")
        self.left_content.bind("<Configure>", self._on_left_content_configure)
        self.left_canvas.bind("<Configure>", self._on_left_canvas_configure)
        self.left_canvas.bind("<Enter>", self._bind_left_mousewheel)
        self.left_canvas.bind("<Leave>", self._unbind_left_mousewheel)

        self.right = tk.Frame(
            body,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=12,
            pady=12,
        )
        self.right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self.right.grid_columnconfigure(0, weight=1)

        self._build_left_panel()
        self._build_right_panel()

    def _build_status_bar(self) -> None:
        status_bar = tk.Frame(
            self,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=10,
            pady=6,
        )
        status_bar.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 8))
        status_bar.grid_columnconfigure(4, weight=1)

        self.status_dot = tk.Canvas(status_bar, width=10, height=10, bg=COLORS["panel"], highlightthickness=0, bd=0)
        self.status_dot.grid(row=0, column=0, sticky="w")
        self._status_dot_id = self.status_dot.create_oval(1, 1, 9, 9, fill=COLORS["accent"], outline="")

        self.status_servo_pill = tk.Label(status_bar, text="SRV OFF", bg="#2A1A1A", fg=COLORS["danger"], font=("Helvetica", 10, "bold"), padx=6, pady=2)
        self.status_servo_pill.grid(row=0, column=1, sticky="w", padx=(8, 0))

        self.status_homed_pill = tk.Label(status_bar, text="NOT HOMED", bg="#2A1A1A", fg=COLORS["danger"], font=("Helvetica", 10, "bold"), padx=6, pady=2)
        self.status_homed_pill.grid(row=0, column=2, sticky="w", padx=(4, 0))

        self.status_motion_pill = tk.Label(status_bar, text="IN MOTION", bg="#1A2A3A", fg=COLORS["accent"], font=("Helvetica", 10, "bold"), padx=6, pady=2)
        self.status_motion_pill.grid(row=0, column=3, sticky="w", padx=(4, 0))

        self.status_command = tk.Label(status_bar, text="", bg=COLORS["panel"], fg=COLORS["text_muted"], font=FONT_SMALL, anchor="w")
        self.status_command.grid(row=0, column=4, sticky="ew", padx=(10, 0))

        self.status_axis = tk.Label(status_bar, text="", bg=COLORS["panel"], fg=COLORS["text"], font=("Helvetica", 10, "bold"))
        self.status_axis.grid(row=0, column=5, sticky="e")

    def _build_left_panel(self) -> None:
        self.axis_selector = tk.Frame(self.left_content, bg=COLORS["panel"])
        self.axis_selector.grid(row=0, column=0, sticky="ew")

        tk.Label(
            self.left_content,
            text="Axis Basic Control",
            bg=COLORS["panel"],
            fg=COLORS["accent"],
            font=("Helvetica", 12, "bold"),
        ).grid(row=1, column=0, sticky="w", pady=(10, 8))

        self.servo_error_banner = tk.Frame(
            self.left_content,
            bg="#3A1A1A",
            highlightthickness=1,
            highlightbackground=COLORS["danger"],
            padx=8,
            pady=6,
        )
        self.servo_error_banner.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self.servo_error_banner.grid_remove()
        self.servo_error_banner.grid_columnconfigure(1, weight=1)

        self.servo_error_dot = tk.Canvas(
            self.servo_error_banner,
            width=8,
            height=8,
            bg="#3A1A1A",
            highlightthickness=0,
            bd=0,
        )
        self.servo_error_dot.grid(row=0, column=0, sticky="nw", pady=(4, 0))
        self.servo_error_dot.create_oval(1, 1, 7, 7, fill=COLORS["danger"], outline="")

        self.servo_error_label = tk.Label(
            self.servo_error_banner,
            text="",
            bg="#3A1A1A",
            fg=COLORS["danger"],
            font=FONT_SMALL,
            justify="left",
            wraplength=230,
        )
        self.servo_error_label.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        servo_row = tk.Frame(self.left_content, bg=COLORS["panel_alt"])
        servo_row.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        servo_row.grid_columnconfigure(0, weight=1)
        servo_row.configure(highlightthickness=1, highlightbackground=COLORS["border"], padx=10, pady=8)

        servo_text = tk.Frame(servo_row, bg=COLORS["panel_alt"])
        servo_text.grid(row=0, column=0, sticky="w")

        tk.Label(
            servo_text,
            text="Servo Motor",
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            font=("Helvetica", 12, "bold"),
        ).grid(row=0, column=0, sticky="w")

        self.servo_state_label = tk.Label(
            servo_text,
            text="Inactive",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        )
        self.servo_state_label.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.servo_label = tk.Label(
            servo_row,
            text="",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        )
        self.servo_label.grid(row=1, column=0, sticky="w", pady=(8, 0))

        self.servo_toggle = tk.Canvas(
            servo_row,
            width=68,
            height=34,
            bg=COLORS["panel_alt"],
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.servo_toggle.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))
        self.servo_toggle.bind("<Button-1>", lambda _event: self._on_toggle_servo())
        self._servo_toggle_parts = {
            "track": self.servo_toggle.create_rectangle(4, 4, 64, 30, fill=COLORS["danger"], outline=COLORS["danger"], width=1),
            "left_cap": self.servo_toggle.create_oval(4, 4, 30, 30, fill=COLORS["danger"], outline=COLORS["danger"]),
            "right_cap": self.servo_toggle.create_oval(38, 4, 64, 30, fill=COLORS["danger"], outline=COLORS["danger"]),
            "knob": self.servo_toggle.create_oval(7, 7, 27, 27, fill="#FFFFFF", outline="#FFFFFF"),
            "label": self.servo_toggle.create_text(48, 17, text="OFF", fill="#FFFFFF", font=("Helvetica", 8, "bold")),
        }

        controls = tk.Frame(self.left_content, bg=COLORS["panel"])
        controls.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        controls.grid_columnconfigure(0, weight=1)
        controls.grid_columnconfigure(1, weight=1)

        tk.Button(
            controls,
            text="HOME AXIS",
            command=self._on_home,
            bg=COLORS["accent"],
            fg=COLORS["panel"],
            activebackground=COLORS["accent_hover"],
            activeforeground=COLORS["panel"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            pady=8,
            cursor="hand2",
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        tk.Button(
            controls,
            text="STOP AXIS",
            command=self._on_stop,
            bg=COLORS["warning"],
            fg=COLORS["text"],
            activebackground=COLORS["warning_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            pady=8,
            cursor="hand2",
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        tk.Button(
            self.left_content,
            text="RESET FAULT",
            command=self._on_reset_fault,
            bg=COLORS["danger"],
            fg=COLORS["text"],
            activebackground=COLORS["danger_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            pady=8,
            cursor="hand2",
        ).grid(row=5, column=0, sticky="ew", pady=(0, 8))

        status_box = tk.Frame(self.left_content, bg=COLORS["panel_alt"], padx=10, pady=10)
        status_box.grid(row=6, column=0, sticky="nsew")
        status_box.grid_columnconfigure(0, weight=1)

        tk.Label(
            status_box,
            text="AXIS STATUS",
            bg=COLORS["panel_alt"],
            fg=COLORS["accent"],
            font=("Helvetica", 10, "bold"),
        ).grid(row=0, column=0, sticky="w")

        self.status_tiles = tk.Frame(status_box, bg=COLORS["panel_alt"])
        self.status_tiles.grid(row=1, column=0, sticky="ew", pady=(8, 8))
        self.status_tiles.grid_columnconfigure(0, weight=1)
        self.status_tiles.grid_columnconfigure(1, weight=1)

        self._status_widgets: dict[str, dict[str, tk.Widget]] = {}
        tile_specs = [
            ("servo", 0, 0, "SERVO"),
            ("homed", 0, 1, "HOMED"),
            ("fault", 1, 0, "FAULT"),
            ("motion", 1, 1, "MOTION"),
        ]
        for key, row, column, title in tile_specs:
            self._status_widgets[key] = self._create_status_tile(self.status_tiles, row, column, title)

        tk.Frame(status_box, bg=COLORS["border"], height=1).grid(row=2, column=0, sticky="ew", pady=(0, 8))

        metrics = tk.Frame(status_box, bg=COLORS["panel_alt"])
        metrics.grid(row=3, column=0, sticky="ew")
        metrics.grid_columnconfigure(0, weight=1)
        metrics.grid_columnconfigure(2, weight=1)

        position_block = tk.Frame(metrics, bg=COLORS["panel_alt"])
        position_block.grid(row=0, column=0, sticky="ew")
        tk.Label(
            position_block,
            text="POSITION",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        ).grid(row=0, column=0, sticky="w")
        self.position_label = tk.Label(position_block, text="Position", bg=COLORS["panel_alt"], fg=COLORS["text"], font=FONT_BODY)
        self.position_label.grid(row=1, column=0, sticky="w", pady=(2, 0))

        tk.Frame(metrics, bg=COLORS["border"], width=1).grid(row=0, column=1, sticky="ns", padx=8)

        velocity_block = tk.Frame(metrics, bg=COLORS["panel_alt"])
        velocity_block.grid(row=0, column=2, sticky="ew")
        tk.Label(
            velocity_block,
            text="VELOCITY",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_muted"],
            font=FONT_SMALL,
        ).grid(row=0, column=0, sticky="w")
        self.velocity_label = tk.Label(velocity_block, text="Velocity", bg=COLORS["panel_alt"], fg=COLORS["text"], font=FONT_BODY)
        self.velocity_label.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.fault_label = tk.Label(status_box, text="Fault", bg=COLORS["panel_alt"], fg=COLORS["text_muted"], font=FONT_SMALL)
        self.fault_label.grid(row=4, column=0, sticky="w", pady=(8, 0))

    def _build_right_panel(self) -> None:
        tk.Label(
            self.right,
            text="Axis Motion Commands",
            bg=COLORS["panel"],
            fg=COLORS["accent"],
            font=("Helvetica", 12, "bold"),
        ).grid(row=0, column=0, sticky="w")

        move_panel = tk.Frame(
            self.right,
            bg=COLORS["panel_alt"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=10,
            pady=8,
        )
        move_panel.grid(row=1, column=0, sticky="ew", pady=(8, 6))

        form = tk.Frame(move_panel, bg=COLORS["panel_alt"])
        form.grid(row=0, column=0, sticky="ew")
        form.grid_columnconfigure(1, weight=1)

        tk.Label(form, text="Move Control", bg=COLORS["panel_alt"], fg=COLORS["text"], font=("Helvetica", 12, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 8))

        mode = tk.Frame(form, bg=COLORS["panel_alt"])
        mode.grid(row=0, column=1, sticky="e", pady=(0, 8))
        self.mode_var = tk.StringVar(value="ABS")

        self.mode_abs_btn = tk.Button(mode, text="ABS", command=lambda: self._set_move_mode("ABS"), relief="flat", bd=0, padx=12, pady=5, font=FONT_SMALL, cursor="hand2")
        self.mode_abs_btn.pack(side="left")
        self.mode_rel_btn = tk.Button(mode, text="REL", command=lambda: self._set_move_mode("REL"), relief="flat", bd=0, padx=12, pady=5, font=FONT_SMALL, cursor="hand2")
        self.mode_rel_btn.pack(side="left", padx=(8, 0))

        inputs = tk.Frame(form, bg=COLORS["panel_alt"])
        inputs.grid(row=1, column=0, columnspan=2, sticky="ew")
        inputs.grid_columnconfigure(0, weight=1)
        inputs.grid_columnconfigure(1, weight=1)
        inputs.grid_columnconfigure(2, weight=1)

        self.position_entry = self._entry_row(inputs, 0, "Position/Delta (mm)", "0.0")
        self.velocity_entry = self._entry_row(inputs, 0, "Velocity (mm/s)", "100.0", column=1)
        self.accel_entry = self._entry_row(inputs, 0, "Acceleration (mm/s2)", "100.0", column=2)

        tk.Button(
            move_panel,
            text="SUBMIT MOVE",
            command=self._on_submit_move,
            bg=COLORS["success"],
            fg=COLORS["panel"],
            activebackground="#7CCA7F",
            activeforeground=COLORS["panel"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            pady=8,
            cursor="hand2",
        ).grid(row=1, column=0, sticky="ew", pady=(10, 0))

        jog_panel = tk.Frame(
            self.right,
            bg=COLORS["panel_alt"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=12,
            pady=10,
        )
        jog_panel.grid(row=2, column=0, sticky="nsew", pady=(6, 0))
        jog_panel.grid_columnconfigure(0, weight=1)
        jog_panel.grid_rowconfigure(2, weight=1)

        tk.Label(jog_panel, text="Manual Jog Control", bg=COLORS["panel_alt"], fg=COLORS["text"], font=("Helvetica", 12, "bold")).grid(row=0, column=0, sticky="n", pady=(0, 8))

        jog_row = tk.Frame(jog_panel, bg=COLORS["panel_alt"])
        jog_row.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        jog_row.grid_columnconfigure(1, weight=1)

        self.jog_toggle_btn = tk.Button(
            jog_row,
            text="ENABLE JOG",
            command=self._on_toggle_jog,
            bg=COLORS["success"],
            fg=COLORS["text"],
            activebackground="#7CCA7F",
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            padx=12,
            pady=8,
            cursor="hand2",
        )
        self.jog_toggle_btn.grid(row=0, column=0, sticky="w")

        tk.Button(
            jog_row,
            text="RESET FAULT",
            command=self._on_reset_fault,
            bg=COLORS["danger"],
            fg=COLORS["text"],
            activebackground=COLORS["danger_hover"],
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            font=FONT_BODY,
            padx=12,
            pady=8,
            cursor="hand2",
        ).grid(row=0, column=1, sticky="e")

        jog_controls = tk.Frame(jog_panel, bg=COLORS["panel_alt"])
        jog_controls.grid(row=2, column=0, sticky="nsew")
        jog_controls.grid_columnconfigure(0, weight=1)
        jog_controls.grid_columnconfigure(1, weight=1)

        self.jog_neg_btn = tk.Button(
            jog_controls,
            text="-- JOG Rev",
            bg="#8F5420",
            fg=COLORS["text"],
            activebackground="#A86423",
            activeforeground=COLORS["text"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground="#C98A45",
            font=("Helvetica", 15, "bold"),
            padx=12,
            pady=18,
            cursor="hand2",
        )
        self.jog_neg_btn.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.jog_neg_btn.bind("<ButtonPress-1>", self._on_jog_neg_down)
        self.jog_neg_btn.bind("<ButtonRelease-1>", self._on_jog_up)
        self.jog_neg_btn.bind("<Leave>", self._on_jog_up)

        self.jog_pos_btn = tk.Button(
            jog_controls,
            text="JOG Fwd ++",
            bg="#2D7D46",
            fg=COLORS["panel"],
            activebackground="#389658",
            activeforeground=COLORS["panel"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground="#61B877",
            font=("Helvetica", 15, "bold"),
            padx=12,
            pady=18,
            cursor="hand2",
        )
        self.jog_pos_btn.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.jog_pos_btn.bind("<ButtonPress-1>", self._on_jog_pos_down)
        self.jog_pos_btn.bind("<ButtonRelease-1>", self._on_jog_up)
        self.jog_pos_btn.bind("<Leave>", self._on_jog_up)

        live_readout = tk.Frame(
            jog_panel,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=10,
            pady=8,
        )
        live_readout.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        live_readout.grid_columnconfigure(0, weight=1)
        live_readout.grid_columnconfigure(2, weight=1)

        position_live = tk.Frame(live_readout, bg=COLORS["panel"])
        position_live.grid(row=0, column=0, sticky="ew")
        tk.Label(position_live, text="Position", bg=COLORS["panel"], fg=COLORS["text_muted"], font=FONT_SMALL).grid(row=0, column=0)
        self.position_live_label = tk.Label(position_live, text="", bg=COLORS["panel"], fg=COLORS["text"], font=("Helvetica", 15, "bold"))
        self.position_live_label.grid(row=1, column=0, pady=(2, 0))

        tk.Frame(live_readout, bg=COLORS["border"], width=1).grid(row=0, column=1, sticky="ns", padx=8)

        velocity_live = tk.Frame(live_readout, bg=COLORS["panel"])
        velocity_live.grid(row=0, column=2, sticky="ew")
        tk.Label(velocity_live, text="Velocity", bg=COLORS["panel"], fg=COLORS["text_muted"], font=FONT_SMALL).grid(row=0, column=0)
        self.velocity_live_label = tk.Label(velocity_live, text="", bg=COLORS["panel"], fg=COLORS["text"], font=("Helvetica", 15, "bold"))
        self.velocity_live_label.grid(row=1, column=0, pady=(2, 0))

    def _entry_row(self, parent: tk.Misc, row: int, label: str, default: str, column: int = 0) -> tk.Entry:
        block = tk.Frame(parent, bg=parent.cget("bg"))
        block.grid(row=row, column=column, sticky="ew", padx=(0 if column == 0 else 4, 0), pady=4)
        tk.Label(block, text=label, bg=parent.cget("bg"), fg=COLORS["text_muted"], font=FONT_SMALL).grid(row=0, column=0, sticky="w", pady=(0, 2))
        entry = tk.Entry(
            block,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
            font=FONT_BODY,
        )
        entry.insert(0, default)
        entry.grid(row=1, column=0, sticky="ew")
        block.grid_columnconfigure(0, weight=1)
        return entry

    def _create_status_tile(self, parent: tk.Misc, row: int, column: int, title: str) -> dict[str, tk.Widget]:
        tile = tk.Frame(
            parent,
            bg=COLORS["panel"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            padx=8,
            pady=6,
        )
        tile.grid(row=row, column=column, sticky="nsew", padx=3, pady=3)

        tk.Label(tile, text=title, bg=tile.cget("bg"), fg=COLORS["text_muted"], font=FONT_SMALL).grid(row=0, column=0, sticky="w")

        value_row = tk.Frame(tile, bg=tile.cget("bg"))
        value_row.grid(row=1, column=0, sticky="w", pady=(4, 0))

        dot = tk.Canvas(value_row, width=10, height=10, bg=value_row.cget("bg"), highlightthickness=0, bd=0)
        dot.grid(row=0, column=0, sticky="w")
        dot_id = dot.create_oval(1, 1, 9, 9, fill=COLORS["text_muted"], outline="")

        value = tk.Label(value_row, text="", bg=value_row.cget("bg"), fg=COLORS["text"], font=("Helvetica", 11, "bold"))
        value.grid(row=0, column=1, sticky="w", padx=(5, 0))

        return {"tile": tile, "dot": dot, "dot_id": dot_id, "value": value, "title_row": value_row}

    def _tile_palette(self, is_ok: bool, is_alert: bool = False) -> tuple[str, str, str]:
        if is_alert:
            return "#2A1316", COLORS["danger"], COLORS["danger"]
        if is_ok:
            return "#13251B", COLORS["success"], COLORS["success"]
        return COLORS["panel"], COLORS["border"], COLORS["text_muted"]

    def _apply_status_tile(self, key: str, value_text: str, *, is_ok: bool, is_alert: bool = False) -> None:
        palette_bg, palette_border, palette_fg = self._tile_palette(is_ok, is_alert)
        widgets = self._status_widgets[key]
        tile = widgets["tile"]
        dot = widgets["dot"]
        value = widgets["value"]
        title_row = widgets["title_row"]

        tile.configure(bg=palette_bg, highlightbackground=palette_border)
        title_row.configure(bg=palette_bg)
        dot.configure(bg=palette_bg)
        dot.itemconfigure(widgets["dot_id"], fill=palette_fg)
        value.configure(text=value_text, bg=palette_bg, fg=palette_fg)

        for child in tile.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=palette_bg)

    def _update_servo_toggle(self, servo_enabled: bool) -> None:
        track_color = COLORS["success"] if servo_enabled else COLORS["danger"]
        knob_coords = (41, 7, 61, 27) if servo_enabled else (7, 7, 27, 27)
        label_coords = (21, 17) if servo_enabled else (47, 17)
        label_text = "ON" if servo_enabled else "OFF"

        for item_key in ("track", "left_cap", "right_cap"):
            self.servo_toggle.itemconfigure(self._servo_toggle_parts[item_key], fill=track_color, outline=track_color)

        self.servo_toggle.coords(self._servo_toggle_parts["knob"], *knob_coords)
        self.servo_toggle.coords(self._servo_toggle_parts["label"], *label_coords)
        self.servo_toggle.itemconfigure(self._servo_toggle_parts["label"], text=label_text)

    def _update_status_tiles(self, axis) -> None:
        self._apply_status_tile("servo", "ON" if axis.servo_enabled else "OFF", is_ok=axis.servo_enabled)
        self._apply_status_tile("homed", "YES" if axis.is_homed else "NO", is_ok=axis.is_homed)
        self._apply_status_tile("fault", axis.fault_display, is_ok=not axis.has_fault, is_alert=axis.has_fault)
        self._apply_status_tile("motion", axis.move_complete_display, is_ok=axis.is_move_complete)

    def _cancel_refresh(self) -> None:
        if self._refresh_job is not None:
            self.after_cancel(self._refresh_job)
            self._refresh_job = None

    def _schedule_refresh(self) -> None:
        self._cancel_refresh()
        self._refresh_job = self.after(self._REFRESH_MS, self._periodic_refresh)

    def _periodic_refresh(self) -> None:
        self._refresh_job = None
        if self.winfo_exists() and self.winfo_ismapped():
            self._refresh_ui()
            self._schedule_refresh()

    def _on_left_content_configure(self, _event) -> None:
        self.left_canvas.configure(scrollregion=self.left_canvas.bbox("all"))

    def _on_left_canvas_configure(self, event) -> None:
        self.left_canvas.itemconfigure(self._left_canvas_window, width=event.width)

    def _bind_left_mousewheel(self, _event) -> None:
        self.left_canvas.bind_all("<MouseWheel>", self._on_left_mousewheel)

    def _unbind_left_mousewheel(self, _event) -> None:
        self.left_canvas.unbind_all("<MouseWheel>")

    def _on_left_mousewheel(self, event) -> None:
        if self.left_canvas.winfo_height() < self.left_content.winfo_reqheight():
            self.left_canvas.yview_scroll(int(-event.delta / 120), "units")

    def _apply_jog_button_colors(self, jog_enabled: bool) -> None:
        neg_bg = "#8F5420" if jog_enabled else "#5E432A"
        neg_active = "#A86423" if jog_enabled else "#725135"
        neg_fg = COLORS["text"] if jog_enabled else "#CDBAA7"
        pos_bg = "#2D7D46" if jog_enabled else "#255638"
        pos_active = "#389658" if jog_enabled else "#2D6A44"
        pos_fg = COLORS["panel"] if jog_enabled else "#BCDCC6"

        self.jog_neg_btn.configure(
            bg=neg_bg,
            fg=neg_fg,
            activebackground=neg_active,
            activeforeground=neg_fg,
            disabledforeground=neg_fg,
            highlightbackground="#C98A45" if jog_enabled else "#7A6146",
        )
        self.jog_pos_btn.configure(
            bg=pos_bg,
            fg=pos_fg,
            activebackground=pos_active,
            activeforeground=pos_fg,
            disabledforeground=pos_fg,
            highlightbackground="#61B877" if jog_enabled else "#4D7D5A",
        )

    def _render_axis_selector(self) -> None:
        for widget in self.axis_selector.winfo_children():
            widget.destroy()
        self._axis_buttons.clear()

        for idx, axis in enumerate(self._vm.axes):
            is_active = idx == self._vm.selected_axis_index
            button = tk.Button(
                self.axis_selector,
                text=axis.axis_label,
                command=lambda i=idx: self._on_select_axis(i),
                bg=COLORS["accent"] if is_active else COLORS["panel_alt"],
                fg=COLORS["panel"] if is_active else COLORS["text"],
                activebackground=COLORS["accent_hover"] if is_active else COLORS["panel_alt"],
                activeforeground=COLORS["panel"] if is_active else COLORS["text"],
                relief="flat",
                bd=0,
                padx=6,
                pady=12,
                font=("Helvetica", 12, "bold"),
                cursor="hand2",
                highlightthickness=1,
                highlightbackground=COLORS["accent"] if is_active else COLORS["border"],
            )
            button.grid(row=0, column=idx, sticky="ew", padx=(0, 6))
            self.axis_selector.grid_columnconfigure(idx, weight=1)
            self._axis_buttons.append(button)

    def _set_move_mode(self, mode: str) -> None:
        self.mode_var.set(mode)
        self._on_mode_change()
        self._refresh_ui()

    def _update_move_mode_buttons(self) -> None:
        is_abs = self.mode_var.get() == "ABS"
        self.mode_abs_btn.configure(
            bg=COLORS["panel"] if is_abs else COLORS["border"],
            fg=COLORS["text"],
            activebackground=COLORS["panel" if is_abs else "border"],
            activeforeground=COLORS["text"],
        )
        self.mode_rel_btn.configure(
            bg=COLORS["panel"] if not is_abs else COLORS["border"],
            fg=COLORS["text"],
            activebackground=COLORS["panel" if not is_abs else "border"],
            activeforeground=COLORS["text"],
        )

    def _on_back(self) -> None:
        self._vm.back()

    def _on_select_axis(self, index: int) -> None:
        self._vm.select_axis(index)
        self._refresh_ui()

    def _on_toggle_servo(self) -> None:
        self._vm.toggle_servo()
        self._refresh_ui()

    def _on_home(self) -> None:
        self._vm.home_axis()
        self._refresh_ui()

    def _on_stop(self) -> None:
        self._vm.stop_axis()
        self._refresh_ui()

    def _on_reset_fault(self) -> None:
        self._vm.reset_fault()
        self._refresh_ui()

    def _on_mode_change(self) -> None:
        self._vm.is_move_absolute = self.mode_var.get() == "ABS"

    def _on_submit_move(self) -> None:
        self._sync_motion_inputs()
        self._vm.submit_move()
        self._refresh_ui()

    def _on_toggle_jog(self) -> None:
        self._vm.toggle_jog_enable()
        self._refresh_ui()

    def _on_jog_pos_down(self, _event) -> None:
        self._sync_motion_inputs()
        self._vm.jog_positive_start()
        self._refresh_ui()

    def _on_jog_neg_down(self, _event) -> None:
        self._sync_motion_inputs()
        self._vm.jog_negative_start()
        self._refresh_ui()

    def _on_jog_up(self, _event) -> None:
        self._vm.jog_stop()
        self._refresh_ui()

    def _sync_motion_inputs(self) -> None:
        self._vm.move_position_mm = self._safe_float(self.position_entry.get(), 0.0)
        self._vm.move_velocity_mm_s = self._safe_float(self.velocity_entry.get(), 100.0)
        self._vm.move_accel_mm_s2 = self._safe_float(self.accel_entry.get(), 100.0)

    def _safe_float(self, raw: str, fallback: float) -> float:
        try:
            return float(raw)
        except ValueError:
            return fallback

    def _refresh_ui(self) -> None:
        self._vm.tick()
        self._render_axis_selector()

        axis = self._vm.selected_axis
        self.title = self._vm.page_title
        self.badge.configure(text=self._vm.gantry_badge, bg=self._vm.accent_hex)
        self.page_title.configure(text=self._vm.page_title)

        self.connection_label.configure(
            text="Connected" if self._vm.is_connected() else "Disconnected",
            fg=COLORS["success"] if self._vm.is_connected() else COLORS["danger"],
        )

        if axis.has_servo_error:
            self.servo_error_label.configure(text=axis.servo_error_message)
            self.servo_error_banner.grid()
        else:
            self.servo_error_banner.grid_remove()

        self.servo_label.configure(
            text=f"Axis: {axis.axis_name}",
            fg=COLORS["success"] if axis.servo_enabled else COLORS["text_muted"],
        )
        self.servo_state_label.configure(
            text="Active" if axis.servo_enabled else "Inactive",
            fg=COLORS["success"] if axis.servo_enabled else COLORS["text_muted"],
        )
        self._update_servo_toggle(axis.servo_enabled)

        self._update_status_tiles(axis)
        self._update_move_mode_buttons()

        self.position_label.configure(text=f"Position: {axis.position_display}")
        self.velocity_label.configure(text=f"Velocity: {axis.velocity_display}")
        self.position_live_label.configure(text=axis.position_display)
        self.velocity_live_label.configure(text=axis.velocity_display)
        self.fault_label.configure(
            text=f"Fault: {axis.fault_display}",
            fg=COLORS["danger"] if axis.has_fault else COLORS["text_muted"],
        )

        self.jog_toggle_btn.configure(
            text="DISABLE JOG" if axis.is_jog_enabled else "ENABLE JOG",
            bg=COLORS["danger"] if axis.is_jog_enabled else COLORS["success"],
            fg=COLORS["text"],
            activebackground=COLORS["danger_hover"] if axis.is_jog_enabled else "#7CCA7F",
        )

        jog_enabled = axis.is_jog_enabled and axis.servo_enabled
        self.jog_neg_btn.configure(state="normal" if jog_enabled else "disabled")
        self.jog_pos_btn.configure(state="normal" if jog_enabled else "disabled")
        self._apply_jog_button_colors(jog_enabled)

        self.status_dot.itemconfigure(self._status_dot_id, fill=COLORS["success"] if self._vm.is_connected() else COLORS["warning"])
        self.status_servo_pill.configure(
            text="SRV ON" if axis.servo_enabled else "SRV OFF",
            bg="#1A3A24" if axis.servo_enabled else "#2A1A1A",
            fg=COLORS["success"] if axis.servo_enabled else COLORS["danger"],
        )
        self.status_homed_pill.configure(
            text="HOMED" if axis.is_homed else "NOT HOMED",
            bg="#1A3A24" if axis.is_homed else "#2A1A1A",
            fg=COLORS["success"] if axis.is_homed else COLORS["danger"],
        )
        self.status_motion_pill.configure(
            text="MOVE OK" if axis.is_move_complete else "IN MOTION",
            bg="#1A3A24" if axis.is_move_complete else "#1A2A3A",
            fg=COLORS["success"] if axis.is_move_complete else COLORS["accent"],
        )
        self.status_command.configure(text=self._vm.last_command_status)
        self.status_axis.configure(text=f"[ {axis.axis_name} ]")
