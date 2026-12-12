import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import sign_windows as signing


class SigningTests(unittest.TestCase):
    def test_accepts_powershell_bom_and_preserves_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'metadata.json'
            data = {'Endpoint': 'https://eus.codesigning.azure.net/',
                    'CodeSigningAccountName': 'account', 'CertificateProfileName': 'profile'}
            path.write_text(json.dumps(data), encoding='utf-8-sig')
            with patch.dict(os.environ, {'CMT_SIGNING_METADATA': str(path)}):
                self.assertEqual(signing.load_metadata(), data)

    def test_missing_profile_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'metadata.json'
            path.write_text('{"Endpoint":"https://eus.codesigning.azure.net/","CodeSigningAccountName":"a"}')
            with patch.dict(os.environ, {'CMT_SIGNING_METADATA': str(path)}):
                with self.assertRaisesRegex(RuntimeError, 'CertificateProfileName'):
                    signing.load_metadata()

    def test_sdk_selection_uses_numeric_versions(self):
        old = Path('10.0.26100.0/x64/signtool.exe')
        new = Path('10.0.28000.0/x64/signtool.exe')
        self.assertGreater(signing.version_key(new), signing.version_key(old))

    def test_inno_quotes_spaces_and_escapes_literal_dollars(self):
        command = signing.inno_command('C:/Program Files/Python/python.exe', 'C:/Matt$/sign_windows.py')
        self.assertEqual(command, '/SCMTArtifactSigning=$qC:/Program Files/Python/python.exe$q $qC:/Matt$$/sign_windows.py$q $f')

    def test_signing_requires_timestamp_and_writes_no_bom(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'inno-uninstaller.e32'
            target.write_bytes(b'publisher executable')
            config = {'Endpoint': 'https://eus.codesigning.azure.net/',
                      'CodeSigningAccountName': 'account', 'CertificateProfileName': 'profile'}
            def check_call(*args):
                self.assertEqual(args[args.index('/tr') + 1], signing.TIMESTAMP)
                self.assertEqual(args[args.index('/td') + 1], 'SHA256')
                metadata = Path(args[args.index('/dmdf') + 1])
                self.assertFalse(metadata.read_bytes().startswith(b'\xef\xbb\xbf'))
                self.assertEqual(json.loads(metadata.read_text()), config)
                self.assertEqual(args[-1], target.resolve())
            with patch.object(signing, 'find_signtool', return_value=Path('signtool.exe')), \
                 patch.object(signing, 'find_dlib', return_value=Path('dlib.dll')), \
                 patch.object(signing, 'load_metadata', return_value=config), \
                 patch.object(signing, 'run', side_effect=check_call), \
                 patch.object(signing, 'verify') as verify:
                signing.sign(target)
                verify.assert_called_once_with(target.resolve(), Path('signtool.exe'))

    def test_signing_failure_does_not_proceed_to_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'application.exe'
            target.write_bytes(b'executable')
            with patch.object(signing, 'find_signtool', return_value=Path('signtool.exe')), \
                 patch.object(signing, 'find_dlib', return_value=Path('dlib.dll')), \
                 patch.object(signing, 'load_metadata', return_value={}), \
                 patch.object(signing, 'run', side_effect=subprocess.CalledProcessError(1, 'signtool')), \
                 patch.object(signing, 'verify') as verify:
                with self.assertRaises(subprocess.CalledProcessError):
                    signing.sign(target)
                verify.assert_not_called()

    def test_verification_enforces_timestamp_and_llc_publisher(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'application.exe'
            target.write_bytes(b'executable')
            with patch.object(signing.shutil, 'which', return_value='powershell.exe'), \
                 patch.object(signing, 'run') as run:
                signing.verify(target, 'signtool.exe')
                command = run.call_args.args[-1]
                self.assertIn("$s.Status -ne 'Valid'", command)
                self.assertIn('$null -eq $s.TimeStamperCertificate', command)
                self.assertEqual(run.call_args.kwargs['env']['CMT_VERIFY_PUBLISHER'], 'Cyber Matt Technologies LLC')

    def test_verification_failure_propagates_to_build(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'application.exe'
            target.write_bytes(b'executable')
            with patch.object(signing, 'run', side_effect=subprocess.CalledProcessError(1, 'verify')):
                with self.assertRaises(subprocess.CalledProcessError):
                    signing.verify(target, 'signtool.exe')
