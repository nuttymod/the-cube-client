"""The in-game Cube Client: hooks, settings pages, mod menu, HUD and optimizer."""
from __future__ import annotations

import colorsys
import os
import time
import webbrowser
from pathlib import Path
from types import MethodType

import pygame

from . import CORE, NAME, UPSTREAM_GAME_VERSION, VERSION, addons_screen, fixes, hud, nnpe, title_screen, ui
from .optimizer import CPEConfiguration
from .settings import CHOICES, CPE_DEFAULTS, DEFAULTS, MOD_KEYS, SettingsStore, valid_value
from .theme import (ACCENTS, ACCENT_ORDER, CARD, CARD_HOVER, DANGER, DIM, LINE, MUTED, PANEL, PANEL_SOFT,
                    TEXT, WARNING, accent, mix, secondary, tint)

TABS = ('Display', 'Physics', 'CPE Basic', 'CPE Advanced', 'Optimizer', 'Mods', 'About')
PALETTE = ((111, 245, 193), (118, 195, 255), (185, 157, 255), (255, 178, 211))
PROJECT_URL = 'https://github.com/nuttyinc578/the-cube'
CORE_URL = 'https://github.com/nuttyinc578/nuttymod-client-for-the-cube-beta'

LABELS = {
    'fps': ('FPS counter', 'Frame rate and average frame time.'),
    'stats': ('Session statistics', 'Shape count, mode and active client state.'),
    'crosshair': ('Precision crosshair', 'A mint crosshair follows your pointer.'),
    'keys': ('Keystrokes', 'Show C, E, P and Space while playing.'),
    'neon': ('Neon palette', 'Mint, blue, lavender and pink shapes in solo play.'),
    'rainbow': ('Rainbow shapes', 'Cycle the hue for every new solo shape.'),
    'low_gravity': ('Low gravity', 'One-quarter gravity in solo play.'),
    'slow_motion': ('Half-speed physics', 'Run solo physics at half speed.'),
    'cpe_enabled': ('Custom CPE settings', 'Apply basic and advanced tuning in solo play.'),
    'cpe_particles': ('CPE particles', 'Turn IPE effects on or off while tuning is enabled.'),
    'optimizer': ('Cube Optimizer', 'Force Fast CPE in solo play. No Root required.'),
    'nnpe': ('NNPE mode', 'Native, no-process engine. Turns off the optional Node bridge.'),
}
CYCLES = {
    'theme': ('Game theme', 'Click to cycle the eight built-in sandbox themes.'),
    'accent': ('Client accent', 'Click to cycle Mint, Azure, Violet, Sunset and Rose.'),
    'cpe_preset': ('CPE preset', 'Click to cycle Balanced, Quality and Custom.'),
    'cpe_iterations': ('Solver iterations', 'Click to cycle 4, 8, 12, 20 and 30.'),
    'cpe_particle_limit': ('Particle budget', 'Click to cycle 0, 200, 800, 1600 and 4000.'),
    'cpe_step_hz': ('Simulation rate', 'Click to cycle 60, 120 and 240 Hz.'),
}
BUTTON_LABELS = {
    'rain': 'Spawn 8 shapes', 'clear': 'Clear shapes', 'reset-cpe': 'Reset CPE to game defaults',
    'reset-mods': 'Reset all mods', 'reset': 'Reset all client settings',
    'github-cube': 'Open The Cube Beta on GitHub', 'github-nuttymod': 'Open NuttyMod Client on GitHub',
}
SOLO_ONLY = set(MOD_KEYS) - {'crosshair', 'keys'} | set(CPE_DEFAULTS) | {'optimizer', 'nnpe', 'reset-cpe',
                                                                         'rain', 'clear'}


class CubeClient:
    def __init__(self, app, game_root, settings=None):
        self.app = app
        self.root = Path(game_root).resolve()
        self.store = SettingsStore(self.root)
        self.path = self.store.path
        if settings is not None:
            merged = dict(DEFAULTS)
            for key in DEFAULTS:
                value = settings.get(key, DEFAULTS[key]) if isinstance(settings, dict) else DEFAULTS[key]
                if valid_value(key, value):
                    merged[key] = value
            self.settings = merged
        else:
            self.settings = self.store.load()
        self.open = False
        self.tab = 'Display'
        self.in_simulation = False
        self.multiplayer = False
        self.world = None
        self.shape_count = 0
        self.held: set[int] = set()
        self.status = 'Ready. Press F8 for the client menu.'
        self.engine_states: list[CPEConfiguration] = []
        self.optimizer_active = False
        self._performance = None
        self._performance_checked = False
        self._previous_fast = None
        self.splash_seconds = 1.25

    # ------------------------------------------------------------------ setup and hooks
    def install(self) -> None:
        app = self.app
        if getattr(app, 'cube_client_enabled', False):
            return
        common, toast = app.common_events, app.draw_toast
        simulation, game_hud = app.run_simulation, app.draw_game_hud
        licence = app.licence_dialog
        client = self

        def common_events(app, events):
            # CPELoader's reserved shortcuts run first through the original wrapper.
            if not common(events):
                return False
            client.handle_events(events)
            return True

        def draw_toast(app):
            client.draw()
            return toast()

        def draw_game_hud(app, *args, **kwargs):
            client.shape_count = args[0] if args else kwargs.get('shape_count', 0)
            return hud.draw_hud(client, *args, **kwargs)

        def licence_dialog(app):
            if client.settings.get('licence_accepted'):
                return True
            if licence():
                client.settings['licence_accepted'] = True
                client.save(silent=True)
                return True
            return False

        def fall_update_screen(app):
            return title_screen.splash(app, client)

        def main_menu(app):
            return title_screen.run(app, client)

        def settings_menu(app):
            client.open = True
            client.tab = 'Display'
            client.status = 'Client settings opened. Press Esc to return.'

        def addons_menu(app):
            return addons_screen.run(app, client)

        def run_simulation(app, peer=None, is_host=True):
            import cube_core
            client.in_simulation = True
            client.multiplayer = peer is not None
            client.world = None
            client.shape_count = 0
            nnpe.apply_environment(client.settings['nnpe'])
            world_type = cube_core.PhysicsWorld
            update, spawn = world_type.update, world_type.spawn

            def update_world(world, dt, wind=0, gravity_scale=1):
                client.world = world
                if client.settings['nnpe']:
                    nnpe.disable_bridge(world)
                client.configure_cpe()
                speed = 0.5 if client.settings['slow_motion'] else 1.0
                gravity = 0.25 if client.settings['low_gravity'] else 1.0
                return update(world, dt * speed, wind, gravity_scale * gravity)

            def spawn_shape(world, x, y, owner='host', spec=None, color=None):
                if color is None:
                    if client.settings['rainbow']:
                        hue = (len(world.entities) * 0.11 + time.monotonic() * 0.03) % 1.0
                        color = tuple(int(channel * 255) for channel in colorsys.hsv_to_rgb(hue, 0.68, 1.0))
                    elif client.settings['neon']:
                        color = PALETTE[len(world.entities) % len(PALETTE)]
                return spawn(world, x, y, owner, spec, color)

            # Multiplayer keeps the game's existing host/guest physics rules.
            if not client.multiplayer:
                world_type.update, world_type.spawn = update_world, spawn_shape
            try:
                return simulation(peer=peer, is_host=is_host)
            finally:
                if not client.multiplayer:
                    world_type.update, world_type.spawn = update, spawn
                client.in_simulation = False
                client.multiplayer = False
                try:
                    client.restore_cpe()
                finally:
                    client.world = None
                    client.held.clear()

        app.common_events = MethodType(common_events, app)
        app.draw_toast = MethodType(draw_toast, app)
        app.draw_game_hud = MethodType(draw_game_hud, app)
        app.run_simulation = MethodType(run_simulation, app)
        app.licence_dialog = MethodType(licence_dialog, app)
        app.fall_update_screen = MethodType(fall_update_screen, app)
        app.main_menu = MethodType(main_menu, app)
        app.settings_menu = MethodType(settings_menu, app)
        app.addons_menu = MethodType(addons_menu, app)
        app.parse_address = lambda value: fixes.parse_address(value)
        app.cube_client = self
        app.cube_client_enabled = True
        app.custom_cube_name = NAME
        pygame.display.set_caption(f'{NAME} {VERSION} | The Cube Beta {UPSTREAM_GAME_VERSION}')

    # ------------------------------------------------------------------ settings
    def save(self, silent: bool = False) -> bool:
        ok = self.store.save(self.settings)
        if not silent:
            self.status = 'Settings saved.' if ok else 'Could not save settings. Changes apply for this session.'
        return ok

    def value_for(self, key: str):
        if key == 'theme':
            return str(self.app.settings.get('theme', 'halloween')).title()
        if key == 'accent':
            return ACCENTS.get(self.settings.get('accent'), ACCENTS['mint'])['name']
        return str(self.settings[key])

    def optimizer_status(self) -> str:
        if not self.settings['optimizer']:
            return 'OFF'
        if self.multiplayer:
            return 'SOLO PLAY ONLY'
        if self.optimizer_active:
            return 'ACTIVE / FAST CPE'
        if self.in_simulation and self.world is not None:
            return 'UNSUPPORTED CPE ENGINE'
        return 'ARMED FOR NEXT SOLO SESSION'

    def nnpe_status(self) -> str:
        if not self.settings['nnpe']:
            return 'OFF'
        if self.in_simulation and not self.multiplayer and self.world is not None:
            return 'ACTIVE / NO NODE BRIDGE' if nnpe.bridge_disabled(self.world) else 'APPLIES NEXT SESSION'
        return 'ARMED FOR NEXT SOLO SESSION'

    # ------------------------------------------------------------------ optimization and CPE
    def root_ready(self) -> bool:
        # Kept for add-on parity. This client's optimizer does not require Root.
        return True

    def sync_fast_mode(self, enabled: bool) -> None:
        if enabled and not self._performance_checked:
            import importlib
            self._performance_checked = True
            try:
                module = importlib.import_module('cpe.performance')
                if callable(getattr(module, 'fast_enabled', None)) and callable(getattr(module, 'set_fast_mode', None)):
                    self._performance = module
            except ImportError:
                self._performance = None
        if self._performance is None:
            return
        if enabled:
            if self._previous_fast is None:
                self._previous_fast = self._performance.fast_enabled()
            if not self._performance.fast_enabled():
                self._performance.set_fast_mode(True)
        elif self._previous_fast is not None:
            previous, self._previous_fast = self._previous_fast, None
            self._performance.set_fast_mode(previous)

    def configure_cpe(self) -> None:
        self.optimizer_active = False
        if not self.in_simulation or self.multiplayer or self.world is None:
            self.sync_fast_mode(False)
            return
        engine = getattr(self.world, 'cpe', None)
        if engine is None:
            return
        state = next((item for item in self.engine_states if item.engine is engine), None)
        if state is None:
            state = CPEConfiguration(engine)
            self.engine_states.append(state)
        optimizer = bool(self.settings['optimizer']) and state.supported
        # Capture the untouched engine before global Fast CPE changes its limits.
        if state.supported and not state.active and (optimizer or self.settings['cpe_enabled']):
            state.capture()
        self.sync_fast_mode(optimizer)
        self.optimizer_active = state.apply(self.settings, optimizer)

    def restore_cpe(self) -> None:
        try:
            self.sync_fast_mode(False)
        finally:
            for state in self.engine_states:
                state.restore()
            self.engine_states.clear()
            self.optimizer_active = False

    # ------------------------------------------------------------------ input and layout
    def handle_events(self, events) -> None:
        remaining = []
        blocked = self.open
        input_types = (pygame.KEYDOWN, pygame.KEYUP, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
                       pygame.MOUSEMOTION, pygame.MOUSEWHEEL, pygame.TEXTINPUT)
        for event in events:
            if event.type == pygame.WINDOWFOCUSLOST:
                self.held.clear()
            elif event.type == pygame.KEYDOWN:
                self.held.add(event.key)
            elif event.type == pygame.KEYUP:
                self.held.discard(event.key)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F8:
                blocked = True
                if not getattr(event, 'repeat', False):
                    self.open = not self.open
                    self.status = ('Menu opened. Tab changes page. Esc closes.' if self.open
                                   else 'Menu closed.')
                continue
            if self.open:
                blocked = True
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self.open = False
                        self.status = 'Menu closed.'
                    elif event.key == pygame.K_TAB:
                        step = -1 if event.mod & pygame.KMOD_SHIFT else 1
                        self.tab = TABS[(TABS.index(self.tab) + step) % len(TABS)]
                    continue
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for rect, action in self.controls():
                        if rect.collidepoint(event.pos):
                            self.activate(action)
                            break
                    continue
                if event.type in input_types:
                    continue
            if blocked and event.type in input_types:
                continue
            remaining.append(event)
        events[:] = remaining

    def layout(self) -> pygame.Rect:
        width, height = self.app.screen.get_size()
        panel = pygame.Rect(0, 0, min(900, width - 28), min(640, height - 24))
        panel.center = (width // 2, height // 2)
        return panel

    def controls(self):
        p = self.layout()
        cx, cy, cw = p.x + 226, p.y + 100, p.width - 250
        controls = [(pygame.Rect(p.right - 56, p.y + 22, 32, 32), 'close')]
        controls += [(pygame.Rect(p.x + 14, p.y + 96 + index * 46, 184, 40), 'tab:' + tab)
                     for index, tab in enumerate(TABS)]
        if self.tab == 'Display':
            controls += [(pygame.Rect(cx, cy + index * 62, cw, 56), key)
                         for index, key in enumerate(('fps', 'stats', 'crosshair', 'keys'))]
            y = cy + 4 * 62 + 6
            controls += [(pygame.Rect(cx, y, cw, 48), 'cycle:theme'),
                         (pygame.Rect(cx, y + 56, cw, 48), 'cycle:accent')]
        elif self.tab == 'Physics':
            controls += [(pygame.Rect(cx, cy + index * 62, cw, 56), key)
                         for index, key in enumerate(('low_gravity', 'slow_motion', 'neon', 'rainbow'))]
            y = cy + 4 * 62 + 6
            half = (cw - 12) // 2
            controls += [(pygame.Rect(cx, y, half, 44), 'rain'),
                         (pygame.Rect(cx + half + 12, y, half, 44), 'clear')]
        elif self.tab == 'CPE Basic':
            controls += [(pygame.Rect(cx, cy + index * 62, cw, 56), action)
                         for index, action in enumerate(('cpe_enabled', 'cycle:cpe_preset', 'cpe_particles'))]
            controls.append((pygame.Rect(cx, cy + 198, cw, 42), 'reset-cpe'))
        elif self.tab == 'CPE Advanced':
            controls += [(pygame.Rect(cx, cy + index * 62, cw, 56), 'cycle:' + key)
                         for index, key in enumerate(('cpe_iterations', 'cpe_particle_limit', 'cpe_step_hz'))]
            controls.append((pygame.Rect(cx, cy + 198, cw, 42), 'reset-cpe'))
        elif self.tab == 'Optimizer':
            controls += [(pygame.Rect(cx, cy + index * 62, cw, 56), action)
                         for index, action in enumerate(('optimizer', 'nnpe'))]
        elif self.tab == 'Mods':
            controls += [(pygame.Rect(cx, cy + index * 52, cw, 48), key)
                         for index, key in enumerate(MOD_KEYS)]
            controls.append((pygame.Rect(cx, cy + 6 * 52 + 2, cw, 42), 'reset-mods'))
        elif self.tab == 'About':
            controls += [(pygame.Rect(cx, cy + offset, cw, 42), action)
                         for offset, action in ((326, 'github-cube'), (376, 'github-nuttymod'), (426, 'reset'))]
        return controls

    # ------------------------------------------------------------------ actions
    def activate(self, action: str) -> None:
        key = action.removeprefix('cycle:')
        solo_tab = self.tab in ('Physics', 'CPE Basic', 'CPE Advanced', 'Optimizer', 'Mods')
        if self.multiplayer and (key in SOLO_ONLY or action in SOLO_ONLY) and solo_tab:
            self.status = 'CPE, optimizer and physics controls apply to solo play.'
            return
        if action == 'close':
            self.open = False
            self.status = 'Menu closed.'
        elif action.startswith('tab:'):
            if action[4:] in TABS:
                self.tab = action[4:]
        elif action == 'cycle:accent':
            current = self.settings.get('accent', 'mint')
            index = ACCENT_ORDER.index(current) if current in ACCENT_ORDER else 0
            self.settings['accent'] = ACCENT_ORDER[(index + 1) % len(ACCENT_ORDER)]
            self.save(silent=True)
            self.status = f"Accent set to {self.value_for('accent')}."
        elif action == 'cycle:theme':
            import cube_core
            names = list(cube_core.THEMES)
            current = self.app.settings.get('theme', 'halloween')
            index = names.index(current) if current in names else 0
            self.app.settings['theme'] = names[(index + 1) % len(names)]
            cube_core.save_settings(self.app.settings)
            getattr(self.app, 'background_cache', {}).clear()
            self.status = f"Game theme set to {self.value_for('theme')}."
        elif action.startswith('cycle:') and key in CHOICES:
            if self.multiplayer:
                self.status = 'CPE controls apply to solo play.'
                return
            choices = CHOICES[key]
            self.settings[key] = choices[(choices.index(self.settings[key]) + 1) % len(choices)]
            self.settings['cpe_enabled'] = True
            if key == 'cpe_preset' and self.settings[key] != 'Custom':
                iterations, limit = (12, 1600) if self.settings[key] == 'Balanced' else (30, 4000)
                self.settings.update(cpe_iterations=iterations, cpe_particle_limit=limit, cpe_step_hz=120)
            elif key != 'cpe_preset':
                self.settings['cpe_preset'] = 'Custom'
            self.save(silent=True)
            self.configure_cpe()
            self.status = f'{CYCLES[key][0]} set to {self.settings[key]}.'
        elif action == 'reset-cpe':
            self.settings.update(CPE_DEFAULTS)
            self.save(silent=True)
            self.configure_cpe()
            self.status = 'CPE reset to game defaults for this solo session.'
        elif action == 'reset-mods':
            for mod_key in MOD_KEYS:
                self.settings[mod_key] = DEFAULTS[mod_key]
            self.save(silent=True)
            self.configure_cpe()
            self.status = 'Mods reset to their defaults.'
        elif action == 'optimizer':
            self.settings['optimizer'] = not self.settings['optimizer']
            self.save(silent=True)
            self.configure_cpe()
            if self.settings['optimizer']:
                self.status = ('Cube Optimizer active: Fast CPE, up to 12 iterations, 800 particles, 120 Hz.'
                               if self.optimizer_active else 'Cube Optimizer armed for the next solo session.')
            else:
                self.status = 'Cube Optimizer off. Original engine settings restored.'
        elif action == 'nnpe':
            self.settings['nnpe'] = not self.settings['nnpe']
            nnpe.apply_environment(self.settings['nnpe'])
            self.save(silent=True)
            stopped = False
            if (self.settings['nnpe'] and self.in_simulation and not self.multiplayer
                    and self.world is not None):
                stopped = nnpe.disable_bridge(self.world)
            if self.settings['nnpe']:
                self.status = ('NNPE active: Node bridge stopped for this solo session.' if stopped
                               else 'NNPE on: the Node bridge stays off in new solo sessions.')
            else:
                self.status = 'NNPE off. The Node bridge can start again next session.'
        elif action in DEFAULTS:
            if self.multiplayer and action in SOLO_ONLY:
                self.status = 'Physics controls apply to solo play.'
                return
            self.settings[action] = not self.settings[action]
            self.save(silent=True)
            self.configure_cpe()
            self.status = f"{LABELS.get(action, (action, ''))[0]}: {'ON' if self.settings[action] else 'OFF'}."
        elif action in ('rain', 'clear'):
            if not self.in_simulation or self.multiplayer or self.world is None:
                self.status = 'Start a solo game to use session actions.'
                return
            if action == 'clear':
                self.world.clear()
                self.status = 'Shapes cleared.'
            else:
                width = self.app.screen.get_width()
                for index in range(8):
                    self.world.spawn(70 + index * (width - 140) / 7, 100 + (index % 3) * 18)
                self.status = 'Spawned eight shapes.'
        elif action == 'reset':
            self.settings = self.store.reset(self.settings)
            self.save(silent=True)
            self.configure_cpe()
            self.status = 'All client settings reset. Licence acceptance and accent stay.'
        elif action in ('github-cube', 'github-nuttymod'):
            webbrowser.open(PROJECT_URL if action == 'github-cube' else CORE_URL)
            self.status = 'Opened the GitHub page in your browser.'

    # ------------------------------------------------------------------ drawing
    def draw(self) -> None:
        self.configure_cpe()
        if self.in_simulation:
            self._draw_game_overlays()
        if self.open:
            self.draw_menu(self.app.screen)

    def _draw_game_overlays(self) -> None:
        app = self.app
        screen = app.screen
        width, height = screen.get_size()
        primary, second = accent(self.settings), secondary(self.settings)
        badge = pygame.Rect(width - 238, 76, 222, 34)
        ui.pill(screen, badge, (8, 12, 23), mix(LINE, primary, 0.25), radius=11)
        ui.text(screen, 'CUBE CLIENT', (badge.x + 12, badge.y + 9), 13, primary, True)
        ui.text(screen, 'F8  MOD MENU', (badge.right - 12, badge.y + 10), 11, MUTED, True, anchor='topright')
        lines = []
        if self.settings.get('fps'):
            fps = app.clock.get_fps()
            lines.append(f'{fps:.0f} FPS  /  {1000 / fps:.1f} ms' if fps > 0 else 'FPS  /  warming up')
        if self.settings.get('stats'):
            mode = 'MULTIPLAYER' if self.multiplayer else 'SOLO'
            lines.append(f'{self.shape_count} SHAPES  /  {mode}')
            active = [] if self.multiplayer else [
                label for key, label in (('low_gravity', 'LOW GRAVITY'), ('slow_motion', 'HALF SPEED'),
                                         ('rainbow', 'RAINBOW'), ('neon', 'NEON')) if self.settings.get(key)]
            if active:
                lines.append('  /  '.join(active[:2]))
            if self.optimizer_active:
                lines.append('OPTIMIZER  /  FAST CPE')
            elif self.settings.get('nnpe') and not self.multiplayer and nnpe.bridge_disabled(self.world):
                lines.append('NNPE  /  NO NODE BRIDGE')
        if lines and not self.open:
            panel = pygame.Rect(width - 238, 114, 222, 14 + len(lines) * 21)
            ui.pill(screen, panel, (8, 12, 23), mix(LINE, primary, 0.18), radius=11)
            for index, line in enumerate(lines):
                color = primary if 'OPTIMIZER' in line or 'NNPE' in line else (mix(TEXT, second, 0.25) if index == 0 else TEXT)
                ui.text(screen, line, (panel.x + 12, panel.y + 8 + index * 21), 11, color, bold=index == 0)
        if self.open:
            return
        if self.settings.get('crosshair'):
            mouse = pygame.mouse.get_pos()
            for color, stroke in (((5, 10, 18), 4), (primary, 2)):
                pygame.draw.line(screen, color, (mouse[0] - 10, mouse[1]), (mouse[0] - 3, mouse[1]), stroke)
                pygame.draw.line(screen, color, (mouse[0] + 3, mouse[1]), (mouse[0] + 10, mouse[1]), stroke)
                pygame.draw.line(screen, color, (mouse[0], mouse[1] - 10), (mouse[0], mouse[1] - 3), stroke)
                pygame.draw.line(screen, color, (mouse[0], mouse[1] + 3), (mouse[0], mouse[1] + 10), stroke)
        if self.settings.get('keys'):
            for index, (key, label) in enumerate(((pygame.K_c, 'C'), (pygame.K_e, 'E'),
                                                   (pygame.K_p, 'P'), (pygame.K_SPACE, 'SPACE'))):
                rect = pygame.Rect(16 + index * 64, height - 110, 56, 36)
                active = key in self.held
                ui.pill(screen, rect, primary if active else (8, 12, 23), mix(LINE, primary, 0.3), radius=10)
                ui.text(screen, label, rect.center, 11, (10, 16, 27) if active else TEXT, True, anchor='center')

    def draw_menu(self, screen) -> None:
        p = self.layout()
        width, height = screen.get_size()
        primary, second = accent(self.settings), secondary(self.settings)
        ticks = pygame.time.get_ticks() / 1000
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((3, 5, 12, 208))
        screen.blit(shade, (0, 0))
        ui.panel(screen, p, fill=PANEL, border=LINE, radius=22)
        # Sidebar surface.
        sidebar = pygame.Surface((212, p.height - 2), pygame.SRCALPHA)
        pygame.draw.rect(sidebar, (13, 17, 30, 255), sidebar.get_rect(), border_radius=22)
        pygame.draw.rect(sidebar, (13, 17, 30, 255), (22, 0, 190, p.height - 2))
        screen.blit(sidebar, (p.x + 1, p.y + 1))
        pygame.draw.line(screen, LINE, (p.x + 212, p.y + 14), (p.x + 212, p.bottom - 14), 1)
        pygame.draw.line(screen, LINE, (p.x + 18, p.y + 82), (p.right - 18, p.y + 82), 1)

        cx, cy, cw = p.x + 226, p.y + 100, p.width - 250
        ui.draw_cube(screen, (p.x + 37, p.y + 44), 15, primary, second, ticks, glow=False, float_amp=0)
        ui.text(screen, 'THE CUBE', (p.x + 62, p.y + 24), 18, TEXT, True)
        ui.text(screen, 'CLIENT', (p.x + 62, p.y + 43), 18, primary, True)
        ui.text(screen, f'MOD MENU v{VERSION}', (p.x + 23, p.y + 67), 9, MUTED, True)

        ui.text(screen, self.tab.upper(), (cx, p.y + 35), 12, primary, True)
        ui.text(screen, 'CLIENT CONTROL CENTER', (p.right - 70, p.y + 36), 10, DIM, True, anchor='topright')

        controls = self.controls()
        mouse = pygame.mouse.get_pos()
        for rect, action in controls:
            if action == 'close':
                ui.close_button(screen, rect, rect.collidepoint(mouse))
        for rect, action in controls:
            if not action.startswith('tab:'):
                continue
            selected = action[4:] == self.tab
            hovered = rect.collidepoint(mouse)
            if selected:
                pygame.draw.rect(screen, primary, rect, border_radius=11)
                pygame.draw.circle(screen, (10, 16, 27), (rect.x + 17, rect.centery), 3)
                ui.text(screen, action[4:], (rect.x + 30, rect.centery), 15, (10, 16, 27), True, anchor='midleft')
            else:
                if hovered:
                    pygame.draw.rect(screen, CARD, rect, border_radius=11)
                ui.text(screen, action[4:], (rect.x + 30, rect.centery), 15, TEXT if hovered else MUTED,
                        hovered, anchor='midleft')

        disabled_keys = SOLO_ONLY if self.multiplayer else set()
        for rect, action in controls:
            if action in ('close',) or action.startswith('tab:'):
                continue
            hovered = rect.collidepoint(mouse)
            if action in LABELS:
                disabled = action in disabled_keys
                self._draw_toggle_row(screen, rect, action, hovered, disabled, primary, tall=rect.height >= 52)
            elif action.startswith('cycle:'):
                key = action[6:]
                disabled = key in ('cpe_preset', 'cpe_iterations', 'cpe_particle_limit', 'cpe_step_hz') and self.multiplayer
                self._draw_cycle_row(screen, rect, key, hovered, disabled, primary, second)
            elif action in BUTTON_LABELS:
                disabled = action in disabled_keys
                if action in ('rain', 'clear'):
                    disabled = disabled or not (self.in_simulation and self.world is not None)
                self._draw_action_button(screen, rect, action, hovered, disabled, primary)

        self._draw_tab_details(screen, p, cx, cy, cw, primary, second)
        pygame.draw.line(screen, LINE, (p.x + 18, p.bottom - 45), (p.right - 18, p.bottom - 45), 1)
        ui.text(screen, self.status, (p.x + 23, p.bottom - 23), 12, MUTED, width=p.width - 110, anchor='midleft')
        ui.text(screen, 'F8 / ESC', (p.right - 23, p.bottom - 23), 10, primary, True, anchor='midright')

    def _draw_toggle_row(self, screen, rect, action, hovered, disabled, primary, tall=True) -> None:
        pygame.draw.rect(screen, CARD_HOVER if hovered and not disabled else CARD, rect, border_radius=11)
        pygame.draw.rect(screen, tint(primary, 0.9) if hovered and not disabled else LINE, rect, 1, border_radius=11)
        label, detail = LABELS[action]
        ui.text(screen, label, (rect.x + 16, rect.y + (8 if tall else 6)), 16, DIM if disabled else TEXT, True)
        ui.text(screen, detail, (rect.x + 16, rect.y + (31 if tall else 26)), 11, DIM if disabled else MUTED,
                width=rect.width - 90)
        enabled = bool(self.settings.get(action)) and not disabled
        toggle = pygame.Rect(rect.right - 62, rect.centery - 13, 44, 26)
        ui.toggle(screen, toggle, enabled, primary, disabled)

    def _draw_cycle_row(self, screen, rect, key, hovered, disabled, primary, second) -> None:
        pygame.draw.rect(screen, CARD_HOVER if hovered and not disabled else CARD, rect, border_radius=11)
        pygame.draw.rect(screen, tint(primary, 0.9) if hovered and not disabled else LINE, rect, 1, border_radius=11)
        label, detail = CYCLES[key]
        ui.text(screen, label, (rect.x + 16, rect.y + 6), 15, DIM if disabled else TEXT, True)
        ui.text(screen, detail, (rect.x + 16, rect.y + 26), 11, DIM if disabled else MUTED,
                width=rect.width - 150)
        value = self.value_for(key)
        chip_width = max(98, ui.font(13, True).size(value)[0] + 28)
        chip = pygame.Rect(rect.right - 14 - chip_width, rect.centery - 14, chip_width, 28)
        ui.pill(screen, chip, mix(CARD, primary, 0.16), mix(LINE, primary, 0.45))
        ui.text(screen, value, chip.center, 13, DIM if disabled else primary, True, anchor='center')

    def _draw_action_button(self, screen, rect, action, hovered, disabled, primary) -> None:
        pygame.draw.rect(screen, CARD_HOVER if hovered and not disabled else CARD, rect, border_radius=10)
        pygame.draw.rect(screen, tint(primary, 0.9) if hovered and not disabled else LINE, rect, 1, border_radius=10)
        ui.text(screen, BUTTON_LABELS[action], (rect.x + 16, rect.centery), 14,
                DIM if disabled else mix(TEXT, primary, 0.45), True, anchor='midleft')
        if not disabled:
            ui.text(screen, '>', (rect.right - 16, rect.centery), 14, primary, True, anchor='midright')

    def _draw_tab_details(self, screen, p, cx, cy, cw, primary, second) -> None:
        if self.tab == 'Display':
            self._note(screen, 'Changes save to userdata/the-cube-client/settings.json.', cx, cy + 372, cw)
            self._note(screen, 'The HUD shows your choices on the next game frame.', cx, cy + 396, cw)
        elif self.tab == 'Physics':
            self._note(screen, 'Physics changes and session actions work in solo play only.', cx, cy + 316, cw)
            self._note(screen, 'Multiplayer keeps the original host and guest physics rules.', cx, cy + 340, cw)
        elif self.tab in ('CPE Basic', 'CPE Advanced'):
            if self.optimizer_active:
                note = 'Optimizer is active: Fast CPE, 120 Hz and up to 800 particles take priority.'
            else:
                note = 'Solo tuning. Game defaults apply when custom settings are off.'
            self._note(screen, note, cx, cy + 252, cw, primary if self.optimizer_active else MUTED)
            state = next((item for item in self.engine_states if item.engine is getattr(self.world, 'cpe', None)), None)
            if state and state.supported:
                step = getattr(state.engine, '_fixed_step', None)
                hz = f'{1 / step:.0f} Hz' if step else 'native rate'
                live = f'LIVE: {state.space.iterations} iterations / {hz} / {state.particles.max_particles} particles'
            else:
                live = 'Start solo play to inspect the active CPE engine.'
            ui.text(screen, live, (cx, cy + 282), 13, primary, True, width=cw)
            self._note(screen, 'Advanced changes select the Custom preset automatically.', cx, cy + 310, cw)
        elif self.tab == 'Optimizer':
            box = pygame.Rect(cx, cy + 136, cw, 184)
            ui.panel(screen, box, fill=PANEL_SOFT, border=LINE, radius=14, shadow=False)
            rows = (
                ('CUBE OPTIMIZER', self.optimizer_status(), primary),
                ('Fast CPE, 12 iterations, 800 particles, 120 Hz in solo play.', '', MUTED),
                ('NNPE MODE', self.nnpe_status(), second),
                ('Native, no-process engine. The optional Node bridge stays off.', '', MUTED),
            )
            y = box.y + 15
            for label, value, color in rows:
                if value:
                    ui.text(screen, label, (box.x + 16, y), 11, MUTED, True)
                    ui.text(screen, value, (box.x + 16, y + 17), 14, color, True, width=box.width - 32)
                    y += 47
                else:
                    ui.text(screen, label, (box.x + 16, y), 11, color, width=box.width - 32)
                    y += 22
            self._note(screen, 'Optimizer lowers physics work. NNPE removes bridge polling. Both are solo-only.',
                       cx, cy + 336, cw)
            self._note(screen, 'No Root or Root Mode is required. The client owns these controls.', cx, cy + 360, cw)
            self._note(screen, 'Leaving solo play or turning a toggle off restores the original engine state.',
                       cx, cy + 384, cw)
        elif self.tab == 'Mods':
            count = sum(1 for key in MOD_KEYS if self.settings.get(key))
            self._note(screen, f'{count} of {len(MOD_KEYS)} mods are on. Hover a row to read what it does.',
                       cx, cy + 372, cw)
            self._note(screen, 'HUD mods work everywhere. Physics and shape mods apply in solo play.',
                       cx, cy + 396, cw)
        elif self.tab == 'About':
            ui.text(screen, f'{NAME} {VERSION}', (cx, cy), 26, TEXT, True)
            intro = (
                'A Fluent client and launcher for The Cube Beta.',
                f'Client core adapted from {CORE} (CC0).',
                f'Game: The Cube Beta {UPSTREAM_GAME_VERSION} by nuttyinc578 (MIT).',
                'All new client and launcher code is written in Python.',
            )
            for index, line in enumerate(intro):
                ui.text(screen, line, (cx, cy + 40 + index * 23), 13, MUTED, width=cw)
            ui.text(screen, 'BUG FIXES AND IMPROVEMENTS', (cx, cy + 144), 10, primary, True)
            for index, line in enumerate(fixes.FIXES):
                ui.text(screen, f'{index + 1}. {line}', (cx, cy + 165 + index * 21), 12,
                        mix(TEXT, MUTED, 0.45), width=cw)

    @staticmethod
    def _note(screen, value, x, y, width, color=MUTED) -> None:
        ui.text(screen, value, (x, y), 12, color, width=width)


__all__ = ['CubeClient', 'TABS', 'PALETTE']
