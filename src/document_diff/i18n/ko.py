"""Korean messages. Keys must match ``en.py`` exactly (checked by a test)."""

MESSAGES: dict[str, str] = {
    # -- common ------------------------------------------------------------- #
    "common.on": "켬",
    "common.off": "끔",
    "common.error": "오류",
    "common.ok": "확인",
    "common.cancel": "취소",
    "severity.warning": "경고",
    "severity.info": "참고",
    # -- change types ------------------------------------------------------- #
    "change.added": "추가",
    "change.deleted": "삭제",
    "change.modified": "수정",
    "change.unchanged": "변경 없음",
    "change.moved": "이동",
    # -- significant change categories -------------------------------------- #
    "category.money": "금액",
    "category.percent": "백분율",
    "category.date": "날짜",
    "category.quantity": "수량·단위",
    "category.number": "숫자",
    "category.comparison": "비교 기호",
    "category.math_symbol": "수학 기호",
    "category.phone": "전화번호",
    "category.identifier": "식별번호",
    "category.equation": "수식",
    # -- options ------------------------------------------------------------ #
    "option.ignore_whitespace": "공백 차이 무시",
    "option.ignore_line_breaks": "줄바꿈 차이 무시",
    "option.ignore_case": "영문 대소문자 차이 무시",
    "option.unicode_nfc": "유니코드 정규화(NFC)",
    "option.granularity": "비교 단위",
    "option.ignore_whitespace.tip": (
        "공백의 유무와 개수 차이를 무시합니다. 한글 띄어쓰기 차이도 무시되지만, "
        "영문·숫자 사이의 공백은 유지됩니다(3 4 ≠ 34)."
    ),
    "option.ignore_line_breaks.tip": (
        "줄과 문단이 어디서 나뉘는지를 무시하고, 문장부호를 기준으로 문장 단위로 비교합니다. "
        "PDF처럼 줄 단위로 끊긴 문서나 서로 다른 형식의 문서를 비교할 때 켜세요. "
        "문단 나눔만 달라진 것은 변경으로 표시되지 않습니다."
    ),
    "option.ignore_case.tip": "A와 a를 같은 글자로 봅니다.",
    "option.unicode_nfc.tip": (
        "같은 글자의 서로 다른 유니코드 표현(예: 조합형/완성형 한글)을 같게 봅니다. "
        "끄면 코드 포인트 단위로 비교합니다."
    ),
    "granularity.paragraph": "문단",
    "granularity.sentence": "문장",
    "granularity.word": "단어",
    "granularity.character": "문자",
    # -- extraction --------------------------------------------------------- #
    "confidence.exact": "원문 그대로",
    "confidence.structured": "문서 구조에서 추출",
    "confidence.heuristic": "추정 기반 추출",
    "role.body": "본문",
    "role.header": "머리말",
    "role.footer": "꼬리말",
    "role.footnote": "각주",
    "role.endnote": "미주",
    "role.textbox": "글상자",
    "kind.paragraph": "문단",
    "kind.table_row": "표 행",
    "kind.equation": "수식",
    "object.picture": "그림",
    "object.ole": "OLE 개체",
    "object.chart": "차트",
    "object.video": "동영상",
    "object.form": "양식 개체",
    "object.shape": "도형",
    # -- locations ---------------------------------------------------------- #
    "loc.page": "{n}쪽",
    "loc.section": "구역 {n}",
    "loc.paragraph": "¶{n}",
    "loc.line": "{n}행",
    "loc.table": "표 {n}",
    "loc.row": "{n}행",
    # -- errors ------------------------------------------------------------- #
    "error.file_not_found": "파일을 찾을 수 없습니다.",
    "error.not_a_file": "폴더가 아닌 파일을 선택해 주세요.",
    "error.read_error": "파일을 읽을 수 없습니다. 다른 프로그램에서 열려 있거나 권한이 없을 수 있습니다. ({reason})",
    "error.write_error": "파일을 저장할 수 없습니다. 저장 위치의 권한과 남은 공간을 확인해 주세요. ({reason})",
    "error.output_is_input": "비교 중인 원본 문서 위에는 보고서를 저장할 수 없습니다. 다른 이름을 선택해 주세요.",
    "error.unsupported_format": "지원하지 않는 형식입니다({extension}). PDF, DOCX, HWPX, TXT 파일을 선택해 주세요.",
    "error.legacy_hwp": (
        "구형 HWP(바이너리) 형식은 지원하지 않습니다. 한글에서 "
        "'다른 이름으로 저장' → HWPX로 저장한 뒤 다시 시도해 주세요."
    ),
    "error.legacy_doc": "구형 DOC 형식은 지원하지 않습니다. Word에서 DOCX로 저장한 뒤 다시 시도해 주세요.",
    "error.file_too_large": "파일이 너무 큽니다({size_mb} MB). 최대 {limit_mb} MB까지 열 수 있습니다.",
    "error.too_many_pages": "쪽수가 너무 많습니다({pages}쪽). 최대 {limit}쪽까지 열 수 있습니다.",
    "error.too_much_text": "문서의 텍스트가 너무 많아 처리할 수 없습니다(최대 {limit}자).",
    "error.corrupted": "파일이 손상되었거나 형식이 올바르지 않아 열 수 없습니다.",
    "error.encrypted": "암호로 보호된 문서는 열 수 없습니다. 암호를 해제한 사본으로 다시 시도해 주세요.",
    "error.encrypted_or_legacy_office": (
        "이 파일은 암호로 보호된 문서이거나 구형 DOC 형식입니다. "
        "암호를 해제하거나 DOCX로 저장한 뒤 다시 시도해 주세요."
    ),
    "error.scanned_pdf": (
        "이 PDF에는 텍스트가 없습니다. 스캔한 이미지로만 이루어진 문서로 보입니다. "
        "문자 인식(OCR)은 아직 지원하지 않습니다."
    ),
    "error.unsafe_archive": "안전하지 않은 압축 구조가 감지되어 열지 않았습니다({reason}).",
    "error.unsafe_xml": "안전하지 않은 XML 선언(DTD/엔티티)이 포함되어 있어 열지 않았습니다.",
    "error.binary_file": "텍스트 파일이 아닙니다. 파일 형식과 확장자를 확인해 주세요.",
    "error.not_hwpx": "HWPX 문서가 아닙니다. 파일 형식과 확장자를 확인해 주세요.",
    "error.unknown": "알 수 없는 오류가 발생했습니다({code}).",
    # -- notices ------------------------------------------------------------ #
    "notice.empty_document": "문서에 텍스트가 없습니다.",
    "notice.encoding_guessed": "UTF-8이 아니어서 {encoding} 인코딩으로 읽었습니다. 글자가 깨져 보이면 UTF-8로 저장해 주세요.",
    "notice.encoding_replaced": "인코딩을 확인할 수 없어 일부 글자가 '�'로 바뀌었습니다.",
    "notice.tracked_changes_accepted": (
        "변경 내용 추적이 포함되어 있습니다. 모든 변경을 적용한 상태(삽입 포함, 삭제 제외)로 비교합니다."
    ),
    "notice.hwpx_tracked_changes_included": (
        "변경 추적 표시가 포함되어 있습니다. 삭제로 표시된 글자도 본문에 포함되어 비교될 수 있습니다."
    ),
    "notice.comments_not_compared": "메모(주석)는 비교하지 않습니다.",
    "notice.graphics_not_compared": "그림·도형 등 개체 {count}개는 비교하지 않습니다.",
    "notice.object_not_compared": "{kind} {count}개는 비교하지 않습니다.",
    "notice.textboxes_out_of_flow": (
        "글상자·도형 안의 텍스트 {count}개를 추출했습니다. 화면에 보이는 위치와 순서가 다를 수 있습니다."
    ),
    "notice.nested_tables_flattened": "표 안의 표 {count}개를 바깥 칸의 텍스트로 합쳤습니다.",
    "notice.symbol_font_characters": (
        "기호 글꼴 문자 {count}개는 정확한 글자를 알 수 없어 '�'로 표시했습니다."
    ),
    "notice.auto_numbering_not_included": (
        "자동 번호·글머리표는 파일에 글자로 저장되지 않아 비교에 포함되지 않습니다."
    ),
    "notice.hwpx_unknown_namespace": (
        "알려지지 않은 HWPX 버전입니다({namespaces}). 일부 내용이 누락되었을 수 있습니다."
    ),
    "notice.unknown_elements": (
        "해석하지 못한 요소가 {count}개 있습니다({names}). 이 중 {with_text}개에 텍스트가 있어 비교에서 빠졌습니다."
    ),
    "notice.pdf_heuristic_extraction": (
        "PDF는 글자 위치로부터 문단과 읽기 순서를 추정합니다. 다단 편집, 표, 머리말·꼬리말이 있으면 "
        "순서가 달라질 수 있습니다. '줄바꿈 차이 무시'를 켜는 것을 권장합니다."
    ),
    "notice.pdf_pages_without_text": (
        "{count}개 쪽에 텍스트 없이 이미지만 있습니다({pages}쪽). 스캔된 쪽은 비교되지 않습니다."
    ),
    "notice.pdf_pages_failed": "{count}개 쪽의 텍스트를 추출하지 못했습니다({pages}쪽).",
    "notice.flow_comparison": (
        "줄바꿈 차이 무시: 줄·문단 나눔과 관계없이 문장 단위로 비교했습니다. "
        "문단 나눔만 달라진 것은 표시되지 않습니다."
    ),
    "notice.line_breaks_hint": (
        "PDF나 서로 다른 형식의 문서는 줄이 나뉘는 위치가 달라 실제보다 많은 변경이 표시될 수 있습니다. "
        "'줄바꿈 차이 무시'를 켜면 문장 단위로 비교합니다."
    ),
    "notice.tables_compared_as_rows": "표는 한 행을 한 줄의 텍스트로 보고 비교합니다(칸 사이는 탭). 칸 병합 같은 표 구조는 비교하지 않습니다.",
    "notice.equations_compared_as_text": "수식은 구조가 아닌 선형 텍스트로 비교합니다.",
    "notice.inline_diff_skipped": (
        "매우 큰 문단 {count}개는 세부 강조 없이 전체를 변경으로 표시했습니다."
    ),
    # -- report ------------------------------------------------------------- #
    "report.title": "문서 비교 보고서",
    "report.created_at": "비교 시각",
    "report.documents": "비교한 문서",
    "report.old_document": "원본 문서",
    "report.new_document": "수정 문서",
    "report.comparison": "비교 과정",
    "report.file_name": "파일 이름",
    "report.format": "형식",
    "report.size": "크기",
    "report.pages": "쪽수",
    "report.extraction": "추출 방식",
    "report.options": "비교 옵션",
    "report.summary": "변경 요약",
    "report.significant": "중요 변경",
    "report.significant_changes": "중요 변경사항",
    "report.no_significant": "숫자·금액·날짜·기호 등의 중요 변경이 없습니다.",
    "report.changes": "상세 변경 목록",
    "report.identical": "선택한 옵션 기준으로 두 문서의 내용이 같습니다.",
    "report.unchanged_gap": "… 변경 없는 항목 {count}개 …",
    "report.notices": "경고 및 분석 제한 사항",
    "report.no_notices": "없음",
    "report.category": "분류",
    "report.type": "유형",
    "report.before": "변경 전",
    "report.after": "변경 후",
    "report.location": "위치",
    "report.local_only": "이 보고서는 사용자의 컴퓨터에서만 생성되었으며 외부로 전송되지 않았습니다.",
    # -- ui ----------------------------------------------------------------- #
    "ui.app_title": "Document Diff",
    "ui.menu.file": "파일(&F)",
    "ui.menu.view": "보기(&V)",
    "ui.menu.navigate": "탐색(&N)",
    "ui.menu.help": "도움말(&H)",
    "ui.menu.language": "언어",
    "ui.menu.theme": "테마",
    "ui.action.open_old": "원본 문서 열기…",
    "ui.action.open_new": "수정 문서 열기…",
    "ui.action.swap": "원본과 수정본 바꾸기",
    "ui.action.compare": "비교",
    "ui.action.cancel": "취소",
    "ui.action.export_html": "HTML 보고서 저장…",
    "ui.action.export_json": "JSON 보고서 저장…",
    "ui.action.exit": "끝내기",
    "ui.action.prev_change": "이전 변경",
    "ui.action.next_change": "다음 변경",
    "ui.action.find": "찾기",
    "ui.action.exact": "원문 그대로 비교",
    "ui.action.copy": "선택한 행 복사",
    "ui.action.about": "Document Diff 정보",
    "ui.theme.light": "라이트",
    "ui.theme.dark": "다크",
    "ui.picker.old": "원본 문서",
    "ui.picker.new": "수정 문서",
    "ui.picker.placeholder": "파일을 여기에 끌어다 놓거나 선택하세요",
    "ui.picker.browse": "파일 선택…",
    "ui.picker.formats": "PDF · DOCX · HWPX · TXT",
    "ui.dialog.open_title": "문서 선택",
    "ui.dialog.filter_supported": "지원 문서",
    "ui.dialog.filter_all": "모든 파일",
    "ui.dialog.save_html": "HTML 보고서 저장",
    "ui.dialog.save_json": "JSON 보고서 저장",
    "ui.dialog.error_title": "문서를 열 수 없습니다",
    "ui.dialog.export_error_title": "보고서를 저장할 수 없습니다",
    "ui.dialog.unexpected": "예상하지 못한 오류가 발생했습니다({kind}). 문서는 변경되지 않았습니다.",
    "ui.dialog.file_label": "파일: {name}",
    "ui.column.old": "원본",
    "ui.column.new": "수정본",
    "ui.column.status": "유형",
    "ui.column.location": "위치",
    "ui.sidebar.changes": "변경 목록",
    "ui.sidebar.significant": "중요 변경",
    "ui.sidebar.notices": "경고",
    "ui.sidebar.summary": "요약",
    "ui.sidebar.filter": "표시할 유형",
    "ui.sidebar.empty_changes": "표시할 변경사항이 없습니다.",
    "ui.sidebar.empty_significant": "중요 변경이 없습니다.",
    "ui.sidebar.empty_notices": "경고가 없습니다.",
    "ui.sidebar.notice_old": "원본",
    "ui.sidebar.notice_new": "수정본",
    "ui.sidebar.notice_engine": "비교",
    "ui.search.placeholder": "문서 내용 검색",
    "ui.search.clear": "검색 지우기",
    "ui.empty.title": "두 문서를 선택하고 '비교'를 누르세요",
    "ui.empty.hint": "모든 처리는 이 컴퓨터 안에서만 이루어집니다. 문서는 어디로도 전송되지 않습니다.",
    "ui.empty.identical": "선택한 옵션 기준으로 두 문서의 내용이 같습니다.",
    "ui.empty.filtered": "현재 필터와 검색 조건에 맞는 항목이 없습니다.",
    "ui.blank_line": "(빈 줄)",
    "ui.status.ready": "준비됨",
    "ui.status.select_both": "원본과 수정 문서를 모두 선택해 주세요.",
    "ui.status.cancelled": "비교를 취소했습니다.",
    "ui.status.cancelling": "취소하는 중…",
    "ui.status.failed": "비교하지 못했습니다.",
    "ui.status.done": "비교 완료 · 변경 {changes}건 · 중요 {significant}건 · {seconds}초",
    "ui.status.exported": "보고서를 저장했습니다: {name}",
    "ui.status.showing": "{shown} / {total}행 표시",
    "ui.status.position": "변경 {current} / {total}",
    "ui.status.copied": "{count}행을 복사했습니다.",
    "ui.stage.load_old": "원본 문서를 읽는 중…",
    "ui.stage.load_new": "수정 문서를 읽는 중…",
    "ui.stage.normalize": "텍스트를 정규화하는 중…",
    "ui.stage.align": "문단을 정렬하는 중…",
    "ui.stage.inline": "변경 내용을 비교하는 중…",
    "ui.stage.detect": "중요 변경을 찾는 중…",
    "ui.about.title": "Document Diff 정보",
    "ui.about.body": (
        "Document Diff {version}\n\n"
        "두 문서의 변경사항을 찾아 나란히 보여 주는 무료 오픈소스 프로그램입니다.\n\n"
        "• 모든 문서는 이 컴퓨터에서만 처리됩니다.\n"
        "• 네트워크 전송이나 사용 통계 수집이 없습니다.\n"
        "• 원본 문서를 수정하거나 삭제하지 않습니다.\n\n"
        "라이선스: MIT\n"
        "사용 라이브러리: Qt for Python(PySide6, LGPL-3.0), pypdf(BSD-3-Clause), "
        "python-docx(MIT), lxml(BSD-3-Clause)"
    ),
    "ui.a11y.diff_table": "문서 비교 결과 표",
    "ui.a11y.row": "{kind}. 원본: {old}. 수정본: {new}.",
    "ui.moved.from": "이동 전 위치",
    "ui.moved.to": "이동 후 위치",
}
