"""Chat thử với ResearchBook từ dòng lệnh (server phải đang chạy).

Cách dùng (trong thư mục ResearchBook):
    backend\\.venv\\Scripts\\python scripts\\chat.py --models
    backend\\.venv\\Scripts\\python scripts\\chat.py "Câu hỏi của bạn"
    backend\\.venv\\Scripts\\python scripts\\chat.py "Câu hỏi" --model anthropic:claude-opus-5-5 --reasoning high
    backend\\.venv\\Scripts\\python scripts\\chat.py "Câu hỏi" --notebook <id> --show-thinking

Mặc định dùng notebook cập nhật gần nhất. Nhấn Ctrl+C giữa chừng để thử huỷ.
"""

from __future__ import annotations

import argparse
import json
import sys

import httpx

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

DIM, BOLD, RED, CYAN, RESET = "\033[2m", "\033[1m", "\033[31m", "\033[36m", "\033[0m"


def main() -> int:
    ap = argparse.ArgumentParser(description="Chat thử với ResearchBook")
    ap.add_argument("question", nargs="?", help="câu hỏi")
    ap.add_argument("--server", default="http://127.0.0.1:8000")
    ap.add_argument("--notebook", help="id notebook (mặc định: notebook gần nhất)")
    ap.add_argument("--model", help="id model trong /api/models (mặc định: model mặc định)")
    ap.add_argument("--reasoning", choices=["off", "low", "medium", "high"])
    ap.add_argument("--mode", choices=["auto", "full", "search"], default="auto", help="cách lấy nguồn")
    ap.add_argument("--show-thinking", action="store_true", help="in phần suy luận (nếu model trả về)")
    ap.add_argument("--models", action="store_true", help="liệt kê model dùng được rồi thoát")
    args = ap.parse_args()

    api = args.server.rstrip("/") + "/api"
    with httpx.Client(timeout=httpx.Timeout(30, read=600)) as client:
        try:
            client.get(f"{api}/health").raise_for_status()
        except httpx.HTTPError:
            print(f"{RED}Không kết nối được {args.server}. Hãy chạy start.bat trước.{RESET}")
            return 1

        if args.models:
            data = client.get(f"{api}/models").json()
            for p in data["providers"]:
                print(f"{p['label']:<22} {'có key' if p['available'] else 'CHƯA có key'}")
            print()
            for m in data["models"]:
                mark = " (mặc định)" if m["id"] == data["default_model"] else ""
                print(f"{m['id']:<40} {m['label']}{mark}  suy luận: {'/'.join(m['reasoning_levels'])}")
            for e in data["errors"]:
                print(f"{RED}{e}{RESET}")
            return 0

        if not args.question:
            ap.error("cần câu hỏi (hoặc --models)")

        nid = args.notebook
        if not nid:
            notebooks = client.get(f"{api}/notebooks").json()
            if not notebooks:
                print(f"{RED}Chưa có notebook nào.{RESET}")
                return 1
            nid = notebooks[0]["id"]
            print(f"{DIM}Notebook: {notebooks[0]['title']} ({nid}){RESET}")

        body = {"question": args.question, "retrieval_mode": args.mode}
        if args.model:
            body["model"] = args.model
        if args.reasoning:
            body["reasoning_level"] = args.reasoning

        try:
            with client.stream("POST", f"{api}/notebooks/{nid}/chat", json=body) as resp:
                if resp.status_code != 200:
                    resp.read()
                    print(f"{RED}Lỗi {resp.status_code}: {resp.json().get('detail')}{RESET}")
                    return 1
                return render(resp, args.show_thinking)
        except KeyboardInterrupt:
            print(f"\n{DIM}[Đã huỷ - server dừng gọi AI và lưu phần đã nhận]{RESET}")
            return 130


def render(resp: httpx.Response, show_thinking: bool) -> int:
    event = None
    thinking_open = False
    for line in resp.iter_lines():
        if line.startswith("event: "):
            event = line[7:]
            continue
        if not line.startswith("data: "):
            continue
        data = json.loads(line[6:])
        if event == "start":
            r = data["retrieval"]
            print(f"{DIM}Model: {data['model_label']} | suy luận: {data['reasoning_level']} | "
                  f"nguồn: {r['mode']} ({r['chunk_count']} đoạn) - {r['reason']}{RESET}\n")
        elif event == "thinking" and show_thinking:
            if not thinking_open:
                print(f"{DIM}[suy luận] ", end="")
                thinking_open = True
            print(data["text"], end="", flush=True)
        elif event == "token":
            if thinking_open:
                print(f"{RESET}\n")
                thinking_open = False
            print(data["text"], end="", flush=True)
        elif event == "citations":
            print(f"\n\n{BOLD}Trích dẫn:{RESET}")
            for c in data["citations"]:
                page = f", tr. {c['page_label']}" if c["page_label"] else ""
                print(f"  {CYAN}[{c['n']}]{RESET} {c['source_title']}{page}: {DIM}{c['quote'][:120]}{RESET}")
            if not data["citations"]:
                print(f"  {DIM}(không có){RESET}")
            if data["invalid"]:
                print(f"  {RED}Số trích dẫn không hợp lệ: {data['invalid']}{RESET}")
        elif event == "usage":
            print(f"{DIM}Token: vào {data.get('input_tokens')}, ra {data.get('output_tokens')}"
                  + (f" (suy luận {data['thinking_tokens']})" if data.get("thinking_tokens") else "")
                  + RESET)
        elif event == "error":
            print(f"\n{RED}Lỗi: {data['message']}{RESET}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
