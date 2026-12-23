#!/usr/bin/env python3
"""Open the Fluent launcher for The Cube Client."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='The Cube Client Launcher: a Fluent Python launcher.')
    parser.add_argument('--game-dir', type=Path, help='The Cube Beta source folder to use (default: bundled game/).')
    parser.add_argument('--data-dir', type=Path, help='Folder for launcher settings (default: launcher_data/).')
    parser.add_argument('--self-test', action='store_true', help='Open and close the launcher with a dummy display.')
    args = parser.parse_args(argv)
    if args.self_test:
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
        os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    from cube_client import require_pygame
    from cube_client.launcher import LauncherState
    state = LauncherState(root=ROOT, data_dir=args.data_dir)
    if args.game_dir and not state.set_game_dir(args.game_dir):
        print(state.status, file=sys.stderr)
        return 2
    pygame = require_pygame()
    if args.self_test:
        from cube_client.launcher_ui import LauncherUI
        pygame.init()
        display = pygame.display.set_mode((1100, 720))
        launcher = LauncherUI(state, display)
        for page in ('Home', 'Downloads', 'Settings', 'About'):
            launcher.page = page
            launcher.render()
        pygame.quit()
        print('Launcher self-test passed:', state.summary())
        return 0
    from cube_client.launcher_ui import show
    show(state)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
