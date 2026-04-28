import tkinter as tk
from tkinter import ttk

from app.components.sidebar import Sidebar
from app.components.topbar import Topbar
from app.pages.dashboard_page import DashboardPage
from app.pages.gantry_axis_page import GantryAxisPage
from app.pages.gantry_module_page import GantryModulePage
from app.pages.home_page import HomePage
from app.pages.robot_module_page import RobotModulePage
from app.pages.settings_page import SettingsPage
from app.pages.vacuum_module_page import VacuumModulePage
from app.services.module_grpc_service import ModuleGrpcService
from app.services.navigation_service import NavigationService
from app.theme import COLORS, FONT_TITLE, SIDEBAR_WIDTH, TOPBAR_HEIGHT
from app.viewmodels.gantry_axis_viewmodel import GantryAxisViewModel
from app.viewmodels.gantry_module_page_viewmodel import GantryModulePageViewModel
from app.viewmodels.module_main_viewmodel import ModuleMainViewModel


class MainWindow(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("LINUX UI")
        self.geometry("1200x760")
        self.minsize(900, 560)
        self.configure(bg=COLORS["bg"])

        self.navigation = NavigationService()
        self.navigation.on_change(self.show_page)
        self.module_grpc_service = ModuleGrpcService()
        self.module_main_vm = ModuleMainViewModel(self.navigation, self.module_grpc_service)
        self.gantry_module_vm = GantryModulePageViewModel(self.navigation, self.module_grpc_service)
        self.gantry_axis_vm = GantryAxisViewModel(self.navigation, self.module_grpc_service)

        self._configure_styles()
        self._build_layout()
        self._build_pages()

        self.show_page("home")

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["panel"], borderwidth=1, relief="solid")
        style.configure("ContentTitle.TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=FONT_TITLE)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = Sidebar(
            self,
            width=SIDEBAR_WIDTH,
            on_select=self.navigation.navigate,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        self.content_shell = tk.Frame(self, bg=COLORS["bg"])
        self.content_shell.grid(row=0, column=1, sticky="nsew")
        self.content_shell.grid_columnconfigure(0, weight=1)
        self.content_shell.grid_rowconfigure(1, weight=1)

        self.topbar = Topbar(self.content_shell, height=TOPBAR_HEIGHT)
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.grid_propagate(False)

        self.page_container = tk.Frame(self.content_shell, bg=COLORS["bg"])
        self.page_container.grid(row=1, column=0, sticky="nsew", padx=16, pady=(8, 16))
        self.page_container.grid_rowconfigure(0, weight=1)
        self.page_container.grid_columnconfigure(0, weight=1)

    def _build_pages(self) -> None:
        self.pages = {
            "home": HomePage(self.page_container, self.module_main_vm),
            "dashboard": DashboardPage(self.page_container),
            "settings": SettingsPage(self.page_container),
            "gantry_module": GantryModulePage(self.page_container, self.gantry_module_vm),
            "gantry_axis": GantryAxisPage(self.page_container, self.gantry_axis_vm),
            "vacuum_module": VacuumModulePage(self.page_container),
            "robot_module": RobotModulePage(self.page_container),
        }

        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

    def show_page(self, page_name: str) -> None:
        resolved_name = page_name
        title_override = None

        if page_name.startswith("gantry_axis:"):
            route_key = page_name.split(":", 1)[1]
            self.gantry_axis_vm.set_gantry(route_key)
            resolved_name = "gantry_axis"
            title_override = self.gantry_axis_vm.page_title

        page = self.pages.get(resolved_name)
        if not page:
            return

        if hasattr(page, "on_show"):
            page.on_show()

        page.tkraise()
        sidebar_key = resolved_name
        if resolved_name in {"gantry_module", "gantry_axis"}:
            sidebar_key = "home"

        self.sidebar.set_active(sidebar_key)
        self.topbar.set_title(title_override or page.title)
