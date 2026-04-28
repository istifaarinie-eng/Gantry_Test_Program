from dataclasses import dataclass


@dataclass
class GantryAxisState:
    axis_name: str
    position_mm: float = 0.0
    velocity_mm_s: float = 0.0
    is_homed: bool = False
    fault_code: int = 0
    servo_enabled: bool = False
    is_move_complete: bool = True
    servo_error_message: str = ""
    is_jog_enabled: bool = False
    is_jogging: bool = False

    @property
    def axis_label(self) -> str:
        if "_" in self.axis_name:
            return self.axis_name.split("_")[-1]
        return self.axis_name

    @property
    def has_fault(self) -> bool:
        return self.fault_code != 0

    @property
    def has_servo_error(self) -> bool:
        return bool(self.servo_error_message)

    @property
    def position_display(self) -> str:
        return f"{self.position_mm:.3f} mm"

    @property
    def velocity_display(self) -> str:
        return f"{self.velocity_mm_s:.2f} mm/s"

    @property
    def fault_display(self) -> str:
        return f"ERROR ({self.fault_code})" if self.has_fault else "NONE"

    @property
    def move_complete_display(self) -> str:
        return "COMPLETE" if self.is_move_complete else "IN MOTION"
