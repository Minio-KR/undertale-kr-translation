import argparse
import sys
import tempfile
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build as port


def fake_form(path, payload=b'test'):
    path.write_bytes(b'FORM' + struct.pack('<I', len(payload)) + payload)
    return path


class PatchSafetyTests(unittest.TestCase):
    def test_known_original_and_unknown_data(self):
        with tempfile.TemporaryDirectory() as folder:
            file = fake_form(Path(folder) / 'game.unx')
            with patch.dict(port.VERSIONS, {port.digest(file): 'Steam'}, clear=True):
                self.assertEqual(port.identify(file), 'Steam')
                fake_form(file, b'modified')
                with self.assertRaises(port.PatchError):
                    port.identify(file)

    def test_corrupt_form_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'game.unx'
            file.write_bytes(b'FORM\x01\x00\x00\x00')
            with self.assertRaises(port.PatchError):
                port.verify_form(file)

    def test_expected_missing_pages_and_real_failures(self):
        marks = '[LINUX-PORT] PREFLIGHT_OK\n[LINUX-PORT] METADATA_OK\n'
        port.validate_report(marks + 'Failed to import 0.png: not supplied', port.TEXTURE_IDS)
        with self.assertRaises(port.PatchError):
            port.validate_report(marks + 'Failed to import 2.png: corrupted', port.TEXTURE_IDS)
        with self.assertRaises(port.PatchError):
            port.validate_report('[LINUX-PORT] PREFLIGHT_OK', port.TEXTURE_IDS)

    def test_existing_output_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            original = fake_form(folder / 'game.unx')
            output = folder / 'game.ko.unx'
            output.write_bytes(b'do not overwrite')
            args = argparse.Namespace(game=original, output=output)
            with patch.dict(port.VERSIONS, {port.digest(original): 'Steam'}, clear=True):
                with self.assertRaises(port.PatchError):
                    port.run_patch(args)
            self.assertEqual(output.read_bytes(), b'do not overwrite')


if __name__ == '__main__':
    unittest.main()
