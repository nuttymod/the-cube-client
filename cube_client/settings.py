"""Validated, atomic client settings stored under game/userdata/the-cube-client."""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from .theme import ACCENT_ORDER

SCHEMA = 2
FOLDER = Path('userdata') / 'the-cube-client'
LEGACY_FOLDER = Path('userdata') / 'nuttymod-client'  # NuttyMod Client 1.0.2

CPE_DEFAULTS = {
    'cpe_enabled': False,
    'cpe_particles': True,
    'cpe_preset': 'Custom',
    'cpe_iterations': 20,
    'cpe_particle_limit': 4000,
    'cpe_step_hz': 120,
}

MOD_KEYS = ('crosshair', 'keys', 'neon', 'rainbow', 'low_gravity', 'slow_motion')

DEFAULTS = {
    'licence_accepted': False,
    'accent': 'mint',
    'fps': True,
    'stats': True,
    'crosshair': False,
    'keys': False,
    'neon': True,
    'rainbow': False,
    'low_gravity': False,
    'slow_motion': False,
    **CPE_DEFAULTS,
    'optimizer': False,
    'nnpe': False,
}

CHOICES = {
    'accent': ACCENT_ORDER,
    'cpe_preset': ('Balanced', 'Quality', 'Custom'),
    'cpe_iterations': (4, 8, 12, 20, 30),
    'cpe_particle_limit': (0, 200, 800, 1600, 4000),
    'cpe_step_hz': (60, 120, 240),
}

# Keys copied from an existing NuttyMod Client settings.json during first run.
MIGRATED_KEYS = tuple(key for key in DEFAULTS if key not in {'licence_accepted', 'accent'})


def valid_value(key: str, value) -> bool:
    default = DEFAULTS[key]
    if type(value) is not type(default):  # bool must not pass as int
        return False
    if key in CHOICES:
        return value in CHOICES[key]
    return True


class SettingsStore:
    def __init__(self, game_root):
        self.root = Path(game_root).resolve()
        self.path = self.root / FOLDER / 'settings.json'
        self.legacy_path = self.root / LEGACY_FOLDER / 'settings.json'
        self.last_error = ''
        self.migrated_from_nuttymod = False

    def load(self) -> dict:
        settings = dict(DEFAULTS)
        migrated = False
        source = self.path if self.path.exists() else self.legacy_path
        if source.exists():
            data = self._read(source)
            if isinstance(data, dict) and data.get('schema') in (1, SCHEMA):
                keys = DEFAULTS if source == self.legacy_path else tuple(DEFAULTS)
                for key in keys:
                    if key == 'licence_accepted' and source == self.legacy_path:
                        continue
                    value = data.get(key)
                    if key in DEFAULTS and valid_value(key, value):
                        settings[key] = value
                migrated = source == self.legacy_path
        self.migrated_from_nuttymod = migrated
        if migrated or not self.path.exists():
            self.save(settings)
        return settings

    @staticmethod
    def _read(path: Path):
        try:
            if path.stat().st_size > 65536:
                return None
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeDecodeError):
            return None

    def save(self, settings: dict) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {'schema': SCHEMA, **{key: settings[key] for key in DEFAULTS}}
            temporary = self.path.with_name(self.path.name + '.' + uuid.uuid4().hex + '.tmp')
            temporary.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8', newline='\n')
            os.replace(temporary, self.path)
            self.last_error = ''
            return True
        except OSError as exc:
            self.last_error = str(exc)
            return False

    def reset(self, current: dict | None = None) -> dict:
        fresh = dict(DEFAULTS)
        if isinstance(current, dict):
            fresh['licence_accepted'] = bool(current.get('licence_accepted', False))
            fresh['accent'] = current.get('accent', DEFAULTS['accent'])
        return fresh
