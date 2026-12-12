"""Publisher-only Authenticode signing. No credentials or keys are stored here."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

PUBLISHER = 'Cyber Matt Technologies LLC'
TIMESTAMP = 'http://timestamp.acs.microsoft.com'


def require_file(path, description):
    path = Path(path)
    if not path.is_file():
        raise RuntimeError(f'{description} not found: {path}')
    return path.resolve()


def version_key(path):
    return tuple(int(n) for n in re.findall(r'\d+', path.parent.parent.name))


def find_signtool():
    override = os.environ.get('CMT_SIGNTOOL')
    if override:
        return require_file(override, 'CMT_SIGNTOOL')
    candidates = []
    for key in ('ProgramFiles(x86)', 'ProgramFiles'):
        base = os.environ.get(key)
        if base:
            candidates.extend((Path(base) / 'Windows Kits/10/bin').glob('*/x64/signtool.exe'))
    candidates = [p for p in candidates if version_key(p) >= (10, 0, 22621, 755)]
    if not candidates:
        raise RuntimeError('No supported x64 SignTool found. Install Microsoft.Azure.ArtifactSigningClientTools or set CMT_SIGNTOOL.')
    return max(candidates, key=version_key).resolve()


def find_dlib():
    override = os.environ.get('CMT_SIGNING_DLIB')
    if override:
        return require_file(override, 'CMT_SIGNING_DLIB')
    for key in ('LOCALAPPDATA', 'ProgramFiles', 'ProgramFiles(x86)'):
        base = os.environ.get(key)
        if base:
            candidate = Path(base) / 'Microsoft/MicrosoftArtifactSigningClientTools/Azure.CodeSigning.Dlib.dll'
            if candidate.is_file():
                return candidate.resolve()
    raise RuntimeError('Artifact Signing Dlib not found. Set CMT_SIGNING_DLIB to the installed x64 Azure.CodeSigning.Dlib.dll.')


def load_metadata():
    path = Path(os.environ.get('CMT_SIGNING_METADATA', str(Path.home() / 'CMT-Signing/metadata.json')))
    require_file(path, 'Signing configuration')
    # Windows PowerShell 5.1 writes a BOM with -Encoding UTF8. Accept it on
    # input; the Dlib receives a separate, BOM-free temporary copy.
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    for key in ('Endpoint', 'CodeSigningAccountName', 'CertificateProfileName'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise RuntimeError(f'Signing configuration is missing {key}')
    if not data['Endpoint'].startswith('https://'):
        raise RuntimeError('The signing endpoint must use HTTPS.')
    return data


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def verify(path, signtool=None):
    path = require_file(path, 'File to verify')
    run(signtool or find_signtool(), 'verify', '/pa', '/all', '/v', '/tw', path)
    # SignTool can return success with a warning for an absent timestamp.
    # Require both a trusted signature and a timestamp, plus our publisher.
    powershell = shutil.which('powershell.exe')
    if not powershell:
        raise RuntimeError('Windows PowerShell is required for timestamp/publisher verification.')
    env = os.environ.copy()
    env['CMT_VERIFY_FILE'] = str(path)
    env['CMT_VERIFY_PUBLISHER'] = PUBLISHER
    command = r"""$ErrorActionPreference = 'Stop'
$s = Get-AuthenticodeSignature -LiteralPath $env:CMT_VERIFY_FILE
if ($s.Status -ne 'Valid') { throw ('Invalid signature: ' + $s.StatusMessage) }
if ($null -eq $s.TimeStamperCertificate) { throw 'A trusted timestamp is required.' }
$name = $s.SignerCertificate.GetNameInfo([System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false)
if ($name -ne $env:CMT_VERIFY_PUBLISHER) { throw ('Unexpected signing publisher: ' + $name) }
Write-Host ('Verified publisher and timestamp: ' + $name)
"""
    run(powershell, '-NoProfile', '-NonInteractive', '-Command', command, env=env)


def sign(path):
    path = require_file(path, 'File to sign')
    # Inno's temporary uninstaller/self-copy may use an extension other than
    # .exe (for example .e32). Let SignTool validate the actual file format.
    signtool, dlib, config = find_signtool(), find_dlib(), load_metadata()
    with tempfile.TemporaryDirectory(prefix='cmt-sign-') as folder:
        metadata_path = Path(folder) / 'metadata.json'
        metadata_path.write_text(json.dumps(config), encoding='utf-8')
        run(signtool, 'sign', '/v', '/fd', 'SHA256', '/tr', TIMESTAMP,
            '/td', 'SHA256', '/dlib', dlib, '/dmdf', metadata_path, path)
    verify(path, signtool)


def preflight():
    if sys.platform != 'win32':
        raise RuntimeError('Signing requires Windows.')
    print('SignTool:', find_signtool())
    print('Signing Dlib:', find_dlib())
    config = load_metadata()
    print('Signing account:', config['CodeSigningAccountName'])
    print('Certificate profile:', config['CertificateProfileName'])
    az = shutil.which('az.cmd') or shutil.which('az')
    if not az:
        raise RuntimeError('Install Microsoft.AzureCLI and run az login first.')
    # az.cmd is a Windows batch file. Only this fixed, non-user command is
    # routed through cmd.exe; file names and signing inputs never are.
    account = subprocess.check_output([az, 'account', 'show', '--output', 'json'], text=True)
    if json.loads(account).get('state') != 'Enabled':
        raise RuntimeError('The current Azure subscription is not Enabled. Run az login.')
    if not shutil.which('powershell.exe'):
        raise RuntimeError('Windows PowerShell was not found.')
    print('Signing preflight passed. No signature was requested.')


def inno_command(python, helper):
    # Inno expands dollar sequences itself. Escape literal dollar signs in
    # directory names before adding its $q and $f placeholders.
    def quoted(value):
        return '$q' + str(value).replace('$', '$$') + '$q'
    return '/SCMTArtifactSigning=' + quoted(python) + ' ' + quoted(helper) + ' $f'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.check:
        preflight()
    elif args.file:
        if args.verify:
            verify(args.file)
        else:
            sign(args.file)
    else:
        parser.error('Provide a file or use --check.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('SIGNING FAILED:', exc, file=sys.stderr)
        sys.exit(1)
