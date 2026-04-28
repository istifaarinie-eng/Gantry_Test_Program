"""RapidCode import shim for the TP gantry controller."""

from __future__ import annotations

import sys

RSI_PYTHON_PATH = "/rsi/examples/Python"

if RSI_PYTHON_PATH not in sys.path:
    sys.path.append(RSI_PYTHON_PATH)

from _imports import RapidCode, config as rc_config, constants as rc_constants, helpers  # noqa: E402

__all__ = ["RapidCode", "helpers", "rc_config", "rc_constants"]
