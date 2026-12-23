#!/usr/bin/env python3
"""Stage The Cube Client and build the Fluent Windows installer (Inno Setup 6).

On Windows with Inno Setup 6 installed this compiles ``installer/TheCubeClient.iss``
into ``TheCubeClient-Setup.exe``. On other systems it still stages the complete
payload so the setup can be compiled later on Windows.
"""
from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETUP_NAME = 'TheCubeClient-Setup.exe'
COPY_FILES = ('the_cube_client.py', 'cube_client_launcher.py', 'requirements.txt', 'README.md')
COPY_FOLDERS = ('cube_client', 'licenses', 'game')
SKIP_NAMES = {'__pycache__', 'userdata', 'backup', 'backups', '.git', 'settings.json',
              'cpeloader_state.json', 'cpeloader_manifest.json', '.theme_state.json',
              'fall_music.mp3', 'halloween_music.mp3'}
LAUNCHER_CMD = (
    '@echo off\r\n'
    'cd /d "%~dp0"\r\n'
    'where py >nul 2>nul\r\n'
    'if %errorlevel%==0 (\r\n'
    '  py -3 cube_client_launcher.py\r\n'
    ') else (\r\n'
    '  python cube_client_launcher.py\r\n'
    ')\r\n'
)
DARK = (11, 18, 30)
ACCENT = (74, 222, 170)


def _ignore(_folder, names):
    return [name for name in names if name in SKIP_NAMES or name.endswith('.pyc')]


def stage_payload(payload: Path) -> Path:
    """Copy the client, bundled game and licences into one installer payload folder."""
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(parents=True)
    missing = [name for name in (*COPY_FILES, *COPY_FOLDERS) if not (ROOT / name).exists()]
    if missing:
        raise SystemExit('Cannot stage the installer; missing: ' + ', '.join(missing))
    for name in COPY_FILES:
        shutil.copy2(ROOT / name, payload / name)
    for folder in COPY_FOLDERS:
        shutil.copytree(ROOT / folder, payload / folder, ignore=_ignore)
    (payload / 'Launch The Cube Client.cmd').write_text(LAUNCHER_CMD, encoding='utf-8', newline='')
    return payload


def _solid_bmp(width: int, height: int, top=(11, 18, 30), bottom=(22, 33, 52)) -> bytes:
    """Return a 24-bit BMP with a vertical gradient (fallback art without pygame)."""
    row_size = (width * 3 + 3) & ~3
    pixels = bytearray()
    for y in range(height - 1, -1, -1):
        ratio = y / max(1, height - 1)
        color = bytes(int(top[index] + (bottom[index] - top[index]) * ratio) for index in range(3))
        pixels += color * width + b'\x00' * (row_size - width * 3)
    header = b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54)
    info = struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return header + info + bytes(pixels)


def make_wizard_images(payload: Path) -> None:
    """Draw the Fluent installer sidebar and small badge as BMP files."""
    os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
    os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
    os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    try:
        import pygame

        pygame.init()
        from cube_client import ui

        surface = ui.gradient((164, 314), DARK, (22, 33, 52))
        glow = pygame.Surface((164, 314), pygame.SRCALPHA)
        for radius, alpha in ((150, 8), (105, 12), (62, 18)):
            pygame.draw.circle(glow, (*ACCENT, alpha), (120, 112), radius)
        surface.blit(glow, (0, 0))
        ui.draw_cube(surface, (82, 112), 30, ACCENT, (96, 165, 250), 0.35, glow=False, float_amp=0)
        ui.text(surface, 'THE CUBE', (82, 196), 15, (240, 246, 255), True, anchor='center')
        ui.text(surface, 'CLIENT', (82, 214), 11, ACCENT, True, anchor='center')
        ui.text(surface, 'FLUENT SETUP', (82, 284), 8, (148, 163, 184), True, anchor='center')
        pygame.image.save(surface, str(payload / 'wizard.bmp'))
        small = pygame.Surface((55, 55))
        small.fill(DARK)
        ui.draw_cube(small, (27, 29), 11, ACCENT, (96, 165, 250), 0.35, glow=False, float_amp=0)
        pygame.image.save(small, str(payload / 'wizard-small.bmp'))
        pygame.quit()
    except Exception:
        (payload / 'wizard.bmp').write_bytes(_solid_bmp(164, 314))
        (payload / 'wizard-small.bmp').write_bytes(_solid_bmp(55, 55))


def find_iscc() -> Path | None:
    """Return the Inno Setup 6 compiler on Windows, or None."""
    if os.name != 'nt':
        return None
    candidates = [shutil.which('ISCC.exe'), shutil.which('iscc')]
    for variable in ('ProgramFiles(x86)', 'ProgramFiles'):
        base = os.environ.get(variable)
        if base:
            candidates.append(str(Path(base) / 'Inno Setup 6' / 'ISCC.exe'))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Stage and build The Cube Client Windows installer.')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'build' / 'client-installer',
                        help='Folder for the payload and TheCubeClient-Setup.exe (default: build/client-installer).')
    parser.add_argument('--stage-only', action='store_true', help='Only stage the payload; do not run Inno Setup.')
    args = parser.parse_args(argv)
    output = args.output_dir.expanduser().resolve()
    for folder in COPY_FOLDERS:
        source = (ROOT / folder).resolve()
        if output == source or source in output.parents:
            print('Choose an output folder outside the client source folders.', file=sys.stderr)
            return 2
    payload = stage_payload(output / 'payload')
    make_wizard_images(payload)
    print(f'Payload staged at {payload}')
    if not args.stage_only:
        compiler = find_iscc()
        if compiler is None:
            print('The Windows installer needs Windows and Inno Setup 6 (https://jrsoftware.org/isdl.php).',
                  file=sys.stderr)
            print(f'Payload is ready. On Windows, compile installer/TheCubeClient.iss with ISCC.', file=sys.stderr)
            return 2
        script = ROOT / 'installer' / 'TheCubeClient.iss'
        command = [str(compiler), f'/DPayloadDir={payload}', f'/DOutputDir={output}', str(script)]
        result = subprocess.run(command, cwd=str(ROOT))
        if result.returncode != 0:
            print('Inno Setup failed to compile the installer.', file=sys.stderr)
            return result.returncode
        setup = output / SETUP_NAME
        if not setup.is_file():
            print('Inno Setup finished but TheCubeClient-Setup.exe is missing.', file=sys.stderr)
            return 1
        print(f'Windows installer built: {setup}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
