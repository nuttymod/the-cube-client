#!/usr/bin/env python3
"""Render deterministic screenshots for the client, menu tabs, HUD and launcher.

Everything runs in a temporary copy of game/ and launcher_data, with SDL's dummy
drivers, so the preview run does not change the project or open a window.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'preview'
os.environ.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', PYGAME_HIDE_SUPPORT_PROMPT='1',
                  CPE_DISABLE_BRIDGE='1')


def ignore(_folder, names):
    return [name for name in names if name in {'__pycache__', 'userdata', 'backup', 'backups', '.git'} or name.endswith('.pyc')]


def main() -> int:
    sys.path.insert(0, str(ROOT))
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cube-client-preview-') as folder:
        stage = Path(folder)
        game_dir = stage / 'game'
        shutil.copytree(ROOT / 'game', game_dir, ignore=ignore)
        sys.path.insert(0, str(game_dir))
        from cube_client import require_pygame
        pygame = require_pygame()
        pygame.init()
        import the_cube_beta_summer as game
        from cube_client import title_screen
        from cube_client.client import CubeClient, TABS
        from cube_client.settings import DEFAULTS
        from cube_client.downloads import catalog_payload
        from cube_client.launcher import LauncherState
        from cube_client.launcher_ui import LauncherUI

        with mock.patch.object(game, 'AddonManager', return_value=SimpleNamespace(shapes=[], events=[])):
            app = game.GameApp()
        settings = dict(DEFAULTS, licence_accepted=True, optimizer=True, nnpe=True, rainbow=True, keys=True)
        client = CubeClient(app, game_dir, settings)
        client.splash_seconds = 0.05
        client.install()

        title_screen.render(app, client, 1.4)
        pygame.image.save(app.screen, str(OUT / 'title.png'))

        for tab in TABS:
            client.open = True
            client.tab = tab
            client.draw()
            name = 'menu-' + tab.lower().replace(' ', '-') + '.png'
            pygame.image.save(app.screen, str(OUT / name))

        # Real gameplay frames, including the active optimizer and NNPE mode.
        client.open = False
        frames = {'count': 0}

        def preview_toast():
            frames['count'] += 1
            frame = frames['count']
            client.draw()
            if frame == 3:
                app.notify('Cube Optimizer + NNPE active', 3)
            if frame == 6:
                # Let the toast expire for a clean gameplay capture later.
                pass
            if frame == 18:
                pygame.image.save(app.screen, str(OUT / 'gameplay.png'))
            if frame == 20:
                client.tab = 'Mods'
                client.open = True
            if frame == 24:
                pygame.image.save(app.screen, str(OUT / 'gameplay-mods.png'))
                client.open = False
            if frame == 26:
                client.open = False
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))

        app.draw_toast = preview_toast
        client.status = 'Cube Optimizer + NNPE active. Press F8 for the mod menu.'
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(500, 220)))
        app.run_simulation()
        print('Simulation frames:', frames['count'], '| shapes:', client.shape_count,
              '| world restored:', client.world is None)

        # Launcher screens in a separate temp copy so no real userdata is touched.
        launcher_game = stage / 'launcher-game'
        shutil.copytree(ROOT / 'game', launcher_game, ignore=ignore)
        state = LauncherState(root=stage, data_dir=stage / 'launcher-data')
        state.set_game_dir(launcher_game)
        state.toggle_client_default('optimizer')
        state.toggle_client_default('nnpe')
        # Demo catalog for the Downloads preview only; nothing is downloaded.
        state.release_catalog = catalog_payload([
            {'tag_name': version, 'draft': False, 'prerelease': False, 'assets': [{
                'name': f'The-Cube-Beta-{version}-Portable.zip',
                'browser_download_url': (f'https://github.com/nuttyinc578/the-cube/releases/download/{version}/'
                                         f'The-Cube-Beta-{version}-Portable.zip'),
                'digest': 'sha256:' + f'{index:064x}', 'size': size}]}
            for index, (version, size) in enumerate((('6.4.2', 30643071), ('6.4.1', 28192568),
                                                       ('6.4.0', 35464951), ('6.3.0', 33128072),
                                                       ('6.2.2', 30868210)), 1)
        ])
        state.selected_release = state.release_catalog[0]['version']
        screen = pygame.Surface((1100, 720)).convert()
        launcher = LauncherUI(state, screen)
        for page in ('Home', 'Downloads', 'Settings', 'About'):
            launcher.page = page
            launcher.render()
            pygame.image.save(screen, str(OUT / f'launcher-{page.lower()}.png'))
        print('Saved previews to', OUT)
        pygame.quit()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
