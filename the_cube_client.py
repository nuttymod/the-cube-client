#!/usr/bin/env python3
"""Start The Cube Client on top of a The Cube Beta source folder."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _prepare(game_dir: Path):
    game_dir = Path(game_dir).expanduser().resolve()
    required = ('the_cube_beta_summer.py', 'cube_core.py', 'cpe', 'cpe_rephysics')
    missing = [name for name in required if not (game_dir / name).exists()]
    if missing:
        raise SystemExit(f'Not a complete The Cube Beta source folder: {game_dir} (missing {", ".join(missing)})')
    if str(game_dir) not in sys.path:
        sys.path.insert(0, str(game_dir))
    os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    from cube_client import nnpe
    from cube_client.settings import SettingsStore
    settings = SettingsStore(game_dir).load()
    nnpe.apply_environment(settings['nnpe'])
    return game_dir, settings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='The Cube Client: a Fluent client for The Cube Beta.')
    parser.add_argument('--game-dir', type=Path,
                        default=Path(os.environ.get('CUBE_GAME_DIR', ROOT / 'game')),
                        help='Path to a complete The Cube Beta source folder (default: bundled game/).')
    args = parser.parse_args(argv)
    game_dir, settings = _prepare(args.game_dir)
    from cube_client import require_pygame
    pygame = require_pygame()
    import the_cube_beta_summer as game
    from cpeloader_ui import LoaderReset
    from cube_client.client import CubeClient

    while True:
        try:
            app = game.GameApp()
            client = CubeClient(app, game_dir, settings)
            client.install()
            app.run()
            return 0
        except LoaderReset:
            # CPELoader changed its state and asked for a fresh GameApp.
            pygame.quit()
            continue
        except KeyboardInterrupt:
            pygame.quit()
            return 130


if __name__ == '__main__':
    raise SystemExit(main())
