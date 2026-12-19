"""Client-styled Add-on Dock with a cross-platform folder opener."""
from __future__ import annotations

import pygame

from . import ui
from .fixes import open_folder
from .theme import DIM, DANGER, LINE, MUTED, PANEL, TEXT, WARNING, accent, mix, secondary, tint


def _buttons(width: int):
    return (
        (pygame.Rect(64, 640, 210, 46), 'reload', 'Reload add-ons', True),
        (pygame.Rect(288, 640, 286, 46), 'folder', 'Open add-ons folder', False),
        (pygame.Rect(width - 220, 640, 156, 46), 'back', 'Back', False),
    )


def render(app, client) -> None:
    screen = app.screen
    width, height = screen.get_size()
    primary, second = accent(client.settings), secondary(client.settings)
    base = ui.gradient((width, height), (6, 8, 17), mix((14, 18, 33), primary, 0.1))
    screen.blit(base, (0, 0))
    glow = pygame.Surface((width, height), pygame.SRCALPHA)
    for radius, alpha in ((300, 7), (210, 10), (130, 14), (70, 22)):
        pygame.draw.circle(glow, (*primary, alpha), (width - 80, 60), radius)
    screen.blit(glow, (0, 0))

    mouse = pygame.mouse.get_pos()
    ui.draw_cube(screen, (82, 56), 17, primary, second, glow=False, float_amp=0)
    ui.text(screen, 'MAKE IT YOURS', (114, 40), 11, primary, True)
    ui.text(screen, 'Add-on Dock', (112, 56), 34, TEXT, True)
    ui.text(screen, 'Built-in mods live in the F8 mod menu. Drop .py or .rb add-on files here for the original loader.',
            (64, 110), 14, MUTED)
    ui.panel(screen, (64, 150, width - 128, 462), fill=PANEL, border=LINE, radius=20)

    records = list(getattr(app.addons, 'records', []))
    if not records:
        ui.text(screen, 'No add-ons found yet.', (width // 2, 350), 22, TEXT, True, anchor='center')
        ui.text(screen, 'Drop a Python (.py) or Ruby (.rb) add-on file anywhere on this window.',
                (width // 2, 386), 15, MUTED, anchor='center')
    else:
        y = 170
        for record in records[:7]:
            ok = bool(record.ok)
            color = primary if ok else DANGER
            pygame.draw.circle(screen, color, (92, y + 22), 5)
            ui.text(screen, f'{record.name}  v{record.version}', (110, y + 8), 18, TEXT, True, width=520)
            meta = f'{record.language}  •  {record.author}'
            ui.text(screen, meta[:42], (width - 88, y + 11), 12, MUTED, anchor='topright')
            detail = record.description if ok else record.detail
            ui.text(screen, str(detail)[:110], (110, y + 33), 13, MUTED, width=width - 220)
            pygame.draw.line(screen, LINE, (88, y + 57), (width - 88, y + 57), 1)
            y += 62
    ui.text(screen, 'Add-ons run code on your computer. Only use files from creators you trust.',
            (64, height - 28), 12, mix(TEXT, MUTED, 0.35), anchor='midleft')

    for rect, _action, label, is_primary in _buttons(width):
        ui.button(screen, rect, label, primary, primary=is_primary, hovered=rect.collidepoint(mouse), size=16)


def run(app, client) -> None:
    from cube_core import ADDONS_DIR  # imported lazily so this screen is easy to test

    while True:
        events = pygame.event.get()
        if not app.common_events(events):
            raise SystemExit
        action = None
        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and not client.open:
                return
            if event.type == pygame.DROPFILE:
                _, message = app.addons.install(event.file)
                app.notify(message, 5)
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                for rect, code, _label, _primary in _buttons(*app.screen.get_size()):
                    if rect.collidepoint(event.pos):
                        app.play_click()
                        action = code
                        break
        if action == 'reload':
            app.addons.reload()
            app.notify(app.addons.last_message)
        elif action == 'folder':
            if not open_folder(ADDONS_DIR):
                app.notify(f'Add-ons folder: {ADDONS_DIR}', 6)
        elif action == 'back':
            return
        render(app, client)
        app.draw_toast()
        pygame.display.flip()
        app.clock.tick(60)
