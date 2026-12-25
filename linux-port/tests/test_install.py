import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import install


def form(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'FORM' + struct.pack('<I', len(data)) + data)
    return path


class SteamDiscoveryTests(unittest.TestCase):
    def test_default_and_custom_library_deduplication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Steam'
            custom = Path(directory) / 'Games With Spaces'
            default_game = form(root / 'steamapps/common/Undertale/assets/game.unx', b'original')
            custom_game = form(custom / 'steamapps/common/UNDERTALE custom/assets/game.unx', b'other')
            (root / 'steamapps/libraryfolders.vdf').write_text(
                f'"libraryfolders" {{ "0" {{ "path" "{root}" }} "1" {{ "path" "{custom}" }} }}')
            (custom / 'steamapps/appmanifest_391540.acf').write_text(
                '"AppState" { "appid" "391540" "installdir" "UNDERTALE custom" }')
            alias = Path(directory) / 'steam-alias'
            alias.symlink_to(root, target_is_directory=True)
            self.assertEqual(install.discover_games([root, alias]), [default_game.resolve(), custom_game.resolve()])

    def test_legacy_vdf_and_malformed_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Steam'
            custom = Path(directory) / 'Games'
            root.joinpath('steamapps').mkdir(parents=True)
            root.joinpath('steamapps/libraryfolders.vdf').write_text(f'"LibraryFolders" {{ "1" "{custom}" }}')
            expected = form(custom / 'steamapps/common/Undertale/assets/game.unx', b'x')
            self.assertEqual(install.discover_games([root]), [expected.resolve()])
            root.joinpath('steamapps/libraryfolders.vdf').write_text('"LibraryFolders" {')
            self.assertEqual(install.discover_games([root]), [])

    def test_normalize_install_directory_and_reject_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'Undertale'
            game = form(root / 'assets/game.unx', b'x')
            self.assertEqual(install.normalize_game(root), game.resolve())
            self.assertEqual(install.normalize_game(root / 'assets'), game.resolve())
            self.assertEqual(install.normalize_game(game), game.resolve())
            windows = root / 'data.win'
            windows.write_bytes(b'Windows')
            with self.assertRaises(install.InstallError):
                install.normalize_game(windows)

    def test_no_auto_selection_of_multiple_installations(self):
        args = argparse.Namespace(game=None, restore=False, yes=True)
        with patch.object(install, 'discover_games', return_value=[Path('/a/game.unx'), Path('/b/game.unx')]):
            with self.assertRaises(install.InstallError):
                install.select_game(args)


class InstallationTests(unittest.TestCase):
    def test_each_build_attempt_preserves_a_complete_log(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / 'game.unx'
            log = root / 'temporary.patch.log'
            log.write_text('first error')
            original = install.preserve_build_log(log, game)
            log.write_text('second error including details')
            second = install.preserve_build_log(log, game)
            self.assertEqual(original.name, 'game.unx.underpatcher-v4.log')
            self.assertEqual(second.name, 'game.unx.underpatcher-v4.1.log')
            self.assertEqual(original.read_text(), 'first error')
            self.assertEqual(second.read_text(), 'second error including details')


    def test_publish_backup_then_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = form(root / 'game.unx', b'original')
            original = game.read_bytes()
            original_md5 = build.digest(game)
            stage = form(root / 'staging/ko.unx', b'patched')
            patched_bytes = stage.read_bytes()
            with patch.dict(build.VERSIONS, {original_md5: 'Steam'}, clear=True):
                install.publish(game, stage, original_md5)
                self.assertEqual(game.read_bytes(), patched_bytes)
                self.assertEqual(install.backup_path(game).read_bytes(), original)
                install.restore_game(game, argparse.Namespace(yes=True))
                self.assertEqual(game.read_bytes(), original)
                self.assertEqual(install.backup_path(game).read_bytes(), original)

    def test_conflicting_backup_stops_installation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = form(root / 'game.unx', b'original')
            original = game.read_bytes()
            stage = form(root / 'staging/ko.unx', b'patched')
            backup = install.backup_path(game)
            backup.write_bytes(b'unknown backup')
            with self.assertRaises(install.InstallError):
                install.publish(game, stage, build.digest(game))
            self.assertEqual(game.read_bytes(), original)
            self.assertEqual(backup.read_bytes(), b'unknown backup')

    def test_delta_metadata_detects_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = form(root / 'game.unx', b'original')
            delta = root / 'test.xdelta'
            delta.write_bytes(b'fake patch for hash test')
            metadata = {'format': 1, 'translation': 'v4', 'source_md5': build.digest(source),
                        'delta_sha256': build.digest(delta, 'sha256'), 'output_sha256': '0' * 64}
            Path(str(delta) + '.json').write_text(json.dumps(metadata))
            with patch.dict(build.VERSIONS, {metadata['source_md5']: 'Steam'}, clear=True):
                self.assertEqual(install.read_delta_metadata(delta), metadata)
                delta.write_bytes(b'corrupt patch')
                with self.assertRaises(install.InstallError):
                    install.read_delta_metadata(delta)

    @unittest.skipUnless(shutil.which('xdelta3'), 'xdelta3 not installed')
    def test_real_xdelta_full_install_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = form(root / 'game.unx', b'original')
            original = game.read_bytes()
            modified = form(root / 'patched.unx', b'patched')
            delta = root / 'linux-steam-v4.xdelta'
            with patch.dict(build.VERSIONS, {build.digest(game): 'Steam'}, clear=True):
                install.export_delta(game, modified, delta)
                args = argparse.Namespace(restore=False, yes=True, build_from_source=False, delta=delta)
                install.install(game, args)
                self.assertEqual(game.read_bytes(), modified.read_bytes())
                install.install(game, args)  # repeat install is a no-op
                install.restore_game(game, argparse.Namespace(yes=True))
                self.assertEqual(game.read_bytes(), original)

    def test_failed_decode_preserves_game_and_does_not_create_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = form(root / 'game.unx', b'original')
            original = game.read_bytes()
            delta = root / 'test.xdelta'
            delta.write_bytes(b'fake patch')
            md5 = build.digest(game)
            metadata = {'format': 1, 'translation': 'v4', 'source_md5': md5,
                        'delta_sha256': build.digest(delta, 'sha256'), 'output_sha256': '0' * 64}
            Path(str(delta) + '.json').write_text(json.dumps(metadata))
            args = argparse.Namespace(restore=False, yes=True, build_from_source=False, delta=delta)
            with patch.dict(build.VERSIONS, {md5: 'Steam'}, clear=True), \
                 patch.object(install, 'run_xdelta', side_effect=install.InstallError('bad delta')):
                with self.assertRaises(install.InstallError):
                    install.install(game, args)
            self.assertEqual(game.read_bytes(), original)
            self.assertFalse(install.backup_path(game).exists())


if __name__ == '__main__':
    unittest.main()
