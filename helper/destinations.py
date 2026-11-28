"""Local account launch destinations. Never put Gmail data in a launch request."""
from contextlib import closing
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import threading
from urllib.parse import unquote, urlsplit

import desktop

INBOX_URL = 'https://mail.google.com/mail/'
MAX_FILE = 8 * 1024 * 1024
MAX_CHOICES = 100
PROFILE_ID = re.compile(r'(?:Default|Profile [1-9][0-9]{0,5})')
SERVICE_ID = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')
BROWSERS = {
    'chrome': (('google-chrome-stable', 'google-chrome'), 'google-chrome', 'com.google.Chrome', 'Chrome'),
    'chromium': (('chromium', 'chromium-browser'), 'chromium', 'org.chromium.Chromium', 'Chromium'),
    'brave': (('brave', 'brave-browser', 'brave-browser-stable'), 'BraveSoftware/Brave-Browser', 'com.brave.Browser', 'Brave'),
    'vivaldi': (('vivaldi-stable', 'vivaldi'), 'vivaldi', 'com.vivaldi.Vivaldi', 'Vivaldi'),
}
GECKO = {
    'firefox': (('firefox',), ('.mozilla/firefox',), 'org.mozilla.firefox', 'Firefox'),
    'zen': (('zen-browser', 'zen'), ('.zen',), 'app.zen_browser.zen', 'Zen'),
}
FERDIUM_DESKTOP_IDS = {'ferdium.desktop', 'org.ferdium.Ferdium.desktop', 'org.ferdium.ferdium-app.desktop'}


class DestinationError(Exception):
    """A fixed error code safe to show in the widget."""


def config_home():
    path = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return path if path.is_absolute() else Path.home() / '.config'


def browser_installations():
    home = Path.home()
    chrome_home = Path(os.environ.get('CHROME_CONFIG_HOME') or config_home())
    if not chrome_home.is_absolute():
        chrome_home = config_home()
    flatpak = shutil.which('flatpak')
    flatpak_roots = (home / '.local/share/flatpak', Path('/var/lib/flatpak'))

    def flatpak_installed(app_id):
        return flatpak and any((root / 'app' / app_id / 'current/active').is_dir() for root in flatpak_roots)

    for browser, (executables, folder, app_id, label) in BROWSERS.items():
        binary = next((path for name in executables if (path := shutil.which(name))), None)
        if binary:
            override = os.environ.get('CHROME_USER_DATA_DIR') if browser in ('chrome', 'chromium') else None
            root = Path(override) if override else chrome_home / folder
            if root.is_absolute():
                yield browser, [binary], root, label
        # A deployment's current link exists only while that application is installed.
        if flatpak_installed(app_id):
            yield browser + '-flatpak', [flatpak, 'run', app_id], (
                home / '.var/app' / app_id / 'config' / folder), label + ' (Flatpak)'
    for browser, (executables, folders, app_id, label) in GECKO.items():
        binary = next((path for name in executables if (path := shutil.which(name))), None)
        if browser == 'zen' and not binary:
            binary = shutil.which(str(home / '.tarball-installations/zen/zen'))
        if binary:
            yield browser, [binary], tuple(home / folder for folder in folders), label
        if flatpak_installed(app_id):
            flatpak_home = home / '.var/app' / app_id
            roots = ('.zen', 'zen') if browser == 'zen' else ('.mozilla/firefox', 'config/mozilla/firefox')
            yield browser + '-flatpak', [flatpak, 'run', app_id], (
                tuple(flatpak_home / root for root in roots)), label + ' (Flatpak)'


def read_local_file(path):
    # Reject pipes and oversized inputs before decoding. Never follow a selected
    # file into a network URL or echo its contents or path in an error.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
            raise ValueError
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError
    return data


def read_json(path):
    return json.loads(read_local_file(path))


def label_for(value, fallback):
    if not isinstance(value, str):
        return fallback
    # Strip control and bidi formatting characters before displaying app labels.
    return ''.join(ch for ch in value[:100] if ch.isprintable()).strip() or fallback


def browser_profiles(root):
    try:
        state = read_json(root / 'Local State')
        cache = state.get('profile', {}).get('info_cache', {})
        if not isinstance(cache, dict):
            cache = {}
    except (OSError, ValueError, AttributeError, RecursionError):
        cache = {}
    try:
        entries = sorted(path.name for path in root.iterdir() if PROFILE_ID.fullmatch(path.name))
    except OSError:
        return []
    profiles = []
    for profile in entries[:MAX_CHOICES]:
        folder = root / profile
        if folder.is_symlink() or not folder.is_dir() or not (folder / 'Preferences').is_file():
            continue
        info = cache.get(profile)
        if isinstance(info, dict) and info.get('is_omitted'):
            continue
        name = label_for(info.get('name'), profile) if isinstance(info, dict) else profile
        profiles.append({'id': profile, 'label': f'{name} · {profile}' if name != profile else name})
    return profiles


def gecko_profiles(roots):
    """Read only the browser's profile registry, never the profile contents."""
    seen = set()
    for root in roots:
        config = configparser.ConfigParser(interpolation=None)
        try:
            config.read_string(read_local_file(root / 'profiles.ini').decode('utf-8-sig'))
        except (OSError, ValueError, configparser.Error):
            continue
        for section in config.sections():
            if not re.fullmatch(r'Profile[0-9]+', section):
                continue
            record = config[section]
            path = record.get('Path', '')
            relative = record.get('IsRelative')
            if not path or len(path) > 4096 or any(ord(ch) < 32 for ch in path):
                continue
            folder = Path(path)
            if relative == '1' and not folder.is_absolute() and '..' not in folder.parts:
                folder = root / folder
            elif relative != '0' or not folder.is_absolute():
                continue
            try:
                if not folder.is_dir() or folder.stat().st_uid != os.getuid():
                    continue
            except OSError:
                continue
            identifier = hashlib.sha256(os.fsencode(folder)).hexdigest()
            if identifier in seen:
                continue
            seen.add(identifier)
            yield {'id': identifier, 'label': label_for(record.get('Name'), section) + ' · ' + section}, folder
            if len(seen) >= MAX_CHOICES:
                return


def profiles_for(browser, roots):
    if browser.removesuffix('-flatpak') in GECKO:
        return [profile for profile, _path in gecko_profiles(roots)]
    return browser_profiles(roots)


def ferdium_handler():
    try:
        gio, _ = desktop.gio()
        handler = gio.AppInfo.get_default_for_uri_scheme('ferdium')
        if handler and handler.get_id() in FERDIUM_DESKTOP_IDS:
            return handler
    except RuntimeError:
        pass
    return None


def ferdium_available():
    return bool(ferdium_handler() or shutil.which('ferdium'))


def is_gmail_service(recipe, custom_url):
    if recipe == 'gmail':
        return True
    if recipe != 'customwebsite' or not isinstance(custom_url, str) or len(custom_url) > 4096:
        return False
    try:
        parsed = urlsplit(custom_url)
        return parsed.scheme == 'https' and parsed.hostname == 'mail.google.com' and parsed.username is None
    except ValueError:
        return False


def gmail_services(rows):
    services = {}
    for service_id, name, recipe, custom_url in rows:
        if (is_gmail_service(recipe, custom_url) and isinstance(service_id, str)
                and SERVICE_ID.fullmatch(service_id)):
            services[service_id] = {'id': service_id, 'label': label_for(name, 'Gmail') + ' · ' + service_id[:8]}
        if len(services) >= MAX_CHOICES:
            break
    return list(services.values())


def local_ferdium_services():
    base = Path.home() / '.var/app/org.ferdium.Ferdium/config'
    roots = [parent / name for parent in (config_home(), base) for name in ('Ferdium', 'ferdium')]
    if os.environ.get('FERDIUM_APPDATA_DIR'):
        roots.insert(0, Path(os.environ['FERDIUM_APPDATA_DIR']))
    for root in dict.fromkeys(roots):
        path = root / 'server.sqlite'
        try:
            info = path.lstat()
            if (not path.is_absolute() or not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.getuid() or info.st_size > 128 * 1024 * 1024):
                continue
            # A live DB can have committed changes in SQLite's WAL. Immutable
            # mode skips those changes and may hide services until Ferdium exits.
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=0.2)) as db:
                db.execute('PRAGMA query_only=ON')
                db.execute('PRAGMA trusted_schema=OFF')
                instructions = iter(range(200))
                db.set_progress_handler(lambda: int(next(instructions, None) is None), 1000)
                rows = db.execute(
                    '''
                    SELECT serviceId, name, recipeId,
                           CASE WHEN recipeId = 'customwebsite' AND json_valid(settings)
                                THEN json_extract(settings, '$.customUrl') END
                    FROM services WHERE recipeId IN ('gmail', 'customwebsite')
                    ORDER BY recipeId = 'gmail' DESC LIMIT ?
                    ''',
                    (MAX_CHOICES,),
                ).fetchall()
            yield from gmail_services(rows)
        except (OSError, sqlite3.Error, ValueError):
            continue


def import_ferdium_services(uri):
    try:
        parts = urlsplit(uri)
        if parts.scheme != 'file' or parts.netloc or parts.query or parts.fragment:
            raise ValueError
        path = Path(unquote(parts.path))
        if not path.is_absolute() or path.suffix not in ('.ferdium-data', '.json'):
            raise ValueError
        data = read_json(path)
        if not isinstance(data, dict) or not isinstance(data.get('services'), list):
            raise ValueError
        def export_rows():
            for row in data['services']:
                if not isinstance(row, dict):
                    continue
                settings = row.get('settings')
                # Ferdium's service rows can serialize settings as JSON text.
                if isinstance(settings, str) and len(settings) <= 64 * 1024:
                    try:
                        settings = json.loads(settings)
                    except (ValueError, RecursionError):
                        settings = None
                custom_url = settings.get('customUrl') if isinstance(settings, dict) else None
                yield (row.get('serviceId') or row.get('id'), row.get('name'), row.get('recipeId'),
                       row.get('customUrl') or custom_url)

        result = gmail_services(export_rows())
    except (OSError, ValueError, RecursionError):
        raise DestinationError('invalid_export') from None
    if not result:
        raise DestinationError('no_ferdium_services')
    return result


def discover():
    apps = [{'id': 'default', 'label': '', 'profiles': []}]
    for app, _argv, root, label in browser_installations():
        apps.append({'id': app, 'label': label, 'profiles': profiles_for(app, root)})
    if ferdium_available():
        services = {entry['id']: entry for entry in local_ferdium_services()}
        apps.append({'id': 'ferdium', 'label': 'Ferdium', 'profiles': list(services.values())[:MAX_CHOICES]})
    return apps


def validate(app, identifier):
    if app == 'default' and identifier == '':
        return
    if app == 'ferdium':
        if not SERVICE_ID.fullmatch(identifier):
            raise DestinationError('invalid_service')
        if not ferdium_available():
            raise DestinationError('destination_missing')
        return
    browser_command(app, identifier)


def browser_command(app, identifier):
    for candidate, argv, root, _label in browser_installations():
        if app != candidate:
            continue
        if app.removesuffix('-flatpak') in GECKO:
            for profile, folder in gecko_profiles(root):
                if profile['id'] == identifier:
                    return argv + ['--profile', str(folder), '--new-tab', INBOX_URL]
        elif any(profile['id'] == identifier for profile in browser_profiles(root)):
            return argv + ['--profile-directory=' + identifier, INBOX_URL]
    raise DestinationError('destination_missing')


def launch(app, identifier):
    try:
        if app == 'default':
            validate(app, identifier)
            gio, _ = desktop.gio()
            if not gio.AppInfo.launch_default_for_uri(INBOX_URL, None):
                raise DestinationError('launch_failed')
            return
        if app == 'ferdium':
            if not SERVICE_ID.fullmatch(identifier):
                raise DestinationError('invalid_service')
            uri = 'ferdium://service/' + identifier
            handler = ferdium_handler()
            if handler:
                if not handler.launch_uris([uri], None):
                    raise DestinationError('launch_failed')
                return
            binary = shutil.which('ferdium')
            if not binary:
                raise DestinationError('destination_missing')
            argv = [binary, uri]
        else:
            argv = browser_command(app, identifier)
        # No shell, mailbox address, message ID, sender, subject or credentials.
        # The process remains separate from the widget and is reaped by a waiter.
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            if process.wait(timeout=0.25) != 0:
                raise DestinationError('launch_failed')
        except subprocess.TimeoutExpired:
            threading.Thread(target=process.wait, daemon=True).start()
    except DestinationError:
        raise
    except Exception:
        raise DestinationError('launch_failed') from None
