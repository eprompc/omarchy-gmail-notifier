"""Test account routing with synthetic profiles and service exports."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import test_upgrade
from service import Service
from test_service import FakeClient

h = test_upgrade.h
d = h.destinations
GMAIL_ID = '1d1d4ba7-ab73-4ef5-9d15-a15e3431a931'
OTHER_GMAIL_ID = '314f7a42-3f8f-4ef2-a7df-4353cde07b89'
OTHER_RECIPE_ID = '63bbf817-cefb-44c5-80a1-8f2051db4ec6'


class MailDestinations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def browser_root(self, name='google-chrome'):
        profiles = self.root / name
        for directory in ('Default', 'Profile 2', 'Guest Profile', 'Profile 3'):
            folder = profiles / directory
            folder.mkdir(parents=True)
            (folder / 'Preferences').write_text('{}')
        (profiles / 'Local State').write_text(json.dumps({'profile': {'info_cache': {
            'Default': {'name': 'Work', 'user_name': 'mail@example.invalid'},
            'Profile 2': {'name': 'Personal'},
            'Profile 3': {'name': 'Hidden', 'is_omitted': True},
        }}}))
        return profiles

    def test_profiles_list_names_and_ids_without_account_metadata(self):
        choices = d.browser_profiles(self.browser_root())
        self.assertEqual(choices, [
            {'id': 'Default', 'label': 'Work · Default'},
            {'id': 'Profile 2', 'label': 'Personal · Profile 2'},
        ])

    def test_chrome_and_chromium_launch_only_existing_profile_and_generic_url(self):
        installs = [
            ('chrome', ['/usr/bin/google-chrome'], self.browser_root(), 'Chrome'),
            ('chromium', ['/usr/bin/chromium'], self.browser_root('chromium'), 'Chromium'),
        ]
        with patch.object(d, 'browser_installations', return_value=installs), \
                patch.object(d.subprocess, 'Popen') as popen:
            popen.return_value.wait.return_value = 0
            for app, argv, _root, _label in installs:
                d.launch(app, 'Profile 2')
                self.assertEqual(popen.call_args.args[0], argv + ['--profile-directory=Profile 2', d.INBOX_URL])
                self.assertNotIn('shell', popen.call_args.kwargs)
            for invalid in ('Profile 3', 'Profile 55', '../Profile 2', '--user-data-dir=/tmp'):
                with self.assertRaises(d.DestinationError):
                    d.launch('chromium', invalid)
            self.assertEqual(popen.call_count, 2)

    def test_discovery_covers_every_requested_browser_and_preserves_profile_identity(self):
        with patch.object(d.Path, 'home', return_value=self.root), \
                patch.dict(os.environ, {'XDG_CONFIG_HOME': str(self.root / 'config'),
                                        'CHROME_CONFIG_HOME': '', 'CHROME_USER_DATA_DIR': ''}), \
                patch.object(d.shutil, 'which', side_effect=lambda name: None if name == 'flatpak' else '/usr/bin/' + name), \
                patch.object(d, 'ferdium_handler', return_value=None), \
                patch.object(d, 'local_ferdium_services', return_value=iter(())):
            firefox, zen = self.root / '.mozilla/firefox', self.root / '.zen'
            for root in (firefox, zen):
                (root / 'profiles/work').mkdir(parents=True)
                (root / 'profiles.ini').write_text(
                    '[Profile0]\nName=Work\nIsRelative=1\nPath=profiles/work\n'
                    '[Profile1]\nName=Unsafe\nIsRelative=1\nPath=../\n'
                    '[Profile2]\nName=Deleted\nIsRelative=1\nPath=profiles/old\n'
                )
            self.browser_root('config/BraveSoftware/Brave-Browser')
            self.browser_root('config/vivaldi')
            apps = {app['id']: app for app in d.discover()}
            self.assertEqual(set(apps), {'default', 'chrome', 'chromium', 'brave', 'vivaldi', 'firefox', 'zen', 'ferdium'})
            for name in ('brave', 'vivaldi'):
                self.assertIn('--profile-directory=Profile 2', d.browser_command(name, 'Profile 2'))
            for name, root in (('firefox', firefox), ('zen', zen)):
                profiles = apps[name]['profiles']
                self.assertEqual(len(profiles), 1)
                identifier = profiles[0]['id']
                self.assertEqual(profiles[0]['label'], 'Work · Profile0')
                self.assertNotIn(str(root), json.dumps(profiles))
                self.assertEqual(d.browser_command(name, identifier)[1:],
                                 ['--profile', str(root / 'profiles/work'), '--new-tab', d.INBOX_URL])
                with self.assertRaises(d.DestinationError):
                    d.browser_command(name, 'Work')

    def test_local_ferdium_detection_scopes_read_to_gmail_services(self):
        folder = self.root / 'Ferdium'
        folder.mkdir()
        path = folder / 'server.sqlite'
        db = sqlite3.connect(path)
        with db:
            db.execute('CREATE TABLE services(serviceId, name, recipeId, settings)')
            db.executemany('INSERT INTO services VALUES (?, ?, ?, ?)', [
                (GMAIL_ID, 'Inbox A', 'gmail', '{"token":"synthetic-private"}'),
                (OTHER_GMAIL_ID, 'Inbox B', 'gmail', '{}'),
                (OTHER_RECIPE_ID, 'Other app', 'slack', '{}'),
            ])
        db.close()
        before = path.read_bytes()
        with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(self.root), 'FERDIUM_APPDATA_DIR': str(folder)}), \
                patch.object(d.Path, 'home', return_value=self.root):
            self.assertEqual(list(d.local_ferdium_services()), [
                {'id': GMAIL_ID, 'label': 'Inbox A · 1d1d4ba7'},
                {'id': OTHER_GMAIL_ID, 'label': 'Inbox B · 314f7a42'},
            ])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(folder.iterdir()), [path])

    def test_export_filters_recipe_and_never_launches_a_link_from_the_file(self):
        path = self.root / 'with spaces.ferdium-data'
        path.write_text(json.dumps({'mail': 'private@example.invalid', 'services': [
            {'serviceId': GMAIL_ID, 'recipeId': 'gmail', 'name': 'Gmail', 'settings': {'url': 'https://example.invalid'}},
            {'serviceId': OTHER_RECIPE_ID, 'recipeId': 'slack'},
            {'serviceId': '../unexpected', 'recipeId': 'gmail'},
        ]}))
        self.assertEqual(d.import_ferdium_services(path.as_uri()), [{'id': GMAIL_ID, 'label': 'Gmail · 1d1d4ba7'}])
        for bad in ('https://example.invalid/export.ferdium-data', 'file://elsewhere/export.ferdium-data'):
            with self.assertRaisesRegex(d.DestinationError, 'invalid_export'):
                d.import_ferdium_services(bad)

    def test_discovers_live_ferdium_services_before_wal_checkpoint(self):
        config_root = self.root / '.var/app/org.ferdium.Ferdium/config'
        folder = config_root / 'ferdium'
        folder.mkdir(parents=True)
        path = folder / 'server.sqlite'
        writer = sqlite3.connect(path)
        self.addCleanup(writer.close)
        writer.execute('CREATE TABLE services(serviceId, name, recipeId, settings)')
        writer.execute('PRAGMA journal_mode=WAL')
        writer.execute('PRAGMA wal_autocheckpoint=0')
        with writer:
            writer.executemany('INSERT INTO services VALUES (?, ?, ?, ?)', [
                (GMAIL_ID, 'Inbox A', 'gmail', '{}'),
                (OTHER_GMAIL_ID, 'Inbox B', 'customwebsite', '{"customUrl":"https://mail.google.com/mail/"}'),
                (OTHER_RECIPE_ID, 'Not Gmail', 'customwebsite', '{"customUrl":"https://mail.google.com.example.invalid/"}'),
            ])
        before = path.read_bytes()
        with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(self.root / '.config'), 'FERDIUM_APPDATA_DIR': ''}), \
                patch.object(d.Path, 'home', return_value=self.root):
            self.assertEqual({p['id'] for p in d.local_ferdium_services()}, {GMAIL_ID, OTHER_GMAIL_ID})
        self.assertEqual(path.read_bytes(), before)

    def test_custom_gmail_export_with_serialized_settings(self):
        path = self.root / 'accounts.ferdium-data'
        path.write_text(json.dumps({'services': [
            {'id': GMAIL_ID, 'recipeId': 'customwebsite', 'name': 'Gmail',
             'settings': json.dumps({'customUrl': 'https://mail.google.com/mail/'})},
            {'id': OTHER_GMAIL_ID, 'recipeId': 'customwebsite', 'customUrl': 'https://mail.google.com@other.invalid/'},
        ]}))
        self.assertEqual([x['id'] for x in d.import_ferdium_services(path.as_uri())], [GMAIL_ID])

    def test_ferdium_routes_two_services_by_uuid_and_refuses_other_schemes(self):
        handler = Mock()
        with patch.object(d, 'ferdium_handler', return_value=handler), patch.object(d.subprocess, 'Popen') as popen:
            for target in (GMAIL_ID, OTHER_GMAIL_ID):
                d.launch('ferdium', target)
                handler.launch_uris.assert_called_with(['ferdium://service/' + target], None)
            with self.assertRaisesRegex(d.DestinationError, 'invalid_service'):
                d.launch('ferdium', GMAIL_ID + '/https://example.invalid')
            popen.assert_not_called()
        self.assertEqual(handler.launch_uris.call_count, 2)

    def test_default_launch_does_not_fall_back_when_saved_profile_is_missing(self):
        with patch.object(d, 'browser_installations', return_value=[]), patch.object(d.desktop, 'gio') as gio:
            gio.return_value = (Mock(), Mock())
            d.launch('default', '')
            gio.return_value[0].AppInfo.launch_default_for_uri.assert_called_once_with(d.INBOX_URL, None)
            with self.assertRaisesRegex(d.DestinationError, 'destination_missing'):
                d.launch('chrome', 'Default')
            self.assertEqual(gio.return_value[0].AppInfo.launch_default_for_uri.call_count, 1)


class Preferences(unittest.TestCase):
    def setUp(self):
        test_upgrade.UpgradeTests.setUp(self)

    def test_ferdium_launch_reports_request_without_claiming_service_opened(self):
        service = Service(h)
        client = FakeClient()
        service.clients = {client: True}
        account_id = h.load_config()['accounts'][0]['id']
        with patch.object(d, 'validate'), patch.object(d, 'launch') as launch:
            h.destination_action('set-destination', [account_id, 'ferdium', GMAIL_ID])
            for request_id, args in enumerate((
                ['open-inbox', account_id],
                ['test-destination', 'ferdium', GMAIL_ID],
            ), 1):
                service.request({'request_id': request_id, 'args': args}, client)
                self.assertEqual(client.messages[-1]['destination_status'], 'ferdium_requested')
                self.assertEqual(client.messages[-1]['request_id'], request_id)
                launch.assert_called_with('ferdium', GMAIL_ID)

    def test_routes_two_existing_accounts_and_keeps_original_authorization(self):
        first, second = [account['id'] for account in h.load_config()['accounts']]
        original = h.load_config()
        with patch.object(d, 'validate'), patch.object(d, 'launch') as launch, \
                patch.object(h, 'authorize_account', side_effect=AssertionError('No OAuth launch')):
            h.destination_action('set-destination', [first, 'chrome', 'Default'])
            h.destination_action('set-destination', [second, 'ferdium', GMAIL_ID])
            h.destination_action('open-inbox', [first])
            h.destination_action('open-inbox', [second])
            self.assertEqual([call.args for call in launch.call_args_list], [('chrome', 'Default'), ('ferdium', GMAIL_ID)])
            self.assertEqual(h.token_lookup(self.address)['refresh_token'], 'existing-refresh')
            h.destination_action('set-destination', [first, 'default', ''])
            self.assertNotIn('open_destination', h.find_account(h.load_config(), first))
        persisted = h.load_config()
        for account in persisted['accounts']:
            account.pop('open_destination', None)
        self.assertEqual(original, persisted)
        self.assertEqual(h.OAUTH_CLIENT_PATH.read_text(), self.oauth)
        self.assertEqual(self.secrets.clear_calls, [])

    def test_discovery_reply_is_private_to_the_querying_monitor(self):
        service = Service(h)
        first, second = FakeClient(), FakeClient()
        service.clients = {first: True, second: True}
        apps = [{'id': 'ferdium', 'label': 'Ferdium', 'profiles': [{'id': GMAIL_ID, 'label': 'Work'}]}]
        with patch.object(d, 'discover', return_value=apps):
            service.request({'request_id': 7, 'args': ['list-destinations']}, first)
        self.assertEqual(first.messages[-1]['destinations'], apps)
        self.assertFalse(any('destinations' in packet for packet in second.messages))
