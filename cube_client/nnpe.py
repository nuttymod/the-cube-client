"""NNPE: native, no-process mode for the physics engine.

Neither upstream repository defines the name "nnpe". In this client NNPE turns
off the optional external Node CPE bridge. Physics then runs fully in-process:
no bridge polling thread, no cache publishing and no command queue. The setting
is applied to every new world and also takes effect immediately in the current
solo world.
"""
from __future__ import annotations

import os

ENV_NAME = 'CPE_DISABLE_BRIDGE'


def apply_environment(enabled: bool) -> None:
    """Set the environment flag read by CPEBridgeRuntime on the next world."""
    os.environ[ENV_NAME] = '1' if enabled else '0'


def disable_bridge(world) -> bool:
    """Stop an enabled bridge on a live world. Return True if it was stopped."""
    bridge = getattr(world, 'bridge', None)
    if bridge is None or not getattr(bridge, 'enabled', False):
        return False
    close = getattr(bridge, 'close', None)
    if callable(close):
        try:
            close()
        except Exception:
            pass
    bridge.enabled = False
    return True


def bridge_disabled(world) -> bool:
    bridge = getattr(world, 'bridge', None)
    return bridge is not None and not getattr(bridge, 'enabled', True)
