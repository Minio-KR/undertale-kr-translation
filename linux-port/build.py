#!/usr/bin/env python3
"""Apply locally supplied Minio v4 resources to a known Linux UNDERTALE 1.08 data file."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

VERSIONS = {
    'e996649a751e5dc5182b8416168042b5': 'Steam',
    'a6036317aa1d668bdd9ec3669e6c266c': 'Humble',
}
IMPORTERS = (
    'ImportAllEmbeddedTextures.csx', 'ImportFonts.csx',
    'ImportGML.csx', 'ImportSingleSound.csx',
)
TEXTURE_IDS = {2, 7, 10, 11, 13, 17, 18, 22, 23, 24}
ROOT = Path(__file__).resolve().parent


class PatchError(Exception):
    pass


def digest(path, algorithm='md5'):
    h = hashlib.new(algorithm)
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_form(path):
    with path.open('rb') as f:
        header = f.read(8)
    if len(header) != 8 or header[:4] != b'FORM':
        raise PatchError(f'Not a GameMaker FORM data file: {path}')
    if struct.unpack('<I', header[4:])[0] != path.stat().st_size - 8:
        raise PatchError(f'Invalid FORM length: {path}')


def identify(path):
    verify_form(path)
    md5 = digest(path)
    if md5 not in VERSIONS:
        raise PatchError(f'Unsupported or modified game.unx (MD5 {md5}). '
                         'Restore the original Linux 1.08 file first.')
    return VERSIONS[md5]


def required_file(path):
    if not path.is_file() or path.stat().st_size == 0:
        raise PatchError(f'Missing or empty file: {path}')
    return path.resolve()


def verify_source_manifest(source, folders):
    manifest = json.loads((ROOT / "v4_manifest.json").read_text(encoding="utf-8"))
    for folder in folders:
        for entry in manifest[folder]:
            path = required_file(source / folder / entry["name"])
            contents = path.read_bytes()
            h = hashlib.sha1(f"blob {len(contents)}\0".encode("ascii") + contents).hexdigest()
            if len(contents) != entry["size"] or h != entry["sha"]:
                raise PatchError(f"Resource differs from upstream v4: {path}")


def inputs(source, variant, importer_dir):
    textures = source / ('EmbeddedTextures' if variant == 'Steam' else 'EmbeddedTextures_DRMFREE')
    fonts = source / 'fonts'
    codes = source / 'codes'
    sound = required_file(source / 'sound' / 'snd_wonderfulidea.wav')
    for folder in (textures, fonts, codes):
        if not folder.is_dir():
            raise PatchError(f'Missing resource directory: {folder}')
    ids = {int(p.stem) for p in textures.glob('*.png') if p.stem.isdecimal()}
    if ids != TEXTURE_IDS:
        raise PatchError(f'Unexpected v4 texture set: {sorted(ids)}')
    for i in ids:
        required_file(textures / f'{i}.png')
    pngs = list(fonts.glob('*.png'))
    if len(pngs) != 9 or len(list(codes.glob('*.gml'))) != 22:
        raise PatchError('Unexpected v4 font or GML resource count.')
    for png in pngs:
        required_file(png)
        required_file(fonts / f'glyphs_{png.stem}.csv')
    for gml in codes.glob('*.gml'):
        required_file(gml)
    verify_source_manifest(source, [textures.name, 'fonts', 'codes', 'sound'])
    scripts = [required_file(importer_dir / name) for name in IMPORTERS]
    return (textures.resolve(), fonts.resolve(), codes.resolve(), sound), scripts


def create_work_scripts(directory, assets):
    # Inject only paths into the preflight script to inspect the local files.
    # Base64 avoids quoting issues in paths with non-ASCII or special characters.
    import base64
    def b64(path):
        return base64.b64encode(os.fsencode(str(path))).decode('ascii')
    template = (ROOT / 'preflight.csx').read_text(encoding='utf-8')
    preflight = directory / 'preflight.csx'
    preflight.write_text(template.replace('__TEXTURES_PATH_BASE64__', b64(assets[0]))
                        .replace('__CODES_PATH_BASE64__', b64(assets[2])), encoding='utf-8')
    return preflight


def validate_report(report, texture_ids):
    # Upstream texture importer reports missing non-patched pages as "Failed to import".
    # A failed import for one of the ten actual patch resources is fatal.
    for match in re.finditer(r'Failed to import\s+(\d+)\.png\s*:', report):
        if int(match.group(1)) in texture_ids:
            raise PatchError(f'Failed to import supplied texture {match.group(1)}.png')
    if 'script execution failed' in report.lower() or '----------------------ERROR!' in report:
        raise PatchError('UndertaleModCli reported an error.')
    for marker in ('[LINUX-PORT] PREFLIGHT_OK', '[LINUX-PORT] METADATA_OK'):
        if marker not in report:
            raise PatchError(f'Missing verification marker: {marker}')


def build_cli_command(cli, working, scripts, patched):
    # System.CommandLine requires a separate option token for each array item
    # unless AllowMultipleArgumentsPerToken is enabled. UMT 0.9.2.0 does not
    # enable it for --scripts, so repeat the option and preserve script order.
    command = [str(cli), 'load', str(working)]
    for script in scripts:
        command.extend(['--scripts', str(script)])
    command.extend(['--output', str(patched), '--verbose'])
    return command


def run_patch(args):
    source_file = required_file(args.game)
    variant = identify(source_file)
    source_md5 = digest(source_file)
    output = args.output.expanduser().resolve()
    if output.exists() or output == source_file:
        raise PatchError(f'Output already exists or is the input: {output}')
    if not output.parent.is_dir():
        raise PatchError(f'Output directory does not exist: {output.parent}')
    cli = required_file(args.cli)
    if not os.access(cli, os.X_OK):
        raise PatchError(f'CLI is not executable: {cli}. Use chmod +x.')
    assets, scripts = inputs(args.source.resolve(), variant, args.importers.resolve())
    log_path = Path(str(output) + '.patch.log')
    if log_path.exists():
        raise PatchError(f'Log already exists: {log_path}')
    print(f'Linux UNDERTALE 1.08 ({variant}), MD5 {source_md5}')
    with tempfile.TemporaryDirectory(prefix='.underpatcher-', dir=output.parent) as temp:
        temp = Path(temp)
        working = temp / 'game.unx'
        patched = temp / 'result.unx'
        shutil.copyfile(source_file, working)
        preflight = create_work_scripts(temp, assets)
        command = build_cli_command(cli, working, [preflight, *scripts, ROOT / 'metadata.csx'], patched)
        # The upstream prompts, in order: texture directory, fonts directory,
        # GML directory, link code? N, sound file, replace properties? N.
        # The final N is harmless if the optional sound question is not asked.
        answers = '\n'.join([str(assets[0]), str(assets[1]), str(assets[2]), 'n',
                             str(assets[3]), 'n']) + '\n'
        print('Applying v4 resources to a temporary copy. This may take several minutes.')
        try:
            result = subprocess.run(command, input=answers, text=True,
                                    encoding='utf-8', errors='replace',
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=args.timeout, check=False,
                                    start_new_session=True, cwd=temp)
        except subprocess.TimeoutExpired as exc:
            report = exc.stdout or b''
            if isinstance(report, bytes):
                report = report.decode('utf-8', errors='replace')
            with log_path.open('x', encoding='utf-8') as log:
                log.write(report + '\n[Wrapper] Timeout\n')
            raise PatchError(f'CLI timed out; see {log_path}') from exc
        with log_path.open('x', encoding='utf-8') as log:
            log.write(result.stdout)
        if result.returncode != 0:
            raise PatchError(f'CLI exited with {result.returncode}; see {log_path}')
        validate_report(result.stdout, TEXTURE_IDS)
        if not patched.is_file():
            raise PatchError(f'No patched output was produced; see {log_path}')
        verify_form(patched)
        if digest(patched) == source_md5:
            raise PatchError('Output is identical to original; no patch was applied.')
        # Re-open with the upstream tool to detect serialization errors before publishing.
        check = subprocess.run([str(cli), 'info', str(patched)], text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               encoding='utf-8', errors='replace', timeout=args.timeout,
                               check=False, start_new_session=True, cwd=temp)
        with log_path.open('a', encoding='utf-8') as log:
            log.write('\n[Wrapper] Output re-open check:\n' + check.stdout)
        if check.returncode != 0:
            raise PatchError(f'Patched data cannot be re-opened; see {log_path}')
        if digest(source_file) != source_md5:
            raise PatchError('The original changed during patching; refusing to publish.')
        # Same-filesystem atomic publication; never overwrite any existing path.
        os.link(patched, output)
    print(f'Created: {output}\nSHA-256: {digest(output, "sha256")}\nLog: {log_path}')
    print('Game runtime compatibility has NOT been verified. Test on a backed-up installation.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True, help='Original Linux assets/game.unx')
    parser.add_argument('--source', type=Path, required=True, help='Local Minio v4 source checkout')
    parser.add_argument('--cli', type=Path, required=True, help='UndertaleModCli 0.9.2.0 executable')
    parser.add_argument('--importers', type=Path, required=True, help='UMT 0.9.2.0 Scripts/Resource Importers directory')
    parser.add_argument('--output', type=Path, required=True, help='New file, e.g. game.ko.unx')
    parser.add_argument('--timeout', type=int, default=900, help='CLI timeout in seconds')
    args = parser.parse_args()
    try:
        if args.timeout <= 0:
            raise PatchError('Timeout must be positive.')
        run_patch(args)
    except (PatchError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'Error: {exc}\n')


if __name__ == '__main__':
    main()
