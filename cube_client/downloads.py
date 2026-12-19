"""Optional downloads of official, checksum-verified The Cube Beta builds.

The rules follow the original Cube Beta Launcher: only published stable GitHub
releases, only portable ZIP or standalone game EXE assets, only HTTPS downloads
from GitHub hosts, and only assets with a GitHub SHA-256 digest. Downloads are
installed separately under the launcher data folder. The bundled game is never
changed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import urllib.request
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

REPO = 'nuttyinc578/the-cube'
API = f'https://api.github.com/repos/{REPO}/releases?per_page=100'
RELEASES_URL = f'https://github.com/{REPO}/releases'
LIMIT = 900 * 1024 * 1024
ALLOWED_HOSTS = {'github.com', 'api.github.com', 'release-assets.githubusercontent.com',
                 'objects.githubusercontent.com'}
VERSION_PATTERN = re.compile(r'v?\d+(?:\.\d+){0,3}')
SHA256_PATTERN = re.compile(r'[0-9a-f]{64}')
EXCLUDED_EXE_WORDS = ('setup', 'unins', 'flasher', 'launcher')


class TrustedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if parsed.scheme != 'https' or parsed.hostname not in ALLOWED_HOSTS:
            raise ValueError('Unexpected download redirect; cancelled.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url):
    """Open an official GitHub HTTPS URL and refuse other redirect hosts."""
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in {'api.github.com', 'github.com'}:
        raise ValueError('Only official HTTPS GitHub downloads are supported.')
    return urllib.request.build_opener(TrustedRedirect()).open(
        urllib.request.Request(url, headers={'User-Agent': 'The-Cube-Client/1.0',
                                             'Accept': 'application/vnd.github+json'}),
        timeout=40)


def redirected(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')
    os.replace(temporary, path)


def version_key(value: str) -> tuple[int, ...]:
    if not isinstance(value, str) or not VERSION_PATTERN.fullmatch(value):
        raise ValueError('Unsupported release version.')
    return tuple(int(part) for part in value.lstrip('v').split('.'))


def version_slug(value: str) -> str:
    version_key(value)  # Validate before using the tag as a folder name.
    return value.lstrip('v')


def _asset_record(tag: str, asset: dict):
    if not isinstance(asset, dict):
        return None
    name = asset.get('name')
    url = asset.get('browser_download_url')
    digest = asset.get('digest')
    size = asset.get('size')
    if (not isinstance(name, str) or not name or len(name) > 200 or '/' in name or '\\' in name
            or any(ord(char) < 32 for char in name)):
        return None
    lower = name.lower()
    portable = lower.endswith('.zip') and 'portable' in lower
    standalone = lower.endswith('.exe') and not any(word in lower for word in EXCLUDED_EXE_WORDS)
    if not (portable or standalone):
        return None
    prefix = f'https://github.com/{REPO}/releases/download/{tag}/'
    if (not isinstance(url, str) or not url.startswith(prefix)
            or any(ord(char) < 33 for char in url)):
        return None
    if not isinstance(digest, str) or not digest.startswith('sha256:') or not SHA256_PATTERN.fullmatch(digest[7:]):
        return None
    if type(size) is not int or not 0 < size <= LIMIT:
        return None
    return {'version': tag, 'name': name, 'url': url, 'sha256': digest[7:], 'size': size,
            'kind': 'zip' if portable else 'exe'}


def catalog_payload(payload) -> list[dict]:
    """Return verified stable portable releases from a GitHub releases response."""
    if not isinstance(payload, list):
        raise ValueError('Invalid release catalog.')
    result = []
    for release in payload:
        if not isinstance(release, dict) or release.get('draft') or release.get('prerelease'):
            continue
        tag = release.get('tag_name', '')
        if not isinstance(tag, str) or not VERSION_PATTERN.fullmatch(tag):
            continue
        assets = release.get('assets', [])
        if not isinstance(assets, list):
            continue
        candidates = []
        for asset in assets:
            record = _asset_record(tag, asset)
            if record is not None:
                candidates.append(record)
        if candidates:
            # A portable ZIP is easier to inspect and verify than a single EXE.
            result.append(next((item for item in candidates if item['kind'] == 'zip'), candidates[0]))
    if not result:
        raise ValueError('No verified portable releases available.')
    return sorted(result, key=lambda item: version_key(item['version']), reverse=True)


def validate_release(entry) -> dict:
    """Validate and normalise one catalog or cached release record."""
    if not isinstance(entry, dict):
        raise ValueError('Invalid release record.')
    version = entry.get('version')
    digest = entry.get('sha256')
    try:
        version_key(version)
    except ValueError:
        raise ValueError('Invalid release version.') from None
    if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
        raise ValueError('Invalid release SHA-256 digest.')
    record = _asset_record(version, {
        'name': entry.get('name'),
        'browser_download_url': entry.get('url'),
        'digest': 'sha256:' + digest,
        'size': entry.get('size'),
    })
    if record is None or entry.get('kind') != record['kind']:
        raise ValueError('Invalid release record.')
    return record


def unpack(archive: Path, destination: Path) -> None:
    """Validate the whole ZIP before extracting any game files."""
    seen, total = set(), 0
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if len(entries) > 20000:
            raise ValueError('Too many package files.')
        for entry in entries:
            name = entry.filename.rstrip('/')
            parts = name.split('/')
            if not name or '\\' in name or any(part in ('', '.', '..') or ':' in part
                                                or part.endswith(('.', ' ')) for part in parts):
                raise ValueError('Invalid portable package filename.')
            for part in parts:
                base = part.split('.')[0].upper()
                if base in {'CON', 'PRN', 'AUX', 'NUL', *('COM' + str(i) for i in range(1, 10)),
                            *('LPT' + str(i) for i in range(1, 10))}:
                    raise ValueError('Reserved package filename.')
            key = name.casefold()
            if key in seen or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
                raise ValueError('Unsupported portable package entry.')
            seen.add(key)
            total += entry.file_size
            if total > 2 * LIMIT:
                raise ValueError('Expanded portable package too large.')
        bundle.extractall(destination)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


class DownloadManager:
    """Fetch, verify and install official portable builds under one data folder."""

    def __init__(self, root, opener=None):
        self.root = Path(root).resolve()
        self.opener = opener or request
        self.downloads = self.root / 'downloads'
        self.builds = self.root / 'builds'
        self.catalog_path = self.root / 'releases.json'

    def _ensure_dirs(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for folder in (self.downloads, self.builds):
            folder.mkdir(parents=True, exist_ok=True)
            if redirected(folder) or folder.resolve().parent != self.root:
                raise ValueError('Launcher download folder is redirected.')

    def fetch(self, progress=None) -> list[dict]:
        if progress:
            progress('Fetching official stable releases from GitHub...')
        with self.opener(API) as response:
            data = response.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError('Release catalog too large.')
        try:
            payload = json.loads(data)
        except (TypeError, ValueError, UnicodeDecodeError):
            raise ValueError('Invalid release catalog.') from None
        releases = catalog_payload(payload)
        atomic_json(self.catalog_path, releases)
        return releases

    def cached(self) -> list[dict]:
        try:
            if not self.catalog_path.is_file() or self.catalog_path.stat().st_size > 1_000_000:
                return []
            data = json.loads(self.catalog_path.read_text(encoding='utf-8'))
            if not isinstance(data, list):
                return []
            result = []
            for entry in data:
                try:
                    result.append(validate_release(entry))
                except ValueError:
                    continue
            return sorted(result, key=lambda item: version_key(item['version']), reverse=True)
        except (OSError, ValueError, UnicodeDecodeError):
            return []

    def _valid_cached_download(self, path: Path, release: dict) -> bool:
        try:
            return (path.is_file() and not redirected(path) and path.stat().st_size == release['size']
                    and _sha256_file(path) == release['sha256'])
        except OSError:
            return False

    def download(self, release: dict, progress=None, cancelled=None) -> Path:
        release = validate_release(release)
        self._ensure_dirs()
        target = self.downloads / (release['sha256'] + '.' + release['kind'])
        if redirected(target):
            raise ValueError('Downloaded file is redirected; cancelled.')
        if not self._valid_cached_download(target, release):
            if target.exists():
                target.unlink()
            partial = target.with_name(target.name + '.' + uuid.uuid4().hex + '.part')
            digest, count = hashlib.sha256(), 0
            try:
                with self.opener(release['url']) as response, partial.open('xb') as output:
                    while chunk := response.read(256 * 1024):
                        if cancelled is not None and cancelled.is_set():
                            raise InterruptedError('Download cancelled.')
                        count += len(chunk)
                        if count > LIMIT or count > release['size']:
                            raise ValueError('Download exceeds expected size.')
                        output.write(chunk)
                        digest.update(chunk)
                        if progress:
                            progress(f"Downloading {release['version']}: {count * 100 // release['size']}%")
                if count != release['size'] or digest.hexdigest() != release['sha256']:
                    raise ValueError('Download verification failed. Nothing was installed.')
                os.replace(partial, target)
            finally:
                partial.unlink(missing_ok=True)
        elif progress:
            progress(f"Using the verified download for {release['version']}.")
        return target

    def install(self, release: dict, progress=None, cancelled=None) -> dict:
        release = validate_release(release)
        self._ensure_dirs()
        slug = version_slug(release['version'])
        base = self.builds / slug
        if redirected(base):
            raise ValueError('Downloaded build folder is redirected.')
        existing = self.installed(release['version'])
        if (existing and existing['asset_sha256'] == release['sha256']
                and existing['asset'] == release['name']):
            if progress:
                progress(f"Official build {release['version']} is already downloaded and verified.")
            return existing
        archive = self.download(release, progress, cancelled)
        stage = self.builds / ('.staging-' + uuid.uuid4().hex)
        stage.mkdir()
        try:
            game = stage / 'game'
            game.mkdir()
            if release['kind'] == 'zip':
                unpack(archive, game)
                children = list(game.iterdir())
                if len(children) == 1 and children[0].is_dir():
                    wrapper = children[0]
                    moved = stage / 'flattened'
                    wrapper.rename(moved)
                    game.rmdir()
                    moved.rename(game)
            else:
                shutil.copy2(archive, game / release['name'])
            executables = [path for path in game.glob('*.exe') if path.is_file()
                           and not any(word in path.name.lower() for word in EXCLUDED_EXE_WORDS)]
            if len(executables) != 1:
                raise ValueError('Package must contain exactly one top-level game EXE. Nothing was installed.')
            meta = {'version': release['version'], 'asset': release['name'],
                    'asset_sha256': release['sha256'], 'exe': executables[0].name,
                    'kind': release['kind'], 'source': f'github.com/{REPO}'}
            atomic_json(stage / 'build.json', meta)
            backup = None
            if base.exists():
                backup = self.builds / ('.old-' + slug + '-' + uuid.uuid4().hex)
                base.rename(backup)
            try:
                stage.rename(base)
            except OSError:
                if backup is not None and not base.exists():
                    backup.rename(base)
                raise
            if backup is not None:
                shutil.rmtree(backup, ignore_errors=True)
            if progress:
                progress(f"Verified and installed official build {release['version']}.")
            return meta
        finally:
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)

    def installed(self, version: str) -> dict | None:
        """Return metadata for a complete installed build, or None."""
        try:
            slug = version_slug(version)
        except ValueError:
            return None
        base = self.builds / slug
        try:
            if (not base.is_dir() or redirected(base)
                    or base.resolve().parent != self.builds.resolve()):
                return None
            meta_path = base / 'build.json'
            if redirected(meta_path) or not meta_path.is_file() or meta_path.stat().st_size > 65536:
                return None
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            if not isinstance(meta, dict) or meta.get('version') != version:
                return None
            digest = meta.get('asset_sha256')
            name = meta.get('exe')
            if (not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest)
                    or meta.get('kind') not in ('zip', 'exe') or not isinstance(name, str)
                    or Path(name).name != name or not name.lower().endswith('.exe')):
                return None
            game = base / 'game'
            if not game.is_dir() or redirected(game) or game.resolve().parent != base.resolve():
                return None
            executable = game / name
            if (not executable.is_file() or redirected(executable)
                    or executable.resolve().parent != game.resolve()):
                return None
            return {**meta, 'path': str(base), 'executable': str(executable)}
        except (OSError, ValueError, UnicodeDecodeError):
            return None


__all__ = ['API', 'REPO', 'RELEASES_URL', 'DownloadManager', 'TrustedRedirect', 'catalog_payload',
           'request', 'unpack', 'validate_release', 'version_key']
