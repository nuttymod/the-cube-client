"""Colour tokens for the client, title screen, HUD and launcher."""
from __future__ import annotations

BG_TOP = (8, 10, 19)
BG_BOTTOM = (14, 18, 33)
PANEL = (18, 22, 36)
PANEL_SOFT = (23, 28, 46)
CARD = (27, 32, 51)
CARD_HOVER = (35, 42, 66)
LINE = (50, 58, 86)
TEXT = (241, 245, 253)
MUTED = (155, 166, 190)
DIM = (102, 114, 143)
DANGER = (255, 124, 132)
WARNING = (255, 196, 112)

ACCENT_ORDER = ('mint', 'azure', 'violet', 'sunset', 'rose')
ACCENTS = {
    'mint': {'name': 'Mint', 'primary': (111, 245, 193), 'secondary': (118, 195, 255)},
    'azure': {'name': 'Azure', 'primary': (112, 193, 255), 'secondary': (139, 142, 255)},
    'violet': {'name': 'Violet', 'primary': (183, 154, 255), 'secondary': (246, 142, 213)},
    'sunset': {'name': 'Sunset', 'primary': (255, 180, 106), 'secondary': (255, 116, 148)},
    'rose': {'name': 'Rose', 'primary': (255, 148, 193), 'secondary': (164, 152, 255)},
}


def accent(settings) -> tuple[int, int, int]:
    key = settings.get('accent', 'mint') if isinstance(settings, dict) else 'mint'
    return ACCENTS.get(key, ACCENTS['mint'])['primary']


def secondary(settings) -> tuple[int, int, int]:
    key = settings.get('accent', 'mint') if isinstance(settings, dict) else 'mint'
    return ACCENTS.get(key, ACCENTS['mint'])['secondary']


def tint(color, factor: float) -> tuple[int, int, int]:
    """Darken below 1.0 and lighten above 1.0, clamped to 0..255."""
    if factor <= 1.0:
        return tuple(max(0, min(255, int(channel * factor))) for channel in color)
    amount = factor - 1.0
    return tuple(max(0, min(255, int(channel + (255 - channel) * amount))) for channel in color)


def mix(first, second, amount: float) -> tuple[int, int, int]:
    amount = max(0.0, min(1.0, amount))
    return tuple(int(first[i] * (1 - amount) + second[i] * amount) for i in range(3))
