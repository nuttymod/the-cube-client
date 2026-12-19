"""Launcher state: game folder, client defaults, process launch and links."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import uuid
import webbrowser
from pathlib import Path

from . import NAME, VERSION
from .downloads import DownloadManager, RELEASES_URL
from .settings import SettingsStore
from .theme import ACCENT_ORDER

CUBE_URL = 'https://github.com/nuttyinc578/the-cube'
CORE_URL = 'https://github.com/nuttyinc578/nuttymod-client-for-the-cube-beta'


def can_run_official_build() -> bool:
    """Official portable builds are Windows programs."""
    return os.name == 'nt'

DEFAULTS = {
    'accent': 'mint',
    'optimizer_default': False,
    'nnpe_default': False,
    'close_on_launch': True,
    'game_dir': '',
}


def valid_game_dir(path) -> bool:
    folder = Path(path).expanduser()
    required = ('the_cube_beta_summer.py', 'cube_core.py', 'cpe', 'cpe_rephysics', 'fluent_ui.py')
    return folder.is_dir() and all((folder / name).exists() for name in required)


class LauncherState:
    def __init__(self, root=None, data_dir=None):
        self.root = Path(root or Path(__file__).resolve().parents[1]).resolve()
        self.data_dir = Path(data_dir or self.root / 'launcher_data').resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.data_dir / 'settings.json'
        self.settings = self._load()
        self.process = None
        self.official_process = None
        self.status = 'Ready. Press Play to start The Cube Client.'
        bundled = self.root / 'game'
        if not self.settings.get('game_dir') or not valid_game_dir(self.settings['game_dir']):
            if valid_game_dir(bundled):
                self.settings['game_dir'] = str(bundled)
        self._client_settings: dict | None = None
        self.refresh_client_settings()
        # Optional official downloads live beside launcher settings and never
        # replace the bundled game source used by the client.
        self.downloads = DownloadManager(self.data_dir)
        self.release_catalog = self.downloads.cached()
        self.selected_release = self.release_catalog[0]['version'] if self.release_catalog else ''
        self.release_busy = False
        self.release_action = ''
        self.release_target = ''
        self.release_progress = ''
        self.release_error = ''
        self._release_thread: threading.Thread | None = None

    def _load(self) -> dict:
        settings = dict(DEFAULTS)
        try:
            if self.settings_path.stat().st_size <= 65536:
                data = json.loads(self.settings_path.read_text(encoding='utf-8'))
                if isinstance(data, dict):
                    for key, default in DEFAULTS.items():
                        value = data.get(key)
                        if type(value) is type(default) and (key != 'accent' or value in ACCENT_ORDER):
                            settings[key] = value
        except (OSError, ValueError, UnicodeDecodeError):
            pass
        return settings

    def save(self) -> bool:
        try:
            payload = {'schema': 1, **self.settings}
            temporary = self.settings_path.with_name(self.settings_path.name + '.' + uuid.uuid4().hex + '.tmp')
            temporary.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8', newline='\n')
            os.replace(temporary, self.settings_path)
            return True
        except OSError as exc:
            self.status = f'Could not save launcher settings: {exc}'
            return False

    @property
    def game_dir(self) -> Path:
        return Path(self.settings.get('game_dir', ''))

    def game_ready(self) -> bool:
        return valid_game_dir(self.game_dir)

    def set_game_dir(self, path) -> bool:
        candidate = Path(path).expanduser().resolve()
        if not valid_game_dir(candidate):
            self.status = 'That folder is not a complete The Cube Beta source folder.'
            return False
        self.settings['game_dir'] = str(candidate)
        self.save()
        self.refresh_client_settings()
        self.status = 'Game folder selected.'
        return True

    def use_bundled(self) -> bool:
        bundled = self.root / 'game'
        if not valid_game_dir(bundled):
            self.status = 'The bundled game folder is missing.'
            return False
        self.settings['game_dir'] = str(bundled)
        self.save()
        self.refresh_client_settings()
        self.status = 'Using the bundled game source.'
        return True

    def client_store(self) -> SettingsStore:
        return SettingsStore(self.game_dir)

    def refresh_client_settings(self) -> dict:
        if not self.game_ready():
            self._client_settings = None
            return {}
        self._client_settings = self.client_store().load()
        return self._client_settings

    @property
    def client_settings(self) -> dict:
        if self._client_settings is None:
            self.refresh_client_settings()
        return self._client_settings or {}

    def toggle_client_default(self, key: str) -> bool:
        if key not in ('optimizer', 'nnpe'):
            raise ValueError('Unknown client default.')
        if not self.game_ready():
            self.status = 'Select a valid game folder first.'
            return False
        store = self.client_store()
        settings = store.load()
        settings[key] = not settings[key]
        if not store.save(settings):
            self.status = 'Could not save client settings.'
            return False
        self._client_settings = settings
        self.settings[key + '_default'] = settings[key]
        self.save()
        self.status = f"{'Cube Optimizer' if key == 'optimizer' else 'NNPE'} is {'ON' if settings[key] else 'OFF'} for the client."
        return True

    def cycle_accent(self) -> str:
        current = self.settings.get('accent', 'mint')
        index = ACCENT_ORDER.index(current) if current in ACCENT_ORDER else 0
        self.settings['accent'] = ACCENT_ORDER[(index + 1) % len(ACCENT_ORDER)]
        self.save()
        if self.game_ready():
            store = self.client_store()
            settings = store.load()
            settings['accent'] = self.settings['accent']
            store.save(settings)
            self._client_settings = settings
        self.status = 'Accent changed for the launcher and client.'
        return self.settings['accent']

    def toggle_close_on_launch(self) -> bool:
        self.settings['close_on_launch'] = not self.settings['close_on_launch']
        self.save()
        self.status = f"Close launcher on play: {'ON' if self.settings['close_on_launch'] else 'OFF'}."
        return self.settings['close_on_launch']

    def reset_client_settings(self) -> bool:
        if not self.game_ready():
            self.status = 'Select a valid game folder first.'
            return False
        store = self.client_store()
        fresh = store.reset(self.client_settings)
        fresh['accent'] = self.settings.get('accent', 'mint')
        if not store.save(fresh):
            self.status = 'Could not reset client settings.'
            return False
        self._client_settings = fresh
        self.settings['optimizer_default'] = fresh['optimizer']
        self.settings['nnpe_default'] = fresh['nnpe']
        self.save()
        self.status = 'Client settings reset. You can still change them in the F8 menu.'
        return True

    # ------------------------------------------------------------------ official downloads
    def release_for(self, version: str) -> dict | None:
        return next((release for release in self.release_catalog if release['version'] == version), None)

    def select_release(self, version: str) -> bool:
        if self.release_for(version) is None:
            return False
        self.selected_release = version
        return True

    def installed_build(self, version: str) -> dict | None:
        if not version:
            return None
        return self.downloads.installed(version)

    def refresh_releases(self, progress=None) -> list[dict]:
        releases = self.downloads.fetch(progress)
        self.release_catalog = releases
        if self.selected_release not in {release['version'] for release in releases}:
            self.selected_release = releases[0]['version']
        self.release_error = ''
        self.status = (f'Loaded {len(releases)} verified official release{"s" if len(releases) != 1 else ""}. '
                       'The bundled game remains the default.')
        return releases

    def download_release(self, version: str | None = None, progress=None) -> dict:
        version = version or self.selected_release
        release = self.release_for(version)
        if release is None:
            raise ValueError('Refresh the official release list and select a version first.')

        def report(message: str) -> None:
            self.release_progress = message
            if progress:
                progress(message)

        meta = self.downloads.install(release, report)
        self.release_error = ''
        self.status = (f'Official build {version} is downloaded and SHA-256 verified. '
                       'Press Launch official to play it.')
        return meta

    def _finish_release_task(self, error: str = '') -> None:
        self.release_busy = False
        self.release_action = ''
        self.release_target = ''
        self._release_thread = None
        if error:
            self.release_error = error
            self.status = error
        else:
            self.release_error = ''
            self.release_progress = ''

    def start_refresh_releases(self) -> bool:
        if self.release_busy:
            self.status = 'An official download task is already running.'
            return False
        self.release_busy = True
        self.release_action = 'refresh'
        self.release_target = ''
        self.release_error = ''
        self.release_progress = 'Fetching official stable releases from GitHub...'
        self.status = self.release_progress

        def work() -> None:
            error = ''
            try:
                self.refresh_releases()
            except Exception as exc:
                error = f'Could not load official releases: {exc}'
            self._finish_release_task(error)

        self._release_thread = threading.Thread(target=work, daemon=True, name='cube-client-releases')
        self._release_thread.start()
        return True

    def start_download_release(self, version: str | None = None) -> bool:
        if self.release_busy:
            self.status = 'An official download task is already running.'
            return False
        version = version or self.selected_release
        if self.release_for(version) is None:
            self.release_error = 'Refresh the official release list and select a version first.'
            self.status = self.release_error
            return False
        self.release_busy = True
        self.release_action = 'download'
        self.release_target = version
        self.release_error = ''
        self.release_progress = 'Starting download...'
        self.status = self.release_progress

        def work() -> None:
            error = ''
            try:
                self.download_release(version)
            except InterruptedError as exc:
                error = f'Download stopped: {exc}'
            except Exception as exc:
                error = f'Download failed: {exc}'
            self._finish_release_task(error)

        self._release_thread = threading.Thread(target=work, daemon=True, name='cube-client-download')
        self._release_thread.start()
        return True

    def launch_official(self, version: str | None = None) -> int:
        version = version or self.selected_release
        running = self._running_process()
        if running is not None:
            self.status = f'Game is already running (PID {running.pid}).'
            return running.pid
        info = self.installed_build(version)
        if info is None:
            raise ValueError('Download and verify this official build first.')
        if not can_run_official_build():
            raise RuntimeError('Official Cube Beta downloads are Windows programs. You can download them here, '
                               'but launching them needs Windows. Use the bundled game on this system.')
        process = subprocess.Popen([info['executable']], cwd=str(Path(info['path']) / 'game'), shell=False)
        self.official_process = process
        self.status = (f'Official build {version} started (PID {process.pid}). '
                       'It is unmodified, so client mods do not apply.')
        return process.pid

    # ------------------------------------------------------------------ processes
    def _running_process(self):
        for process in (self.process, self.official_process):
            if process is not None and process.poll() is None:
                return process
        return None

    def process_running(self) -> bool:
        return self._running_process() is not None

    def client_command(self) -> list[str]:
        return [sys.executable, str(self.root / 'the_cube_client.py'), '--game-dir', str(self.game_dir)]

    def launch(self) -> int:
        running = self._running_process()
        if running is not None:
            self.status = f'Game is already running (PID {running.pid}).'
            return running.pid
        if not self.game_ready():
            raise RuntimeError('Select a complete The Cube Beta game folder first.')
        environment = os.environ.copy()
        environment.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
        self.process = subprocess.Popen(self.client_command(), cwd=str(self.root), env=environment, shell=False)
        self.status = f'Game started (PID {self.process.pid}). Press F8 in game for the mod menu.'
        return self.process.pid

    def open_link(self, action: str) -> None:
        targets = {
            'link:cube': CUBE_URL,
            'link:nuttymod': CORE_URL,
            'link:releases': RELEASES_URL,
            'link:readme': (self.root / 'README.md').as_uri(),
        }
        if action in targets:
            webbrowser.open(targets[action])
            self.status = 'Opened in your browser.'

    def summary(self) -> str:
        return f'{NAME} {VERSION}'
