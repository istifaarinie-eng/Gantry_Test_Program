from app.config.gantry_axis_config import GANTRY_REGISTRY, GantryAxisConfig
from app.models.gantry_axis_state import GantryAxisState
from app.services.module_grpc_service import ModuleGrpcService
from app.services.navigation_service import NavigationService


class GantryAxisViewModel:
    def __init__(self, nav: NavigationService, grpc_service: ModuleGrpcService) -> None:
        self._nav = nav
        self._grpc = grpc_service
        self._config: GantryAxisConfig = GANTRY_REGISTRY["LeftFront"]
        self.axes: list[GantryAxisState] = []
        self.selected_axis_index = 0

        self.move_position_mm = 0.0
        self.move_velocity_mm_s = 100.0
        self.move_accel_mm_s2 = 100.0
        self.is_move_absolute = True
        self.last_command_status = ""

        self.set_gantry("LeftFront")

    @property
    def page_title(self) -> str:
        return f"{self._config.display_name} - Motion Control"

    @property
    def gantry_badge(self) -> str:
        return self._config.badge

    @property
    def accent_hex(self) -> str:
        return self._config.accent_hex

    @property
    def selected_axis(self) -> GantryAxisState:
        return self.axes[self.selected_axis_index]

    def set_gantry(self, route_key: str) -> None:
        self._config = GANTRY_REGISTRY.get(route_key, GANTRY_REGISTRY["LeftFront"])
        self.axes = [self._grpc.get_or_create_axis(axis_name) for axis_name in self._config.axis_names]
        self.selected_axis_index = 0

    def select_axis(self, index: int) -> None:
        if 0 <= index < len(self.axes):
            self.selected_axis_index = index

    def back(self) -> None:
        self._nav.navigate("gantry_module")

    def toggle_servo(self) -> None:
        axis = self.selected_axis
        enabled = self._grpc.toggle_servo(axis.axis_name)
        axis.servo_enabled = enabled
        self.last_command_status = f"Servo {'ON' if enabled else 'OFF'} - {axis.axis_name}"

    def home_axis(self) -> None:
        axis = self.selected_axis
        self._grpc.home_axis(axis.axis_name)
        self.last_command_status = f"Homed {axis.axis_name}"

    def stop_axis(self) -> None:
        axis = self.selected_axis
        self._grpc.stop_axis(axis.axis_name)
        self.last_command_status = f"Stopped {axis.axis_name}"

    def reset_fault(self) -> None:
        axis = self.selected_axis
        self._grpc.reset_fault(axis.axis_name)
        self.last_command_status = f"Fault reset {axis.axis_name}"

    def submit_move(self) -> None:
        axis = self.selected_axis
        self._grpc.submit_move(
            axis_name=axis.axis_name,
            is_absolute=self.is_move_absolute,
            position_mm=self.move_position_mm,
            velocity_mm_s=self.move_velocity_mm_s,
            accel_mm_s2=self.move_accel_mm_s2,
        )
        self.last_command_status = f"Move command sent to {axis.axis_name}"

    def toggle_jog_enable(self) -> None:
        axis = self.selected_axis
        axis.is_jog_enabled = not axis.is_jog_enabled
        if not axis.is_jog_enabled and axis.is_jogging:
            self.jog_stop()

    def jog_positive_start(self) -> None:
        axis = self.selected_axis
        if not axis.is_jog_enabled or not axis.servo_enabled:
            return
        self._grpc.jog_start(axis.axis_name, direction=1, velocity_mm_s=self.move_velocity_mm_s)
        axis.is_jogging = True
        self.last_command_status = f"Jog+ {axis.axis_name}"

    def jog_negative_start(self) -> None:
        axis = self.selected_axis
        if not axis.is_jog_enabled or not axis.servo_enabled:
            return
        self._grpc.jog_start(axis.axis_name, direction=-1, velocity_mm_s=self.move_velocity_mm_s)
        axis.is_jogging = True
        self.last_command_status = f"Jog- {axis.axis_name}"

    def jog_stop(self) -> None:
        axis = self.selected_axis
        self._grpc.stop_axis(axis.axis_name)
        axis.is_jogging = False
        self.last_command_status = f"Jog stop {axis.axis_name}"

    def is_connected(self) -> bool:
        return self._grpc.is_connected()

    def tick(self) -> None:
        self._grpc.simulate_status_tick()
