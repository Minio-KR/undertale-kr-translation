#!/usr/bin/env python3
"""Native Linux UNDERTALE 1.08 Korean patch installer; no Wine or Proton."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

import build

ROOT = Path(__file__).resolve().parent
APP_ID = '391540'
BACKUP_SUFFIX = '.underpatcher-v4.orig'
PATCH_NAME = 'linux-steam-v4.xdelta'


class InstallError(Exception):
    pass


def vdf_tokens(text):
    """Minimal Valve KeyValues tokenizer; supports quoted paths, escaped quotes/backslashes."""
    # Drop comments outside quotes, and let unquoted words through as tokens.
    pattern = re.compile(r'//[^\n]*|"((?:\\.|[^"\\])*)"|([{}])|([^\s{}"]+)|\s+')
    for m in pattern.finditer(text):
        if m.group(1) is not None:
            yield re.sub(r'\\([\\"])', r'\1', m.group(1)), False
        elif m.group(2):
            yield m.group(2), True
        elif m.group(3):
            yield m.group(3), False


def parse_vdf(text):
    tokens = iter(vdf_tokens(text))

    def parse_group(nested=False):
        result = {}
        for key, structural in tokens:
            if structural:
                if key == '}' and nested:
                    return result
                raise ValueError('Unexpected VDF brace')
            value, structural = next(tokens, (None, False))
            if value is None or (structural and value != '{'):
                raise ValueError('Invalid VDF value')
            result[key.lower()] = parse_group(True) if structural else value
        if nested:
            raise ValueError('Unclosed VDF group')
        return result

    return parse_group()


def read_vdf(path):
    try:
        return parse_vdf(path.read_text(encoding='utf-8-sig', errors='replace'))
    except (OSError, ValueError, RecursionError):
        return {}


def steam_roots(home=None):
    home = Path.home() if home is None else home
    return [home / p for p in (
        '.local/share/Steam', '.steam/steam', '.steam/root', '.steam/debian-installation',
        '.var/app/com.valvesoftware.Steam/data/Steam',
        'snap/steam/common/.local/share/Steam', 'snap/steam/common/.steam/steam',
    )]


def steam_libraries(roots):
    seen = set()
    for root in roots:
        candidates = [root]
        for vdf in (root / 'steamapps/libraryfolders.vdf', root / 'config/libraryfolders.vdf'):
            folders = read_vdf(vdf).get('libraryfolders', {})
            if not isinstance(folders, dict):
                continue
            for key, value in folders.items():
                if not key.isdecimal():
                    continue
                path = value.get('path') if isinstance(value, dict) else value
                if isinstance(path, str) and Path(path).is_absolute():
                    candidates.append(Path(path))
        for candidate in candidates:
            try:
                canonical = candidate.resolve()
            except (OSError, RuntimeError):
                continue
            if canonical.is_dir() and canonical not in seen:
                seen.add(canonical)
                yield canonical


def backup_path(game):
    return game.with_name(game.name + BACKUP_SUFFIX)


def normalize_game(path, allow_missing=False):
    value = str(path).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        value = value[1:-1]
    p = Path(value).expanduser()
    if p.is_dir():
        for child in (p / 'assets/game.unx', p / 'game.unx'):
            if child.is_file() or (allow_missing and backup_path(child).is_file()):
                p = child
                break
    if p.name != 'game.unx' or not (p.is_file() or (allow_missing and backup_path(p).is_file())):
        raise InstallError('Linux 네이티브 game.unx를 찾지 못했습니다. 설치 폴더, assets 폴더 또는 game.unx를 지정하세요. (data.win은 Windows판입니다.)')
    if p.is_symlink():
        raise InstallError('game.unx가 심볼릭 링크입니다. 실제 파일 경로를 입력하세요.')
    return p.absolute().parent.resolve() / p.name


def discover_games(roots=None, allow_missing=False):
    candidates = []
    for library in steam_libraries(steam_roots() if roots is None else roots):
        apps = library / 'steamapps'
        state = read_vdf(apps / f'appmanifest_{APP_ID}.acf').get('appstate', {})
        name = state.get('installdir') if isinstance(state, dict) else None
        if not isinstance(name, str) or Path(name).name != name or name in ('.', '..'):
            name = 'Undertale'
        for install_dir in dict.fromkeys((name, 'Undertale')):
            try:
                game = normalize_game(apps / 'common' / install_dir, allow_missing)
            except (InstallError, OSError, RuntimeError):
                continue
            if game not in candidates:
                candidates.append(game)
    return candidates


def select_game(args):
    if args.game:
        return normalize_game(args.game, args.restore)
    candidates = discover_games(allow_missing=args.restore)
    if args.yes:
        if len(candidates) == 1:
            return candidates[0]
        raise InstallError('자동 설치에는 검색 결과가 정확히 1개이거나 --game 경로가 필요합니다.')
    if not sys.stdin.isatty():
        raise InstallError('비대화형 환경에서는 --game과 --yes를 사용하세요.')
    if candidates:
        print('검색된 Linux Steam 설치 경로:')
        for n, game in enumerate(candidates, 1):
            print(f'  {n}. {game}')
        print('Enter: 추천 경로(1번), 숫자: 선택, 또는 직접 경로 입력. q: 종료')
    else:
        print('Steam 설치에서 game.unx를 찾지 못했습니다. Linux 설치 경로를 입력하세요. q: 종료')
    while True:
        answer = input('경로 선택: ').strip()
        if answer.lower() == 'q':
            raise InstallError('취소했습니다.')
        if not answer and candidates:
            return candidates[0]
        if answer.isdecimal() and 1 <= int(answer) <= len(candidates):
            return candidates[int(answer)-1]
        if answer:
            try:
                return normalize_game(answer, args.restore)
            except InstallError as exc:
                print(exc)


def require_confirm(action, game, yes):
    if yes:
        return
    if not sys.stdin.isatty():
        raise InstallError('비대화형 환경에서 변경하려면 --yes를 지정하세요.')
    if input(f'{action}: {game}\n언더테일을 종료한 상태에서 계속하시겠습니까? [y/N] ').strip().lower() not in ('y', 'yes'):
        raise InstallError('취소했습니다.')


def read_delta_metadata(delta):
    metadata = Path(str(delta) + '.json')
    try:
        result = json.loads(metadata.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise InstallError(f'패치 검증 파일을 읽을 수 없습니다: {metadata}') from exc
    if not isinstance(result, dict) or result.get('format') != 1 or result.get('translation') != 'v4':
        raise InstallError('지원하지 않는 패치 메타데이터입니다.')
    for key, size in (('source_md5', 32), ('delta_sha256', 64), ('output_sha256', 64)):
        if not isinstance(result.get(key), str) or not re.fullmatch(r'[0-9a-f]{%d}' % size, result[key]):
            raise InstallError(f'잘못된 메타데이터: {key}')
    if build.VERSIONS.get(result['source_md5']) != 'Steam':
        raise InstallError('Linux Steam 1.08용 패치가 아닙니다.')
    if not delta.is_file() or build.digest(delta, 'sha256') != result['delta_sha256']:
        raise InstallError('패치 파일 SHA-256이 메타데이터와 일치하지 않습니다.')
    return result


def run_xdelta(delta, source, target, metadata):
    exe = shutil.which('xdelta3')
    if not exe:
        raise InstallError('xdelta3를 설치하세요. 예: Debian/Ubuntu/antiX: sudo apt install xdelta3')
    if build.digest(source) != metadata['source_md5']:
        raise InstallError('Linux 원본 체크섬이 일치하지 않습니다.')
    subprocess.run([exe, '-d', '-s', str(source), str(delta), str(target)], check=True)
    build.verify_form(target)
    if build.digest(target, 'sha256') != metadata['output_sha256']:
        raise InstallError('패치 결과 SHA-256 검증 실패. 원본은 변경되지 않았습니다.')


def preserve_build_log(log, game):
    # Each attempt keeps a complete diagnostic log; never replace an earlier log.
    prefix = game.name + '.underpatcher-v4'
    index = 0
    while True:
        suffix = f'.{index}.log' if index else '.log'
        destination = game.with_name(prefix + suffix)
        try:
            with log.open('rb') as src, destination.open('xb') as dst:
                shutil.copyfileobj(src, dst)
            return destination
        except FileExistsError:
            index += 1


def build_local(args, game, output):
    cli = args.cli or os.environ.get('UNDERTALE_MOD_CLI')
    importers = args.importers or os.environ.get('UNDERTALE_MOD_IMPORTERS')
    if not cli or not importers:
        raise InstallError('소스 빌드에는 --cli 및 --importers 경로가 필요합니다. README.md 참고.')
    config = argparse.Namespace(game=game, output=output, source=args.source or ROOT.parent,
                                cli=Path(cli).expanduser(), importers=Path(importers).expanduser(),
                                timeout=args.timeout)
    log = Path(str(output) + '.patch.log')
    log_dest = None
    try:
        try:
            build.run_patch(config)
        finally:
            if log.is_file():
                log_dest = preserve_build_log(log, game)
                print(f'빌드 로그: {log_dest}')
    except build.PatchError as exc:
        if log_dest is not None:
            raise InstallError(str(exc).replace(str(log), str(log_dest))) from exc
        raise


def publish(game, staged, expected_md5):
    backup = backup_path(game)
    if build.digest(game) != expected_md5:
        raise InstallError('설치 중 game.unx가 변경되었습니다. 다시 시도하세요.')
    if backup.exists() or backup.is_symlink():
        if backup.is_symlink() or not backup.is_file() or build.digest(backup) != expected_md5:
            raise InstallError(f'기존 백업이 원본과 다릅니다: {backup}')
    else:
        # Prepare a complete backup without overwriting an existing backup or hardlinking the game.
        backup_temp = staged.parent / 'original.unx'
        shutil.copy2(game, backup_temp)
        if build.digest(backup_temp) != expected_md5:
            raise InstallError('백업 검증 실패.')
        os.link(backup_temp, backup)
    os.chmod(staged, stat.S_IMODE(game.stat().st_mode))
    if build.digest(game) != expected_md5:
        raise InstallError('백업 중 game.unx가 변경되었습니다. 원본 백업은 보존됩니다.')
    os.replace(staged, game)
    print(f'한글패치 적용: {game}\n원본 백업: {backup}')


def restore_game(game, args):
    backup = backup_path(game)
    if backup.is_symlink() or not backup.is_file():
        raise InstallError(f'원본 백업을 찾을 수 없습니다: {backup}')
    variant = build.identify(backup)
    if variant != 'Steam':
        raise InstallError('Linux Steam 원본 백업이 아닙니다.')
    require_confirm('원본 복원', game, args.yes)
    with tempfile.TemporaryDirectory(prefix='.underpatcher-', dir=game.parent) as temp:
        staged = Path(temp) / 'restore.unx'
        shutil.copy2(backup, staged)
        if build.digest(staged) != build.digest(backup):
            raise InstallError('복원 파일 검증 실패.')
        os.replace(staged, game)
    print(f'원본 복원 완료: {game} (백업 보존)')


def export_delta(game, patched, dest):
    exe = shutil.which('xdelta3')
    if not exe:
        raise InstallError('배포용 델타 생성에는 xdelta3가 필요합니다.')
    dest = dest.resolve()
    meta = Path(str(dest) + '.json')
    if dest.exists() or meta.exists():
        raise InstallError('기존 배포 패치 또는 메타데이터를 덮어쓸 수 없습니다.')
    with tempfile.TemporaryDirectory(prefix='.underpatcher-release-', dir=dest.parent) as temp:
        temp = Path(temp)
        staged = temp / 'patch.xdelta'
        roundtrip = temp / 'roundtrip.unx'
        subprocess.run([exe, '-e', '-s', str(game), str(patched), str(staged)], check=True)
        metadata = {'format': 1, 'translation': 'v4', 'source_md5': build.digest(game),
                    'delta_sha256': build.digest(staged, 'sha256'),
                    'output_sha256': build.digest(patched, 'sha256')}
        run_xdelta(staged, game, roundtrip, metadata)
        staged_meta = temp / 'patch.json'
        staged_meta.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
        os.link(staged, dest)
        try:
            os.link(staged_meta, meta)
        except OSError:
            dest.unlink()
            raise
    print(f'배포 후보 델타 생성 및 round-trip 검증 완료: {dest}')
    print('실기 테스트 통과 전에는 배포하지 마세요.')


def install(game, args):
    if args.restore:
        restore_game(game, args)
        return
    delta = None
    metadata = None
    if not args.build_from_source:
        delta = (args.delta or ROOT / PATCH_NAME).resolve()
        if not delta.is_file():
            raise InstallError('Linux 배포용 델타가 아직 없습니다. 개발용 --build-from-source를 참고하세요.')
        metadata = read_delta_metadata(delta)
        if build.digest(game, 'sha256') == metadata['output_sha256']:
            print('이미 동일한 한글패치가 적용되어 있습니다.')
            return
    if build.identify(game) != 'Steam':
        raise InstallError('Linux Steam 1.08 원본만 지원합니다.')
    original_md5 = build.digest(game)
    require_confirm('한국어 패치 적용', game, args.yes)
    with tempfile.TemporaryDirectory(prefix='.underpatcher-', dir=game.parent) as temp:
        stage = Path(temp) / 'game.ko.unx'
        if args.build_from_source:
            build_local(args, game, stage)
            if args.export_delta:
                export_delta(game, stage, args.export_delta)
        else:
            run_xdelta(delta, game, stage, metadata)
        publish(game, stage, original_md5)
    print('Steam에서 네이티브 Linux판을 실행하세요. Steam 파일 무결성 검사는 패치를 제거할 수 있습니다.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, help='Steam 설치 폴더, assets 폴더, 또는 game.unx')
    parser.add_argument('--list', action='store_true', help='검색한 네이티브 설치 경로만 표시')
    parser.add_argument('--yes', '-y', action='store_true', help='선택한 파일에 변경 확인 생략')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--restore', action='store_true', help='보존된 원본 game.unx 복원')
    mode.add_argument('--build-from-source', action='store_true', help='개발용 직접 빌드 및 설치')
    parser.add_argument('--delta', type=Path, help='배포용 Linux xdelta 파일 경로')
    parser.add_argument('--source', type=Path, help='v4 원본 리소스 저장소 (기본: 상위 폴더)')
    parser.add_argument('--cli', type=Path, help='UndertaleModCli 0.9.2.0 실행 파일')
    parser.add_argument('--importers', type=Path, help='UMT Scripts/Resource Importers 폴더')
    parser.add_argument('--export-delta', type=Path, help='소스 빌드 결과로 배포용 xdelta와 JSON 생성')
    parser.add_argument('--timeout', type=int, default=900, help='소스 빌드 제한 시간(초)')
    args = parser.parse_args(argv)
    if args.export_delta and not args.build_from_source:
        parser.error('--export-delta requires --build-from-source')
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    try:
        if args.list:
            for game in discover_games():
                print(game)
            return 0
        install(select_game(args), args)
        return 0
    except (InstallError, build.PatchError, OSError, RuntimeError, subprocess.SubprocessError, EOFError, KeyboardInterrupt) as exc:
        print(f'오류: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
