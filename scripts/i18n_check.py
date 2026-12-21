"""Kiểm tra / gộp bản dịch giao diện ResearchBook (vi gốc + en, fr, zh, es, de).

Câu tiếng Việt là khoá (kiểu gettext):
  - frontend: t("…") / tr("…") / N("…") trong frontend/src  -> frontend/src/i18n/locales/<mã>.json
  - backend : tr("…") / N_("…") trong backend/app           -> backend/app/locales/<mã>.json

Lệnh (chạy ở thư mục gốc repo, Windows: py -X utf8 scripts/i18n_check.py …):
  check                 thiếu / thừa bản dịch, {biến} hoặc <thẻ> lệch giữa câu gốc và bản dịch (mặc định)
  lint [đường dẫn…]     chữ tiếng Việt chưa bọc t()/tr() (frontend) hoặc tr() (backend, bỏ qua log,
                        docstring, dòng "i18n-ignore", file có "i18n-ignore-file")
  keys [fe|be]          in các khoá đang dùng
  todo <fe|be> <mã>     in các khoá còn thiếu bản dịch của một ngôn ngữ (JSON)
  part <fe|be> <tệp.json> <đường dẫn…>
                        tạo / cập nhật tệp dịch một phần (i18n-parts/…): thêm khoá mới của các file đã cho
                        (bản dịch rỗng), bỏ khoá không còn dùng, báo khoá chưa dịch và {biến}/<thẻ> lệch
  prune                 xoá khỏi locales các câu không còn dùng trong mã (sau khi sửa / bỏ chữ)
  merge                 gộp i18n-parts/fe-*.json, be-*.json ({khoá: {en, fr, zh, es, de}}) vào locales
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FE_LOCALES = ROOT / "frontend" / "src" / "i18n" / "locales"
BE_APP = ROOT / "backend" / "app"
BE_LOCALES = BE_APP / "locales"
PARTS = ROOT / "i18n-parts"
LANGS = ("en", "fr", "zh", "es", "de")
VI = re.compile(r"[\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F\u1E00-\u1EFF]")
VAR = re.compile(r"\{([A-Za-z0-9_]+)\}")
TAG = re.compile(r"<(/?)([A-Za-z0-9]+)\s*/?>")
LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}


# ------------------------------------------------------------------ frontend

def fe_scan(paths: list[str] | None = None) -> dict:
    cmd = ["node", str(ROOT / "scripts" / "i18n_fe.mjs"), *(paths or [])]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, check=True)
    return json.loads(out.stdout.decode("utf-8"))


# ------------------------------------------------------------------ backend

def _call_name(node: ast.Call) -> str | None:
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _is_log_call(node: ast.Call) -> bool:
    f = node.func
    if not isinstance(f, ast.Attribute) or f.attr not in LOG_METHODS:
        return False
    base = f.value
    name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
    return "log" in name.lower()


def be_scan(paths: list[str] | None = None) -> dict:
    keys: dict[str, list[str]] = {}
    violations: list[dict] = []
    files = sorted(p for p in BE_APP.rglob("*.py") if "__pycache__" not in p.parts)
    if paths:
        wanted = [Path(p).resolve() for p in paths if not p.endswith(".json")]
        files = [f for f in files if any(f == w or w in f.parents for w in wanted)]
    for path in files:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        lines = text.splitlines()
        skip_file = any("i18n-ignore-file" in ln for ln in lines[:40])
        tree = ast.parse(text)
        skip: set[int] = set()  # id() của Constant là docstring / tham số log / khoá đã bọc
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                body = node.body
                if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                    skip.add(id(body[0].value))
            elif isinstance(node, ast.Call):
                name = _call_name(node)
                if name in ("tr", "N_") and node.args and isinstance(node.args[0], ast.Constant) \
                        and isinstance(node.args[0].value, str):
                    keys.setdefault(node.args[0].value, []).append(f"{rel}:{node.lineno}")
                    skip.add(id(node.args[0]))
                elif _is_log_call(node):
                    for sub in ast.walk(node):
                        skip.add(id(sub))
        if skip_file:
            continue

        def ignored(lineno: int) -> bool:
            here = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
            prev = lines[lineno - 2] if 1 < lineno <= len(lines) + 1 else ""
            return "i18n-ignore" in here or "i18n-ignore" in prev

        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip \
                    and VI.search(node.value) and not ignored(node.lineno):
                violations.append({"file": rel, "line": node.lineno, "text": node.value.strip()[:160]})
    if not paths or any(Path(x).name == "models.json" for x in paths):
        for key in dynamic_backend_keys():
            keys.setdefault(key, []).append("backend/models.json")
    return {"keys": keys, "violations": violations}


def dynamic_backend_keys() -> list[str]:
    """Chữ hiển thị nằm trong dữ liệu (không nằm trong tr("…")) nhưng vẫn được dịch lúc trả về."""
    out: list[str] = []
    try:
        data = json.loads((ROOT / "backend" / "models.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    for m in data.get("models", []):
        for field in ("price_note", "label"):
            v = m.get(field)
            if isinstance(v, str) and VI.search(v):
                out.append(v)
    return out


# ------------------------------------------------------------------ catalog

def load(side: str, lang: str) -> dict:
    path = (FE_LOCALES if side == "fe" else BE_LOCALES) / f"{lang}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(side: str, lang: str, data: dict) -> None:
    path = (FE_LOCALES if side == "fe" else BE_LOCALES) / f"{lang}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = {k: data[k] for k in sorted(data)}
    path.write_text(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _forms(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [v for v in value.values() if isinstance(v, str)]
    return []


def _tags(s: str) -> set[str]:
    return {m[2] for m in TAG.finditer(s)}


def problems(key: str, value) -> list[str]:
    out = []
    forms = _forms(value)
    if not forms or any(not f.strip() for f in forms):
        return ["bản dịch rỗng"]
    if isinstance(value, dict) and "other" not in value:
        out.append("thiếu dạng 'other'")
    want_vars, want_tags = set(VAR.findall(key)), _tags(key)
    for f in forms:
        got = set(VAR.findall(f))
        if got != want_vars:
            out.append(f"{{biến}} lệch: cần {sorted(want_vars)}, có {sorted(got)}")
        if _tags(f) != want_tags:
            out.append(f"<thẻ> lệch: cần {sorted(want_tags)}, có {sorted(_tags(f))}")
    return out


def check(verbose: bool = True) -> int:
    bad = 0
    for side, scan in (("fe", fe_scan), ("be", be_scan)):
        keys = set(scan()["keys"])
        for lang in LANGS:
            cat = load(side, lang)
            missing = sorted(keys - set(cat))
            unused = sorted(set(cat) - keys)
            broken = {k: p for k in keys & set(cat) if (p := problems(k, cat[k]))}
            print(f"[{side}/{lang}] {len(keys)} khoá · thiếu {len(missing)} · thừa {len(unused)} · lỗi {len(broken)}")
            if verbose:
                for k in missing[:15]:
                    print(f"    thiếu: {k[:110]}")
                for k in unused[:5]:
                    print(f"    thừa : {k[:110]}")
                for k, p in list(broken.items())[:15]:
                    print(f"    lỗi  : {k[:80]} -> {'; '.join(p)}")
            bad += len(missing) + len(broken)
    return 1 if bad else 0


def lint(paths: list[str]) -> int:
    fe_paths = [p for p in paths if "frontend" in Path(p).resolve().as_posix()] if paths else None
    be_paths = [p for p in paths if "backend" in Path(p).resolve().as_posix()] if paths else None
    total = 0
    if not paths or fe_paths:
        for v in fe_scan(fe_paths)["violations"]:
            print(f"{v['file']}:{v['line']}: {v['text']}")
            total += 1
    if not paths or be_paths:
        for v in be_scan(be_paths)["violations"]:
            print(f"{v['file']}:{v['line']}: {v['text']}")
            total += 1
    print(f"-- {total} chỗ còn chữ tiếng Việt chưa bọc", file=sys.stderr)
    return 1 if total else 0


def merge() -> int:
    if not PARTS.is_dir():
        print("Không có thư mục i18n-parts/")
        return 1
    cats = {(side, lang): load(side, lang) for side in ("fe", "be") for lang in LANGS}
    n = 0
    for part in sorted(PARTS.glob("*.json")):
        side = "fe" if part.name.startswith("fe-") else "be" if part.name.startswith("be-") else None
        if side is None:
            print(f"bỏ qua {part.name} (tên phải bắt đầu bằng fe- hoặc be-)")
            continue
        data = json.loads(part.read_text(encoding="utf-8"))
        for key, tr in data.items():
            if not isinstance(tr, dict):
                print(f"{part.name}: bỏ qua {key[:60]!r} (không phải {{en, fr, zh, es, de}})")
                continue
            for lang in LANGS:
                forms = _forms(tr.get(lang))
                if forms and all(f.strip() for f in forms):  # ô chưa dịch: không đè bản dịch đã có
                    cats[(side, lang)][key] = tr[lang]
            n += 1
    for (side, lang), cat in cats.items():
        # Bỏ ô rỗng còn sót: thiếu bản dịch thì giao diện tự hiện tiếng Việt.
        save(side, lang, {k: v for k, v in cat.items() if _forms(v) and all(f.strip() for f in _forms(v))})
    print(f"Đã gộp {n} khoá từ {PARTS}")
    return 0


def part(side: str, path: Path, paths: list[str]) -> int:
    if not paths:
        print("Cần ít nhất một đường dẫn file / thư mục")
        return 2
    keys = (fe_scan if side == "fe" else be_scan)(paths)["keys"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    out = {}
    for k in sorted(keys):
        cur = data.get(k)
        out[k] = cur if isinstance(cur, dict) else {lang: "" for lang in LANGS}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    todo, broken = 0, 0
    for k, tr in out.items():
        for lang in LANGS:
            v = tr.get(lang)
            if not _forms(v) or any(not f.strip() for f in _forms(v)):
                todo += 1
                continue
            if p := problems(k, v):
                broken += 1
                print(f"lỗi [{lang}] {k[:70]} -> {'; '.join(p)}")
    print(f"{path}: {len(out)} khoá · còn {todo} ô chưa dịch · {broken} ô lệch {{biến}}/<thẻ>")
    return 1 if todo or broken else 0


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    if cmd == "check":
        return check()
    if cmd == "lint":
        return lint(argv[1:])
    if cmd == "keys":
        side = argv[1] if len(argv) > 1 else "fe"
        keys = (fe_scan if side == "fe" else be_scan)()["keys"]
        print(json.dumps(sorted(keys), ensure_ascii=False, indent=1))
        return 0
    if cmd == "todo":
        side, lang = argv[1], argv[2]
        keys = (fe_scan if side == "fe" else be_scan)()["keys"]
        cat = load(side, lang)
        todo = {k: keys[k][0] for k in sorted(keys) if k not in cat or problems(k, cat[k])}
        print(json.dumps(todo, ensure_ascii=False, indent=1))
        return 0
    if cmd == "merge":
        return merge()
    if cmd == "prune":
        for side, scan in (("fe", fe_scan), ("be", be_scan)):
            keys = set(scan()["keys"])
            for lang in LANGS:
                cat = load(side, lang)
                kept = {k: v for k, v in cat.items() if k in keys}
                if len(kept) != len(cat):
                    print(f"[{side}/{lang}] bỏ {len(cat) - len(kept)} câu không còn dùng")
                save(side, lang, kept)
        return 0
    if cmd == "part":
        return part(argv[1], Path(argv[2]), argv[3:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
