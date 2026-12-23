"""기능 ID · 테스트 ID 검사의 공통 로직. 규칙은 CLAUDE.md 「이름 규칙」의 「기능 ID · 테스트 ID」.

매핑(notes/FEATURE_MAP.md)과 테스트 파일의 주석 · 함수 이름이 어긋난 곳을 글 목록으로 돌려준다.
매핑의 「코드」 칸(파일 · 이름) · 「검증 기준 번호」와 체크리스트(notes/keep-N.md) 줄 앞의 ID가 끊어졌는지도 본다.
"""

import ast
import re
from pathlib import Path

from harness.core import contract

APP = Path(__file__).resolve().parents[2]
MAP = APP / "notes" / "FEATURE_MAP.md"
APPS = ("catalog", "reservations")
COMMON = "공통"

DOMAIN = r"(?:CATALOG|PRICING|PICKUP|COMMON)"
NUMBER = r"(?!000)\d{3}"
FEATURE_ID = re.compile(rf"F-{DOMAIN}-{NUMBER}")
TEST_ID = re.compile(rf"T-{DOMAIN}-{NUMBER}-(?:FUNC|REG|INT|PERF)-{NUMBER}")

TEST_FILE = re.compile(r"test_(?:(\d+)_(?:features|problem)|smoke)\.py")
ENTRY = re.compile(r"(\S+) → (test_\w+) \((.+ → .+)\)")  # 매핑의 「테스트」 칸 하나
CRITERIA = re.compile(r"문제 (\d+) ([A-Z]+\d*)")  # 매핑의 「검증 기준 번호」 칸
FEATURE_LINE = re.compile(r"# 기능: (.+) \(([^()]+)\) · (\S+) · (\S+)")
CASE_LINE = re.compile(r"# 경우: (.+ → .+)")
QUOTED = re.compile(r"`([^`]+)`")  # 「코드」 칸의 파일 · 이름 하나
KEEP_FILE = re.compile(r"keep-(\d+)\.md")
KEEP_LINE = re.compile(r"\s*-\s*(?:★\s*)?(F-\S+)")  # 체크리스트의 ID가 붙은 줄


def read_sources():
    """{앱 폴더 기준 경로: 글} — 검사 대상 테스트 파일."""
    return {
        f"{app}/tests/{file.name}": file.read_text(encoding="utf-8")
        for app in APPS
        for file in sorted((APP / app / "tests").glob("test_*.py"))
        if TEST_FILE.fullmatch(file.name)
    }


def functions(source):
    """(함수 이름, 바로 위 주석 줄 목록) — 테스트 함수마다."""
    lines = source.splitlines()
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        above = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 2
        comment = []
        while above >= 0 and lines[above].strip().startswith("#"):
            comment.insert(0, lines[above].strip())
            above -= 1
        yield node.name, comment


def map_rows(text):
    """「기능 ID」 표의 행마다 칸 다섯 개."""
    rows, inside = [], False
    for line in text.splitlines():
        if not line.startswith("|"):
            inside = False
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "기능 ID":
            inside = True
        elif inside and not all(set(cell) <= set("-: ") for cell in cells):
            rows.append((cells + [""] * 5)[:5])
    return rows


def read_keeps():
    """{앱 폴더 기준 경로: 글} — 지킬 기능 체크리스트."""
    return {
        f"notes/{file.name}": file.read_text(encoding="utf-8")
        for file in sorted((APP / "notes").glob("keep-*.md"))
        if KEEP_FILE.fullmatch(file.name)
    }


def read_numbers():
    """{문제: 검증 기준의 번호 모음}."""
    numbers = {}
    for file in (APP / "harness").glob("CONTRACT-*.md"):
        problem = file.stem.split("-")[1]
        kept, reproduced = contract.items(int(problem))
        numbers[problem] = {*kept, *reproduced}
    return numbers


def check_code(feature, cell, errors):
    """「코드」 칸의 파일이 있는지, 이름이 바로 앞 파일에 정의돼 있는지 본다."""
    path, source = None, None
    for token in QUOTED.findall(cell):
        if token.endswith((".py", ".html")):
            path, source = token, None
            if (APP / path).is_file():
                source = (APP / path).read_text(encoding="utf-8")
            else:
                errors.append(f"{feature}: 「코드」 칸에 없는 파일: {path}")
        elif source is not None:
            if not all(re.search(rf"\b(?:def|class) {re.escape(part)}\b", source) for part in token.split(".")):
                errors.append(f"{feature}: 「코드」 칸에 없는 이름: {path}의 {token}")
    if path is None:
        errors.append(f"{feature}: 「코드」 칸에 파일이 없음")


def check_keeps(keeps, problems, errors):
    """체크리스트 줄 앞의 ID가 그 문제의 매핑 행을 가리키는지 본다. 한 기능이 여러 줄인 것은 괜찮다."""
    for path, text in keeps.items():
        problem = KEEP_FILE.fullmatch(path.rsplit("/", 1)[-1]).group(1)
        for match in filter(None, map(KEEP_LINE.match, text.splitlines())):
            feature = match.group(1)
            if not FEATURE_ID.fullmatch(feature):
                errors.append(f"{path}: 체크리스트의 기능 ID 형식: {feature}")
            elif feature not in problems:
                errors.append(f"{path}: 매핑에 없는 기능 ID: {feature}")
            elif problems[feature] != problem:
                errors.append(f"{path}: 다른 문제의 기능 ID: {feature}")


def read_map(text, errors, numbers, problems):
    """{(문제, 함수 이름): 매핑에 적힌 값}. 매핑 안에서 어긋난 곳은 errors에 더한다.

    problems에는 {기능 ID: 문제}를 채운다.
    """
    rows = map_rows(text)
    if not rows:
        errors.append("매핑에서 「기능 ID」 표의 행을 찾지 못함")
    mapped, seen = {}, set()
    for feature, name, code, cell, criteria in rows:
        if not FEATURE_ID.fullmatch(feature):
            errors.append(f"기능 ID 형식: {feature}")
        if feature in seen:
            errors.append(f"기능 ID 중복: {feature}")
        seen.add(feature)
        check_code(feature, code, errors)
        entries = [part.strip() for part in cell.split("<br>") if part.strip()]
        if not entries:
            errors.append(f"{feature}: 「테스트」 칸이 비어 있음")
        match = CRITERIA.fullmatch(criteria)
        if match:
            problem, number = match.groups()
            problems[feature] = problem
            if number not in numbers.get(problem, ()):
                errors.append(f"{feature}: 검증 기준에 없는 번호: 문제 {problem} {number}")
        elif criteria == COMMON:
            problem, number = COMMON, COMMON
        else:
            errors.append(f"{feature}: 「검증 기준 번호」 칸이 「문제 N 번호」나 「공통」이 아님: {criteria}")
            continue
        for entry in entries:
            parsed = ENTRY.fullmatch(entry)
            if not parsed:
                errors.append(f"{feature}: 「ID → 이름 (입력 → 정답)」 꼴이 아님: {entry}")
                continue
            test_id, function, case = parsed.groups()
            if not TEST_ID.fullmatch(test_id):
                errors.append(f"테스트 ID 형식: {test_id}")
            elif test_id.split("-")[1:3] != feature.split("-")[1:3]:
                errors.append(f"{feature} 행의 테스트 ID가 다른 기능의 것: {test_id}")
            if test_id in seen:
                errors.append(f"테스트 ID 중복: {test_id}")
            seen.add(test_id)
            if number != COMMON and not function.startswith(f"test_{number.lower()}_"):
                errors.append(f"{function}: 함수 이름의 번호가 검증 기준 번호 {number}와 다름")
            if (problem, function) in mapped:
                errors.append(f"같은 테스트가 매핑에 두 번: {function}")
            mapped[problem, function] = (name, number, feature, test_id, case)
    return mapped


def check(app, map_text=None, sources=None, keeps=None, numbers=None):
    """어긋난 곳의 목록(없으면 빈 목록). map_text · sources · keeps · numbers를 주면 파일 대신 그것을 본다."""
    errors, problems = [], {}
    mapped = read_map(MAP.read_text(encoding="utf-8") if map_text is None else map_text, errors,
                      read_numbers() if numbers is None else numbers, problems)
    check_keeps(read_keeps() if keeps is None else keeps, problems, errors)
    found = set()
    for path, source in (read_sources() if sources is None else sources).items():
        problem = TEST_FILE.fullmatch(path.rsplit("/", 1)[-1]).group(1) or COMMON
        for function, comment in functions(source):
            key = (problem, function)
            if key in found:
                errors.append(f"{path}: 같은 문제에 같은 함수 이름이 두 번: {function}")
            found.add(key)
            if not path.startswith(f"{app}/"):  # 주석은 그 앱의 검사가 본다
                continue
            where = f"{path}:{function}"
            feature_line = next(filter(None, map(FEATURE_LINE.fullmatch, comment)), None)
            case_line = next(filter(None, map(CASE_LINE.fullmatch, comment)), None)
            if not feature_line:
                errors.append(f"{where}: 「# 기능: 이름 (번호) · F-… · T-…」 줄이 없음")
            if not case_line:
                errors.append(f"{where}: 「# 경우: 입력 → 정답」 줄이 없음")
            if key not in mapped:
                errors.append(f"{where}: 매핑에 없는 테스트")
                continue
            name, number, feature, test_id, case = mapped[key]
            if feature_line:
                for title, got, want in zip(("기능 이름", "번호", "기능 ID", "테스트 ID"),
                                            feature_line.groups(), (name, number, feature, test_id)):
                    if got != want:
                        errors.append(f"{where}: 주석의 {title} 「{got}」 ≠ 매핑 「{want}」")
            if case_line and case_line.group(1) != case:
                errors.append(f"{where}: 「경우」 줄 「{case_line.group(1)}」 ≠ 매핑 「{case}」")
    errors += [f"매핑에만 있는 테스트: 문제 {problem} {function}" for problem, function in mapped if (problem, function) not in found]
    return errors
