"""Registry for status providers contributed by device modules."""

from __future__ import annotations

from nxs_grpc_server.core.contracts import StatusProvider


class StatusRegistry:
    """Keeps track of the provider that builds the public machine snapshot."""

    def __init__(self):
        self._providers: dict[str, StatusProvider] = {}
        self._primary_name: str | None = None

    def register_provider(
        self,
        name: str,
        provider: StatusProvider,
        *,
        primary: bool = False,
    ):
        self._providers[name] = provider
        if primary or self._primary_name is None:
            self._primary_name = name

    def get_status(self):
        if self._primary_name is None:
            raise RuntimeError("No status provider has been registered")
        return self._providers[self._primary_name].make_status()

    def describe_status(self) -> str:
        if self._primary_name is None:
            return "No status provider registered"
        return self._providers[self._primary_name].describe_status()
