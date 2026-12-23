"""NuttyMod Loader mod catalog for The Cube Beta.

The catalog comes from the community repository
https://github.com/nuttyinc065/nuttymod-loader-the-cube-beta. Only the single
Python (.py) or Ruby (.rb) add-on files that its ``addons/catalog`` entries
point to are accepted. Archives, compiled files and other types are skipped.
Installed files go into the game's ``addons`` folder, and a small manifest in
that folder records what the client installed so it can be removed again.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import urllib.request
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

REPO = 'nuttyinc065/nuttymod-loader-the-cube-beta'
REPO_URL = f'https://github.com/{REPO}'
ARCHIVE_URL = f'https://codeload.github.com/{REPO}/zip/refs/heads/main'
RAW_URL = f'https://raw.githubusercontent.com/{REPO}/main/'
BLOB_URL = f'https://github.com/{REPO}/blob/main/'
ALLOWED_HOSTS = {'codeload.github.com', 'raw.githubusercontent.com', 'github.com',
                 'objects.githubusercontent.com'}
ARCHIVE_LIMIT = 64 * 1024 * 1024
FILE_LIMIT = 2 * 1024 * 1024
TOTAL_LIMIT = 128 * 1024 * 1024
MANIFEST_NAME = '.nuttymod-client-mods.json'
SLUG_PATTERN = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
VERSION_PATTERN = re.compile(r'\d+\.\d+\.\d+')
SHA256_PATTERN = re.compile(r'[0-9a-f]{64}')
FILE_PATTERN = re.compile(r'[A-Za-z0-9._-]+\.(?:py|rb)')
ADDON_SUFFIXES = ('.py', '.rb')


class TrustedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if parsed.scheme != 'https' or parsed.hostname not in ALLOWED_HOSTS:
            raise ValueError('Unexpected catalog redirect; cancelled.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url):
    """Open a NuttyMod Loader GitHub HTTPS URL and refuse other hosts."""
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in {'codeload.github.com', 'raw.githubusercontent.com',
                                                          'github.com'}:
        raise ValueError('Only the NuttyMod Loader GitHub catalog is supported.')
    return urllib.request.build_opener(TrustedRedirect()).open(
        urllib.request.Request(url, headers={'User-Agent': 'The-Cube-Client/1.0'}), timeout=40)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_limited(response, limit: int) -> bytes:
    data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('NuttyMod Loader download is too large.')
    return data


def _safe_zip_name(name: str) -> bool:
    if not name or '\\' in name or name.startswith('/') or ':' in name:
        return False
    return all(part not in ('', '.', '..') for part in name.rstrip('/').split('/'))


def catalog_records(archive: bytes) -> list[dict]:
    """Return accepted mod records from a NuttyMod Loader repository archive."""
    if len(archive) > ARCHIVE_LIMIT:
        raise ValueError('NuttyMod Loader archive is too large.')
    try:
        bundle = zipfile.ZipFile(io.BytesIO(archive))
    except zipfile.BadZipFile:
        raise ValueError('Invalid NuttyMod Loader archive.') from None
    with bundle:
        entries = bundle.infolist()
        if len(entries) > 20000:
            raise ValueError('NuttyMod Loader archive has too many files.')
        files, total = {}, 0
        for entry in entries:
            if not _safe_zip_name(entry.filename):
                raise ValueError('Invalid NuttyMod Loader archive entry.')
            total += entry.file_size
            if total > TOTAL_LIMIT:
                raise ValueError('NuttyMod Loader archive is too large.')
            if entry.is_dir() or entry.filename.endswith('/'):
                continue
            if entry.flag_bits & 1 or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Unsupported NuttyMod Loader archive entry.')
            files[entry.filename] = entry
        roots = {name.split('/', 1)[0] for name in files if '/' in name}
        if len(roots) != 1:
            raise ValueError('Invalid NuttyMod Loader archive layout.')
        root = roots.pop() + '/'
        records = []
        for name in sorted(files):
            if not name.startswith(root + 'addons/catalog/') or not name.endswith('.json'):
                continue
            slug = name[len(root + 'addons/catalog/'):-len('.json')]
            if '/' in slug or not SLUG_PATTERN.fullmatch(slug):
                continue
            try:
                data = json.loads(bundle.read(files[name]).decode('utf-8'))
            except (ValueError, UnicodeDecodeError, zipfile.BadZipFile):
                continue
            record = _record_from_catalog(slug, data, root, files, bundle)
            if record is not None:
                records.append(record)
        return sorted(records, key=lambda item: (item['name'].casefold(), item['slug']))


def _record_from_catalog(slug: str, data, root: str, files: dict, bundle: zipfile.ZipFile):
    if not isinstance(data, dict):
        return None
    name, description = data.get('name'), data.get('description')
    version, author, file_path = data.get('version'), data.get('author'), data.get('filePath')
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 60
            or not isinstance(description, str) or len(description) > 200
            or not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version)
            or not isinstance(author, str) or not 1 <= len(author.strip()) <= 60
            or not isinstance(file_path, str) or len(file_path) > 300 or '\\' in file_path
            or file_path.startswith('/') or '..' in file_path.split('/')):
        return None
    parts = file_path.split('/')
    if (len(parts) < 5 or parts[0] != 'addons' or parts[1] != 'packages' or parts[2] != slug
            or parts[3] != version.replace('.', '-')):
        return None
    filename = parts[-1]
    if not FILE_PATTERN.fullmatch(filename):
        return None
    entry = files.get(root + file_path)
    if entry is None or entry.file_size > FILE_LIMIT:
        return None
    try:
        content = bundle.read(entry)
    except zipfile.BadZipFile:
        return None
    if len(content) != entry.file_size or len(content) > FILE_LIMIT:
        return None
    return {
        'slug': slug, 'name': name.strip(), 'description': description.strip(), 'version': version,
        'author': author.strip(), 'file': filename, 'path': file_path,
        'sha256': _sha256(content), 'size': len(content),
        'url': BLOB_URL + quote(file_path), 'raw_url': RAW_URL + quote(file_path),
    }


def validate_record(entry) -> dict:
    """Validate and normalise one catalog record from memory or the cache."""
    if not isinstance(entry, dict):
        raise ValueError('Invalid mod record.')
    slug, name, version, author = entry.get('slug'), entry.get('name'), entry.get('version'), entry.get('author')
    description, filename, path = entry.get('description'), entry.get('file'), entry.get('path')
    digest, size = entry.get('sha256'), entry.get('size')
    if not isinstance(slug, str) or not SLUG_PATTERN.fullmatch(slug):
        raise ValueError('Invalid mod slug.')
    if (not isinstance(name, str) or not 1 <= len(name) <= 60
            or not isinstance(description, str) or len(description) > 200
            or not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version)
            or not isinstance(author, str) or not 1 <= len(author) <= 60):
        raise ValueError('Invalid mod record.')
    if (not isinstance(filename, str) or not FILE_PATTERN.fullmatch(filename)
            or not isinstance(path, str) or not path.startswith(f'addons/packages/{slug}/{version.replace(".", "-")}/')
            or path.split('/')[-1] != filename or '..' in path.split('/')):
        raise ValueError('Invalid mod file path.')
    if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
        raise ValueError('Invalid mod SHA-256 digest.')
    if type(size) is not int or not 0 < size <= FILE_LIMIT:
        raise ValueError('Invalid mod size.')
    return {**entry, 'url': BLOB_URL + quote(path), 'raw_url': RAW_URL + quote(path)}


def _atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')
    os.replace(temporary, path)


def _redirected(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())


class ModManager:
    """Fetch, cache, install and remove catalog add-ons for one add-ons folder."""

    def __init__(self, data_dir, opener=None):
        self.data_dir = Path(data_dir).resolve()
        self.opener = opener or request
        self.catalog_path = self.data_dir / 'mods.json'

    def fetch(self, progress=None) -> list[dict]:
        if progress:
            progress('Fetching the NuttyMod Loader catalog from GitHub...')
        with self.opener(ARCHIVE_URL) as response:
            archive = _read_limited(response, ARCHIVE_LIMIT)
        records = catalog_records(archive)
        if not records:
            raise ValueError('The NuttyMod Loader catalog has no .py or .rb add-ons.')
        _atomic_json(self.catalog_path, records)
        return records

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
                    result.append(validate_record(entry))
                except ValueError:
                    continue
            return result
        except (OSError, ValueError, UnicodeDecodeError):
            return []

    # ---------------------------------------------------------------- manifest
    def _manifest_path(self, addons_dir: Path) -> Path:
        return Path(addons_dir) / MANIFEST_NAME

    def manifest(self, addons_dir) -> dict:
        path = self._manifest_path(addons_dir)
        try:
            if _redirected(path) or not path.is_file() or path.stat().st_size > 262144:
                return {}
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeDecodeError):
            return {}
        if not isinstance(data, dict):
            return {}
        result = {}
        for slug, entry in data.items():
            if not isinstance(slug, str) or not SLUG_PATTERN.fullmatch(slug) or not isinstance(entry, dict):
                continue
            filename, digest = entry.get('file'), entry.get('sha256')
            if (not isinstance(filename, str) or not FILE_PATTERN.fullmatch(filename)
                    or not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest)):
                continue
            result[slug] = {**entry, 'slug': slug, 'file': filename, 'sha256': digest}
        return result

    def _save_manifest(self, addons_dir, manifest: dict) -> None:
        addons_dir = Path(addons_dir)
        path = self._manifest_path(addons_dir)
        if _redirected(path):
            raise ValueError('The add-ons manifest is redirected; cancelled.')
        if manifest:
            _atomic_json(path, manifest)
        elif path.exists():
            path.unlink()

    def installed(self, addons_dir) -> dict:
        """Return installed entries whose file still exists in the add-ons folder."""
        addons_dir = Path(addons_dir)
        return {slug: entry for slug, entry in self.manifest(addons_dir).items()
                if (addons_dir / entry['file']).is_file()}

    def installed_mod(self, addons_dir, slug: str) -> dict | None:
        return self.installed(addons_dir).get(slug)

    # ---------------------------------------------------------------- install
    def install(self, record: dict, addons_dir, progress=None) -> dict:
        record = validate_record(record)
        addons_dir = Path(addons_dir)
        if _redirected(addons_dir):
            raise ValueError('The game add-ons folder is redirected; cancelled.')
        addons_dir.mkdir(parents=True, exist_ok=True)
        manifest = self.manifest(addons_dir)
        for slug, entry in manifest.items():
            if slug != record['slug'] and entry['file'].casefold() == record['file'].casefold():
                raise ValueError(f"Another catalog add-on already uses the file name {record['file']}.")
        target = addons_dir / record['file']
        if _redirected(target) or target.is_dir():
            raise ValueError('The add-on file is redirected; cancelled.')
        managed = manifest.get(record['slug'])
        if target.exists() and (managed is None or managed.get('file') != record['file']):
            raise ValueError(f"{record['file']} already exists in the add-ons folder and was not installed by "
                             'the client. Move it away first.')
        if managed is not None and managed.get('sha256') == record['sha256'] and target.is_file():
            if progress:
                progress(f"{record['name']} {record['version']} is already installed.")
        else:
            if progress:
                progress(f"Downloading {record['name']} {record['version']}...")
            with self.opener(record['raw_url']) as response:
                content = _read_limited(response, FILE_LIMIT)
            if len(content) != record['size'] or _sha256(content) != record['sha256']:
                raise ValueError('Add-on verification failed. Nothing was installed.')
            partial = target.with_name(target.name + '.' + uuid.uuid4().hex + '.part')
            try:
                partial.write_bytes(content)
                os.replace(partial, target)
            finally:
                partial.unlink(missing_ok=True)
        entry = {
            'name': record['name'], 'version': record['version'], 'author': record['author'],
            'description': record['description'], 'file': record['file'], 'path': record['path'],
            'sha256': record['sha256'], 'url': record['url'],
            'installed_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        }
        manifest[record['slug']] = entry
        self._save_manifest(addons_dir, manifest)
        return {**entry, 'slug': record['slug']}

    def remove(self, addons_dir, slug: str) -> dict:
        if not isinstance(slug, str) or not SLUG_PATTERN.fullmatch(slug):
            raise ValueError('Invalid mod slug.')
        addons_dir = Path(addons_dir)
        manifest = self.manifest(addons_dir)
        entry = manifest.get(slug)
        if entry is None:
            raise ValueError('This add-on is not installed by the client.')
        target = addons_dir / entry['file']
        if _redirected(target):
            raise ValueError('The add-on file is redirected; cancelled.')
        if target.is_file():
            if _sha256(target.read_bytes()) != entry['sha256']:
                raise ValueError(f"{entry['file']} was changed after install. Remove it by hand if you want it gone.")
            target.unlink()
        del manifest[slug]
        self._save_manifest(addons_dir, manifest)
        return entry


__all__ = ['ARCHIVE_URL', 'ModManager', 'RAW_URL', 'REPO', 'REPO_URL', 'TrustedRedirect',
           'catalog_records', 'request', 'validate_record']
