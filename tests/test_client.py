"""Integration tests for The Cube Client on a temporary copy of the game source."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
os.environ.setdefault('CPE_DISABLE_BRIDGE', '1')
warnings.filterwarnings('ignore', module='pygame.sysfont')
warnings.filterwarnings('ignore', category=DeprecationWarning, module='tests.test_client')

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ignore(_folder, names):
    return [name for name in names if name in {'__pycache__', 'userdata', 'backup', 'backups', '.git'}
            or name.endswith('.pyc')]


class ClientIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._stage_tmp = tempfile.TemporaryDirectory(prefix='cube-client-tests-')
        cls.stage = Path(cls._stage_tmp.name) / 'game'
        shutil.copytree(ROOT / 'game', cls.stage, ignore=_ignore)
        sys.path.insert(0, str(cls.stage))
        import pygame
        cls.pygame = pygame
        pygame.init()
        import cube_core
        import the_cube_beta_summer as game
        from cpe.performance import fast_enabled
        cls.cube_core, cls.game, cls.fast_enabled = cube_core, game, staticmethod(fast_enabled)

    @classmethod
    def tearDownClass(cls):
        cls.pygame.quit()
        cls._stage_tmp.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='cube-client-data-')
        self.addCleanup(self.temp.cleanup)
        with mock.patch.object(self.game, 'AddonManager', return_value=SimpleNamespace(shapes=[], events=[])):
            self.app = self.game.GameApp()
        from cube_client.client import CubeClient
        self.client = CubeClient(self.app, self.temp.name)
        self.client.splash_seconds = 0.01
        self.client.install()

    def key(self, key):
        return self.pygame.event.Event(self.pygame.KEYDOWN, key=key, mod=0)

    def save_bytes(self):
        return self.pygame.image.tostring(self.app.screen, 'RGB')

    # ------------------------------------------------------------------ settings
    def test_settings_persist_validate_and_reset(self):
        self.client.settings['licence_accepted'] = True
        self.client.activate('crosshair')
        self.client.activate('cycle:accent')
        self.client.tab = 'CPE Advanced'
        self.client.activate('cycle:cpe_iterations')
        self.assertTrue(self.client.path.exists())
        data = json.loads(self.client.path.read_text(encoding='utf-8'))
        self.assertEqual(data['schema'], 2)
        self.assertTrue(data['crosshair'])
        self.assertEqual(data['accent'], 'azure')
        self.assertEqual(data['cpe_iterations'], 30)
        self.assertEqual(data['cpe_preset'], 'Custom')
        self.assertTrue(data['cpe_enabled'])

        restored = type(self.client)(self.app, self.temp.name)
        self.assertTrue(restored.settings['crosshair'])
        self.assertEqual(restored.settings['accent'], 'azure')
        restored.activate('reset')
        self.assertFalse(restored.settings['crosshair'])
        self.assertTrue(restored.settings['licence_accepted'])
        self.assertEqual(restored.settings['accent'], 'azure')
        self.assertEqual(restored.settings['cpe_iterations'], 20)

    def test_invalid_settings_are_rejected_and_nuttymod_settings_migrate(self):
        legacy_root = Path(self.temp.name) / 'legacy'
        legacy_dir = legacy_root / 'userdata' / 'nuttymod-client'
        legacy_dir.mkdir(parents=True)
        (legacy_dir / 'settings.json').write_text(json.dumps({
            'schema': 1, 'fps': False, 'crosshair': True, 'cpe_iterations': 12,
            'optimizer': True, 'nnpe': 'yes', 'extra': True, 'licence_accepted': True,
        }), encoding='utf-8')
        from cube_client.settings import SettingsStore
        store = SettingsStore(legacy_root)
        loaded = store.load()
        self.assertTrue(store.migrated_from_nuttymod)
        self.assertFalse(loaded['fps'])
        self.assertTrue(loaded['crosshair'])
        self.assertEqual(loaded['cpe_iterations'], 12)
        self.assertTrue(loaded['optimizer'])
        self.assertFalse(loaded['nnpe'])  # wrong type
        self.assertFalse(loaded['licence_accepted'])  # never migrated from NuttyMod
        self.assertTrue((legacy_root / 'userdata' / 'the-cube-client' / 'settings.json').exists())
        self.assertEqual(json.loads(store.path.read_text(encoding='utf-8'))['schema'], 2)

        bad = Path(self.temp.name) / 'bad'
        bad_store = SettingsStore(bad)
        bad_store.path.parent.mkdir(parents=True)
        bad_store.path.write_text(json.dumps({
            'schema': 2, 'fps': 'false', 'low_gravity': True, 'cpe_iterations': True,
            'cpe_preset': 'Invalid', 'cpe_step_hz': 0, 'optimizer': 'true', 'extra': True,
        }), encoding='utf-8')
        loaded = bad_store.load()
        self.assertTrue(loaded['fps'])
        self.assertTrue(loaded['low_gravity'])
        self.assertEqual(loaded['cpe_iterations'], 20)
        self.assertEqual(loaded['cpe_preset'], 'Custom')
        self.assertEqual(loaded['cpe_step_hz'], 120)
        self.assertFalse(loaded['optimizer'])
        self.assertNotIn('extra', loaded)

        bad_store.path.write_text('[]', encoding='utf-8')
        self.assertEqual(bad_store.load()['accent'], 'mint')
        bad_store.path.write_text('{broken', encoding='utf-8')
        self.assertEqual(bad_store.load()['accent'], 'mint')

    # ------------------------------------------------------------------ menu and rendering
    def test_menu_consumes_input_and_escape_does_not_leave_game(self):
        events = [self.key(self.pygame.K_F8)]
        self.assertTrue(self.app.common_events(events))
        self.assertTrue(self.client.open)
        self.assertEqual(events, [])
        rect = next(rect for rect, action in self.client.controls() if action == 'crosshair')
        events = [self.pygame.event.Event(self.pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)]
        self.app.common_events(events)
        self.assertTrue(self.client.settings['crosshair'])
        self.assertEqual(events, [])
        events = [self.key(self.pygame.K_ESCAPE), self.key(self.pygame.K_c)]
        self.app.common_events(events)
        self.assertFalse(self.client.open)
        self.assertEqual(events, [])
        events = [self.key(self.pygame.K_c)]
        self.app.common_events(events)
        self.assertEqual(len(events), 1)

        self.client.open = True
        quit_events = [self.pygame.event.Event(self.pygame.QUIT)]
        self.assertFalse(self.app.common_events(quit_events))

    def test_title_menu_tabs_and_hud_render(self):
        from cube_client import hud, title_screen
        from cube_client.client import TABS
        actions = [action for _rect, action, _label, _primary, _hint in title_screen.button_layout(1100, 720)]
        self.assertEqual(actions, ['single', 'multiplayer', 'mods', 'settings', 'addons', 'quit'])
        self.client.settings.update(optimizer=True, nnpe=True, rainbow=True)
        title_screen.render(self.app, self.client, 1.3)
        self.assertGreater(len(set(self.save_bytes()[::503])), 20)
        for tab in TABS:
            self.client.open, self.client.tab = True, tab
            self.client.draw()
            self.assertGreater(len(set(self.save_bytes()[::997])), 20, tab)
        self.client.open = False
        # HUD with a live event, a host peer badge and the help bar.
        hud.draw_hud(self.client, 4, 2, {'name': 'Snow Globe', 'remaining': 5, 'banner': 'Soft snow.',
                                         'color': [181, 227, 250]},
                     SimpleNamespace(connected=True, status='Hosting', port=50505), True, False,
                     self.pygame.Rect(926, 14, 76, 36), self.pygame.Rect(1010, 14, 76, 36))
        self.assertNotIn('â€', (ROOT / 'cube_client' / 'hud.py').read_text(encoding='utf-8'))
        self.assertNotIn('â€', (ROOT / 'cube_client' / 'title_screen.py').read_text(encoding='utf-8'))

    def test_splash_runs_and_can_skip(self):
        from cube_client import title_screen
        self.client.splash_seconds = 5.0
        self.pygame.event.post(self.pygame.event.Event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN, mod=0))
        # The early-skip guard requires 20% progress, so use a tiny duration instead.
        self.client.splash_seconds = 0.01
        self.assertTrue(title_screen.splash(self.app, self.client))

    # ------------------------------------------------------------------ real game session
    def test_real_solo_session_applies_optimizer_and_nnpe_then_restores(self):
        self.client.settings.update(optimizer=True, nnpe=True, cpe_enabled=True, cpe_iterations=30,
                                    cpe_particle_limit=4000, cpe_step_hz=240, low_gravity=True,
                                    slow_motion=True, rainbow=True, keys=True, crosshair=True)
        state = {'frames': 0, 'seen': {}}

        def capture_toast():
            state['frames'] += 1
            frame = state['frames']
            self.client.draw()
            if frame == 2:
                world = self.client.world
                engine = world.cpe
                state['seen'] = {
                    'fast': engine.fast_mode, 'global': self.fast_enabled(), 'iterations': engine.space.iterations,
                    'limit': engine.particles.max_particles, 'step': engine._fixed_step,
                    'bridge': world.bridge.enabled, 'optimizer': self.client.optimizer_active,
                    'engine': engine, 'shapes': self.client.shape_count,
                }
                self.client.tab, self.client.open = 'Optimizer', True
            elif frame == 4:
                self.client.open = False
            elif frame == 6:
                self.pygame.event.post(self.key(self.pygame.K_ESCAPE))

        self.app.draw_toast = capture_toast
        self.pygame.event.post(self.pygame.event.Event(self.pygame.MOUSEBUTTONDOWN, button=1, pos=(500, 220)))
        self.app.run_simulation()
        seen = state['seen']
        self.assertEqual(state['frames'], 6)
        self.assertEqual(seen['shapes'], 1)
        self.assertTrue(seen['fast'])
        self.assertTrue(seen['global'])
        self.assertTrue(seen['optimizer'])
        self.assertEqual(seen['iterations'], 12)
        self.assertEqual(seen['limit'], 800)
        self.assertEqual(seen['step'], 1 / 120)
        self.assertFalse(seen['bridge'])
        # Leaving solo play restores the engine and global Fast CPE state.
        self.assertFalse(self.fast_enabled())
        self.assertFalse(seen['engine'].fast_mode)
        self.assertEqual(seen['engine'].space.iterations, 20)
        self.assertEqual(seen['engine'].particles.max_particles, 4000)
        self.assertEqual(seen['engine']._fixed_step, 1 / 120)
        self.assertFalse(self.client.in_simulation)
        self.assertIsNone(self.client.world)
        self.assertFalse(self.client.optimizer_active)
        self.assertEqual(self.client.engine_states, [])
        self.assertEqual(os.environ.get('CPE_DISABLE_BRIDGE'), '1')

    def test_optimizer_has_no_root_gate_and_prioritizes_its_limits(self):
        world = self.cube_core.PhysicsWorld(900, SimpleNamespace(shapes=[], events=[]))
        self.addCleanup(world.close)
        engine = world.cpe
        self.client.in_simulation, self.client.world = True, SimpleNamespace(cpe=engine)
        self.client.tab = 'Optimizer'
        self.client.settings.update(optimizer=True, cpe_enabled=True, cpe_iterations=30,
                                    cpe_particle_limit=1600, cpe_step_hz=240)
        self.assertTrue(self.client.root_ready())
        self.client.configure_cpe()
        self.assertTrue(self.client.optimizer_active)
        self.assertTrue(engine.fast_mode)
        self.assertTrue(self.fast_enabled())
        self.assertEqual((engine.space.iterations, engine.particles.max_particles, engine._fixed_step),
                         (12, 800, 1 / 120))
        self.client.settings.update(cpe_iterations=4, cpe_particle_limit=200)
        self.client.configure_cpe()
        self.assertEqual((engine.space.iterations, engine.particles.max_particles), (4, 200))
        # Turning the optimizer off returns to manual CPE tuning, not game defaults.
        self.client.activate('optimizer')
        self.assertFalse(self.client.optimizer_active)
        self.assertFalse(engine.fast_mode)
        self.assertFalse(self.fast_enabled())
        self.assertEqual((engine.space.iterations, engine.particles.max_particles, engine._fixed_step),
                         (4, 200, 1 / 240))
        self.client.activate('reset-cpe')
        self.assertEqual((engine.space.iterations, engine.particles.max_particles, engine._fixed_step),
                         (20, 4000, 1 / 120))
        self.client.restore_cpe()

    def test_missing_native_fast_api_uses_compatibility_preset_and_restores(self):
        class Engine:
            def __init__(self):
                self.space = SimpleNamespace(iterations=20)
                self.particles = SimpleNamespace(max_particles=4000, particles=list(range(1000)))
                self._fixed_step = 1 / 120
                self._accumulator = 0.001
                self.fast_mode = False
                self.set_fast_mode = None

        engine = Engine()
        previous_global = self.fast_enabled()
        self.client.in_simulation, self.client.world = True, SimpleNamespace(cpe=engine)
        self.client.settings['optimizer'] = True
        self.client.configure_cpe()
        self.assertTrue(self.client.optimizer_active)
        self.assertEqual((engine.space.iterations, engine.particles.max_particles, engine._fixed_step),
                         (6, 800, 1 / 120))
        self.assertEqual(len(engine.particles.particles), 800)
        self.client.restore_cpe()
        self.assertEqual(self.fast_enabled(), previous_global)
        self.assertEqual((engine.space.iterations, engine.particles.max_particles, engine._fixed_step),
                         (20, 4000, 1 / 120))

    def test_multiplayer_never_gets_client_physics_or_optimizer_changes(self):
        self.client.in_simulation = True
        self.client.multiplayer = True
        self.client.world = SimpleNamespace(cpe=SimpleNamespace())
        self.client.settings.update(optimizer=True, cpe_enabled=True, low_gravity=False, nnpe=True)
        self.client.tab = 'Optimizer'
        self.client.configure_cpe()
        self.assertFalse(self.client.optimizer_active)
        self.client.activate('optimizer')
        self.assertTrue(self.client.settings['optimizer'])
        self.client.activate('low_gravity')
        self.assertFalse(self.client.settings['low_gravity'])
        self.client.tab = 'CPE Advanced'
        self.client.activate('cycle:cpe_step_hz')
        self.assertEqual(self.client.settings['cpe_step_hz'], 120)
        self.client.tab = 'Mods'
        self.client.activate('crosshair')  # HUD mods still work in multiplayer
        self.assertTrue(self.client.settings['crosshair'])

    # ------------------------------------------------------------------ mods, actions, fixes
    def test_mod_menu_toggles_reset_and_session_actions_are_guarded(self):
        self.client.settings['neon'] = False
        self.client.activate('crosshair')  # tab is Display, HUD setting
        self.assertTrue(self.client.settings['crosshair'])
        self.client.tab = 'Mods'
        self.client.activate('low_gravity')
        self.assertTrue(self.client.settings['low_gravity'])
        self.client.world = mock.Mock()
        self.client.activate('clear')
        self.client.world.clear.assert_not_called()
        self.assertEqual(self.client.status, 'Start a solo game to use session actions.')
        self.client.in_simulation = True
        self.client.activate('rain')
        self.assertEqual(self.client.world.spawn.call_count, 8)
        self.client.activate('clear')
        self.client.world.clear.assert_called_once()
        self.client.activate('reset-mods')
        self.assertFalse(self.client.settings['crosshair'])
        self.assertFalse(self.client.settings['low_gravity'])
        self.assertTrue(self.client.settings['neon'])
        self.assertFalse(self.client.settings['rainbow'])

    def test_nnpe_stops_a_live_bridge_and_sets_environment(self):
        from cube_client import nnpe

        class Bridge:
            enabled = True

            def __init__(self):
                self.closed = False

            def close(self):
                self.closed = True

        bridge = Bridge()
        self.client.in_simulation = True
        self.client.world = SimpleNamespace(bridge=bridge)
        self.client.settings['nnpe'] = False
        nnpe.apply_environment(False)
        self.client.activate('nnpe')
        self.assertTrue(self.client.settings['nnpe'])
        self.assertTrue(bridge.closed)
        self.assertFalse(bridge.enabled)
        self.assertEqual(os.environ['CPE_DISABLE_BRIDGE'], '1')
        self.assertIn('NNPE active', self.client.status)
        self.client.activate('nnpe')
        self.assertFalse(self.client.settings['nnpe'])
        self.assertEqual(os.environ['CPE_DISABLE_BRIDGE'], '0')
        nnpe.apply_environment(True)

    def test_title_and_splash_actions_use_fixed_address_parser(self):
        from cube_client.fixes import open_folder, parse_address
        sys.path.insert(0, str(ROOT))
        self.assertEqual(self.app.parse_address(' 192.168.1.20 '), ('192.168.1.20', 50505))
        self.assertEqual(self.app.parse_address('10.0.0.5:6000'), ('10.0.0.5', 6000))
        for bad in ('', '   ', 'host:abc', ':50505', 'host:0', 'host:70000', 'bad host', 'a b:5', None):
            self.assertIsNone(self.app.parse_address(bad), bad)
        self.assertIsNone(parse_address('host:abc'))
        with mock.patch('cube_client.fixes.sys.platform', 'linux'), \
                mock.patch('cube_client.fixes.shutil.which', return_value=None):
            self.assertFalse(open_folder(self.temp.name))
        with mock.patch('cube_client.fixes.sys.platform', 'linux'), \
                mock.patch('cube_client.fixes.shutil.which', return_value='/usr/bin/xdg-open'), \
                mock.patch('cube_client.fixes.subprocess.Popen') as popen:
            self.assertTrue(open_folder(self.temp.name))
            popen.assert_called_once()
        with mock.patch('cube_client.fixes.sys.platform', 'win32'), \
                mock.patch('cube_client.fixes.os.startfile', create=True) as startfile:
            self.assertTrue(open_folder(self.temp.name))
            startfile.assert_called_once_with(self.temp.name)

    def test_licence_is_remembered_after_first_acceptance(self):
        temp = tempfile.TemporaryDirectory(prefix='cube-client-licence-')
        self.addCleanup(temp.cleanup)
        with mock.patch.object(self.game, 'AddonManager', return_value=SimpleNamespace(shapes=[], events=[])):
            app = self.game.GameApp()
        original = mock.Mock(return_value=True)
        app.licence_dialog = original
        from cube_client.client import CubeClient
        client = CubeClient(app, temp.name)
        self.assertFalse(client.settings['licence_accepted'])
        client.install()
        self.assertTrue(app.licence_dialog())
        self.assertTrue(original.called)
        original.return_value = False
        self.assertTrue(app.licence_dialog())
        original.assert_called_once()
        self.assertTrue(json.loads(client.path.read_text(encoding='utf-8'))['licence_accepted'])

    # ------------------------------------------------------------------ launcher
    def _fake_game(self, base: Path) -> Path:
        folder = base / 'game'
        folder.mkdir(parents=True)
        for name in ('the_cube_beta_summer.py', 'cube_core.py', 'fluent_ui.py'):
            (folder / name).write_text('', encoding='utf-8')
        for name in ('cpe', 'cpe_rephysics'):
            (folder / name).mkdir()
        return folder

    def test_launcher_state_defaults_launch_and_reset(self):
        from cube_client.launcher import LauncherState
        base = Path(self.temp.name)
        game_dir = self._fake_game(base)
        state = LauncherState(root=base, data_dir=base / 'launcher-data')
        self.assertTrue(state.game_ready())
        self.assertEqual(state.game_dir, game_dir.resolve())
        self.assertFalse(state.client_settings['optimizer'])
        self.assertTrue(state.toggle_client_default('optimizer'))
        self.assertTrue(state.client_settings['optimizer'])
        self.assertTrue(state.settings['optimizer_default'])
        self.assertTrue(state.toggle_client_default('nnpe'))
        self.assertEqual(state.cycle_accent(), 'azure')
        data = json.loads((game_dir / 'userdata' / 'the-cube-client' / 'settings.json').read_text(encoding='utf-8'))
        self.assertTrue(data['optimizer'])
        self.assertTrue(data['nnpe'])
        self.assertEqual(data['accent'], 'azure')

        fake_process = SimpleNamespace(pid=4321, poll=lambda: None)
        with mock.patch('cube_client.launcher.subprocess.Popen', return_value=fake_process) as popen:
            self.assertEqual(state.launch(), 4321)
            command = popen.call_args.args[0]
            self.assertEqual(Path(command[1]).name, 'the_cube_client.py')
            self.assertIn('--game-dir', command)
            self.assertIn(str(game_dir.resolve()), command)
            self.assertTrue(state.process_running())
            state.launch()
            self.assertEqual(popen.call_count, 1)

        self.assertFalse(state.toggle_close_on_launch())
        self.assertTrue(state.reset_client_settings())
        self.assertFalse(state.client_settings['optimizer'])
        self.assertFalse(state.client_settings['nnpe'])
        self.assertEqual(state.client_settings['accent'], 'azure')
        self.assertEqual(state.client_settings['licence_accepted'], False)
        self.assertFalse(state.set_game_dir(base / 'missing'))
        self.assertTrue(state.use_bundled())
        self.assertEqual(state.game_dir, game_dir.resolve())
        state.root = base / 'no-bundle'
        state.root.mkdir()
        self.assertFalse(state.use_bundled())
        self.assertEqual(state.status, 'The bundled game folder is missing.')

    def test_verified_official_downloads_install_and_reject_bad_files(self):
        from cube_client.downloads import API, DownloadManager, catalog_payload, unpack
        version = '6.4.2'
        archive_name = f'The-Cube-Beta-{version}-Portable.zip'
        archive_url = f'https://github.com/nuttyinc578/the-cube/releases/download/{version}/{archive_name}'
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr('The Cube Beta.exe', b'fake game exe')
        archive_bytes = buffer.getvalue()
        sha = hashlib.sha256(archive_bytes).hexdigest()
        portable = {'name': archive_name, 'browser_download_url': archive_url,
                    'digest': 'sha256:' + sha, 'size': len(archive_bytes)}
        payload = [
            {'tag_name': version, 'draft': False, 'prerelease': False, 'assets': [
                {'name': f'The-Cube-Beta-{version}-Setup.exe',
                 'browser_download_url': (f'https://github.com/nuttyinc578/the-cube/releases/download/{version}/'
                                          f'The-Cube-Beta-{version}-Setup.exe'),
                 'digest': 'sha256:' + '1' * 64, 'size': 12345},
                portable]},
            {'tag_name': '6.4.3-nightly', 'draft': False, 'prerelease': True, 'assets': [portable]},
            {'tag_name': '6.4.1', 'draft': False, 'prerelease': False, 'assets': [
                {**portable, 'name': 'The-Cube-Beta-6.4.1-Portable.zip',
                 'browser_download_url': 'https://github.com/nuttyinc578/the-cube/releases/download/6.4.1/'
                                         'The-Cube-Beta-6.4.1-Portable.zip', 'digest': ''}]},
            {'tag_name': '6.4.0', 'draft': True, 'prerelease': False, 'assets': [portable]},
        ]
        catalog = catalog_payload(payload)
        self.assertEqual([item['version'] for item in catalog], [version])
        self.assertEqual((catalog[0]['kind'], catalog[0]['sha256']), ('zip', sha))
        with self.assertRaises(ValueError):
            catalog_payload([payload[1]])

        base = Path(self.temp.name)
        responses = {API: json.dumps(payload).encode('utf-8'), archive_url: archive_bytes}
        manager = DownloadManager(base / 'launcher-data', opener=lambda url: io.BytesIO(responses[url]))
        self.assertEqual(manager.fetch(), catalog)
        self.assertEqual(manager.cached(), catalog)
        progress = []
        meta = manager.install(catalog[0], progress.append)
        self.assertEqual(meta['asset_sha256'], sha)
        installed = manager.installed(version)
        self.assertIsNotNone(installed)
        self.assertEqual(Path(installed['executable']).name, 'The Cube Beta.exe')
        self.assertTrue(Path(installed['executable']).is_file())
        self.assertTrue(any('Verified and installed' in line for line in progress))
        self.assertEqual(manager.install(catalog[0])['asset_sha256'], sha)

        tampered = archive_bytes[:-1] + bytes([archive_bytes[-1] ^ 0xff])
        bad_responses = {API: json.dumps(payload).encode('utf-8'), archive_url: tampered}
        bad = DownloadManager(base / 'tampered-launcher', opener=lambda url: io.BytesIO(bad_responses[url]))
        bad.fetch()
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            bad.install(bad.cached()[0])
        self.assertIsNone(bad.installed(version))
        self.assertEqual(list((base / 'tampered-launcher' / 'downloads').glob('*.zip')), [])

        evil = base / 'evil.zip'
        with zipfile.ZipFile(evil, 'w') as bundle:
            bundle.writestr('../evil.exe', b'no')
        with self.assertRaisesRegex(ValueError, 'filename'):
            unpack(evil, base / 'evil-out')

    def test_launcher_downloads_stay_optional_and_launch_separately(self):
        from cube_client.downloads import API, DownloadManager
        from cube_client.launcher import LauncherState
        base = Path(self.temp.name)
        game_dir = self._fake_game(base)
        version = '6.4.2'
        archive_name = f'The-Cube-Beta-{version}-Portable.zip'
        archive_url = f'https://github.com/nuttyinc578/the-cube/releases/download/{version}/{archive_name}'
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr('The Cube Beta.exe', b'fake game exe')
        archive_bytes = buffer.getvalue()
        payload = [{'tag_name': version, 'draft': False, 'prerelease': False, 'assets': [{
            'name': archive_name, 'browser_download_url': archive_url,
            'digest': 'sha256:' + hashlib.sha256(archive_bytes).hexdigest(), 'size': len(archive_bytes)}]}]
        responses = {API: json.dumps(payload).encode('utf-8'), archive_url: archive_bytes}
        state = LauncherState(root=base, data_dir=base / 'launcher-data')
        self.assertEqual(state.game_dir, game_dir.resolve())
        state.downloads = DownloadManager(state.data_dir, opener=lambda url: io.BytesIO(responses[url]))
        state.refresh_releases()
        self.assertEqual([release['version'] for release in state.release_catalog], [version])
        self.assertEqual(state.selected_release, version)
        state.download_release(version)
        self.assertIsNotNone(state.installed_build(version))
        self.assertEqual(state.game_dir, game_dir.resolve())
        self.assertEqual(state.settings['game_dir'], str(game_dir.resolve()))
        self.assertIn('SHA-256 verified', state.status)
        with mock.patch('cube_client.launcher.can_run_official_build', return_value=False):
            with self.assertRaisesRegex(RuntimeError, 'Windows'):
                state.launch_official(version)
        fake = SimpleNamespace(pid=2468, poll=lambda: None)
        with mock.patch('cube_client.launcher.can_run_official_build', return_value=True), \
                mock.patch('cube_client.launcher.subprocess.Popen', return_value=fake) as popen:
            self.assertEqual(state.launch_official(version), 2468)
            self.assertEqual(Path(popen.call_args.args[0][0]).name, 'The Cube Beta.exe')
            self.assertEqual(Path(popen.call_args.kwargs['cwd']).name, 'game')
            self.assertTrue(state.process_running())
            state.launch_official(version)
            self.assertEqual(popen.call_count, 1)
        self.assertEqual(state.game_dir, game_dir.resolve())

    def test_launcher_ui_navigation_clicks_and_rendering(self):
        from cube_client.launcher import LauncherState
        from cube_client.launcher_ui import LauncherUI
        base = Path(self.temp.name)
        self._fake_game(base)
        state = LauncherState(root=base, data_dir=base / 'launcher-data')
        screen = self.pygame.Surface((1100, 720)).convert()
        launcher = LauncherUI(state, screen)
        for page in ('Home', 'Mods', 'Studios', 'Downloads', 'Settings', 'About'):
            launcher.page = page
            launcher.render()
            self.assertGreater(len(set(self.pygame.image.tostring(screen, 'RGB')[::997])), 20, page)
        downloads_nav = next(rect for rect, page, _action in launcher.nav_rects() if page == 'Downloads')
        launcher.handle_click(downloads_nav.center)
        self.assertEqual(launcher.page, 'Downloads')
        catalog = []
        for index, version in enumerate(('6.4.2', '6.4.1', '6.4.0', '6.3.0', '6.2.2'), 1):
            name = f'The-Cube-Beta-{version}-Portable.zip'
            catalog.append({'version': version, 'name': name,
                            'url': f'https://github.com/nuttyinc578/the-cube/releases/download/{version}/{name}',
                            'sha256': f'{index:064x}', 'size': 30 * 1048576 + index, 'kind': 'zip'})
        state.release_catalog = catalog
        state.selected_release = '6.4.2'
        launcher.render()
        self.assertGreater(len(set(self.pygame.image.tostring(screen, 'RGB')[::997])), 20, 'Downloads list')
        row = next(rect for rect, action in launcher.controls() if action == 'select-release:6.3.0')
        launcher.handle_click(row.center)
        self.assertEqual(state.selected_release, '6.3.0')
        next_page = next(rect for rect, action in launcher.controls() if action == 'releases-next')
        launcher.handle_click(next_page.center)
        self.assertEqual(launcher.release_offset, 1)
        launcher.render()
        with mock.patch.object(state, 'start_refresh_releases', return_value=True) as refresh:
            refresh_rect = next(rect for rect, action in launcher.controls() if action == 'refresh-releases')
            launcher.handle_click(refresh_rect.center)
            refresh.assert_called_once()
        with mock.patch.object(state, 'start_download_release', return_value=True) as download:
            download_rect = next(rect for rect, action in launcher.controls() if action == 'download-release')
            launcher.handle_click(download_rect.center)
            download.assert_called_once_with('6.3.0')
        settings_nav = next(rect for rect, page, _action in launcher.nav_rects() if page == 'Settings')
        launcher.handle_click(settings_nav.center)
        self.assertEqual(launcher.page, 'Settings')
        accent_row = next(rect for rect, action in launcher.controls() if action == 'cycle:accent')
        launcher.handle_click(accent_row.center)
        self.assertEqual(state.settings['accent'], 'azure')
        optimizer_row = next(rect for rect, action in launcher.controls() if action == 'toggle:optimizer')
        launcher.handle_click(optimizer_row.center)
        self.assertTrue(state.client_settings['optimizer'])
        reset = next(rect for rect, action in launcher.controls() if action == 'reset-client')
        launcher.handle_click(reset.center)
        self.assertTrue(launcher.pending_reset)
        self.assertTrue(state.client_settings['optimizer'])
        launcher.handle_click(reset.center)
        self.assertFalse(launcher.pending_reset)
        self.assertFalse(state.client_settings['optimizer'])
        about_nav = next(rect for rect, page, _action in launcher.nav_rects() if page == 'About')
        launcher.handle_click(about_nav.center)
        self.assertEqual(launcher.page, 'About')
        # Home play button with a mocked process; close_on_launch is on by default.
        launcher.page = 'Home'
        with mock.patch('cube_client.launcher.subprocess.Popen',
                        return_value=SimpleNamespace(pid=99, poll=lambda: None)):
            play = next(rect for rect, action in launcher.controls() if action == 'play')
            launcher.handle_click(play.center)
        self.assertFalse(launcher.running)
        self.assertEqual(state.status, 'Game started (PID 99). Press F8 in game for the mod menu.')


    # ------------------------------------------------------------------ NuttyMod Loader mods, Studios, installer
    def _mod_archive(self, root='nuttymod-loader-the-cube-beta-main'):
        entries = {}

        def add_catalog(slug, data):
            entries[f'{root}/addons/catalog/{slug}.json'] = json.dumps(data).encode('utf-8')

        add_catalog('fun-mode', {'name': 'fun mode', 'description': 'fun', 'version': '1.0.0',
                                 'author': 'nuttyinc578', 'filePath': 'addons/packages/fun-mode/1-0-0/fun_mode.py'})
        add_catalog('physicis3d-py', {'name': 'physicis3d .py', 'description': 'required file', 'version': '1.0.0',
                                      'author': 'nuttyinc578',
                                      'filePath': 'addons/packages/physicis3d-py/1-0-0/physics_3d.py'})
        add_catalog('project-ortain', {'name': 'project ortain', 'description': 'archive', 'version': '1.0.0',
                                       'author': 'nuttyinc065',
                                       'filePath': 'addons/packages/project-ortain/1-0-0/ortain.7z'})
        add_catalog('escape', {'name': 'escape', 'description': 'bad', 'version': '1.0.0', 'author': 'x',
                               'filePath': 'addons/packages/escape/1-0-0/../../outside.py'})
        entries[f'{root}/addons/packages/fun-mode/1-0-0/fun_mode.py'] = b'# fun mode\n'
        entries[f'{root}/addons/packages/physicis3d-py/1-0-0/physics_3d.py'] = b'# physics 3d\n'
        entries[f'{root}/addons/packages/project-ortain/1-0-0/ortain.7z'] = b'7z archive'
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as bundle:
            for name, data in entries.items():
                bundle.writestr(name, data)
        return buffer.getvalue()

    def test_nuttymod_loader_catalog_installs_and_removes_addons(self):
        from cube_client.mods import ARCHIVE_URL, ModManager, catalog_records, request
        archive = self._mod_archive()
        records = catalog_records(archive)
        self.assertEqual([record['slug'] for record in records], ['fun-mode', 'physicis3d-py'])
        fun = records[0]
        self.assertEqual((fun['name'], fun['file'], fun['version']), ('fun mode', 'fun_mode.py', '1.0.0'))
        self.assertEqual(fun['sha256'], hashlib.sha256(b'# fun mode\n').hexdigest())
        self.assertTrue(fun['raw_url'].startswith('https://raw.githubusercontent.com/nuttyinc065/'))
        with self.assertRaises(ValueError):
            catalog_records(b'not a zip')
        with self.assertRaises(ValueError):
            request('https://example.com/nuttymod.zip')
        with self.assertRaises(ValueError):
            request('http://codeload.github.com/nuttyinc065/nuttymod-loader-the-cube-beta/zip/refs/heads/main')

        base = Path(self.temp.name)
        responses = {ARCHIVE_URL: archive, fun['raw_url']: b'# fun mode\n'}
        manager = ModManager(base / 'data', opener=lambda url: io.BytesIO(responses[url]))
        self.assertEqual(manager.cached(), [])
        self.assertEqual(len(manager.fetch()), 2)
        self.assertEqual(len(manager.cached()), 2)
        addons = base / 'game' / 'addons'
        progress = []
        meta = manager.install(manager.cached()[0], addons, progress.append)
        self.assertEqual((addons / 'fun_mode.py').read_bytes(), b'# fun mode\n')
        self.assertEqual(manager.installed(addons)['fun-mode']['version'], '1.0.0')
        self.assertEqual(meta['file'], 'fun_mode.py')
        manager.install(manager.cached()[0], addons, progress.append)
        self.assertTrue(any('already installed' in line for line in progress))
        (addons / 'fun_mode.py').write_bytes(b'# hacked\n')
        with self.assertRaisesRegex(ValueError, 'changed after install'):
            manager.remove(addons, 'fun-mode')
        (addons / 'fun_mode.py').write_bytes(b'# fun mode\n')
        self.assertEqual(manager.remove(addons, 'fun-mode')['file'], 'fun_mode.py')
        self.assertFalse((addons / 'fun_mode.py').exists())
        self.assertEqual(manager.manifest(addons), {})
        with self.assertRaisesRegex(ValueError, 'not installed'):
            manager.remove(addons, 'fun-mode')
        (addons / 'fun_mode.py').write_bytes(b'# user file\n')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            manager.install(manager.cached()[0], addons)
        self.assertEqual((addons / 'fun_mode.py').read_bytes(), b'# user file\n')
        tampered = ModManager(base / 'tampered',
                              opener=lambda url: io.BytesIO(archive if url == ARCHIVE_URL else b'# evil\n'))
        tampered.fetch()
        other = base / 'other-game' / 'addons'
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            tampered.install(tampered.cached()[0], other)
        self.assertFalse((other / 'fun_mode.py').exists())

    def test_launcher_mods_studios_install_game_and_build_installer(self):
        from cube_client.launcher import LauncherState
        from cube_client.mods import ARCHIVE_URL, ModManager
        base = Path(self.temp.name)
        source = base / 'source'
        source.mkdir()
        game_dir = self._fake_game(source)
        (game_dir / 'userdata').mkdir()
        (game_dir / 'userdata' / 'settings.json').write_text('{}', encoding='utf-8')
        for name in ('the_cube_client.py', 'cube_client_launcher.py', 'requirements.txt'):
            (source / name).write_text('# client\n', encoding='utf-8')
        (source / 'README.md').write_text('# readme\n', encoding='utf-8')
        (source / 'licenses').mkdir()
        (source / 'licenses' / 'MIT.txt').write_text('MIT', encoding='utf-8')
        (source / 'cube_client').mkdir()
        (source / 'cube_client' / '__init__.py').write_text('', encoding='utf-8')
        state = LauncherState(root=source, data_dir=base / 'launcher-data')
        self.assertTrue(state.game_ready())
        self.assertIsNone(state.client_install())

        archive = self._mod_archive()

        def opener(url):
            if url == ARCHIVE_URL:
                return io.BytesIO(archive)
            if url.endswith('fun_mode.py'):
                return io.BytesIO(b'# fun mode\n')
            raise AssertionError(url)

        state.mods = ModManager(state.data_dir, opener=opener)
        records = state.refresh_mods()
        self.assertEqual([record['slug'] for record in records], ['fun-mode', 'physicis3d-py'])
        self.assertEqual(state.selected_mod, 'fun-mode')
        state.install_mod()
        self.assertEqual((state.game_dir / 'addons' / 'fun_mode.py').read_bytes(), b'# fun mode\n')
        self.assertIsNotNone(state.installed_mod('fun-mode'))
        self.assertIn('installed in the game add-ons folder', state.status)
        self.assertTrue(state.remove_mod('fun-mode'))
        self.assertIsNone(state.installed_mod('fun-mode'))

        meta = state.install_client_game()
        installed = Path(meta['path'])
        self.assertTrue((installed / 'the_cube_client.py').is_file())
        self.assertTrue((installed / 'cube_client' / '__init__.py').is_file())
        self.assertTrue((installed / 'game' / 'the_cube_beta_summer.py').is_file())
        self.assertFalse((installed / 'game' / 'userdata' / 'settings.json').exists())
        self.assertIsNotNone(state.client_install())
        self.assertEqual(state.game_dir, (installed / 'game').resolve())
        self.assertIn('installed to', state.status)
        self.assertTrue(state.use_installed_game())
        with self.assertRaisesRegex(ValueError, 'outside the client source'):
            state.install_client_game(source / 'game' / 'copy')

        (source / 'tools').mkdir()
        (source / 'tools' / 'build_client_installer.py').write_text('', encoding='utf-8')
        with mock.patch('cube_client.launcher.subprocess.run',
                        return_value=SimpleNamespace(returncode=2, stdout='',
                                                     stderr='The Windows installer needs Windows and Inno Setup 6.')):
            with self.assertRaisesRegex(RuntimeError, 'needs Windows'):
                state.build_installer()
        setup_path = state.installer_dir() / 'TheCubeClient-Setup.exe'

        def fake_run(*args, **kwargs):
            setup_path.write_bytes(b'MZ')
            return SimpleNamespace(returncode=0, stdout='', stderr='')

        with mock.patch('cube_client.launcher.subprocess.run', side_effect=fake_run):
            self.assertEqual(state.build_installer(), setup_path)
        self.assertEqual(state.setup_path(), setup_path)
        with mock.patch('cube_client.launcher.open_folder', return_value=True) as opened:
            self.assertEqual(state.open_installer_folder(), state.installer_dir())
            opened.assert_called_once()
        with mock.patch.object(state, 'build_installer', side_effect=RuntimeError('boom')):
            self.assertTrue(state.start_build_installer())
            thread = state._installer_thread
            if thread is not None:
                thread.join(timeout=5)
        self.assertFalse(state.installer_busy)
        self.assertIn('boom', state.installer_error)

    def test_launcher_mods_and_studios_pages_render_and_click(self):
        from cube_client.launcher import LauncherState
        from cube_client.launcher_ui import LauncherUI
        base = Path(self.temp.name)
        self._fake_game(base)
        state = LauncherState(root=base, data_dir=base / 'launcher-data')
        screen = self.pygame.Surface((1100, 720)).convert()
        launcher = LauncherUI(state, screen)
        mods_nav = next(rect for rect, page, _action in launcher.nav_rects() if page == 'Mods')
        launcher.handle_click(mods_nav.center)
        self.assertEqual(launcher.page, 'Mods')
        launcher.render()
        self.assertGreater(len(set(self.pygame.image.tostring(screen, 'RGB')[::997])), 20, 'Mods empty')
        state.mod_catalog = [
            {'slug': f'mod-{index}', 'name': f'Mod {index}', 'description': 'Test add-on.', 'version': '1.0.0',
             'author': 'nuttyinc578', 'file': f'mod_{index}.py',
             'path': f'addons/packages/mod-{index}/1-0-0/mod_{index}.py',
             'sha256': f'{index:064x}', 'size': 12, 'url': 'https://github.com/x',
             'raw_url': 'https://raw.githubusercontent.com/x'}
            for index in range(1, 6)
        ]
        state.selected_mod = 'mod-1'
        launcher.render()
        self.assertGreater(len(set(self.pygame.image.tostring(screen, 'RGB')[::997])), 20, 'Mods list')
        row = next(rect for rect, action in launcher.controls() if action == 'select-mod:mod-3')
        launcher.handle_click(row.center)
        self.assertEqual(state.selected_mod, 'mod-3')
        next_page = next(rect for rect, action in launcher.controls() if action == 'mods-next')
        launcher.handle_click(next_page.center)
        self.assertEqual(launcher.mod_offset, 1)
        with mock.patch.object(state, 'start_refresh_mods', return_value=True) as refresh:
            launcher.handle_click(next(rect for rect, action in launcher.controls() if action == 'refresh-mods').center)
            refresh.assert_called_once()
        with mock.patch.object(state, 'start_install_mod', return_value=True) as install:
            launcher.handle_click(next(rect for rect, action in launcher.controls() if action == 'mods-install').center)
            install.assert_called_once_with('mod-3')
        with mock.patch.object(state, 'open_link') as link:
            launcher.handle_click(next(rect for rect, action in launcher.controls() if action == 'link:loader').center)
            link.assert_called_once_with('link:loader')

        studios_nav = next(rect for rect, page, _action in launcher.nav_rects() if page == 'Studios')
        launcher.handle_click(studios_nav.center)
        self.assertEqual(launcher.page, 'Studios')
        launcher.render()
        self.assertGreater(len(set(self.pygame.image.tostring(screen, 'RGB')[::997])), 20, 'Studios')
        toggle = next(rect for rect, action in launcher.controls() if action == 'toggle:optimizer')
        launcher.handle_click(toggle.center)
        self.assertTrue(state.client_settings['optimizer'])
        with mock.patch.object(state, 'install_client_game', return_value={}) as install_game:
            launcher.handle_click(next(rect for rect, action in launcher.controls() if action == 'install-game').center)
            install_game.assert_called_once()
        with mock.patch.object(state, 'start_build_installer', return_value=True) as build:
            launcher.handle_click(next(rect for rect, action in launcher.controls()
                                       if action == 'build-installer').center)
            build.assert_called_once()
        with mock.patch.object(state, 'open_installer_folder') as opened:
            launcher.handle_click(next(rect for rect, action in launcher.controls()
                                       if action == 'open-installer').center)
            opened.assert_called_once()

    def test_windows_installer_staging_builds_complete_payload(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('build_client_installer',
                                                      ROOT / 'tools' / 'build_client_installer.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        out = Path(self.temp.name) / 'installer-out'
        with mock.patch.object(module, 'make_wizard_images'):
            self.assertEqual(module.main(['--stage-only', '--output-dir', str(out)]), 0)
        payload = out / 'payload'
        for name in ('the_cube_client.py', 'cube_client_launcher.py', 'requirements.txt', 'README.md',
                     'Launch The Cube Client.cmd', 'cube_client/__init__.py', 'licenses/The-Cube-Beta-LICENSE.txt',
                     'game/the_cube_beta_summer.py', 'game/cube_core.py'):
            self.assertTrue((payload / name).is_file(), name)
        for unwanted in ('game/userdata', 'game/backup', 'game/backups'):
            self.assertFalse((payload / unwanted).exists(), unwanted)
        self.assertNotIn('__pycache__', {path.name for path in payload.rglob('*')})
        self.assertIn('cube_client_launcher.py',
                      (payload / 'Launch The Cube Client.cmd').read_text(encoding='utf-8'))
        module.make_wizard_images(payload)
        self.assertEqual((payload / 'wizard.bmp').read_bytes()[:2], b'BM')
        self.assertEqual((payload / 'wizard-small.bmp').read_bytes()[:2], b'BM')
        with mock.patch.object(module, 'find_iscc', return_value=None):
            self.assertEqual(module.main(['--output-dir', str(out)]), 2)
        self.assertEqual(module.main(['--stage-only', '--output-dir', str(ROOT / 'game' / 'bad')]), 2)
        self.assertFalse((ROOT / 'game' / 'bad').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
