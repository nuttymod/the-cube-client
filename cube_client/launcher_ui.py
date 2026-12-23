"""Fluent Pygame launcher for The Cube Client."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pygame

from . import NAME, UPSTREAM_GAME_VERSION, VERSION
from . import ui
from .launcher import LauncherState
from .theme import (ACCENTS, BG_BOTTOM, CARD, CARD_HOVER, DANGER, DIM, LINE, MUTED, PANEL, PANEL_SOFT,
                    TEXT, WARNING, accent, mix, secondary, tint)

PAGES = ('Home', 'Mods', 'Studios', 'Downloads', 'Settings', 'About')
NAV_ACTIONS = ('page:Home', 'page:Mods', 'page:Studios', 'page:Downloads', 'page:Settings', 'page:About')
NAV_LABELS = {'Mods': 'Custom mods', 'Studios': 'Studios v2'}
RELEASES_PER_PAGE = 4
MODS_PER_PAGE = 4
FIX_LINES = (
    'Correct HUD and settings glyphs, with no garbled bullet characters.',
    'Cross-platform add-ons folder opener for Linux and macOS.',
    'Empty or malformed multiplayer addresses are rejected.',
    'Client boot splash replaces the old Fall update download screen.',
    'Optimizer restores the previous Fast CPE state, even after errors.',
)
_BACKGROUND_CACHE: dict[tuple[int, int, str], pygame.Surface] = {}


class LauncherUI:
    def __init__(self, state: LauncherState, screen=None):
        self.state = state
        self.page = 'Home'
        self.running = True
        self.pending_reset = False
        self.message = ''
        self.release_offset = 0
        self.mod_offset = 0
        if screen is None:
            if not pygame.get_init():
                pygame.init()
            if pygame.display.get_surface() is None:
                self.screen = pygame.display.set_mode((1100, 720))
            else:
                self.screen = pygame.display.get_surface()
            pygame.display.set_caption(f'{NAME} Launcher {VERSION}')
            self.clock = pygame.time.Clock()
            self.owns_clock = True
        else:
            self.screen = screen
            self.clock = pygame.time.Clock()
            self.owns_clock = False
        if not self.state.status:
            self.state.status = 'Ready.'

    # ------------------------------------------------------------------ layout
    def sidebar_rect(self) -> pygame.Rect:
        width, height = self.screen.get_size()
        return pygame.Rect(24, 24, 212, height - 48)

    def nav_rects(self):
        bar = self.sidebar_rect()
        return [(pygame.Rect(bar.x + 16, bar.y + 124 + index * 50, 180, 42), page, action)
                for index, (page, action) in enumerate(zip(PAGES, NAV_ACTIONS))]

    def controls(self):
        controls = []
        x, width = 282, self.screen.get_width() - 306
        if self.page == 'Home':
            gap = 10
            card_width = (width - gap * 3) // 4
            controls.append((pygame.Rect(x + 20, 344, 300, 56), 'play'))
            controls.append((pygame.Rect(x + 334, 344, 200, 56), 'locate'))
            controls.append((pygame.Rect(x + 548, 344, width - 568, 56), 'bundled'))
            for index, action in enumerate(('toggle:optimizer', 'toggle:nnpe', 'none', 'none')):
                rect = pygame.Rect(x + index * (card_width + gap), 434, card_width, 106)
                if action != 'none':
                    controls.append((rect, action))
        elif self.page == 'Mods':
            catalog = self.state.mod_catalog
            _start, visible = self.mod_window()
            for row, mod in enumerate(visible):
                controls.append((self.mod_row_rect(row), 'select-mod:' + mod['slug']))
            if len(catalog) > MODS_PER_PAGE:
                prev_rect, next_rect = self.pager_rects()
                controls.append((prev_rect, 'mods-prev'))
                controls.append((next_rect, 'mods-next'))
            controls.append((pygame.Rect(x + 16, 544, 170, 40), 'refresh-mods'))
            controls.append((pygame.Rect(x + 196, 544, 236, 40), 'mods-install'))
            controls.append((pygame.Rect(x + 442, 544, 220, 40), 'link:loader'))
        elif self.page == 'Studios':
            optimizer, install, installer = self.studio_cards()
            controls.append((pygame.Rect(optimizer.x + 20, optimizer.y + 132, 200, 40), 'toggle:optimizer'))
            controls.append((pygame.Rect(install.x + 20, install.y + 132, 180, 40), 'install-game'))
            controls.append((pygame.Rect(install.x + 212, install.y + 132, install.width - 232, 40), 'use-installed'))
            controls.append((pygame.Rect(installer.x + 20, installer.y + 132, 200, 40), 'build-installer'))
            controls.append((pygame.Rect(installer.x + 232, installer.y + 132, 210, 40), 'open-installer'))
            controls.append((pygame.Rect(installer.x + 454, installer.y + 132, 240, 40), 'link:loader'))
        elif self.page == 'Downloads':
            catalog = self.state.release_catalog
            _start, visible = self.release_window()
            for row, release in enumerate(visible):
                controls.append((self.release_row_rect(row), 'select-release:' + release['version']))
            if len(catalog) > RELEASES_PER_PAGE:
                prev_rect, next_rect = self.pager_rects()
                controls.append((prev_rect, 'releases-prev'))
                controls.append((next_rect, 'releases-next'))
            controls.append((pygame.Rect(x + 16, 544, 170, 40), 'refresh-releases'))
            controls.append((pygame.Rect(x + 196, 544, 236, 40), 'download-release'))
            controls.append((pygame.Rect(x + 442, 544, 200, 40), 'launch-official'))
        elif self.page == 'Settings':
            for index, action in enumerate(('cycle:accent', 'toggle:optimizer', 'toggle:nnpe', 'toggle:close')):
                controls.append((pygame.Rect(x, 176 + index * 68, width, 58), action))
            controls.append((pygame.Rect(x, 484, 310, 44), 'reset-client'))
        elif self.page == 'About':
            controls.append((pygame.Rect(x, 548, 224, 44), 'link:cube'))
            controls.append((pygame.Rect(x + 238, 548, 236, 44), 'link:nuttymod'))
            controls.append((pygame.Rect(x + 488, 548, 200, 44), 'link:readme'))
        return controls

    def release_window(self):
        catalog = self.state.release_catalog
        maximum = max(0, len(catalog) - RELEASES_PER_PAGE)
        start = max(0, min(self.release_offset, maximum))
        return start, catalog[start:start + RELEASES_PER_PAGE]

    def release_row_rect(self, row: int) -> pygame.Rect:
        width = self.screen.get_width() - 306
        return pygame.Rect(282 + 12, 210 + row * 44, width - 24, 40)

    def pager_rects(self):
        return pygame.Rect(302, 406, 110, 30), pygame.Rect(422, 406, 110, 30)

    def mod_window(self):
        catalog = self.state.mod_catalog
        maximum = max(0, len(catalog) - MODS_PER_PAGE)
        start = max(0, min(self.mod_offset, maximum))
        return start, catalog[start:start + MODS_PER_PAGE]

    def mod_row_rect(self, row: int) -> pygame.Rect:
        width = self.screen.get_width() - 306
        return pygame.Rect(282 + 12, 210 + row * 44, width - 24, 40)

    def studio_cards(self):
        width = self.screen.get_width()
        x, cw = 282, width - 306
        half = (cw - 12) // 2
        optimizer = pygame.Rect(x, 160, half, 188)
        install = pygame.Rect(x + half + 12, 160, cw - half - 12, 188)
        installer = pygame.Rect(x, 360, cw, 188)
        return optimizer, install, installer

    # ------------------------------------------------------------------ actions
    def handle_click(self, pos) -> None:
        if self.page != 'Settings':
            self.pending_reset = False
        for rect, page, _action in self.nav_rects():
            if rect.collidepoint(pos):
                self.page = page
                self.pending_reset = False
                return
        for rect, action in self.controls():
            if not rect.collidepoint(pos):
                continue
            if action.startswith('select-release:'):
                if not self.state.release_busy:
                    self.state.select_release(action.split(':', 1)[1])
                    self.message = ''
            elif action in ('releases-prev', 'releases-next'):
                catalog = self.state.release_catalog
                maximum = max(0, len(catalog) - RELEASES_PER_PAGE)
                step = RELEASES_PER_PAGE
                self.release_offset = max(0, min(maximum, self.release_offset + (step if action == 'releases-next' else -step)))
            elif action.startswith('select-mod:'):
                if not self.state.mod_busy:
                    self.state.select_mod(action.split(':', 1)[1])
                    self.message = ''
            elif action in ('mods-prev', 'mods-next'):
                catalog = self.state.mod_catalog
                maximum = max(0, len(catalog) - MODS_PER_PAGE)
                step = MODS_PER_PAGE
                self.mod_offset = max(0, min(maximum, self.mod_offset + (step if action == 'mods-next' else -step)))
            elif action == 'refresh-mods':
                if self.state.mod_busy:
                    self.message = 'A NuttyMod Loader task is already running.'
                    self.state.status = self.message
                else:
                    self.message = ''
                    self.mod_offset = 0
                    self.state.start_refresh_mods()
            elif action == 'mods-install':
                if self.state.mod_busy:
                    self.message = 'A NuttyMod Loader task is already running.'
                    self.state.status = self.message
                elif not self.state.selected_mod or self.state.mod_for(self.state.selected_mod) is None:
                    self.message = 'Press Refresh list first, then choose a NuttyMod Loader add-on.'
                    self.state.status = self.message
                elif self.state.installed_mod(self.state.selected_mod):
                    self.state.remove_mod(self.state.selected_mod)
                else:
                    self.message = ''
                    self.state.start_install_mod(self.state.selected_mod)
            elif action == 'install-game':
                try:
                    self.state.install_client_game()
                except Exception as exc:
                    self.message = str(exc)
                    self.state.status = self.message
                else:
                    self.message = ''
            elif action == 'use-installed':
                self.state.use_installed_game()
            elif action == 'build-installer':
                if self.state.installer_busy:
                    self.message = 'The installer build is already running.'
                    self.state.status = self.message
                else:
                    self.message = ''
                    self.state.start_build_installer()
            elif action == 'open-installer':
                self.state.open_installer_folder()
            elif action == 'refresh-releases':
                if self.state.release_busy:
                    self.message = 'An official download task is already running.'
                    self.state.status = self.message
                else:
                    self.message = ''
                    self.release_offset = 0
                    self.state.start_refresh_releases()
            elif action == 'download-release':
                if self.state.release_busy:
                    self.message = 'An official download task is already running.'
                    self.state.status = self.message
                elif not self.state.selected_release or self.state.release_for(self.state.selected_release) is None:
                    self.message = 'Press Refresh list first, then choose an official release.'
                    self.state.status = self.message
                elif self.state.installed_build(self.state.selected_release):
                    self.message = 'This official build is already downloaded and verified.'
                    self.state.status = self.message
                else:
                    self.message = ''
                    self.state.start_download_release(self.state.selected_release)
            elif action == 'launch-official':
                if self.state.release_busy:
                    self.message = 'Wait for the official download task to finish.'
                    self.state.status = self.message
                else:
                    try:
                        self.state.launch_official(self.state.selected_release)
                    except Exception as exc:
                        self.message = str(exc)
                        self.state.status = self.message
                    else:
                        self.message = ''
                        if self.state.settings.get('close_on_launch'):
                            self.running = False
            elif action == 'play':
                if self.state.process_running():
                    self.message = f'Game is already running (PID {self.state.process.pid}).'
                    self.state.status = self.message
                else:
                    try:
                        self.state.launch()
                    except Exception as exc:
                        self.message = str(exc)
                        self.state.status = self.message
                    else:
                        self.message = ''
                        if self.state.settings.get('close_on_launch'):
                            self.running = False
            elif action == 'locate':
                self._choose_folder()
            elif action == 'bundled':
                self.state.use_bundled()
            elif action.startswith('toggle:'):
                key = action[7:]
                if key in ('optimizer', 'nnpe'):
                    self.state.toggle_client_default(key)
                elif key == 'close':
                    self.state.toggle_close_on_launch()
            elif action == 'cycle:accent':
                self.state.cycle_accent()
            elif action == 'reset-client':
                if self.pending_reset:
                    self.state.reset_client_settings()
                    self.pending_reset = False
                    self.message = ''
                else:
                    self.pending_reset = True
                    self.state.status = 'Click "Confirm reset" to reset all client settings.'
            elif action.startswith('link:'):
                self.state.open_link(action)
            break

    def _choose_folder(self) -> None:
        start = str(self.state.game_dir) if self.state.game_dir.exists() else str(self.state.root)
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes('-topmost', True)
            except Exception:
                pass
            chosen = filedialog.askdirectory(parent=root, initialdir=start, title='Choose The Cube Beta source folder')
            root.destroy()
        except Exception as exc:
            self.state.status = f'Folder picker unavailable ({exc}). Launch with --game-dir PATH instead.'
            return
        if chosen:
            self.state.set_game_dir(chosen)

    # ------------------------------------------------------------------ drawing
    def _background(self, width: int, height: int, accent_name: str) -> pygame.Surface:
        key = (width, height, accent_name)
        if key in _BACKGROUND_CACHE:
            return _BACKGROUND_CACHE[key]
        palette = ACCENTS.get(accent_name, ACCENTS['mint'])
        primary, second = palette['primary'], palette['secondary']
        surface = ui.gradient((width, height), (6, 8, 17), mix(BG_BOTTOM, primary, 0.09))
        glow = pygame.Surface((width, height), pygame.SRCALPHA)
        for radius, alpha in ((360, 5), (280, 7), (200, 10), (130, 14), (70, 22)):
            pygame.draw.circle(glow, (*primary, alpha), (width - 220, 120), radius)
        for radius, alpha in ((320, 4), (220, 6), (130, 9)):
            pygame.draw.circle(glow, (*second, alpha), (width - 80, height - 40), radius)
        surface.blit(glow, (0, 0))
        dot = mix((6, 8, 17), primary, 0.15)
        for y in range(26, height, 46):
            for x in range(26, width, 46):
                pygame.draw.circle(surface, dot, (x, y), 1)
        _BACKGROUND_CACHE[key] = surface
        return surface

    def render(self) -> None:
        screen = self.screen
        width, height = screen.get_size()
        state = self.state
        settings = state.settings
        primary, second = accent(settings), secondary(settings)
        screen.blit(self._background(width, height, settings.get('accent', 'mint')), (0, 0))
        self._draw_ribbons(screen, width, height, pygame.time.get_ticks() / 1000, primary, second)
        self._draw_sidebar(screen, primary, second)
        mouse = pygame.mouse.get_pos()
        if self.page == 'Home':
            self._draw_home(screen, width, height, primary, second, mouse)
        elif self.page == 'Mods':
            self._draw_mods(screen, width, height, primary, second, mouse)
        elif self.page == 'Studios':
            self._draw_studios(screen, width, height, primary, second, mouse)
        elif self.page == 'Downloads':
            self._draw_downloads(screen, width, height, primary, second, mouse)
        elif self.page == 'Settings':
            self._draw_settings(screen, width, height, primary, second, mouse)
        else:
            self._draw_about(screen, width, height, primary, second, mouse)
        ui.text(screen, f'{NAME} Launcher v{VERSION}   •   Game {UPSTREAM_GAME_VERSION}', (24, 694), 11, DIM,
                True)
        ui.text(screen, 'F8  MOD MENU IN GAME    •    TAB  NEXT PAGE    •    ESC  CLOSE MENU', (width - 24, 694), 11,
                MUTED, True, anchor='topright')

    def _draw_ribbons(self, screen, width, height, ticks, primary, second) -> None:
        for layer in range(2):
            color = mix(BG_BOTTOM, primary if layer == 0 else second, 0.12 + layer * 0.03)
            points = []
            for x in range(-20, width + 41, 20):
                y = height * 0.86 + layer * 24 + math.sin(x * 0.007 + ticks * 0.18 + layer * 1.6) * (22 + layer * 6)
                points.append((x, int(y)))
            pygame.draw.lines(screen, color, False, points, 2)

    def _draw_sidebar(self, screen, primary, second) -> None:
        bar = self.sidebar_rect()
        ui.panel(screen, bar, fill=PANEL, border=LINE, radius=22)
        ticks = pygame.time.get_ticks() / 1000
        ui.draw_cube(screen, (bar.x + 38, bar.y + 42), 16, primary, second, ticks, glow=False, float_amp=0)
        ui.text(screen, 'THE CUBE', (bar.x + 64, bar.y + 25), 18, TEXT, True)
        ui.text(screen, 'CLIENT LAUNCHER', (bar.x + 64, bar.y + 45), 9, primary, True)
        ui.text(screen, 'FLUENT PYTHON EDITION', (bar.x + 20, bar.y + 84), 9, MUTED, True)
        mouse = pygame.mouse.get_pos()
        for rect, page, action in self.nav_rects():
            selected = page == self.page
            hovered = rect.collidepoint(mouse)
            if selected:
                pygame.draw.rect(screen, primary, rect, border_radius=11)
                pygame.draw.circle(screen, (10, 16, 27), (rect.x + 17, rect.centery), 3)
                ui.text(screen, NAV_LABELS.get(page, page), (rect.x + 30, rect.centery), 15, (10, 16, 27), True,
                        anchor='midleft')
            else:
                if hovered:
                    pygame.draw.rect(screen, CARD, rect, border_radius=11)
                ui.text(screen, NAV_LABELS.get(page, page), (rect.x + 30, rect.centery), 15, TEXT if hovered else MUTED,
                        hovered, anchor='midleft')
        bottom = bar.bottom
        ui.text(screen, 'LAUNCHER STATUS', (bar.x + 20, bottom - 106), 9, MUTED, True)
        ready = self.state.game_ready()
        ui.pill(screen, (bar.x + 20, bottom - 86, 132, 26), mix(PANEL, primary if ready else DANGER, 0.18),
                mix(LINE, primary if ready else DANGER, 0.4))
        pygame.draw.circle(screen, primary if ready else DANGER, (bar.x + 35, bottom - 73), 4)
        ui.text(screen, 'GAME READY' if ready else 'GAME MISSING', (bar.x + 46, bottom - 73), 10,
                primary if ready else DANGER, True, anchor='midleft')
        ui.text(screen, f'v{VERSION}', (bar.x + 20, bottom - 38), 11, DIM, True)
        ui.text(screen, 'Single profile', (bar.right - 20, bottom - 38), 10, DIM, anchor='topright')

    def _draw_home(self, screen, width, height, primary, second, mouse) -> None:
        state = self.state
        x, cw = 282, width - 306
        ui.text(screen, 'FLUENT LAUNCHER  /  READY WHEN YOU ARE', (x, 42), 11, primary, True)
        ui.text(screen, 'Launch your cube.', (x - 2, 62), 46, TEXT, True)
        ui.text(screen, 'The Cube Client adds custom settings, a mod menu, optimization and a fresh title screen to The Cube Beta.',
                (x, 130), 14, MUTED, width=cw)
        hero = pygame.Rect(x, 166, cw, 250)
        ui.panel(screen, hero, fill=PANEL, border=LINE, radius=22)
        ui.text(screen, 'THE CUBE BETA', (hero.x + 22, hero.y + 16), 10, primary, True)
        ui.text(screen, 'The Cube Client', (hero.x + 20, hero.y + 32), 30, TEXT, True)
        ui.text(screen, 'Custom title screen  •  F8 mod menu  •  Optimizer  •  NNPE  •  Fluent HUD',
                (hero.x + 22, hero.y + 76), 13, MUTED)
        path_chip = pygame.Rect(hero.x + 20, hero.y + 104, hero.width - 40, 34)
        ui.pill(screen, path_chip, (12, 17, 30), mix(LINE, primary, 0.18), radius=10)
        ready = state.game_ready()
        pygame.draw.circle(screen, primary if ready else DANGER, (path_chip.x + 17, path_chip.centery), 4)
        ui.text(screen, 'GAME FOLDER', (path_chip.x + 29, path_chip.centery), 9, MUTED, True, anchor='midleft')
        shown = str(state.game_dir) if state.game_dir else 'No folder selected'
        ui.text(screen, shown, (path_chip.x + 112, path_chip.centery), 12, TEXT if ready else DANGER,
                anchor='midleft', width=path_chip.width - 128)

        controls = {action: rect for rect, action in self.controls()}
        play_rect = controls['play']
        running = state.process_running()
        ui.button(screen, play_rect, 'GAME RUNNING' if running else 'PLAY', primary, primary=True, hovered=False,
                  size=19)
        # Draw the play triangle as a separate icon for clarity.
        if not running:
            pygame.draw.polygon(screen, (10, 16, 27), [(play_rect.x + 28, play_rect.centery - 8),
                                                       (play_rect.x + 28, play_rect.centery + 8),
                                                       (play_rect.x + 43, play_rect.centery)])
        for action, label in (('locate', 'Locate folder'), ('bundled', 'Use bundled game')):
            rect = controls[action]
            ui.button(screen, rect, label, primary, hovered=rect.collidepoint(mouse), size=14)

        gap = 10
        card_width = (cw - gap * 3) // 4
        cards = (
            ('O', 'Optimizer', 'ON' if state.client_settings.get('optimizer') else 'OFF',
             'Fast CPE in solo play', bool(state.client_settings.get('optimizer')), 'toggle:optimizer'),
            ('N', 'NNPE', 'ON' if state.client_settings.get('nnpe') else 'OFF',
             'No-process physics engine', bool(state.client_settings.get('nnpe')), 'toggle:nnpe'),
            ('M', 'Mod menu', 'F8', '7 pages, 6 built-in mods', True, ''),
            ('F', 'Fluent UI', 'PY', 'Title, HUD and launcher', True, ''),
        )
        for index, (glyph, label, value, detail, active, action) in enumerate(cards):
            rect = pygame.Rect(x + index * (card_width + gap), 434, card_width, 106)
            hovered = bool(action) and rect.collidepoint(mouse)
            ui.panel(screen, rect, fill=CARD_HOVER if hovered else PANEL, border=tint(primary, 0.9) if hovered else LINE,
                     radius=16, shadow=False)
            chip = pygame.Rect(rect.x + 14, rect.y + 15, 32, 32)
            ui.pill(screen, chip, mix(CARD, primary if active else DIM, 0.3), mix(LINE, primary, 0.25), radius=9)
            ui.text(screen, glyph, chip.center, 14, primary if active else MUTED, True, anchor='center')
            ui.text(screen, label, (rect.x + 55, rect.y + 17), 12, MUTED, True)
            ui.text(screen, value, (rect.x + 55, rect.y + 34), 20, primary if active else TEXT, True)
            ui.text(screen, detail, (rect.x + 14, rect.y + 76), 11, MUTED, width=rect.width - 28)
            if action:
                ui.text(screen, 'CLICK TO TOGGLE', (rect.right - 12, rect.y + 20), 8, DIM, True, anchor='topright')

        status = pygame.Rect(x, 558, cw, 108)
        ui.panel(screen, status, fill=PANEL_SOFT, border=LINE, radius=16, shadow=False)
        ui.text(screen, 'LAUNCH STATUS', (status.x + 18, status.y + 14), 9, MUTED, True)
        ui.text(screen, state.status, (status.x + 18, status.y + 32), 15, TEXT, True, width=status.width - 36)
        hint = ('Tip: toggle Optimizer or NNPE cards above. They change the same settings as the F8 menu.' if ready
                else 'The game folder is missing. Use Locate folder or run: python cube_client_launcher.py --game-dir PATH')
        ui.text(screen, hint, (status.x + 18, status.y + 62), 12, MUTED, width=status.width - 36)
        ui.text(screen, 'Local profile only. No account, no telemetry, no uploads.', (status.x + 18, status.y + 84), 11,
                DIM, width=status.width - 36)

    def _draw_mods(self, screen, width, height, primary, second, mouse) -> None:
        state = self.state
        x, cw = 282, width - 306
        ui.text(screen, 'NUTTYMOD LOADER  /  COMMUNITY ADD-ONS', (x, 42), 11, primary, True)
        ui.text(screen, 'Custom mods', (x - 2, 62), 44, TEXT, True)
        ui.text(screen, 'Add-ons from the NuttyMod Loader catalog on GitHub. Only single .py or .rb files are accepted.',
                (x, 130), 14, MUTED, width=cw)

        catalog = state.mod_catalog
        controls = {action: rect for rect, action in self.controls()}
        busy = state.mod_busy
        selected = state.mod_for(state.selected_mod)
        installed = bool(state.installed_mod(state.selected_mod)) if selected else False

        listing = pygame.Rect(x, 160, cw, 296)
        ui.panel(screen, listing, fill=PANEL, border=LINE, radius=20)
        ui.text(screen, 'NUTTYMOD LOADER ADD-ONS', (listing.x + 20, listing.y + 14), 10, primary, True)
        ui.text(screen, 'Sourced from github.com/nuttyinc065/nuttymod-loader-the-cube-beta',
                (listing.right - 20, listing.y + 14), 10, MUTED, anchor='topright')
        if not catalog:
            ui.text(screen, 'No add-ons loaded yet.', (listing.x + 20, listing.y + 66), 20, TEXT, True)
            ui.paragraph(screen, 'Press Refresh list to fetch the NuttyMod Loader catalog from GitHub. The launcher '
                                'needs the internet only for this optional list.',
                         pygame.Rect(listing.x + 20, listing.y + 102, listing.width - 40, 100), 13, MUTED)
        else:
            start, visible = self.mod_window()
            for row, mod in enumerate(visible):
                rect = self.mod_row_rect(row)
                chosen = mod['slug'] == state.selected_mod
                hovered = rect.collidepoint(mouse)
                fill = mix(PANEL, primary, 0.14) if chosen else (CARD_HOVER if hovered else PANEL_SOFT)
                border = primary if chosen else (tint(primary, 0.9) if hovered else LINE)
                ui.panel(screen, rect, fill=fill, border=border, radius=12, shadow=False)
                pygame.draw.circle(screen, primary if chosen else DIM, (rect.x + 16, rect.centery), 4)
                ui.text(screen, mod['name'], (rect.x + 30, rect.centery), 14,
                        TEXT if chosen else mix(TEXT, MUTED, 0.25), True, anchor='midleft', width=215)
                ui.text(screen, 'v' + mod['version'], (rect.x + 252, rect.centery), 11, MUTED, anchor='midleft')
                ui.text(screen, 'by ' + mod['author'], (rect.x + 324, rect.centery), 11, MUTED, anchor='midleft',
                        width=180)
                ext = mod['file'].rsplit('.', 1)[-1].upper()
                ext_rect = pygame.Rect(rect.right - 196, rect.centery - 11, 54, 22)
                ui.pill(screen, ext_rect, mix(CARD, primary, 0.14), mix(LINE, primary, 0.3))
                ui.text(screen, ext, ext_rect.center, 8, primary, True, anchor='center')
                if state.installed_mod(mod['slug']) is not None:
                    saved_rect = pygame.Rect(rect.right - 132, rect.centery - 12, 120, 24)
                    ui.pill(screen, saved_rect, mix(PANEL, primary, 0.22), mix(LINE, primary, 0.48))
                    ui.text(screen, 'INSTALLED', saved_rect.center, 8, primary, True, anchor='center')
            if len(catalog) > MODS_PER_PAGE:
                prev_rect, next_rect = self.pager_rects()
                last = start + len(visible)
                ui.button(screen, prev_rect, 'Previous', primary,
                          hovered=start > 0 and prev_rect.collidepoint(mouse), disabled=start == 0, size=12)
                ui.button(screen, next_rect, 'Next', primary,
                          hovered=last < len(catalog) and next_rect.collidepoint(mouse),
                          disabled=last >= len(catalog), size=12)
                ui.text(screen, f'Showing {start + 1}-{last} of {len(catalog)}',
                        (x + 255, prev_rect.centery), 11, MUTED, anchor='midleft')

        action_panel = pygame.Rect(x, 468, cw, 132)
        ui.panel(screen, action_panel, fill=PANEL, border=LINE, radius=18)
        if selected:
            ui.text(screen, 'SELECTED ADD-ON', (action_panel.x + 20, action_panel.y + 12), 9, MUTED, True)
            ui.text(screen, f"{selected['name']}  v{selected['version']}", (action_panel.x + 20, action_panel.y + 26),
                    20, TEXT, True, width=action_panel.width - 40)
            detail = f"by {selected['author']}  •  {selected['file']}  •  SHA-256 {selected['sha256'][:16]}..."
            ui.text(screen, detail, (action_panel.right - 20, action_panel.y + 38), 11, MUTED, anchor='topright')
            if selected.get('description'):
                ui.text(screen, selected['description'], (action_panel.x + 20, action_panel.y + 56), 11, MUTED,
                        width=action_panel.width - 40)
            note = ('Installed in the game add-ons folder. Open the Add-on Dock in game to use it.' if installed else
                    'Not installed yet. The launcher checks the SHA-256 of the downloaded file.')
            ui.text(screen, note, (action_panel.x + 20, action_panel.y + 78), 11, primary if installed else MUTED)
        else:
            ui.text(screen, 'SELECT AN ADD-ON', (action_panel.x + 20, action_panel.y + 12), 9, MUTED, True)
            ui.text(screen, 'Refresh the list to begin.', (action_panel.x + 20, action_panel.y + 30), 17, TEXT, True)
            ui.text(screen, 'Catalog add-ons are optional. Nothing changes until you choose Install add-on.',
                    (action_panel.x + 20, action_panel.y + 55), 11, MUTED)
        refresh_rect = controls['refresh-mods']
        install_rect = controls['mods-install']
        link_rect = controls['link:loader']
        refresh_label = 'Refreshing...' if busy and state.mod_action == 'refresh' else 'Refresh list'
        if busy and state.mod_action == 'install':
            install_label = 'Installing...'
        elif installed:
            install_label = 'Remove add-on'
        else:
            install_label = 'Install add-on'
        ui.button(screen, refresh_rect, refresh_label, primary, hovered=refresh_rect.collidepoint(mouse),
                  disabled=busy, size=13)
        ui.button(screen, install_rect, install_label, primary, primary=not installed,
                  hovered=install_rect.collidepoint(mouse), disabled=busy or selected is None,
                  size=14)
        ui.button(screen, link_rect, 'NuttyMod Loader', primary, hovered=link_rect.collidepoint(mouse), size=14)

        status = pygame.Rect(x, 610, cw, 74)
        ui.panel(screen, status, fill=PANEL_SOFT, border=LINE, radius=16, shadow=False)
        ui.text(screen, 'ADD-ON STATUS', (status.x + 18, status.y + 10), 9, MUTED, True)
        ui.text(screen, state.status, (status.x + 18, status.y + 25), 13, TEXT, True, width=status.width - 36)
        if busy and state.mod_progress:
            note, note_color = state.mod_progress, primary
        else:
            note = 'Add-ons run code on your computer. Only install add-ons from creators you trust.'
            note_color = MUTED
        ui.text(screen, note, (status.x + 18, status.y + 50), 11, note_color, width=status.width - 36)

    def _draw_studios(self, screen, width, height, primary, second, mouse) -> None:
        state = self.state
        x, cw = 282, width - 306
        ui.text(screen, 'NUTTYMOD STUDIOS  /  VERSION 2', (x, 42), 11, primary, True)
        ui.text(screen, 'NuttyMod Studios v2', (x - 2, 62), 44, TEXT, True)
        ui.text(screen, 'One hub for the NuttyMod optimizer, the client game installer and The Cube Client Windows setup.',
                (x, 130), 14, MUTED, width=cw)

        controls = {action: rect for rect, action in self.controls()}
        optimizer, install, installer = self.studio_cards()
        optimizer_on = bool(state.client_settings.get('optimizer'))
        installed_meta = state.client_install()
        setup = state.setup_path()

        # NuttyMod Optimizer
        ui.panel(screen, optimizer, fill=PANEL, border=LINE, radius=18)
        ui.text(screen, 'NUTTYMOD OPTIMIZER', (optimizer.x + 18, optimizer.y + 14), 9, primary, True)
        ui.text(screen, 'Cube Optimizer', (optimizer.x + 18, optimizer.y + 30), 20, TEXT, True)
        ui.text(screen, 'ON' if optimizer_on else 'OFF', (optimizer.right - 18, optimizer.y + 30), 16,
                primary if optimizer_on else MUTED, True, anchor='topright')
        ui.paragraph(screen, 'Force Fast CPE: 12 iterations, 800 particles and 120 Hz in solo play. '
                             'It restores the engine state when you turn it off.',
                     pygame.Rect(optimizer.x + 18, optimizer.y + 64, optimizer.width - 36, 56), 11, MUTED)
        button = controls['toggle:optimizer']
        ui.button(screen, button, 'Turn Optimizer OFF' if optimizer_on else 'Turn Optimizer ON', primary,
                  primary=not optimizer_on, hovered=button.collidepoint(mouse), size=13)

        # Client game installation
        ui.panel(screen, install, fill=PANEL, border=LINE, radius=18)
        ui.text(screen, 'CLIENT GAME INSTALL', (install.x + 18, install.y + 14), 9, primary, True)
        ui.text(screen, 'Install game', (install.x + 18, install.y + 30), 20, TEXT, True)
        ui.paragraph(screen, 'Copies the client and the bundled game to a separate folder. The launcher then uses '
                             'that copy for Play.',
                     pygame.Rect(install.x + 18, install.y + 64, install.width - 36, 40), 11, MUTED)
        where = installed_meta['path'] if installed_meta else 'Not installed yet.'
        ui.text(screen, where, (install.x + 18, install.y + 108), 10, primary if installed_meta else MUTED,
                width=install.width - 36)
        install_button = controls['install-game']
        use_button = controls['use-installed']
        ui.button(screen, install_button, 'Reinstall game' if installed_meta else 'Install game', primary,
                  primary=not installed_meta, hovered=install_button.collidepoint(mouse), size=13)
        ui.button(screen, use_button, 'Use installed copy', primary,
                  hovered=use_button.collidepoint(mouse), disabled=installed_meta is None, size=13)

        # The Cube Client Windows installer
        ui.panel(screen, installer, fill=PANEL, border=LINE, radius=18)
        ui.text(screen, 'THE CUBE CLIENT SETUP  /  WINDOWS INSTALLER', (installer.x + 18, installer.y + 14), 9, primary,
                True)
        ui.text(screen, 'Build The Cube Client setup', (installer.x + 18, installer.y + 30), 20, TEXT, True)
        ui.paragraph(screen, 'Creates TheCubeClient-Setup.exe with Inno Setup 6: the client, the bundled game, '
                             'Start Menu shortcuts and an uninstaller.',
                     pygame.Rect(installer.x + 18, installer.y + 64, installer.width - 36, 36), 11, MUTED)
        if setup is not None:
            setup_note, setup_color = f'Setup ready: {setup}', primary
        elif state.installer_busy:
            setup_note, setup_color = 'Building the Windows installer...', primary
        elif state.installer_error:
            setup_note, setup_color = state.installer_error, DANGER
        else:
            setup_note, setup_color = ('Not built yet. Building needs Windows and Inno Setup 6.', MUTED)
        ui.text(screen, setup_note, (installer.x + 18, installer.y + 102), 10, setup_color,
                width=installer.width - 36)
        build_button = controls['build-installer']
        folder_button = controls['open-installer']
        link_button = controls['link:loader']
        ui.button(screen, build_button, 'Building...' if state.installer_busy else 'Build installer', primary,
                  primary=True, hovered=build_button.collidepoint(mouse), disabled=state.installer_busy, size=13)
        ui.button(screen, folder_button, 'Open folder', primary, hovered=folder_button.collidepoint(mouse), size=13)
        ui.button(screen, link_button, 'NuttyMod Loader', primary, hovered=link_button.collidepoint(mouse),
                  size=13)

        status = pygame.Rect(x, 564, cw, 116)
        ui.panel(screen, status, fill=PANEL_SOFT, border=LINE, radius=16, shadow=False)
        ui.text(screen, 'STUDIOS STATUS', (status.x + 18, status.y + 12), 9, MUTED, True)
        ui.text(screen, state.status, (status.x + 18, status.y + 30), 14, TEXT, True, width=status.width - 36)
        ui.text(screen, 'The optimizer switch here is the same setting as the F8 menu in game. The installer and the '
                        'game install are optional.',
                (status.x + 18, status.y + 62), 11, MUTED, width=status.width - 36)
        ui.text(screen, 'The Cube Client is an independent project, not an official Nuttyinc release.',
                (status.x + 18, status.y + 88), 11, DIM, width=status.width - 36)

    def _draw_downloads(self, screen, width, height, primary, second, mouse) -> None:
        state = self.state
        x, cw = 282, width - 306
        ui.text(screen, 'OFFICIAL BUILDS  /  OPTIONAL DOWNLOADS', (x, 42), 11, primary, True)
        ui.text(screen, 'Downloads', (x - 2, 62), 44, TEXT, True)
        ui.text(screen, 'Official stable builds from GitHub. Each file is SHA-256 verified. The bundled game stays the default.',
                (x, 130), 14, MUTED, width=cw)

        catalog = state.release_catalog
        controls = {action: rect for rect, action in self.controls()}
        busy = state.release_busy
        selected = state.release_for(state.selected_release)
        installed = state.installed_build(state.selected_release) is not None if selected else False

        releases = pygame.Rect(x, 160, cw, 296)
        ui.panel(screen, releases, fill=PANEL, border=LINE, radius=20)
        ui.text(screen, 'OFFICIAL STABLE RELEASES', (releases.x + 20, releases.y + 14), 10, primary, True)
        ui.text(screen, 'Stable releases with a GitHub SHA-256 digest', (releases.right - 20, releases.y + 14), 10, MUTED,
                anchor='topright')
        if not catalog:
            ui.text(screen, 'No release list loaded yet.', (releases.x + 20, releases.y + 66), 20, TEXT, True)
            ui.paragraph(screen, 'Press Refresh list to fetch official stable versions from GitHub. The launcher needs '
                                'the internet only for this optional list. The bundled game works offline.',
                         pygame.Rect(releases.x + 20, releases.y + 102, releases.width - 40, 100), 13, MUTED)
        else:
            start, visible = self.release_window()
            for row, release in enumerate(visible):
                rect = self.release_row_rect(row)
                chosen = release['version'] == state.selected_release
                hovered = rect.collidepoint(mouse)
                fill = mix(PANEL, primary, 0.14) if chosen else (CARD_HOVER if hovered else PANEL_SOFT)
                border = primary if chosen else (tint(primary, 0.9) if hovered else LINE)
                ui.panel(screen, rect, fill=fill, border=border, radius=12, shadow=False)
                pygame.draw.circle(screen, primary if chosen else DIM, (rect.x + 16, rect.centery), 4)
                ui.text(screen, release['version'], (rect.x + 30, rect.centery), 15,
                        TEXT if chosen else mix(TEXT, MUTED, 0.25), True, anchor='midleft')
                kind_label = 'PORTABLE ZIP' if release['kind'] == 'zip' else 'STANDALONE EXE'
                kind_rect = pygame.Rect(rect.x + 126, rect.centery - 11, 108, 22)
                ui.pill(screen, kind_rect, mix(CARD, primary, 0.14), mix(LINE, primary, 0.3))
                ui.text(screen, kind_label, kind_rect.center, 8, primary, True, anchor='center')
                ui.text(screen, f"{release['size'] / 1048576:.1f} MB", (rect.x + 250, rect.centery), 11, MUTED,
                        anchor='midleft')
                ui.text(screen, f"SHA-256 {release['sha256'][:12]}...", (rect.x + 322, rect.centery), 11, DIM,
                        anchor='midleft')
                if state.installed_build(release['version']) is not None:
                    saved_rect = pygame.Rect(rect.right - 124, rect.centery - 12, 112, 24)
                    ui.pill(screen, saved_rect, mix(PANEL, primary, 0.22), mix(LINE, primary, 0.48))
                    ui.text(screen, 'DOWNLOADED', saved_rect.center, 8, primary, True, anchor='center')
            if len(catalog) > RELEASES_PER_PAGE:
                prev_rect, next_rect = self.pager_rects()
                last = start + len(visible)
                ui.button(screen, prev_rect, 'Previous', primary,
                          hovered=start > 0 and prev_rect.collidepoint(mouse), disabled=start == 0, size=12)
                ui.button(screen, next_rect, 'Next', primary,
                          hovered=last < len(catalog) and next_rect.collidepoint(mouse),
                          disabled=last >= len(catalog), size=12)
                ui.text(screen, f'Showing {start + 1}-{last} of {len(catalog)}',
                        (x + 255, prev_rect.centery), 11, MUTED, anchor='midleft')

        action = pygame.Rect(x, 468, cw, 132)
        ui.panel(screen, action, fill=PANEL, border=LINE, radius=18)
        if selected:
            ui.text(screen, 'SELECTED RELEASE', (action.x + 20, action.y + 12), 9, MUTED, True)
            ui.text(screen, selected['version'], (action.x + 20, action.y + 26), 20, TEXT, True)
            kind_text = 'Portable ZIP' if selected['kind'] == 'zip' else 'Standalone EXE'
            detail = (f"{kind_text}  •  {selected['size'] / 1048576:.1f} MB  •  "
                      f"SHA-256 {selected['sha256'][:16]}...")
            ui.text(screen, detail, (action.right - 20, action.y + 38), 11, MUTED, anchor='topright')
            ui.text(screen, 'Downloaded and verified. Ready to launch.' if installed else
                    'Not downloaded yet. The launcher checks the size and SHA-256 after download.',
                    (action.x + 20, action.y + 55), 11, primary if installed else MUTED)
        else:
            ui.text(screen, 'SELECT A RELEASE', (action.x + 20, action.y + 12), 9, MUTED, True)
            ui.text(screen, 'Refresh the list to begin.', (action.x + 20, action.y + 30), 17, TEXT, True)
            ui.text(screen, 'Downloads are optional. Nothing changes until you choose to download and launch a build.',
                    (action.x + 20, action.y + 55), 11, MUTED)
        refresh_rect = controls['refresh-releases']
        download_rect = controls['download-release']
        launch_rect = controls['launch-official']
        refresh_label = 'Refreshing...' if busy and state.release_action == 'refresh' else 'Refresh list'
        download_label = 'Downloading...' if busy and state.release_action == 'download' else 'Download & verify'
        ui.button(screen, refresh_rect, refresh_label, primary, hovered=refresh_rect.collidepoint(mouse),
                  disabled=busy, size=13)
        ui.button(screen, download_rect, download_label, primary, primary=True,
                  hovered=download_rect.collidepoint(mouse), disabled=busy or selected is None or installed, size=14)
        ui.button(screen, launch_rect, 'Launch official', primary, hovered=launch_rect.collidepoint(mouse),
                  disabled=busy or not installed, size=14)

        status = pygame.Rect(x, 610, cw, 74)
        ui.panel(screen, status, fill=PANEL_SOFT, border=LINE, radius=16, shadow=False)
        ui.text(screen, 'DOWNLOAD STATUS', (status.x + 18, status.y + 10), 9, MUTED, True)
        ui.text(screen, state.status, (status.x + 18, status.y + 25), 13, TEXT, True, width=status.width - 36)
        if busy and state.release_progress:
            note, note_color = state.release_progress, primary
        else:
            note = ('Bundled game stays the default. Official builds are separate and unmodified; client mods do not apply.')
            note_color = MUTED
        ui.text(screen, note, (status.x + 18, status.y + 50), 11, note_color, width=status.width - 36)

    def _draw_control_row(self, screen, rect, label, detail, value, control, primary, hovered) -> None:
        ui.panel(screen, rect, fill=CARD_HOVER if hovered else PANEL, border=tint(primary, 0.9) if hovered else LINE,
                 radius=15, shadow=False)
        ui.text(screen, label, (rect.x + 18, rect.y + 10), 16, TEXT, True)
        ui.text(screen, detail, (rect.x + 18, rect.y + 33), 11, MUTED, width=rect.width - 270)
        kind = control[0]
        if kind == 'toggle':
            enabled = bool(value)
            toggle = pygame.Rect(rect.right - 66, rect.centery - 13, 44, 26)
            ui.toggle(screen, toggle, enabled, primary)
            ui.text(screen, 'ON' if enabled else 'OFF', (toggle.x - 12, rect.centery), 11, primary if enabled else MUTED,
                    True, anchor='midright')
        else:
            chip_width = max(98, ui.font(13, True).size(str(value))[0] + 30)
            chip = pygame.Rect(rect.right - 18 - chip_width, rect.centery - 15, chip_width, 30)
            ui.pill(screen, chip, mix(CARD, primary, 0.16), mix(LINE, primary, 0.45))
            ui.text(screen, str(value), chip.center, 13, primary, True, anchor='center')

    def _draw_settings(self, screen, width, height, primary, second, mouse) -> None:
        state = self.state
        x, cw = 282, width - 306
        ui.text(screen, 'MAKE IT YOURS', (x, 42), 11, primary, True)
        ui.text(screen, 'Settings', (x - 2, 62), 44, TEXT, True)
        ui.text(screen, 'These options style the launcher and write the same client settings the F8 menu uses.',
                (x, 130), 14, MUTED, width=cw)
        accent_name = ACCENTS.get(state.settings.get('accent'), ACCENTS['mint'])['name']
        rows = (
            ('Client accent', 'Mint, Azure, Violet, Sunset and Rose. Applies to both apps.',
             accent_name, ('cycle',), 'cycle:accent'),
            ('Cube Optimizer default', 'Force Fast CPE: 12 iterations, 800 particles, 120 Hz in solo play.',
             bool(state.client_settings.get('optimizer')), ('toggle',), 'toggle:optimizer'),
            ('NNPE default', 'Turn off the optional Node bridge. Physics runs fully in-process.',
             bool(state.client_settings.get('nnpe')), ('toggle',), 'toggle:nnpe'),
            ('Close launcher on play', 'Keep the launcher open to see the game status after launch.',
             bool(state.settings.get('close_on_launch')), ('toggle',), 'toggle:close'),
        )
        for index, (label, detail, value, control, action) in enumerate(rows):
            rect = pygame.Rect(x, 176 + index * 68, cw, 58)
            self._draw_control_row(screen, rect, label, detail, value, control, primary, rect.collidepoint(mouse))
        reset_rect = pygame.Rect(x, 484, 310, 44)
        hovered = reset_rect.collidepoint(mouse)
        label = 'Confirm reset' if self.pending_reset else 'Reset client settings'
        pygame.draw.rect(screen, mix(CARD, DANGER, 0.24 if hovered or self.pending_reset else 0.1), reset_rect,
                         border_radius=11)
        pygame.draw.rect(screen, DANGER if hovered or self.pending_reset else LINE, reset_rect, 1, border_radius=11)
        ui.text(screen, label, (reset_rect.x + 16, reset_rect.centery), 14,
                DANGER if self.pending_reset else mix(TEXT, DANGER, 0.35), True, anchor='midleft')
        ui.text(screen, 'This clears client settings except licence acceptance. Click twice to confirm.',
                (x + 328, reset_rect.centery), 11, MUTED, anchor='midleft', width=cw - 328)

        status = pygame.Rect(x, 558, cw, 108)
        ui.panel(screen, status, fill=PANEL_SOFT, border=LINE, radius=16, shadow=False)
        ui.text(screen, 'SETTINGS STORAGE', (status.x + 18, status.y + 14), 9, MUTED, True)
        ui.text(screen, f'Launcher: {state.settings_path}', (status.x + 18, status.y + 33), 12, TEXT, width=status.width - 36)
        client_path = state.client_store().path if state.game_ready() else 'Select a game folder first'
        ui.text(screen, f'Client: {client_path}', (status.x + 18, status.y + 56), 12, MUTED, width=status.width - 36)
        ui.text(screen, state.status, (status.x + 18, status.y + 82), 12, primary, True, width=status.width - 36)

    def _draw_about(self, screen, width, height, primary, second, mouse) -> None:
        state = self.state
        x, cw = 282, width - 306
        ui.text(screen, 'ABOUT THIS BUILD', (x, 42), 11, primary, True)
        ui.text(screen, 'A Fluent Cube, made in Python.', (x - 2, 62), 38, TEXT, True)
        ui.text(screen, 'The Cube Client is an independent client layer for The Cube Beta. It is not an official Nuttyinc release.',
                (x, 124), 14, MUTED, width=cw)

        top = pygame.Rect(x, 160, cw, 152)
        ui.panel(screen, top, fill=PANEL, border=LINE, radius=20)
        ui.text(screen, f'{NAME} {VERSION}', (top.x + 20, top.y + 16), 22, TEXT, True)
        intro = ('Front end and launcher: all new code in Python (Pygame + standard library).',
                 f'Game source: The Cube Beta {UPSTREAM_GAME_VERSION} by nuttyinc578, MIT licence.',
                 'Client core: adapted from NuttyMod Client 1.0.2 by nuttyinc578, CC0 licence.',
                 'The upstream game keeps its original files, including its optional non-Python helpers.')
        for index, line in enumerate(intro):
            ui.text(screen, line, (top.x + 20, top.y + 50 + index * 23), 12, MUTED, width=top.width - 40)

        fixes = pygame.Rect(x, 326, cw, 200)
        ui.panel(screen, fixes, fill=PANEL, border=LINE, radius=20)
        ui.text(screen, 'BUG FIXES IN THIS CLIENT', (fixes.x + 20, fixes.y + 16), 10, primary, True)
        for index, line in enumerate(FIX_LINES):
            pygame.draw.circle(screen, primary, (fixes.x + 27, fixes.y + 50 + index * 27 - 1), 2)
            ui.text(screen, line, (fixes.x + 40, fixes.y + 42 + index * 27), 13, mix(TEXT, MUTED, 0.35),
                    width=fixes.width - 60)

        for rect, action in self.controls():
            if not action.startswith('link:'):
                continue
            label = {'link:cube': 'The Cube Beta', 'link:nuttymod': 'NuttyMod Client', 'link:readme': 'Project README'}[action]
            ui.button(screen, rect, label, primary, hovered=rect.collidepoint(mouse), size=14)
        status = pygame.Rect(x, 604, cw, 64)
        ui.panel(screen, status, fill=PANEL_SOFT, border=LINE, radius=16, shadow=False)
        ui.text(screen, state.status, (status.x + 18, status.centery), 13, TEXT, width=status.width - 36,
                anchor='midleft')

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        self.running = True
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    self.handle_click(event.pos)
            if not self.running:
                break
            self.render()
            pygame.display.flip()
            self.clock.tick(60)


def show(state: LauncherState) -> None:
    if not pygame.get_init():
        pygame.init()
    ui_state = LauncherUI(state)
    ui_state.run()
    pygame.quit()


__all__ = ['LauncherUI', 'show', 'FIX_LINES']
