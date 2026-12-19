"""Custom animated title screen for The Cube Client."""
from __future__ import annotations

import math

import pygame

from . import CORE, UPSTREAM_GAME_VERSION, VERSION
from . import ui
from .settings import MOD_KEYS
from .theme import (ACCENTS, BG_BOTTOM, CARD, DIM, LINE, MUTED, PANEL, TEXT, accent,
                    mix, secondary, tint)

TITLE_ITEMS = (
    ('single', 'Play Solo', True, 'ENTER'),
    ('multiplayer', 'Play Multiplayer', False, None),
    ('mods', 'Mod Menu', False, 'F8'),
    ('settings', 'Settings', False, None),
    ('addons', 'Add-ons', False, None),
    ('quit', 'Quit', False, None),
)

_BACKGROUND_CACHE: dict[tuple[int, int, str], pygame.Surface] = {}
_SPLASH_CACHE: dict[tuple[int, int, str], pygame.Surface] = {}
_PARTICLES = tuple(
    ((index * 0.61803398875) % 1.0, (index * 0.371) % 1.0, 1 + index % 3, 0.25 + (index % 5) * 0.09)
    for index in range(34)
)


def button_layout(width: int, height: int):
    """Return (rect, action, label, primary, hint) for each title button."""
    x, top, w, h, gap = 64, 332, 408, 45, 7
    return [
        (pygame.Rect(x, top + index * (h + gap), w, h), action, label, primary, hint)
        for index, (action, label, primary, hint) in enumerate(TITLE_ITEMS)
    ]


def _background(width: int, height: int, accent_name: str) -> pygame.Surface:
    key = (width, height, accent_name)
    if key in _BACKGROUND_CACHE:
        return _BACKGROUND_CACHE[key]
    palette = ACCENTS.get(accent_name, ACCENTS['mint'])
    primary, second = palette['primary'], palette['secondary']
    surface = ui.gradient((width, height), (6, 8, 17), mix(BG_BOTTOM, primary, 0.11))

    glow = pygame.Surface((width, height), pygame.SRCALPHA)
    orb_x, orb_y = width - 300, 326
    for radius, alpha in ((410, 5), (340, 6), (270, 8), (205, 11), (150, 15), (98, 22), (58, 34)):
        pygame.draw.circle(glow, (*primary, alpha), (orb_x, orb_y), radius)
    for radius, alpha in ((330, 4), (240, 6), (150, 9), (80, 14)):
        pygame.draw.circle(glow, (*second, alpha), (width - 60, height - 80), radius)
    for radius, alpha in ((280, 4), (190, 5), (110, 8)):
        pygame.draw.circle(glow, (*second, alpha), (70, height - 30), radius)
    surface.blit(glow, (0, 0))

    # Fine dot grid and diagonal light streaks.
    dot = mix((6, 8, 17), primary, 0.16)
    for y in range(26, height, 46):
        for x in range(26, width, 46):
            pygame.draw.circle(surface, dot, (x, y), 1)
    for index in range(5):
        top_x = width - 660 + index * 125
        pygame.draw.line(surface, mix((6, 8, 17), primary, 0.055),
                         (top_x, 0), (top_x + 250, height), 1)
    pygame.draw.line(surface, mix(BG_BOTTOM, primary, 0.16), (64, 682), (width - 64, 682), 1)
    _BACKGROUND_CACHE[key] = surface
    return surface


def _ribbons(screen, width: int, height: int, ticks: float, primary, second) -> None:
    for layer in range(3):
        color = mix(BG_BOTTOM, primary if layer % 2 == 0 else second, 0.13 + layer * 0.035)
        points = []
        for x in range(-20, width + 41, 20):
            y = (height * 0.80 + layer * 22
                 + math.sin(x * 0.0075 + ticks * (0.22 + layer * 0.05) + layer * 1.7) * (25 + layer * 7)
                 + math.sin(x * 0.019 - ticks * 0.17 + layer) * 7)
            points.append((x, int(y)))
        pygame.draw.lines(screen, color, False, points, 2)


def _particles(screen, width: int, height: int, ticks: float, primary, second) -> None:
    for index, (ratio_x, ratio_y, radius, speed) in enumerate(_PARTICLES):
        x = int((ratio_x * width + math.sin(ticks * speed + index) * 26 + ticks * speed * 9) % width)
        y = int((ratio_y * height + math.cos(ticks * speed * 0.7 + index * 1.3) * 18) % height)
        color = mix(BG_BOTTOM, primary if index % 3 else second, 0.28 + (index % 4) * 0.1)
        pygame.draw.circle(screen, color, (x, y), radius)


def _status_cards(screen, width: int, settings, primary, second) -> None:
    enabled_mods = sum(1 for key in MOD_KEYS if settings.get(key))
    cards = (
        ('OPTIMIZER', 'ON' if settings.get('optimizer') else 'OFF', bool(settings.get('optimizer'))),
        ('NNPE', 'ON' if settings.get('nnpe') else 'OFF', bool(settings.get('nnpe'))),
        ('MODS', f'{enabled_mods}/{len(MOD_KEYS)}', enabled_mods > 0),
    )
    x, y, w, h, gap = width - 472, 590, 128, 64, 10
    for index, (label, value, active) in enumerate(cards):
        rect = pygame.Rect(x + index * (w + gap), y, w, h)
        ui.panel(screen, rect, fill=PANEL, border=LINE, radius=14, shadow=False)
        if active:
            pygame.draw.rect(screen, primary if index < 2 else second, (rect.x + 14, rect.y + 12, 3, 38),
                             border_radius=2)
        ui.text(screen, label, (rect.x + 27, rect.y + 13), 10, MUTED, True)
        ui.text(screen, value, (rect.x + 27, rect.y + 31), 21, primary if active else TEXT, True)


def render(app, client, ticks: float | None = None) -> None:
    screen = app.screen
    width, height = screen.get_size()
    settings = client.settings
    ticks = pygame.time.get_ticks() / 1000 if ticks is None else ticks
    primary, second = accent(settings), secondary(settings)

    screen.blit(_background(width, height, settings.get('accent', 'mint')), (0, 0))
    _ribbons(screen, width, height, ticks, primary, second)
    _particles(screen, width, height, ticks, primary, second)

    # Brand row.
    ui.draw_cube(screen, (68, 51), 15, primary, second, ticks, glow=False, float_amp=0)
    ui.text(screen, 'THE CUBE CLIENT', (92, 39), 16, TEXT, True)
    ui.text(screen, 'FLUENT EDITION', (92, 59), 10, MUTED, True)
    badge = pygame.Rect(width - 218, 36, 154, 30)
    ui.pill(screen, badge, PANEL, LINE)
    pygame.draw.circle(screen, primary, (badge.x + 17, badge.centery), 4)
    ui.text(screen, f'CLIENT v{VERSION}', (badge.x + 29, badge.centery), 11, TEXT, True, anchor='midleft')

    # Hero copy.
    ui.text(screen, 'A FLUENT CLIENT FOR THE CUBE BETA', (64, 103), 12, primary, True)
    ui.text(screen, 'THE CUBE', (60, 124), 70, TEXT, True)
    ui.text(screen, 'CLIENT', (60, 192), 70, primary, True)
    ui.text(screen, 'Better settings. Cleaner HUD. Faster solo physics.', (64, 279), 17, TEXT)
    ui.text(screen, 'Built on NuttyMod Client with a new title screen and launcher.', (64, 305), 13, MUTED)

    # Cube mark.
    ui.draw_cube(screen, (width - 300, 330), 112, primary, second, ticks, glow=True, float_amp=7)
    ui.text(screen, 'CPE', (width - 388, 472), 11, DIM, True)
    ui.text(screen, 'OPTIMIZED', (width - 250, 472), 11, DIM, True)
    ui.text(screen, 'MODDED', (width - 134, 472), 11, DIM, True)

    # Animated orbit tags.
    for index, (label, phase) in enumerate((('F8  MOD MENU', 0.4), ('NNPE READY', 2.5), ('FLUENT UI', 4.4))):
        angle = ticks * 0.16 + phase
        bx = width - 300 + math.cos(angle) * 232
        by = 356 + math.sin(angle) * 92
        tag_width = 96 if index != 1 else 106
        rect = pygame.Rect(0, 0, tag_width, 26)
        rect.center = (int(bx), int(by))
        ui.pill(screen, rect, mix(PANEL, primary, 0.08), mix(LINE, primary, 0.25))
        ui.text(screen, label, rect.center, 10, mix(TEXT, primary, 0.35), True, anchor='center')

    # Menu buttons.
    mouse = pygame.mouse.get_pos()
    for rect, action, label, is_primary, hint in button_layout(width, height):
        hovered = rect.collidepoint(mouse)
        ui.button(screen, rect, label, primary, primary=is_primary, hovered=hovered,
                  sublabel=hint, size=17)

    _status_cards(screen, width, settings, primary, second)

    # Footer.
    ui.text(screen, f'GAME {UPSTREAM_GAME_VERSION}   •   CORE {CORE}', (64, 692), 11, DIM, True)
    ui.text(screen, 'F8  MOD MENU    •    ESC  CLOSE MENU    •    TAB  NEXT PAGE', (width - 64, 692), 11,
            MUTED, True, anchor='topright')


def run(app, client) -> str:
    """Title loop. Returns an action for GameApp.run: single, multiplayer, addons or quit."""
    while True:
        ticks = pygame.time.get_ticks() / 1000
        events = pygame.event.get()
        if not app.common_events(events):
            return 'quit'
        action = None
        mouse = pygame.mouse.get_pos()
        for event in events:
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                for rect, code, _label, _primary, _hint in button_layout(*app.screen.get_size()):
                    if rect.collidepoint(event.pos):
                        app.play_click()
                        action = code
                        break
            elif event.type == pygame.KEYDOWN and not client.open:
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    app.play_click()
                    action = 'single'
                elif event.key == pygame.K_m:
                    action = 'mods'
                elif event.key == pygame.K_s:
                    action = 'settings'
                elif event.key == pygame.K_a:
                    action = 'addons'
                elif event.key == pygame.K_ESCAPE:
                    action = 'quit'
        if action == 'mods':
            client.open = True
            client.tab = 'Mods'
            client.status = 'Mod menu opened. Toggle a mod, then press Esc to return.'
            action = None
        elif action == 'settings':
            client.open = True
            client.tab = 'Display'
            client.status = 'Client settings opened. Press Esc to return.'
            action = None
        render(app, client, ticks)
        app.draw_toast()
        pygame.display.flip()
        app.clock.tick(60)
        if action in ('single', 'multiplayer', 'addons', 'quit'):
            return action


def splash(app, client, duration: float | None = None) -> bool:
    """Short client boot splash. Replaces the old misleading Fall update screen."""
    screen = app.screen
    width, height = screen.get_size()
    settings = client.settings
    primary, second = accent(settings), secondary(settings)
    duration = max(0.01, getattr(client, 'splash_seconds', 1.25) if duration is None else duration)
    started = _now()
    while True:
        elapsed = _now() - started
        progress = min(1.0, elapsed / duration)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and progress >= 0.2:
                    progress = 1.0
        ticks = pygame.time.get_ticks() / 1000
        key = (width, height, settings.get('accent', 'mint'))
        if key not in _SPLASH_CACHE:
            _SPLASH_CACHE[key] = _background(width, height, settings.get('accent', 'mint')).copy()
        screen.blit(_SPLASH_CACHE[key], (0, 0))
        ui.draw_cube(screen, (width // 2, height // 2 - 112), 74, primary, second, ticks, glow=True, float_amp=5)
        ui.text(screen, 'THE CUBE CLIENT', (width // 2, height // 2 + 12), 19, primary, True, anchor='center')
        ui.text(screen, 'Starting your Fluent sandbox', (width // 2, height // 2 + 45), 15, TEXT,
                anchor='center')
        track = pygame.Rect(width // 2 - 210, height // 2 + 92, 420, 6)
        pygame.draw.rect(screen, LINE, track, border_radius=3)
        pygame.draw.rect(screen, primary, (track.x, track.y, max(2, int(track.width * progress)), 6),
                         border_radius=3)
        ui.text(screen, f'{int(progress * 100):02d}%   /   CPE + IPE + NNPE', (width // 2, height // 2 + 116), 11,
                MUTED, True, anchor='center')
        ui.text(screen, 'Enter to skip   •   Esc to exit', (width // 2, height - 48), 11, DIM, True,
                anchor='center')
        pygame.display.flip()
        app.clock.tick(60)
        if progress >= 1.0:
            return True


def _now() -> float:
    import time
    return time.monotonic()
