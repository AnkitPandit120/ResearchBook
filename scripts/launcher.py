"""Trình khởi động ResearchBook (start.bat / dev.bat gọi file này).

Chỉ dùng thư viện chuẩn của Python, chạy được trước khi có venv.

  py -3 scripts/launcher.py            # chế độ thường: build frontend nếu cần, chạy 1 cổng
  py -3 scripts/launcher.py --dev      # chế độ phát triển: uvicorn --reload + vite dev
  Tuỳ chọn thêm: --no-browser  --rebuild  --setup-only

Bản cài bằng npm (lệnh rsbook, bin/rsbook.js): chạy với --home <thư mục dữ liệu> (mặc định ~/.researchbook).
Khi đó môi trường Python, .env, dữ liệu, model... đều nằm trong thư mục đó; giao diện dùng bản build sẵn
(frontend/dist); thư viện cài bằng uv (RESEARCHBOOK_UV) nếu có; cổng bận thì tự dùng cổng kế tiếp.

Nút "Tắt" / "Cập nhật" trên giao diện: máy chủ ghi "shutdown" / "restart" vào tệp lệnh
(RESEARCHBOOK_CONTROL) rồi tự tắt. Launcher dừng mọi tiến trình con rồi:
  shutdown -> thoát mã 0 (start.bat kết thúc, cửa sổ đóng);
  restart  -> thoát mã RESTART_CODE (75): start.bat chạy lại launcher, cài / build bản mới nếu cần.
  update   -> thoát mã UPDATE_CODE (76): (bản npm) rsbook cài bản mới từ npm rồi chạy lại.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IS_WIN = os.name == "nt"
DEV_PORT = 5173
RESTART_CODE = 75           # start.bat / dev.bat / rsbook: mã này = chạy lại launcher (nút "Cập nhật")
UPDATE_CODE = 76            # rsbook: cài bản mới từ npm rồi chạy lại
CONTROL_ACTIONS = ("shutdown", "restart", "update")
PORT_TRIES = 20             # bản npm: cổng bận thì thử thêm chừng này cổng kế tiếp

# Thư mục dữ liệu của bản cài npm (None = chạy từ thư mục mã nguồn). Đặt trong configure().
HOME: Path | None = None
VENV = BACKEND / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")
ENV_PATH = BACKEND / ".env"
UV: str | None = None       # đường dẫn uv (cài thư viện nhanh hơn pip); rsbook truyền qua RESEARCHBOOK_UV


def configure(home: str | None) -> None:
    global HOME, VENV, VENV_PY, ENV_PATH, UV
    if home:
        HOME = Path(home).expanduser().resolve()
        HOME.mkdir(parents=True, exist_ok=True)
        VENV = HOME / "venv"
        ENV_PATH = HOME / ".env"
    VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")
    uv = (os.environ.get("RESEARCHBOOK_UV") or "").strip()
    UV = uv if uv and Path(uv).is_file() else None

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass


def say(msg: str) -> None:
    print(f"[ResearchBook] {msg}", flush=True)


def fail(msg: str) -> None:
    say(f"LỖI: {msg}")
    sys.exit(1)


def run(cmd: list[str], cwd: Path, what: str) -> None:
    say(f"{what}...")
    try:
        subprocess.run(cmd, cwd=cwd, check=True)
    except subprocess.CalledProcessError as exc:
        fail(f"{what} thất bại (mã lỗi {exc.returncode}).")
    except FileNotFoundError:
        fail(f"Không tìm thấy lệnh: {cmd[0]}")


def sha256_of(*files: Path) -> str:
    h = hashlib.sha256()
    for f in files:
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = ENV_PATH
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


# ---------------------------------------------------------------- backend


def ensure_env_file() -> None:
    env, example = ENV_PATH, BACKEND / ".env.example"
    if not env.exists() and example.exists():
        shutil.copyfile(example, env)
        if HOME is None:
            say("Đã tạo backend/.env từ .env.example - hãy điền API key vào đó.")
        return
    if env.exists() and example.exists():
        add_missing_env_keys(env, example)


def add_missing_env_keys(env: Path, example: Path) -> None:
    """Bản mới có thêm cấu hình: chép các dòng còn thiếu (kèm chú thích) từ .env.example vào
    cuối .env. KHÔNG sửa hay xoá dòng nào bạn đã có (giữ nguyên key)."""
    have = set(read_env())
    current = env.read_text(encoding="utf-8-sig")
    lines = example.read_text(encoding="utf-8").splitlines()
    blocks: list[str] = []
    comments: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            comments.append(line) if stripped.startswith("#") else comments.clear()
            continue
        key = stripped.split("=", 1)[0].strip()
        if key and key not in have:
            blocks.extend(comments + [line])
        comments = []
    if not blocks:
        return
    added = [b.split("=", 1)[0] for b in blocks if "=" in b and not b.lstrip().startswith("#")]
    sep = "" if current.endswith("\n") else "\n"
    with env.open("a", encoding="utf-8") as f:
        f.write(sep + "\n# ===== Thêm tự động khi cập nhật ResearchBook =====\n" + "\n".join(blocks) + "\n")
    say(f"Đã thêm cấu hình mới vào {'tệp cấu hình' if HOME else 'backend/.env'}: " + ", ".join(added))


def ensure_venv() -> None:
    """Môi trường Python riêng + thư viện LÕI (requirements.txt). Phần nặng tuỳ chọn (bộ đọc hiểu chạy trên máy) cài
    ở Cài đặt → Bộ cài (backend/app/services/addons.py)."""
    if not VENV_PY.exists():
        if UV:
            run([UV, "venv", str(VENV), "--python", sys.executable, "--quiet"], ROOT, "Tạo môi trường Python")
        else:
            run([sys.executable, "-m", "venv", str(VENV)], ROOT, "Tạo môi trường Python (.venv)")
    req = BACKEND / "requirements.txt"
    marker = VENV / ".requirements.sha256"
    digest = sha256_of(req)
    if not marker.exists() or marker.read_text().strip() != digest:
        if UV:
            cmd = [UV, "pip", "install", "--python", str(VENV_PY), "-r", str(req)]
        else:
            cmd = [str(VENV_PY), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req)]
        run(cmd, BACKEND, "Cài thư viện Python")
        marker.write_text(digest)


# ---------------------------------------------------------------- frontend


def find_npm() -> str | None:
    return shutil.which("npm.cmd" if IS_WIN else "npm") or shutil.which("npm")


def ensure_node_modules(npm: str) -> None:
    pkg, lock = FRONTEND / "package.json", FRONTEND / "package-lock.json"
    marker = FRONTEND / "node_modules" / ".researchbook-install.sha256"
    digest = sha256_of(pkg, lock)
    if not marker.exists() or marker.read_text().strip() != digest:
        cmd = [npm, "ci" if lock.exists() else "install", "--no-audit", "--no-fund"]
        run(cmd, FRONTEND, "Cài thư viện frontend (npm)")
        marker.write_text(sha256_of(pkg, lock))


def _newest_mtime(paths: list[Path]) -> float:
    newest = 0.0
    for p in paths:
        if p.is_file():
            newest = max(newest, p.stat().st_mtime)
        elif p.is_dir():
            for f in p.rglob("*"):
                if f.is_file():
                    newest = max(newest, f.stat().st_mtime)
    return newest


def frontend_needs_build() -> bool:
    index = FRONTEND / "dist" / "index.html"
    if not index.exists():
        return True
    inputs = [FRONTEND / n for n in ("src", "public", "index.html", "package.json", "vite.config.ts")]
    inputs += list(FRONTEND.glob("tsconfig*.json"))
    return _newest_mtime(inputs) > index.stat().st_mtime


# ---------------------------------------------------------------- run


def write_run_info(port: int, url: str, control: Path) -> None:
    """Bản npm: ghi thông tin phiên đang chạy để `rsbook stop` / `rsbook status` ở cửa sổ khác tìm thấy."""
    if HOME is None:
        return
    info = {"pid": os.getpid(), "port": port, "url": url, "control": str(control)}
    try:
        (HOME / "run.json").write_text(json.dumps(info), encoding="utf-8")
    except OSError:
        pass


def clear_run_info() -> None:
    if HOME is not None:
        try:
            (HOME / "run.json").unlink()
        except OSError:
            pass


def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def read_control(path: Path) -> str | None:
    """Lệnh giao diện gửi cho launcher ("shutdown" | "restart"), None nếu chưa có / không hợp lệ."""
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value if value in CONTROL_ACTIONS else None

def stop_tree(p: subprocess.Popen) -> None:
    """Dừng tiến trình CÙNG các tiến trình con của nó (npm -> node vite, uvicorn --reload -> worker).
    Ctrl+C trong cửa sổ start.bat tự dừng cả nhóm, nhưng nút "Tắt" trên giao diện thì không."""
    if p.poll() is not None:
        return
    if IS_WIN:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        p.terminate()

def open_when_ready(health_url: str, open_url: str, timeout: float = 60) -> None:
    def worker() -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(health_url, timeout=2) as r:
                    if r.status == 200:
                        say(f"Sẵn sàng: {open_url}")
                        webbrowser.open(open_url)
                        return
            except Exception:
                time.sleep(0.5)

    threading.Thread(target=worker, daemon=True).start()


def main() -> None:
    ap = argparse.ArgumentParser(description="Khởi động ResearchBook")
    ap.add_argument("--dev", action="store_true", help="chế độ phát triển (hot reload)")
    ap.add_argument("--no-browser", action="store_true", help="không tự mở trình duyệt")
    ap.add_argument("--rebuild", action="store_true", help="luôn build lại frontend")
    ap.add_argument("--setup-only", action="store_true", help="chỉ cài đặt/build rồi thoát")
    ap.add_argument("--home", help="thư mục dữ liệu (bản cài bằng npm)")
    ap.add_argument("--restarted", action="store_true", help=argparse.SUPPRESS)  # chạy lại sau "Cập nhật"
    args = ap.parse_args()

    if sys.version_info < (3, 10):
        fail(f"Cần Python 3.10 trở lên (đang dùng {sys.version.split()[0]}).")
    configure(args.home or os.environ.get("RESEARCHBOOK_HOME"))
    if HOME is not None and args.dev:
        fail("Chế độ phát triển chỉ chạy từ thư mục mã nguồn (dev.bat).")

    ensure_env_file()
    ensure_venv()

    npm = None if HOME is not None else find_npm()  # bản npm: luôn dùng giao diện build sẵn
    dist_ok = (FRONTEND / "dist" / "index.html").exists()
    if HOME is not None:
        if not dist_ok:
            fail("Thiếu giao diện đã build (frontend/dist). Hãy cài lại: npm i -g researchbook")
    elif npm:
        ensure_node_modules(npm)
        if not args.dev and (args.rebuild or frontend_needs_build()):
            run([npm, "run", "build"], FRONTEND, "Build giao diện (frontend)")
    elif args.dev or not dist_ok:
        fail("Không tìm thấy npm. Hãy cài Node.js (https://nodejs.org) rồi chạy lại.")
    else:
        say("Không tìm thấy npm - dùng bản giao diện đã build sẵn.")

    if args.setup_only:
        say("Cài đặt xong.")
        return

    # Giống backend (python-dotenv không ghi đè): biến môi trường của hệ thống được ưu tiên hơn .env.
    env = {**read_env(), **{k: v for k in ("HOST", "PORT") if (v := os.environ.get(k))}}
    host = env.get("HOST") or "127.0.0.1"
    port = int(env.get("PORT") or 8000)
    if args.restarted:
        # Bản cũ vừa tắt: đợi Windows trả lại cổng (tối đa 15 giây).
        deadline = time.time() + 15
        while not port_free(host, port) and time.time() < deadline:
            time.sleep(0.3)
    if not port_free(host, port) and HOME is not None:
        # Bản npm: dùng cổng trống kế tiếp (rsbook đã kiểm tra trước rằng ResearchBook chưa chạy ở cửa sổ khác).
        port = next((p for p in range(port + 1, port + PORT_TRIES + 1) if port_free(host, p)), port)
    if not port_free(host, port):
        fail(f"Cổng {port} đang được dùng (có thể ResearchBook đang chạy ở cửa sổ khác). "
             f"Đóng chương trình đó hoặc đổi PORT trong {'tệp cấu hình' if HOME else 'backend/.env'}.")
    if args.dev and not port_free("127.0.0.1", DEV_PORT):
        fail(f"Cổng {DEV_PORT} (Vite) đang được dùng.")

    # Tệp lệnh cho nút "Tắt" / "Cập nhật" trên giao diện (xem backend/app/services/system.py).
    fd, control_name = tempfile.mkstemp(prefix="researchbook-control-", suffix=".txt")
    os.close(fd)
    control = Path(control_name)
    child_env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                 "RESEARCHBOOK_CONTROL": str(control),
                 "RESEARCHBOOK_MODE": "npm" if HOME is not None else ("dev" if args.dev else "start")}
    if HOME is not None:
        child_env["RESEARCHBOOK_HOME"] = str(HOME)
        child_env["PORT"] = str(port)
        child_env["PYTHONPYCACHEPREFIX"] = str(HOME / "pycache")  # không ghi gì vào thư mục chương trình
    backend_cmd = [str(VENV_PY), "-m", "app"] + (["--reload"] if args.dev else [])
    procs = [subprocess.Popen(backend_cmd, cwd=BACKEND, env=child_env)]
    if args.dev:
        procs.append(subprocess.Popen([npm, "run", "dev"], cwd=FRONTEND, env=child_env))  # type: ignore[list-item]

    browse_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    api = f"http://{browse_host}:{port}"
    url = f"http://127.0.0.1:{DEV_PORT}" if args.dev else api
    say(f"Đang khởi động tại {url}  (nhấn Ctrl+C để dừng)")
    write_run_info(port, url, control)
    # Sau "Cập nhật", tab cũ của trình duyệt tự tải lại khi bản mới chạy: không mở thêm tab.
    if not args.no_browser and not args.restarted:
        open_when_ready(f"{api}/api/health", url)

    action: str | None = None
    try:
        while all(p.poll() is None for p in procs):
            action = read_control(control)
            if action:
                break
            time.sleep(0.5)
        action = action or read_control(control)
    except KeyboardInterrupt:
        pass
    finally:
        if action == "shutdown":
            say("Đã nhận lệnh tắt từ giao diện. Đang dừng...")
        elif action == "restart":
            say("Đang tắt bản cũ để cập nhật...")
        else:
            say("Đang dừng...")
        if action:
            # Máy chủ đang tự tắt êm (đóng kết nối, dừng xử lý nền): cho nó vài giây.
            for p in procs:
                try:
                    p.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    pass
        for p in procs:
            if p.poll() is None:
                if action:
                    stop_tree(p)
                else:
                    p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        try:
            control.unlink()
        except OSError:
            pass
        clear_run_info()
    codes = [p.returncode for p in procs]
    if action == "restart":
        say("Đang khởi động bản mới...")
        sys.exit(RESTART_CODE)
    if action == "update":
        say("Đang tải bản mới...")
        sys.exit(UPDATE_CODE)
    if action == "shutdown":
        say("Đã tắt ResearchBook. Hẹn gặp lại!")
        return
    if any(c not in (0, None, 1, 3221225786, -2) for c in codes):
        # 3221225786 = 0xC000013A: tiến trình bị dừng bởi Ctrl+C trên Windows
        say(f"Một tiến trình đã thoát với mã lỗi {codes}.")


def _stop_on_sigterm() -> None:
    """Mac / Linux: rsbook dừng launcher bằng SIGTERM. Mặc định Python thoát ngay, bỏ lại máy chủ con đang chạy (giữ
    cổng); đổi thành như Ctrl+C để khối finally dừng êm cả máy chủ."""
    import signal

    def handler(signum, frame):  # noqa: ARG001
        raise KeyboardInterrupt

    if not IS_WIN:
        signal.signal(signal.SIGTERM, handler)


if __name__ == "__main__":
    _stop_on_sigterm()
    main()
