# Linux Steam UNDERTALE 한국어 패치 v4

이 디렉터리는 미니오의 1.08 한국어 패치 v4를 Linux 네이티브 Steam판에 설치할 수 있도록 하는 작업이다. Wine/Proton으로 Windows판을 실행하지 않는다. 번역 리소스는 기존 저장소의 것을 그대로 사용하며, 게임 원본 데이터는 포함하지 않는다.

**현재 상태**: Linux Steam 1.08에서 소스 기반 한글화, 원본 복원, XDelta 생성 및 재설치를 실기 검증했다. 다만 정식 릴리스 자산(`linux-steam-v4.xdelta`, 검증 JSON)은 유지보수자 배포 전까지 저장소에 포함하지 않는다. 확인 범위는 아래 검증 결과를 참고한다.

## 일반 사용자용 (Linux 배포용 델타가 제공되는 릴리스부터)

1. Steam에서 UNDERTALE의 **Linux 네이티브판**을 설치하고 게임을 종료한다. 호환성 강제 설정(Proton)을 해제한다.
2. 릴리스의 Linux 패치 압축을 푼다. Python 3.9 이상, `xdelta3`를 OS 패키지 관리자로 설치한다. 예: Debian/Ubuntu/antiX: `sudo apt install python3 xdelta3`.
3. 압축을 푼 폴더에서 실행한다.

```sh
python3 install.py
```

Steam 기본 경로(네이티브, Flatpak, Snap)와 `libraryfolders.vdf`의 사용자 라이브러리를 검사한다. 검색 결과에서 Enter로 추천 경로(첫 번째)를 선택하거나, 번호를 선택하거나, 설치 폴더/`assets` 폴더/`game.unx` 경로를 직접 입력할 수 있다. 하나도 발견하지 못하면 직접 경로를 묻는다. 설치 전 선택 경로로 한 번 더 확인한다. Steam의 *관리 → 로컬 파일 탐색* 메뉴로 설치 폴더를 확인할 수도 있다.

```sh
python3 install.py --list
python3 install.py --game "/path/to/steamapps/common/Undertale"
python3 install.py --game "/path/to/Undertale/assets/game.unx" --yes
python3 install.py --restore
```

원본은 `assets/game.unx.underpatcher-v4.orig`로 백업하고 검증된 결과만 `game.unx`에 교체한다. 손상, 중복 설치, 잘못된 버전, 충돌하는 백업은 원본을 덮어쓰지 않는다. 이미 동일한 패치가 적용된 경우 재설치는 필요 없다. 복원은 검증된 원본 백업을 사용하며 백업을 남긴다. Steam 무결성 검사/게임 업데이트로 패치가 제거될 수 있다. `data.win` 또는 `game.ios`는 지원하지 않는다.

## 개발/실기 테스트용: 번역 리소스에서 직접 빌드

필요 파일:

- Steam Linux 1.08의 **원본** `assets/game.unx` (게임 설치 상태 그대로, 업로드 불필요)
- v4 번역 리소스가 포함된 저장소 checkout (`EmbeddedTextures`, `fonts`, `codes`, `sound`)
- [UndertaleModTool 0.9.2.0 Linux CLI](https://github.com/UnderminersTeam/UndertaleModTool/releases/tag/0.9.2.0) (`UTMT_CLI_v0.9.2.0-Ubuntu.zip`)
- 동일 태그 UMT 소스의 `UndertaleModTool/Scripts/Resource Importers` 디렉터리. CLI 압축에 포함되어 있으면 그 디렉터리를 사용해도 된다.
- Python 3.9 이상, 배포 델타를 생성하려면 xdelta3

```sh
cd /path/to/undertale-kr-translation
python3 linux-port/install.py --list
```

CLI와 importers 경로를 실제 위치로 바꿔서 실행한다. 경로 입력은 일반 버전과 동일하며 `--game`은 선택 사항이다.

```sh
python3 linux-port/install.py --build-from-source \
  --cli "$HOME/Downloads/UTMT_CLI/UndertaleModCli" \
  --importers "$HOME/Downloads/UndertaleModTool-0.9.2.0/UndertaleModTool/Scripts/Resource Importers"
```

CLI에 실행 권한이 없으면 `chmod +x`를 실행 파일에 적용한다. CLI는 지원되는 Linux 배포판/아키텍처에서 동작해야 한다. source mode는 v4 Git blob SHA-1과 정확한 Linux Steam 1.08 체크섬을 확인하고 임시 복사본을 패치한다. 불일치 시 중단한다. 폰트/스프라이트 수동 변경도 자동화한다. `game.unx.underpatcher-v4.log`를 보존한다. 재시도마다 `.1.log`, `.2.log`처럼 별도 로그를 남긴다. 출력된 로그 경로를 확인한다.

`build.py`는 원본을 교체하지 않고 별도 출력만 생성하는 하위 도구다. Steam Linux v1.08 원본 MD5: `e996649a751e5dc5182b8416168042b5`. Humble Linux 체크섬은 하위 실험 도구에만 존재하며 설치기는 Steam만 지원한다. 참고: [UMT 버전별 체크섬](https://underminersteam.github.io/reference/undertale-deltarune-versions/).

### 검증 결과 (Linux Steam 1.08)

| 환경 | 검증 | 결과 |
| --- | --- | --- |
| GitHub Actions Ubuntu | 가상 FORM 데이터, Steam 경로 검색, 체크섬, xdelta3 생성/적용, 중복 설치, 백업/복원, 오류 처리 | 15개 테스트 통과 |
| GitHub Actions Ubuntu | 실제 UndertaleModCli 0.9.2.0, 복수 스크립트 실행 순서, 출력 저장 | 통과 |
| Surface Pro 1 / antiX x86-64 (Steam 네이티브) | 실제 원본 식별, v4 리소스 가져오기, 출력 데이터 재읽기 및 설치 | 통과 |
| 동일 실기 (테스터 확인) | 한글화된 게임 정상 실행 | 통과 |
| 동일 실기 | XDelta 배포 후보 생성, encode/decode round-trip 체크섬 검증, 원본 복원, 일반 사용자 모드 재설치 | 통과 |
| 동일 실기 (테스터 확인) | 재설치 후 게임 정상 동작 | 통과 |

- 실제 원본 MD5: `e996649a751e5dc5182b8416168042b5`
- 실제 한글화 결과 SHA-256: `a188270a5539756e6358555715753924f20307a5b5be87995e2742a0602eaaa3`
- [GitHub Actions 테스트 결과](https://github.com/che5ya/undertale-kr-translation/actions/runs/51718759667)
- 다른 실제 Linux 배포판, Steam Deck, Flatpak/Snap 및 다양한 게임 플레이 경로의 추가 실기 검증은 별도 수행이 필요하다. 자동 테스트가 지원하는 경로 검색과 실제 배포판별 실기 확인을 구분한다.

게임 원본 파일이나 전체 패치된 데이터 파일을 GitHub에 커밋하지 않는다.

## 배포 후보 생성 (유지보수자)

실제 Steam Linux 원본과 v4 리소스로 테스트 후, 원본으로 복원하여 다시 빌드하면서 델타 후보를 생성한다. 출력 경로는 이미 존재하지 않아야 한다.

```sh
python3 linux-port/install.py --build-from-source \
  --cli /path/to/UndertaleModCli \
  --importers "/path/to/Scripts/Resource Importers" \
  --export-delta "$PWD/linux-port/linux-steam-v4.xdelta"
```

이미 테스트를 성공적으로 완료한 설치의 검증된 원본 백업과 패치된 데이터를 사용할 경우 재빌드 없이 배포 후보를 생성할 수도 있다. `game` 경로를 실제 Steam 설치 경로로 바꾼다.

```sh
PYTHONPATH=linux-port python3 - <<'PY'
from pathlib import Path
from install import export_delta, backup_path

game = Path.home() / ".local/share/Steam/steamapps/common/Undertale/assets/game.unx"
export_delta(backup_path(game), game, Path("linux-port/linux-steam-v4.xdelta"))
PY
```

생성된 `.xdelta`와 `.xdelta.json`은 원본+델타로 재생성한 데이터의 SHA-256을 확인한다. 실제 게임 테스트가 통과하기 전에는 배포하지 않는다. 릴리스에는 다음 파일만 필요하며 게임 데이터/UMT/번역 리소스 전체를 다시 포함할 필요가 없다.

- `install.py`, `build.py`, `README.md`
- `linux-steam-v4.xdelta`, `linux-steam-v4.xdelta.json`

배포 후보 ZIP 예시(저장소 루트에서):

```sh
zip -j UnderPatcher-Linux-v4.zip \
  linux-port/install.py linux-port/build.py linux-port/README.md \
  linux-port/linux-steam-v4.xdelta linux-port/linux-steam-v4.xdelta.json
```

릴리스 후보는 깨끗한 Steam 설치 또는 원본 복원 상태에서 일반 사용자 방식으로 적용·복원 및 게임 실행을 검증한다. 기존 Windows 패치 흐름은 바꾸지 않는다.

## 자동화 테스트 (게임 데이터가 없는 환경)

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s linux-port/tests -v
```

테스트는 가상의 게임 파일로 확인한다. Steam VDF 파싱, 검색/수동 경로, 원본 보호, 해시, 복원, 잘못된 델타 거부를 포함한다. `xdelta3`가 설치되어 있으면 실제 바이너리로 encode/decode 및 설치/복원 라운드트립도 실행한다. 이 테스트는 실제 언더테일 번역 및 게임 실행 검증을 대체하지 않는다.

기존 한국어 번역: Team Waldo, 개선 이식: Minio-KR ([v4](https://github.com/Minio-KR/undertale-kr-translation/tree/v4)). UMT 제공: [UnderminersTeam](https://github.com/UnderminersTeam/UndertaleModTool).
