"""Corrected in-game HUD for The Cube Client."""
from __future__ import annotations

import pygame

from . import ui
from .theme import DANGER, MUTED, TEXT, accent, mix, secondary, tint

CORAL = (255, 112, 122)
YELLOW = (255, 211, 92)


def safe_color(value, fallback=CORAL):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return fallback
    try:
        return tuple(max(0, min(255, int(channel))) for channel in value)
    except (TypeError, ValueError):
        return fallback


def draw_hud(client, shape_count, energy, event, peer, is_host, paused, clear_rect, menu_rect) -> None:
    """Draw the game HUD with proper bullet glyphs and client branding."""
    app = client.app
    screen = app.screen
    width, height = screen.get_size()
    primary, second = accent(client.settings), secondary(client.settings)

    bar = pygame.Surface((width, 64), pygame.SRCALPHA)
    bar.fill((7, 13, 24, 235))
    screen.blit(bar, (0, 0))
    pygame.draw.line(screen, mix((7, 13, 24), primary, 0.45), (0, 63), (width, 63), 2)
    ui.text(screen, 'THE CUBE CLIENT', (16, 11), 20, TEXT, True)
    ui.text(screen, 'CHRISTMAS SANDBOX  /  FLUENT EDITION', (17, 39), 10, MUTED, True)
    ui.text(screen, f'{shape_count} SHAPES   •   {energy} ENERGY', (300, 22), 16, mix(TEXT, second, 0.35))
    for rect, label, color in ((clear_rect, 'CLEAR', CORAL), (menu_rect, 'MENU', primary)):
        ui.pill(screen, rect, color, radius=10)
        ui.text(screen, label, rect.center, 13, (10, 16, 27), True, anchor='center')

    if event.get('name'):
        event_color = safe_color(event.get('color'), YELLOW)
        banner = pygame.Rect(250, 78, 600, 70)
        ui.panel(screen, banner, fill=event_color, border=tint(event_color, 0.7), radius=16, shadow=True)
        ui.text(screen, f"{event['name']}  •  {float(event.get('remaining', 0)):.0f}s", (width // 2, 101),
                20, (18, 28, 42), True, anchor='center')
        ui.text(screen, str(event.get('banner', ''))[:74], (width // 2, 128), 14, (26, 36, 50),
                anchor='center')
    else:
        ui.pill(screen, (width // 2 - 150, 76, 300, 28), (9, 18, 31), mix((9, 18, 31), primary, 0.3), radius=14)
        ui.text(screen, f"NEXT CHRISTMAS EVENT  {float(event.get('next', 0)):.0f}s", (width // 2, 90), 11,
                mix(TEXT, primary, 0.25), True, anchor='center')

    if peer:
        role = 'HOST' if is_host else 'GUEST'
        badge_color = primary if peer.connected else YELLOW
        badge = pygame.Rect(14, 78, 245, 46)
        ui.pill(screen, badge, badge_color, radius=13)
        ui.text(screen, f'{role}  •  {peer.status}'[:42], badge.center, 11, (10, 16, 27), True, anchor='center')
        if is_host and not peer.connected:
            from cube_core import local_ip
            chip = pygame.Rect(14, 132, 290, 30)
            ui.pill(screen, chip, (9, 20, 34), mix((9, 20, 34), primary, 0.3), radius=10)
            ui.text(screen, f'Friend enters: {local_ip()}:{peer.port}', (chip.x + 12, chip.centery), 13, TEXT,
                    anchor='midleft')

    if paused:
        ui.text(screen, 'PAUSED', (width // 2, height // 2), 52, TEXT, True, anchor='center')

    help_bar = pygame.Surface((width, 40), pygame.SRCALPHA)
    help_bar.fill((7, 13, 24, 238))
    screen.blit(help_bar, (0, height - 40))
    pygame.draw.line(screen, mix((7, 13, 24), primary, 0.3), (0, height - 40), (width, height - 40), 1)
    help_text = ('CLICK: spawn   •   DRAG: grab and throw   •   RIGHT CLICK: burst   •   SPACE: shape shower   '
                 '•   E: event   •   C: clear   •   ESC: menu   •   F8: client')
    ui.text(screen, help_text, (width // 2, height - 20), 12, mix(TEXT, MUTED, 0.35), anchor='center')
