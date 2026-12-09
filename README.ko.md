# Document Diff

두 문서를 비교해 무엇이 바뀌었는지 정확히 보여 주는 프로그램입니다. 모든 처리는 내 컴퓨터 안에서만 이루어집니다.

[English](README.md) · **한국어**

Document Diff는 **PDF, DOCX, HWPX, TXT** 파일을 읽어 두 판본을 좌우로 나란히 놓고, 추가·삭제·수정·이동된 부분을 표시합니다. 숫자, 금액, 날짜, 부호가 바뀐 곳은 놓치지 않도록 별도 목록으로 모아 보여 줍니다. 무료 오픈소스(MIT)이며, 한국어 문서를 제대로 다루는 것을 목표로 만들었습니다.

![DOCX와 HWPX 비교 화면](docs/screenshots/02-compare-docx-hwpx-ko.png)

> **상태: 0.1.0, 알파.** 동작하며 테스트도 갖추었지만([테스트](#테스트) 참고), 아직 실제 문서로 폭넓게 검증되지 않았습니다. 믿고 쓰기 전에 [제한 사항](#제한-사항)을 읽어 주시고, 중요한 차이는 반드시 원본 파일에서 다시 확인하세요.

## 개인정보 보호

* 모든 처리는 내 컴퓨터에서 이루어집니다. 프로그램에는 네트워크 코드가 전혀 없고, Windows 빌드에는 Python과 Qt의 네트워크 라이브러리도 넣지 않습니다. 누군가 네트워크 코드를 추가하면 테스트가 실패합니다.
* 텔레메트리, 사용 통계, 업데이트 확인, 계정이 없습니다.
* 문서는 읽기만 하며 수정하거나 삭제하지 않습니다. 보고서를 비교 중인 문서 위에 덮어쓸 수 없습니다.
* 오류 메시지와 로그에는 오류 코드만 남고 문서 내용은 들어가지 않습니다.
* 저장되는 것은 화면 설정(언어, 테마, 비교 옵션, 창 크기, 마지막 폴더)뿐입니다. 최근 파일 목록은 저장하지 않습니다.

자세한 내용은 [SECURITY.md](SECURITY.md)에 있습니다.

## 기능

* 파일 선택 창이나 끌어다 놓기로 문서를 엽니다. 어떤 형식끼리도 비교할 수 있습니다.
* 좌우 비교 화면에서 줄 안의 바뀐 단어까지 강조합니다.
* 변경 유형은 색과 함께 **기호와 글자**로도 표시합니다(`+ 추가`, `− 삭제`, `~ 수정`, `↔ 이동`). 색만으로 구분하지 않습니다.
* 사이드바: 요약, 유형별 필터, 본문 검색, 그리고 변경 목록·중요 변경·경고 세 가지 목록.
* 이전/다음 변경으로 이동(`F7` / `F8`).
* 중요 변경: 금액(`100만 원 → 150만 원`), 백분율, 날짜, 단위가 붙은 수량, 비교 기호(`≤ → <`, `이상 → 초과`), 수학 기호, 전화번호, 식별번호 형태의 숫자.
* 옵션: 공백 차이 무시, 줄바꿈 차이 무시, 영문 대소문자 무시, 유니코드 정규화(NFC). 비교 단위는 단어·문자·문장·문단.
* HTML 보고서(스크립트 없는 오프라인 파일 하나)와 JSON 보고서.
* 한국어/영어 화면, 밝은/어두운 테마. 실행 중에 바꿀 수 있습니다.
* 비교는 백그라운드에서 실행되며 취소할 수 있습니다.
* 스크립트용 명령줄 도구: `document-diff-cli old.docx new.hwpx`.

| | |
| --- | --- |
| ![중요 변경 목록](docs/screenshots/03-significant-changes-ko.png) | ![PDF와 TXT 비교, 경고 표시](docs/screenshots/04-pdf-txt-notices-ko.png) |

모든 스크린샷은 [`scripts/capture_screenshots.py`](scripts/capture_screenshots.py)가 지어낸 샘플 문서로 프로그램을 실제 실행해 캡처한 것입니다.

## 지원 형식

| 형식 | 읽는 내용 | 신뢰도 |
| --- | --- | --- |
| TXT | 본문. UTF-8, UTF-16(BOM 있음), CP949/EUC-KR을 판별합니다. | 원문 그대로 |
| DOCX | 문단, 표, 머리말/꼬리말, 각주/미주, 글상자, 수식(선형 텍스트로). 변경 내용 추적은 '적용된 상태'로 읽습니다. | 문서 구조에서 추출 |
| HWPX | 문단, 표, 머리말/꼬리말, 각주/미주, 도형 안의 글, 수식(스크립트 그대로). | 문서 구조에서 추출. 아래 주의 참고 |
| PDF | 텍스트만. 페이지 위의 위치로 줄을 문단으로 묶습니다. | 추정 |

지원하지 않는 것: **HWP**(예전 바이너리 형식. 한컴오피스에서 HWPX로 다시 저장해 주세요), **DOC**, 텍스트 레이어가 없는 스캔 PDF(OCR 없음), 암호가 걸린 파일. 이런 파일은 잘못된 결과 대신 분명한 안내 메시지를 보여 줍니다.

## 제한 사항

결과를 잘못 읽을 수 있는 경우들입니다. 꼭 읽어 주세요.

* **HWPX는 이 프로젝트의 테스트 코드가 공개된 OWPML 규격에 맞춰 만든 파일로만 검증했습니다.** 한컴오피스가 저장한 실제 파일로는 아직 확인하지 못했습니다. 알 수 없는 요소는 조용히 버리지 않고 경고로 알립니다. 그런 경고나 잘못된 결과를 보면 이슈로 알려 주세요.
* **PDF의 글 순서는 추정입니다.** PDF에는 문단이 없고 글자 위치만 있습니다. 다단 편집, 표, 머리말·꼬리말은 순서가 달라질 수 있습니다. PDF가 한쪽이라도 있으면 *줄바꿈 차이 무시*를 켜세요.
* ***줄바꿈 차이 무시*는 문장 단위로 비교하며**, 문단 나눔만 달라진 것은 일부러 변경으로 표시하지 않습니다.
* **표는 텍스트로 비교합니다.** 한 행을 한 줄로 봅니다. 칸 병합 같은 표 구조는 비교하지 않습니다. 행이 옮겨지면 이동 또는 삭제+추가로 표시됩니다.
* **수식은 수학이 아니라 텍스트로 비교합니다.** `a+b`와 `b+a`는 다르다고 봅니다.
* **서식은 비교하지 않습니다.** 글꼴, 크기, 색, 정렬, 그림 등. 그림·차트·개체는 개수만 알리고 비교하지 않습니다.
* **DOCX의 자동 번호는 본문 텍스트에 없으므로**, 번호가 다시 매겨진 것은 변경으로 나타나지 않습니다.
* DOCX의 **메모**는 비교하지 않습니다.
* **이동**은 한 줄 또는 한 문장 전체가 내용 변화 없이 옮겨졌고 문서 안에서 유일할 때만 탐지합니다.
* **중요 변경은 패턴 탐지이지 의미 이해가 아닙니다.** 애매한 경우는 일부러 일반 변경으로 둡니다.
* 크기 제한(악의적인 파일에 대비): 파일당 200 MiB, TXT 50 MiB, PDF 5,000쪽, 본문 3,000만 자.
* **Windows에서만 테스트했습니다.** Windows 10 + Python 3.11에서 직접 실행했고, CI에서는 GitHub의 Windows 실행 환경에서 Python 3.11과 3.12로 테스트와 빌드를 확인합니다. 코드에 Windows 전용 부분은 없지만 macOS와 Linux는 테스트하지 않았으므로 지원한다고 하지 않습니다.

## 설치와 실행

### 내려받기 (Windows)

1. [릴리스 페이지](https://github.com/tangx2large/document-diff/releases)에서 `DocumentDiff-<버전>-windows-x64.zip`을 내려받습니다.
2. 필요하면 함께 올라간 `.sha256` 파일과 비교해 파일이 온전한지 확인합니다: `Get-FileHash DocumentDiff-0.1.0-windows-x64.zip -Algorithm SHA256`
3. `C:\DocumentDiff`처럼 짧은 경로에 압축을 풀고 `DocumentDiff.exe`를 실행합니다. 설치 과정은 없습니다.

코드 서명이 없으므로 처음 실행할 때 Windows SmartScreen 경고가 나올 수 있습니다("추가 정보" → "실행").

### 소스에서 실행 (Windows)

Python 3.11 이상이 필요합니다.

```powershell
git clone https://github.com/tangx2large/document-diff.git
cd document-diff
py -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\document-diff
```

명령줄:

```powershell
.venv\Scripts\document-diff-cli old.docx new.hwpx --html report.html --json report.json --lang ko
```

종료 코드는 선택한 옵션 기준으로 두 문서가 같으면 `0`, 다르면 `1`, 오류면 `2`입니다. 옵션은 `document-diff-cli --help`로 볼 수 있습니다.

내 파일 없이 먼저 써 보기:

```powershell
.venv\Scripts\python scripts\generate_fixtures.py samples
.venv\Scripts\document-diff samples\contract_v1.docx samples\contract_v2.hwpx
```

### Windows 실행 폴더 직접 만들기

```powershell
.venv\Scripts\python -m pip install -e ".[build]"
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Python .venv\Scripts\python.exe
```

`dist\DocumentDiff\` 폴더에 `DocumentDiff.exe`와 `document-diff-cli.exe`가 만들어지고, 빌드가 실제로 동작하는지 두 프로그램을 한 번씩 실행해 확인합니다. 폴더 전체를 원하는 곳에 복사해 쓰면 되고 설치 과정은 없습니다. 코드 서명이 없으므로 처음 실행할 때 Windows SmartScreen 경고가 나올 수 있습니다.

## 사용 방법

1. 왼쪽에 원본 문서, 오른쪽에 수정 문서를 고릅니다(파일 두 개를 창에 끌어다 놓아도 됩니다).
2. 필요하면 옵션을 고르고 **비교**(`F5`)를 누릅니다.
3. 차이를 확인합니다. `F7` / `F8`로 변경 사이를 이동하고, 사이드바에서 필터와 검색을 씁니다.
4. **파일** 메뉴에서 HTML 또는 JSON 보고서를 저장합니다(`Ctrl+E`, `Ctrl+Shift+E`).

어떤 옵션을 쓸까:

| 상황 | 권장 옵션 |
| --- | --- |
| 같은 파일의 두 판본 | 기본값 |
| 한쪽이 PDF이거나 형식이 서로 다를 때 | 줄바꿈 차이 무시 |
| DOCX/HWPX의 표와 PDF의 같은 표 | 줄바꿈 차이 무시 + 공백 차이 무시 |
| 띄어쓰기만 손본 것은 보고 싶지 않을 때 | 공백 차이 무시 |
| 코드 포인트 하나까지 다 보고 싶을 때 | 파일 → 원문 그대로 비교 |

*공백 차이 무시*는 한글 띄어쓰기를 포함한 공백 차이를 없애지만, 숫자나 영문 단어를 붙이지는 않습니다. `3 4`와 `34`는 계속 다릅니다.

## 테스트

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

테스트는 [`tests/fixtures/builders.py`](tests/fixtures/builders.py)가 만드는 합성 문서만 사용합니다. 동일 문서와 빈 문서, 한글 정규화, 단어·문장 수정, 금액과 수학 기호, 공백·줄바꿈 옵션, 순서가 바뀐 문단과 중복 문단, 형식 간 비교, 손상·암호화 파일, 스캔 PDF, ZIP 폭탄과 XML 엔티티 공격, 대용량 문서, 보고서의 HTML 삽입 방지, 그리고 창 자체(화면 없이 실행)를 다룹니다.

내 컴퓨터에서 속도를 재려면: `python benchmarks\bench_compare.py`.

## 프로젝트 구조

```
src/document_diff/
  core/        데이터 모델, 정규화, 정렬, 비교, 중요 변경 탐지 (Qt·파일 접근 없음)
  parsers/     형식별 파서, ZIP·XML 안전 검사
  services/    파일 불러오기, 두 파일 비교
  exporters/   HTML·JSON 보고서
  i18n/        한국어·영어 메시지
  ui/          PySide6 창
  cli.py       명령줄 도구
tests/         단위·통합 테스트, 합성 문서 생성기
scripts/       샘플 생성, 스크린샷 캡처, Windows 빌드
packaging/     PyInstaller 빌드 설정
benchmarks/    속도 측정
```

설계 배경은 [PLAN.md](PLAN.md), 로드맵은 [CHANGELOG.md](CHANGELOG.md)에 있습니다.

## 기여

[CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요. 실제 문서나 기밀 문서를 이슈에 첨부하지 마세요. 문제를 말로 설명하거나 작은 합성 파일을 만들어 주세요.

## 라이선스

MIT — [LICENSE](LICENSE). 사용한 외부 구성 요소와 라이선스(LGPL로 쓰는 Qt 포함)는 [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md)에 있습니다.
