"""Isolated regression fixtures; no installed software or user profile is changed."""
import configparser
import copy
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import browser_inventory as browser
import common_inventory as common
import inventory_core as core
import native_inventory as native


def snapshot(data=None):
    return {'format': 2, 'platform': {'system': 'TestOS', 'architecture': 'test'},
            'scope': 'test', 'sources': {'test': core.probe(lambda: data if data is not None else [{'id': 'demo'}])},
            'limitations': ['Fixture scope only']}


class CoreTests(unittest.TestCase):
    def test_failure_is_not_empty_success(self):
        for failure in (PermissionError('secret-path'), ValueError('secret-content'),
                        subprocess.TimeoutExpired('command', 1), configparser.MissingSectionHeaderError('secret', 1, 'token=secret'),
                        IndexError('malformed row')):
            def fail():
                raise failure
            result = core.probe(fail)
            self.assertEqual(result['status'], 'failed')
            self.assertNotIn('secret', core.canonical(result))

    def test_empty_success_distinct_from_absent(self):
        self.assertEqual(core.probe(lambda: [])['status'], 'ok')
        self.assertEqual(core.probe(lambda: [], available=False)['status'], 'absent')

    def test_default_counts_do_not_mask_data_loss(self):
        old = snapshot({'items': [{'id': 'one'}, {'id': 'two'}], 'excluded_defaults': [str(i) for i in range(100)]})
        new = snapshot({'items': [], 'excluded_defaults': [str(i) for i in range(100)]})
        self.assertEqual(old['sources']['test']['count'], 2)
        self.assertTrue(core.regressions(old, new))

    def test_unknown_and_user_override(self):
        baseline = {'defaults': {'test': ['stock', 'reinstalled']}, 'user': {'test': ['reinstalled']}}
        data = core.classify('test', [{'id': x} for x in ('stock', 'reinstalled', 'unknown')], baseline)
        self.assertEqual(data['excluded_defaults'], ['stock'])
        self.assertEqual([x['classification'] for x in data['items']], ['user', 'unknown'])

    def test_wrong_baseline_os_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'baseline.json'
            path.write_text(json.dumps({'format': 1, 'system': 'Windows', 'evidence': 'installer manifest', 'defaults': {}, 'user': {}}))
            with self.assertRaises(ValueError):
                core.load_baseline(path, 'Linux')

    def test_count_and_duplicate_validation(self):
        for data in ([{'id': ''}], [{'id': 'x'}, {'id': 'x'}]):
            with self.assertRaises(ValueError):
                core.validate(snapshot(data))
        value = snapshot()
        value['sources']['test']['count'] = 999
        with self.assertRaises(ValueError):
            core.validate(value)

    def test_secret_and_url_rejection(self):
        for data in ([{'id': 'x', 'token': 'private'}], [{'id': 'https://private.example/path'}],
                     [{'id': 'x', 'location': str(Path.home() / 'private')}], [{'id': 'x\nline'}]):
            with self.assertRaises(ValueError):
                core.validate(snapshot(data))

    def test_readme_date_checksum_and_manual_text(self):
        value = snapshot()
        encoded = core.canonical(value)
        now = datetime(2026, 12, 9, 23, 59, tzinfo=timezone.utc)
        text = core.render_readme('Custom restore notes\n', value, encoded, 'inventory.json', now)
        core.verify_readme(text, encoded)
        self.assertIn('2026-12-09', text)
        self.assertIn('Custom restore notes', text)
        changed = core.render_readme(text, value, encoded, 'inventory.json', now)
        self.assertEqual(text, changed)
        with self.assertRaises(ValueError):
            core.verify_readme(text, encoded + ' ')

    def test_failed_run_preserves_both_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'inventory.json'
            core.publish(path, snapshot())
            original = (path.read_bytes(), path.with_name('README.md').read_bytes())
            broken = snapshot()
            broken['sources']['test'] = core.probe(lambda: 1 / 0, available=False)
            broken['sources']['test']['status'] = 'failed'
            with self.assertRaises(ValueError):
                core.publish(path, broken, allow_partial=True)
            self.assertEqual(original, (path.read_bytes(), path.with_name('README.md').read_bytes()))

    def test_partial_only_new_path_and_marked_incomplete(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'inventory.json'
            value = snapshot()
            value['sources']['test']['status'] = 'failed'
            value['sources']['test']['data'] = []
            value['sources']['test']['count'] = 0
            core.publish(path, value, allow_partial=True)
            self.assertIn('**incomplete**', path.with_name('README.md').read_text())

    def test_new_filename_cannot_corrupt_existing_directory_report(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'inventory.json'
            core.publish(path, snapshot())
            before = path.with_name('README.md').read_bytes()
            broken = snapshot()
            broken['sources']['test'].update(status='failed', data=[], count=0)
            with self.assertRaises(ValueError):
                core.publish(path.with_name('diagnostics.json'), broken, allow_partial=True)
            with self.assertRaises(ValueError):
                core.publish(path.with_name('different.json'), snapshot())
            self.assertEqual(before, path.with_name('README.md').read_bytes())
            core.verify_readme(before.decode(), path.read_text())

    def test_writer_rolls_back_on_second_file_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'inventory.json'
            core.publish(path, snapshot())
            before = (path.read_bytes(), path.with_name('README.md').read_bytes())
            real = core.write_atomic
            calls = 0
            def fail_once(target, content):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError('simulated disk failure')
                real(target, content)
            with patch.object(core, 'write_atomic', side_effect=fail_once):
                with self.assertRaises(OSError):
                    core.publish(path, snapshot([{'id': 'demo2'}]))
            self.assertEqual(before, (path.read_bytes(), path.with_name('README.md').read_bytes()))
            self.assertFalse(path.with_name('.inventory.lock').exists())

    def test_lock_and_migration_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'inventory.json'
            lock = path.with_name('.inventory.lock')
            lock.touch()
            with self.assertRaises(FileExistsError):
                core.publish(path, snapshot())
            self.assertTrue(lock.exists())
            lock.unlink()
            path.write_text('{"format": 1}')
            with self.assertRaises(ValueError):
                core.publish(path, snapshot())
            core.publish(path, snapshot(), accept_removals=True)

    def test_strict_glob_permission_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(Path, 'iterdir', side_effect=PermissionError('private')):
                result = core.probe(lambda: list(core.strict_glob(Path(folder), '*')))
            self.assertEqual(result['status'], 'failed')

    def test_explicit_walk_exclusion_is_not_entered(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            blocked = root / 'blocked'
            blocked.mkdir()
            with patch.object(core, 'EXCLUDED_ROOTS', [blocked.resolve()]):
                self.assertEqual(list(core.checked_walk(blocked)), [])
                self.assertEqual(list(core.checked_walk(root))[0][1], [])


class BrowserTests(unittest.TestCase):
    def test_allowlist_excludes_arbitrary_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'Preferences').write_text(json.dumps({'autofill': {'profile_enabled': False},
                'account_info': [{'email': 'private@example.test'}], 'homepage': 'https://private.example'}))
            data = browser.chromium_profile(root)
            self.assertEqual(data['preferences'], {'autofill.profile_enabled': False})
            self.assertNotIn('private', json.dumps(data))

    def test_wrong_json_shape_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'Preferences').write_text('[]')
            self.assertEqual(core.probe(lambda: browser.chromium_profile(root))['status'], 'failed')

    def test_json_mid_read_disappearance_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.json'
            path.write_text('{}')
            with patch.object(Path, 'read_text', side_effect=FileNotFoundError()):
                self.assertEqual(core.probe(lambda: browser.read_json(path))['status'], 'failed')

    def test_secure_only_profile_is_discovered(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            profile = home / '.config/google-chrome/Default'
            profile.mkdir(parents=True)
            (profile / 'Secure Preferences').write_text(json.dumps({'extensions': {'settings': {'a' * 32:
                {'location': 1, 'state': 1, 'manifest': {'name': 'Demo', 'version': '1'}}}}}))
            data = browser.browser_inventory(home, home / '.config', [], home / 'no-omarchy', system='Linux')
            self.assertEqual(data[0]['extensions'][0]['id'], 'a' * 32)

    def test_default_policy_vs_custom_policy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            settings = {letter * 32: {'location': 7, 'state': 1, 'manifest': {'name': 'demo'}} for letter in 'ab'}
            (root / 'Preferences').write_text(json.dumps({'extensions': {'settings': settings}}))
            self.assertEqual([x['id'] for x in browser.chromium_profile(root, {'a' * 32})['extensions']], ['b' * 32])

    def test_gecko_prefs_never_executed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'prefs.js').write_text('user_pref("browser.newtabpage.enabled", false);\nuser_pref("browser.startup.homepage", "https://private.example");\n')
            data = browser.gecko_profile(root)
            self.assertEqual(data['preferences'], {'browser.newtabpage.enabled': False})
            self.assertNotIn('private', json.dumps(data))

    def test_bad_profiles_ini_sanitized(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'profiles.ini').write_text('private-secret-invalid-header')
            result = core.probe(lambda: browser.gecko_profiles(root))
            self.assertEqual(result['status'], 'failed')
            self.assertNotIn('private-secret', core.canonical(result))

    def test_mac_and_windows_default_roots(self):
        for system, relative in [('Darwin', 'Library/Application Support/Google/Chrome/Default'),
                                 ('Windows', 'AppData/Local/Google/Chrome/User Data/Default')]:
            with self.subTest(system=system), tempfile.TemporaryDirectory() as folder:
                home = Path(folder)
                root = home / relative
                root.mkdir(parents=True)
                (root / 'Preferences').write_text('{"autofill":{"profile_enabled":false}}')
                with patch.dict(os.environ, {'LOCALAPPDATA': str(home / 'AppData/Local'), 'APPDATA': str(home / 'AppData/Roaming')}):
                    data = browser.browser_inventory(home, home / '.config', [], system=system)
                self.assertEqual(len(data), 1)


class NativeTests(unittest.TestCase):
    def test_brew_keeps_requested_dependency(self):
        response = {'formulae': [{'name': 'dependency', 'installed': [{'version': '2', 'installed_on_request': True}]},
                                {'name': 'automatic', 'installed': [{'version': '1', 'installed_on_request': False}]}],
                    'casks': [{'token': 'desktop', 'installed': '3'}]}
        with patch.object(native, 'json_query', return_value=response):
            self.assertEqual([x['id'] for x in native.homebrew()], ['dependency', 'desktop'])

    def test_mac_missing_optional_root_and_duplicate_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ('Demo.app', 'Demo copy.app'):
                info = root / name / 'Contents/Info.plist'
                info.parent.mkdir(parents=True)
                info.write_bytes(plistlib.dumps({'CFBundleIdentifier': 'test.demo', 'CFBundleName': 'Demo', 'CFBundleVersion': '1'}))
            data = native.mac_applications([root, root / 'missing'])
            self.assertEqual(len(data), 2)
            core.validate(snapshot(data))

    def test_apt_filters_removed_and_automatic(self):
        def query(*args, **kwargs):
            return 'chosen\nremoved\n' if args[0] == 'apt-mark' else 'chosen\t1\tinstalled\nremoved\t2\tconfig-files\nautomatic\t3\tinstalled\n'
        with patch.object(native, 'query', side_effect=query), patch.object(native.shutil, 'which', return_value='/bin/tool'):
            self.assertEqual(native.apt_packages(), [{'id': 'chosen', 'version': '1'}])

    def test_unexpected_package_columns_fail(self):
        with self.assertRaises(ValueError):
            native.tabular('name version unexpected', ('id', 'version'))

    def test_chocolatey_v1_v2_commands(self):
        for version, local in [('1.4.0', True), ('2.3.0', False)]:
            calls = []
            def query(*args):
                calls.append(args)
                return version if '--version' in args else 'demo|1.2\n'
            with patch.object(native, 'query', side_effect=query):
                self.assertEqual(native.chocolatey(), [{'id': 'demo', 'version': '1.2'}])
            self.assertEqual('--local-only' in calls[-1], local)

    def test_scoop_reads_only_safe_manifest_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'apps/demo/current/manifest.json'
            path.parent.mkdir(parents=True)
            path.write_text('{"version":"1","url":"https://private.example","installer":{"script":"must not execute"}}')
            data = native.scoop([('user', root)])
            self.assertEqual(data[0]['id'], 'demo')
            self.assertNotIn('private', json.dumps(data))

    def test_windows_registry_scopes_views_and_system_filter(self):
        rows = {'demo': {'DisplayName': 'Demo', 'DisplayVersion': '2', 'UninstallString': 'private-command'},
                'builtin': {'DisplayName': 'Builtin', 'SystemComponent': 1},
                'update': {'DisplayName': 'Update', 'ReleaseType': 'Security Update'}}
        class Key:
            def __init__(self, name): self.name = name
            def __enter__(self): return self
            def __exit__(self, *args): pass
        calls = []
        def open_key(root, name, *args):
            if isinstance(root, str):
                calls.append((root, args[-1]))
                return Key('root')
            return Key(name)
        def value(key, name):
            if name not in rows[key.name]: raise FileNotFoundError()
            return rows[key.name][name], 1
        api = types.SimpleNamespace(HKEY_CURRENT_USER='HKCU', HKEY_LOCAL_MACHINE='HKLM',
            KEY_WOW64_64KEY=64, KEY_WOW64_32KEY=32, KEY_READ=1, OpenKey=open_key,
            QueryInfoKey=lambda key: (len(rows), 0, 0), EnumKey=lambda key, i: list(rows)[i], QueryValueEx=value)
        with patch.dict(sys.modules, {'winreg': api}):
            data = native.windows_registry()
        self.assertEqual(len(data), 4)
        self.assertEqual({x['scope'] for x in data}, {'user', 'system'})
        self.assertEqual({x['view'] for x in data}, {'32', '64'})
        self.assertNotIn('private', json.dumps(data))
        self.assertTrue(all(x['id'] == 'demo' for x in data))

    def test_appx_explicit_safe_fields(self):
        with patch.object(native, 'powershell', return_value=[{'PackageFamilyName': 'Demo_pub', 'Name': 'Demo', 'Version': '1', 'NonRemovable': True, 'UserSid': 'secret'}]):
            data = native.windows_appx()
            self.assertEqual(data[0]['id'], 'Demo_pub')
            self.assertTrue(data[0]['non_removable'])
            self.assertNotIn('secret', json.dumps(data))

    def test_pnpm_uses_global_cli_not_active_project(self):
        with patch.object(common.shutil, 'which', return_value='pnpm'), patch.object(common, 'json_query',
                return_value=[{'path': 'private-path', 'dependencies': {'demo': {'version': '1'}}}]) as query:
            self.assertEqual(common.pnpm_globals(), [{'id': 'demo', 'version': '1'}])
            self.assertIn('--global', query.call_args.args)

    def test_zed_macos_extension_root(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            extension = home / 'Library/Application Support/Zed/extensions/installed/demo/extension.toml'
            extension.parent.mkdir(parents=True)
            extension.write_text('id = "demo"')
            with patch.object(common, 'HOME', home), patch.object(common, 'CONFIG', home / '.config'), patch.object(common, 'DATA', home / '.local/share'), patch.object(common.platform, 'system', return_value='Darwin'):
                self.assertEqual(common.editor_extensions()['Zed'], ['demo'])

    def test_runtime_only_dotnet_is_valid_empty_registry(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'DOTNET_CLI_HOME': folder}), patch.object(native, 'query', return_value=''):
            self.assertEqual(native.dotnet_tools(), [])

    def test_appimage_magic(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fake.AppImage'
            path.write_bytes(b'not an appimage')
            self.assertFalse(common.is_appimage(path))
            path.write_bytes(b'\x7fELF' + b'\0' * 4 + b'AI\x02')
            self.assertTrue(common.is_appimage(path))


if __name__ == '__main__':
    unittest.main()
