from app.services.module_grpc_service import ModuleGrpcService
from app.services.navigation_service import NavigationService


class ModuleMainViewModel:
    """Command-style view-model inspired by the WPF ModuleMainViewModel."""

    def __init__(self, nav: NavigationService, grpc_service: ModuleGrpcService) -> None:
        self._nav = nav
        self._grpc = grpc_service

    def navigate_gantry(self) -> None:
        self._grpc.notify_module_selected("GantryModule")
        self._nav.navigate("gantry_module")

    def navigate_vacuum(self) -> None:
        self._grpc.notify_module_selected("VacuumModule")
        self._nav.navigate("vacuum_module")

    def navigate_robot(self) -> None:
        self._grpc.notify_module_selected("RobotModule")
        self._nav.navigate("robot_module")
