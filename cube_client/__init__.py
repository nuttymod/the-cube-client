"""The Cube Client: a Fluent Python client and launcher for The Cube Beta."""

NAME = 'The Cube Client'
VERSION = '1.0.0'
CORE = 'NuttyMod Client 1.0.2'
UPSTREAM_GAME_VERSION = '6.4.3-nightly.3'

__all__ = ['NAME', 'VERSION', 'CORE', 'UPSTREAM_GAME_VERSION', 'require_pygame']

PYGAME_CE_VERSION = '2.5.8'


def require_pygame():
    """Import the pygame module from pygame-ce, or stop with install instructions."""
    try:
        import pygame
    except ImportError as error:
        raise SystemExit(
            'The Cube Client needs pygame-ce (Pygame Community Edition).\n'
            'Install it from the project folder with:\n'
            '  python -m pip install -r requirements.txt\n'
            f'Or: python -m pip install pygame-ce=={PYGAME_CE_VERSION}'
        ) from error
    if not getattr(pygame, 'IS_CE', False):
        raise SystemExit(
            'The Cube Client runs on pygame-ce, but the original pygame is installed.\n'
            'Replace it with pygame-ce:\n'
            '  python -m pip uninstall -y pygame\n'
            '  python -m pip install -r requirements.txt'
        )
    return pygame
