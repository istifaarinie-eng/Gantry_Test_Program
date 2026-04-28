from dataclasses import dataclass

from app.config.gantry_axis_config import GANTRY_REGISTRY
from app.services.module_grpc_service import ModuleGrpcService
from app.services.navigation_service import NavigationService


@dataclass
class GantryFaceplateVM:
    route_key: str
    title: str
    gantry_index: str
    badge: str
    is_ready: bool = False
    has_fault: bool = False
    is_safety_ok: bool = True
    is_busy: bool = False

    @property
    def status_text(self) -> str:
        if self.has_fault:
            return "FAULT"
        if not self.is_safety_ok:
            return "SAFETY ERR"
        if self.is_busy:
            return "BUSY"
        if self.is_ready:
            return "READY"
        return "IDLE"


class GantryModulePageViewModel:
    def __init__(self, nav: NavigationService, grpc_service: ModuleGrpcService) -> None:
        self._nav = nav
        self._grpc = grpc_service
        self.page_status_text = "Select a gantry to open its axis control panel."

        self.faceplates = [
            GantryFaceplateVM("LeftFront", "GANTRY LEFT FRONT", "Gantry 1", "LF"),
            GantryFaceplateVM("LeftRear", "GANTRY LEFT REAR", "Gantry 3", "LR"),
            GantryFaceplateVM("RightFront", "GANTRY RIGHT FRONT", "Gantry 2", "RF"),
            GantryFaceplateVM("RightRear", "GANTRY RIGHT REAR", "Gantry 4", "RR"),
        ]

    def go_back(self) -> None:
        self._nav.navigate("home")

    def navigate_faceplate(self, route_key: str) -> None:
        self._nav.navigate(f"gantry_axis:{route_key}")

    def refresh_status(self) -> None:
        snapshot = self._grpc.get_gantry_snapshot()
        for card in self.faceplates:
            cfg = GANTRY_REGISTRY.get(card.route_key)
            if not cfg:
                continue
            status = snapshot.get(card.route_key, {})
            card.is_ready = bool(status.get("is_ready", False))
            card.has_fault = bool(status.get("has_fault", False))
            card.is_safety_ok = bool(status.get("is_safety_ok", True))
            card.is_busy = bool(status.get("is_busy", False))
