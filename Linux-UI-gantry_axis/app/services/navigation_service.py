from typing import Callable, Optional


class NavigationService:
    def __init__(self) -> None:
        self._on_change: Optional[Callable[[str], None]] = None

    def on_change(self, callback: Callable[[str], None]) -> None:
        self._on_change = callback

    def navigate(self, page_name: str) -> None:
        if self._on_change:
            self._on_change(page_name)
