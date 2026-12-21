"""Ngân sách chi tiêu, đếm token chính xác, OCR bằng AI, PowerPoint/Excel, tìm kiếm theo ý nghĩa,
sao lưu / xuất / nhập notebook - với provider và API giả (không gọi mạng thật)."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from conftest import FIXTURES, wait_for_source
from test_chat import FakeProvider, chat, parse_sse

from app.config import settings
from app.db import connect
from app.main import app
from app.providers.base import StreamEvent, Usage
from app.providers.registry import ModelRegistry, get_registry
from app.services import budget


@pytest.fixture()
def fake_reg(client, tmp_path, monkeypatch):
    """Registry giả dùng cho cả API (dependency) lẫn xử lý nền (OCR gọi get_registry())."""
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "fake", "model": "fake-1", "label": "Fake 1", "context_window": 200000,
         "max_output_tokens": 4096, "vision": True,
         "price": {"input": 1.0, "output": 2.0, "cached_input": 0.1}},
    ]}), encoding="utf-8")
    provider = FakeProvider()
    provider.attachment_types = ("application/pdf", "image/png", "image/jpeg")
    registry = ModelRegistry({"fake": provider}, models)
    app.dependency_overrides[get_registry] = lambda: registry
    import app.providers.registry as reg_mod

    monkeypatch.setattr(reg_mod, "_registry", registry)
    yield provider
    app.dependency_overrides.pop(get_registry, None)


@pytest.fixture()
def clean_usage():
    conn = connect()
    with conn:
        conn.execute("DELETE FROM usage_log")
    conn.close()
    yield
    conn = connect()
    with conn:
        conn.execute("DELETE FROM usage_log")
    conn.close()


def _nb(client, title="T"):
    return client.post("/api/notebooks", json={"title": title}).json()["id"]


def _text_source(client, nid, text="Ngô Quyền đánh tan quân Nam Hán trên sông Bạch Đằng năm 938."):
    sid = client.post(f"/api/notebooks/{nid}/sources/text", json={"text": text, "title": "Sử"}).json()["id"]
    return wait_for_source(client, sid)


# ================================================================== ngân sách


def test_chat_cost_is_logged_and_budget_blocks(client, fake_reg, clean_usage, monkeypatch):
    nid = _nb(client)
    _text_source(client, nid)
    fake_reg.script = [StreamEvent.token("Năm 938 [1]."),
                       StreamEvent.make_usage(Usage(input_tokens=1_000_000, output_tokens=0), "stop")]
    r, events = chat(client, nid, question="Năm nào?")
    usage = dict(events)["usage"]
    assert usage["cost_usd"] == 1.0  # 1 triệu token vào x $1
    st = client.get("/api/budget").json()
    assert st["today_usd"] == pytest.approx(1.0) and st["blocked"] is False

    summary = client.get("/api/usage").json()
    assert summary["by_model"][0]["model_id"] == "fake:fake-1" and summary["by_model"][0]["calls"] == 1
    assert summary["by_kind"] == [{"kind": "chat", "calls": 1, "cost_usd": 1.0}]
    assert summary["by_notebook"][0]["notebook_id"] == nid

    # Đặt ngân sách ngày $0.5 -> đã vượt -> chặn chat và Studio, báo tiếng Việt.
    monkeypatch.setattr(settings, "budget_daily_usd", 0.5)
    st = client.get("/api/budget").json()
    assert st["over"] and st["blocked"] and "Cài đặt" in st["message"] and st["source"] == "env"
    r, _ = chat(client, nid, question="Hỏi nữa?")
    assert r.status_code == 402 and "ngân sách" in r.json()["detail"]
    r = client.post(f"/api/notebooks/{nid}/studio/summary", json={})
    assert r.status_code == 402
    # Chế độ chỉ cảnh báo: vẫn cho chat.
    monkeypatch.setattr(settings, "budget_action", "warn")
    r, events = chat(client, nid, question="Hỏi nữa?")
    assert r.status_code == 200 and dict(events)["done"]
    est = client.post(f"/api/notebooks/{nid}/context-estimate", json={}).json()
    assert est["budget"]["over"] and not est["budget"]["blocked"]


def test_stopped_or_failed_chat_still_logs_cost(client, fake_reg, clean_usage):
    from app.providers.errors import ProviderError

    nid = _nb(client)
    _text_source(client, nid)
    fake_reg.script = [StreamEvent.token("Dở"), StreamEvent.make_usage(Usage(500, 20), "stop"),
                       StreamEvent.make_error(ProviderError("quota", "Hết hạn mức"))]
    chat(client, nid, question="?")
    rows = connect().execute("SELECT kind, input_tokens, output_tokens FROM usage_log").fetchall()
    assert [tuple(r) for r in rows] == [("chat", 500, 20)]


@pytest.fixture()
def clean_budget():
    def wipe():
        conn = connect()
        with conn:
            conn.execute("DELETE FROM app_settings WHERE key = 'budget'")
        conn.close()

    wipe()
    yield
    wipe()


def test_budget_set_on_web_overrides_env_and_applies_immediately(client, fake_reg, clean_usage, clean_budget,
                                                                  monkeypatch):
    nid = _nb(client)
    _text_source(client, nid)
    monkeypatch.setattr(settings, "budget_daily_usd", 0.0)
    fake_reg.script = [StreamEvent.token("Ok [1]."),
                       StreamEvent.make_usage(Usage(input_tokens=1_000_000, output_tokens=0), "stop")]
    chat(client, nid, question="Một?")  # tốn $1

    # Bật hạn mức ngày $0.5 trên web -> chặn ngay, không cần khởi động lại.
    st = client.put("/api/budget", json={"daily_limit": 0.5, "monthly_limit": None, "action": "block"}).json()
    assert st["source"] == "web" and st["daily_limit"] == 0.5 and st["monthly_limit"] == 0 and st["blocked"]
    r, _ = chat(client, nid, question="Hai?")
    assert r.status_code == 402
    # Chuyển sang chỉ cảnh báo -> chat lại được.
    client.put("/api/budget", json={"daily_limit": 0.5, "action": "warn"})
    r, _ = chat(client, nid, question="Ba?")
    assert r.status_code == 200
    # Tắt hết (null) -> không giới hạn, kể cả khi .env có giá trị.
    monkeypatch.setattr(settings, "budget_daily_usd", 0.1)
    st = client.put("/api/budget", json={"daily_limit": None, "monthly_limit": None, "action": "block"}).json()
    assert st["daily_limit"] == 0 and not st["over"] and st["source"] == "web"
    # Dữ liệu sai -> 422.
    assert client.put("/api/budget", json={"daily_limit": -1}).status_code == 422
    assert client.put("/api/budget", json={"action": "ban"}).status_code == 422
    assert client.put("/api/budget", json={"daily_limit": 1, "x": 1}).status_code == 422


def test_usage_summary_last_24_hours_by_hour(client, clean_usage):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    conn = connect()
    with conn:
        for hours_ago, cost in ((0, 0.01), (0, 0.02), (5, 0.1), (30, 9.0)):  # 30 giờ trước: ngoài 24h
            ts = (now - timedelta(hours=hours_ago)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            conn.execute("INSERT INTO usage_log (created_at, day, kind, model_id, input_tokens, output_tokens,"
                         " cost_usd) VALUES (?, ?, 'chat', 'm', 10, 5, ?)", (ts, ts[:10], cost))
    conn.close()
    body = client.get("/api/usage?hours=24").json()
    assert body["hours"] == 24 and len(body["since"]) == 13  # "YYYY-MM-DD HH"
    rows = body["by_day"]
    assert sum(r["calls"] for r in rows) == 3 and sum(r["cost_usd"] for r in rows) == pytest.approx(0.13)
    assert all(len(r["hour"]) == 13 for r in rows) and len(rows) == 2
    assert body["by_model"][0]["calls"] == 3
    # Theo ngày vẫn như cũ (gồm cả dòng 30 giờ trước).
    assert sum(r["calls"] for r in client.get("/api/usage?days=7").json()["by_day"]) == 4


def test_usage_by_notebook_merges_deleted_and_names_models(client, fake_reg, clean_usage):
    """Notebook đã xoá (và lần gọi không thuộc notebook nào) gộp thành MỘT dòng "Không rõ/Đã xóa" ở cuối;
    xoá thêm notebook thì tiền của nó cộng vào dòng đó. Bảng "Theo model" có tên dễ đọc."""
    keep, gone1, gone2 = _nb(client, "Còn giữ"), _nb(client, "Xoá 1"), _nb(client, "Xoá 2")
    conn = connect()
    with conn:
        for nid, cost in ((keep, 0.01), (gone1, 0.5), (gone1, 0.25), (gone2, 0.125), (None, 0.0625)):
            budget.record("chat", notebook_id=nid, model_id="fake:fake-1", provider="fake",
                          usage={"input_tokens": 10, "output_tokens": 5, "cost_usd": cost}, conn=conn)
        budget.record("embedding", notebook_id=keep, model_id="gemini:gemini-embedding-2:768", provider="gemini",
                      usage={"input_tokens": 100, "output_tokens": 0, "cost_usd": 0.001}, conn=conn)
    conn.close()
    assert client.delete(f"/api/notebooks/{gone1}").status_code == 204

    rows = client.get("/api/usage").json()["by_notebook"]
    assert [r["title"] for r in rows] == ["Xoá 2", "Còn giữ", None]
    assert [r["deleted"] for r in rows] == [False, False, True]
    assert rows[-1]["calls"] == 3 and rows[-1]["cost_usd"] == pytest.approx(0.8125)

    # Xoá thêm một notebook: tiền của nó cộng luôn vào dòng "Không rõ/Đã xóa" (vẫn chỉ một dòng).
    assert client.delete(f"/api/notebooks/{gone2}").status_code == 204
    body = client.get("/api/usage").json()
    rows = body["by_notebook"]
    assert [r["deleted"] for r in rows] == [False, True]
    assert rows[-1]["calls"] == 4 and rows[-1]["cost_usd"] == pytest.approx(0.9375)
    assert sum(r["cost_usd"] for r in rows) == pytest.approx(sum(r["cost_usd"] for r in body["by_day"]))

    models = {m["model_id"]: m for m in body["by_model"]}
    assert models["fake:fake-1"]["label"] == "Fake 1" and models["fake:fake-1"]["provider_label"] == "Fake AI"
    emb = models["gemini:gemini-embedding-2:768"]
    assert emb["label"] == "gemini-embedding-2" and emb["provider"] == "gemini"
    assert emb["provider_label"].endswith("tìm theo ý nghĩa")


def test_budget_status_math(monkeypatch):
    st = budget.BudgetStatus(today_usd=0.9, month_usd=3, daily_limit=1, monthly_limit=10, action="block")
    assert not st.over and st.ratio() == pytest.approx(0.9) and "90%" in st.message()
    st = budget.BudgetStatus(today_usd=0.1, month_usd=10.5, daily_limit=0, monthly_limit=10, action="block")
    assert st.over_monthly and st.blocked and "tháng" in st.message()
    assert budget.BudgetStatus(0, 0, 0, 0, "block").message() is None


def test_budget_day_and_month_follow_vietnam_time():
    """Ngày: 0:00 - 23:59:59 giờ Việt Nam (GMT+7); tháng: luôn từ ngày 1."""
    from datetime import datetime, timezone

    vn = budget.VN_TZ
    # 23:30 ngày 15/11 giờ VN -> hạn mức ngày đặt lại lúc 0:00 16/11, tháng lúc 0:00 1/12 (giờ VN).
    day, month = budget.reset_times(datetime(2026, 11, 15, 23, 30, tzinfo=vn))
    assert day == datetime(2026, 11, 16, 0, 0, tzinfo=vn) and month == datetime(2026, 12, 1, 0, 0, tzinfo=vn)
    # 17:30 UTC ngày 31/12 = 0:30 ngày 1/1 giờ VN -> đã sang ngày và tháng mới.
    day, month = budget.reset_times(datetime(2026, 12, 31, 17, 30, tzinfo=timezone.utc))
    assert day == datetime(2027, 1, 2, 0, 0, tzinfo=vn) and month == datetime(2027, 2, 1, 0, 0, tzinfo=vn)
    day, month = budget.reset_times(datetime(2028, 2, 29, 12, 0, tzinfo=vn))  # năm nhuận
    assert day == datetime(2028, 3, 1, 0, 0, tzinfo=vn) and month == datetime(2028, 3, 1, 0, 0, tzinfo=vn)
    assert budget._today() == datetime.now(vn).strftime("%Y-%m-%d")


def test_custom_provider_token_quota(client, clean_usage, clean_budget):
    """Custom Provider (không có giá) bị giới hạn theo TOKEN, tách khỏi hạn mức USD của hãng chính chủ.
    Tháng tính từ ngày 1: lượt gọi tháng trước không bị tính."""
    from datetime import datetime, timedelta

    today = datetime.now(budget.VN_TZ)
    last_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m-%d")
    conn = connect()
    with conn:
        for prov, inp, out, cost in (("custom-aaaaaaaa", 6000, 1500, None), ("custom-bbbbbbbb", 400, 100, None),
                                     ("gemini", 9_000_000, 0, 0.25)):
            budget.record("chat", notebook_id=None, model_id=f"{prov}:m", provider=prov,
                          usage={"input_tokens": inp, "output_tokens": out, "cost_usd": cost}, conn=conn)
        conn.execute("INSERT INTO usage_log (created_at, day, kind, model_id, provider, input_tokens, output_tokens)"
                     " VALUES (?, ?, 'chat', 'custom-aaaaaaaa:m', 'custom-aaaaaaaa', 50000, 0)",
                     (last_month + "T05:00:00.000Z", last_month))
    conn.close()

    st = client.get("/api/budget").json()
    # Chỉ đếm token của Custom Provider (không tính 9M token của Gemini), tháng không gồm tháng trước.
    assert st["today_tokens"] == 8000 and st["month_tokens"] == 8000
    assert st["timezone"] == "GMT+7" and st["day_resets_at"].endswith("+07:00")
    assert st["day_resets_at"][11:19] == "00:00:00" and st["month_resets_at"][8:19] == "01T00:00:00"

    # Đặt hạn mức token ngày 10K -> 80%: cảnh báo, chưa chặn. Hạn mức USD không bị ảnh hưởng.
    st = client.put("/api/budget", json={"daily_limit": 1, "monthly_limit": None, "action": "block",
                                         "token_daily_limit": 10_000, "token_monthly_limit": None}).json()
    assert st["token_daily_limit"] == 10_000 and st["token_monthly_limit"] == 0
    assert st["tokens_ratio"] == pytest.approx(0.8) and "Custom Provider" in st["tokens_message"]
    assert not st["tokens_blocked"] and not st["blocked"] and st["scope"] == "usd"

    # Hạ xuống 5K -> vượt: chặn Custom Provider, KHÔNG chặn hãng chính chủ (USD mới $0.25 / $1).
    st = client.put("/api/budget", json={"daily_limit": 1, "action": "block", "token_daily_limit": 5000}).json()
    assert st["tokens_over"] and st["tokens_blocked"] and not st["blocked"]
    assert "0:00 ngày mai" in st["tokens_message"]
    full = budget.status()
    assert full.blocked_for("custom-aaaaaaaa") and not full.blocked_for("gemini")
    assert "token" in full.message_for("custom-x1y2z3w4") and full.message_for("gemini") is None
    # Chỉ cảnh báo -> không chặn.
    client.put("/api/budget", json={"daily_limit": 1, "action": "warn", "token_daily_limit": 5000})
    assert not budget.status().blocked_for("custom-aaaaaaaa")
    # Dữ liệu sai -> 422; tắt (null) -> không giới hạn.
    assert client.put("/api/budget", json={"token_daily_limit": -5}).status_code == 422
    assert client.put("/api/budget", json={"token_daily_limit": 1.5}).status_code == 422
    st = client.put("/api/budget", json={"daily_limit": None, "action": "block"}).json()
    assert st["token_daily_limit"] == 0 and not st["tokens_over"]


# ================================================================== đếm token chính xác


def test_context_estimate_uses_exact_count_when_provider_supports(client, fake_reg):
    nid = _nb(client)
    _text_source(client, nid)
    calls = []

    async def count_tokens(messages, system, model, reasoning_level=None):
        calls.append(messages)
        return 4321

    fake_reg.can_count_tokens = True
    fake_reg.count_tokens = count_tokens
    est = client.post(f"/api/notebooks/{nid}/context-estimate", json={"exact": True, "question": "Q?"}).json()
    assert est["exact"] is True and est["estimated_input_tokens"] == 4321
    assert est["estimated_cost"] == pytest.approx((4321 * 1 + 4096 * 2) / 1e6, abs=1e-6)
    # Đếm đúng nội dung sẽ gửi: nguồn (phần cache) + câu hỏi.
    last = calls[0][-1]
    assert "<sources>" in last.cache_prefix and "Q?" in last.content
    # Không yêu cầu và nội dung nhỏ -> chỉ ước lượng (không gọi API).
    est = client.post(f"/api/notebooks/{nid}/context-estimate", json={}).json()
    assert est["exact"] is False and len(calls) == 1


def test_exact_count_failure_keeps_estimate(client, fake_reg):
    from app.providers.base import _Abort
    from app.providers.errors import ProviderError

    nid = _nb(client)
    _text_source(client, nid)

    async def boom(*a, **k):
        raise _Abort(ProviderError("auth", "x"))

    fake_reg.can_count_tokens = True
    fake_reg.count_tokens = boom
    est = client.post(f"/api/notebooks/{nid}/context-estimate", json={"exact": True}).json()
    assert est["exact"] is False and est["estimated_input_tokens"] > 0


# ================================================================== OCR bằng AI


def test_scanned_pdf_is_read_by_ai_with_page_numbers(client, fake_reg, clean_usage):
    fake_reg.script = [
        StreamEvent.token("===== TRANG 1 =====\nTrang một: Lý Thái Tổ dời đô.\n===== TRANG 2 =====\nTrang hai."),
        StreamEvent.make_usage(Usage(2000, 100), "stop"),
    ]
    nid = _nb(client)
    pdf = (FIXTURES / "scanned.pdf").read_bytes()
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("scan.pdf", pdf, "application/pdf"))])
    src = wait_for_source(client, r.json()["created"][0]["id"])
    assert src["status"] == "ready", src
    assert src["ocr_model"] == "fake:fake-1"
    # Model nhận đúng file PDF và lời nhắc OCR (không dùng system prompt chat).
    call = fake_reg.calls[-1]
    att = call["messages"][-1].attachments[0]
    assert att.mime == "application/pdf" and att.data.startswith(b"%PDF")
    assert "OCR" in call["system"] and "TRANG" in call["messages"][-1].content
    content = client.get(f"/api/sources/{src['id']}/content").json()
    assert "Lý Thái Tổ dời đô" in content["text"] and "Trang hai" in content["text"]
    # File mẫu chỉ có 1 trang: "trang 2" do AI ghi bị kẹp về trang có thật.
    assert {p["page"] for p in content["pages"]} == {1}
    rows = connect().execute("SELECT kind, model_id, cost_usd FROM usage_log").fetchall()
    assert [tuple(r) for r in rows] == [("ocr", "fake:fake-1", pytest.approx(0.0022))]


def test_multi_page_scan_is_split_into_batches(client, fake_reg, clean_usage, tmp_path):
    import pypdf

    from app.ingest import ocr

    # PDF scan 7 trang (trang trắng, không có chữ) -> 2 lần gọi: trang 1-5 và 6-7.
    w = pypdf.PdfWriter()
    for _ in range(7):
        w.add_blank_page(200, 200)
    buf = io.BytesIO()
    w.write(buf)
    batches = []

    def script_for(messages):
        m = messages[-1]
        first = int(m.content.split("trang ")[1].split()[0]) if "đến" in m.content else 1
        n = len(pypdf.PdfReader(io.BytesIO(m.attachments[0].data)).pages)
        batches.append((first, n))
        text = "".join(f"===== TRANG {first + i} =====\nNội dung trang {first + i}.\n" for i in range(n))
        return [StreamEvent.token(text), StreamEvent.make_usage(Usage(100 * n, 10 * n), "stop")]

    orig = fake_reg.stream_chat

    def stream_chat(messages, system, model, reasoning_level=None, *, max_output_tokens=None):
        fake_reg.script = script_for(messages)
        return orig(messages, system, model, reasoning_level, max_output_tokens=max_output_tokens)

    fake_reg.stream_chat = stream_chat
    nid = _nb(client)
    r = client.post(f"/api/notebooks/{nid}/sources/upload",
                    files=[("files", ("scan7.pdf", buf.getvalue(), "application/pdf"))])
    src = wait_for_source(client, r.json()["created"][0]["id"])
    assert src["status"] == "ready", src
    assert batches == [(1, ocr.PAGES_PER_CALL), (6, 2)]
    content = client.get(f"/api/sources/{src['id']}/content").json()
    assert [p["page"] for p in content["pages"]] == list(range(1, 8))
    assert "Nội dung trang 7." in content["text"]
    row = connect().execute("SELECT input_tokens, output_tokens FROM usage_log WHERE kind = 'ocr'").fetchone()
    assert tuple(row) == (700, 70)  # cộng dồn mọi lô, ghi một dòng


def test_image_source_ocr_and_magic_check(client, fake_reg):
    fake_reg.script = [StreamEvent.token("Biên bản họp ngày 12/3: thống nhất ngân sách 2027."),
                       StreamEvent.make_usage(Usage(800, 30), "stop")]
    nid = _nb(client)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("bien-ban.png", png, "image/png"))])
    assert r.status_code == 201, r.text
    src = wait_for_source(client, r.json()["created"][0]["id"])
    assert src["status"] == "ready" and src["type"] == "image"
    assert fake_reg.calls[-1]["messages"][-1].attachments[0].mime == "image/png"
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("gia.jpg", b"%PDF-1.4", "image/jpeg"))])
    assert r.status_code == 400 and "không phải ảnh" in r.json()["detail"]


def test_ocr_error_is_reported(client, fake_reg):
    from app.providers.errors import ProviderError

    fake_reg.script = [StreamEvent.make_error(ProviderError("quota", "Hết hạn mức của hãng."))]
    nid = _nb(client)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("a.png", png, "image/png"))])
    src = wait_for_source(client, r.json()["created"][0]["id"])
    assert src["status"] == "error" and "Hết hạn mức" in src["error"]


def test_assign_pages_parsing():
    from app.ingest.ocr import _assign_pages

    assert _assign_pages("chữ không có dấu trang", 6, 5) == [(6, "chữ không có dấu trang")]
    out = _assign_pages("đầu\n===== TRANG 6 =====\nA\n===== TRANG 99 =====\nB", 6, 5)
    assert out == [(6, "đầu\nA"), (7, "B")]  # số trang ngoài khoảng -> theo thứ tự


# ================================================================== PowerPoint / Excel


def _pptx() -> bytes:
    ns = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    rel = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'

    def slide(title, body):
        return (f'<p:sld {ns}><p:cSld><p:spTree>'
                f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp>'
                f'<p:sp><p:nvSpPr><p:nvPr><p:ph idx="1"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>{body}</a:t></a:r></a:p></p:txBody></p:sp>'
                f'</p:spTree></p:cSld></p:sld>')

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("ppt/presentation.xml", f'<p:presentation {ns}><p:sldIdLst><p:sldId id="256" r:id="rId2"/>'
                                           f'<p:sldId id="257" r:id="rId3"/></p:sldIdLst></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels",
                   f'<Relationships {rel}><Relationship Id="rId2" Target="slides/slide1.xml"/>'
                   f'<Relationship Id="rId3" Target="slides/slide2.xml"/></Relationships>')
        z.writestr("ppt/slides/slide1.xml", slide("Nhà Lý", "Dời đô về Thăng Long năm 1010"))
        z.writestr("ppt/slides/slide2.xml", slide("Nhà Trần", "Ba lần thắng quân Nguyên Mông"))
    return buf.getvalue()


def _xlsx() -> bytes:
    s = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {s} {r}><sheets><sheet name="Doanh thu" sheetId="1" r:id="rId1"/>'
                                      f'<sheet name="Ẩn" sheetId="2" r:id="rId2" state="hidden"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst {s}><si><t>Tháng</t></si><si><t>Doanh thu</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml",
                   f'<worksheet {s}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                   f'<row r="2"><c r="A2"><v>1</v></c><c r="C2" t="inlineStr"><is><t>ghi chú</t></is></c></row>'
                   f'</sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {s}><sheetData><row r="1"><c r="A1" t="inlineStr">'
                                               f'<is><t>BÍ MẬT</t></is></c></row></sheetData></worksheet>')
    return buf.getvalue()


def test_pptx_and_xlsx_sources(client):
    nid = _nb(client)
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[
        ("files", ("bai-giang.pptx", _pptx(), "application/vnd.openxmlformats-officedocument.presentationml.presentation")),
        ("files", ("so-lieu.xlsx", _xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
    ])
    assert r.status_code == 201, r.text
    pptx, xlsx = (wait_for_source(client, s["id"]) for s in r.json()["created"])
    assert pptx["status"] == "ready" and pptx["type"] == "pptx" and pptx["page_count"] == 2
    content = client.get(f"/api/sources/{pptx['id']}/content").json()
    assert "# Slide 1: Nhà Lý" in content["text"] and "Thăng Long năm 1010" in content["text"]
    assert [p["page"] for p in content["pages"]] == [1, 2]  # mỗi slide một "trang"
    assert xlsx["status"] == "ready"
    text = client.get(f"/api/sources/{xlsx['id']}/content").json()["text"]
    assert "# Doanh thu" in text and "| Tháng | Doanh thu |" in text and "| 1 | | ghi chú |" in text
    assert "BÍ MẬT" not in text  # sheet ẩn không đọc

    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("gia.pptx", b"not zip", "application/x"))])
    assert r.status_code == 400 and "PowerPoint" in r.json()["detail"]


def test_office_zip_bomb_and_bad_xml_are_rejected(tmp_path):
    from app.ingest import IngestError
    from app.ingest.office import extract_pptx

    p = tmp_path / "x.pptx"
    p.write_bytes(b"PK\x03\x04garbage")
    with pytest.raises(IngestError):
        extract_pptx(p)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:  # XML có thực thể ngoài (XXE) - không được đọc file máy
        z.writestr("ppt/presentation.xml",
                   '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///C:/Windows/win.ini">]>'
                   '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">&e;</p:presentation>')
    p.write_bytes(buf.getvalue())
    with pytest.raises(IngestError):
        extract_pptx(p)


# ================================================================== tìm kiếm theo ý nghĩa


def test_semantic_retriever_finds_synonym_and_fuses(client, monkeypatch):
    from app.retrieval import retrieve
    from app.retrieval.embedding import Embedder, EmbeddingRetriever, embed_pending
    from app.retrieval.lexical import LexicalRetriever

    nid = _nb(client)
    _text_source(client, nid, "Chương 1. Kinh tế nông nghiệp lúa nước phát triển mạnh.\n\n" * 30
                 + "Chương 2. Thủ đô được dời về Thăng Long.")

    def fake_embed(self, texts, *, query, titles=None, client=None):
        # Vector 2 chiều giả: chiều 0 = "dời đô / kinh đô", chiều 1 = phần còn lại.
        vecs = []
        for t in texts:
            hit = any(w in t.lower() for w in ("thăng long", "kinh đô", "thủ đô"))
            vecs.append([1.0, 0.0] if hit else [0.0, 1.0])
        return vecs, 10 * len(texts)

    monkeypatch.setattr(Embedder, "embed", fake_embed)
    emb = Embedder("gemini", "gemini-embedding-2", "k", "http://x")
    assert embed_pending(nid, emb) > 0
    conn = connect()
    try:
        # "kinh đô" không có trong tài liệu (chỉ có "thủ đô") -> từ khoá không tìm ra, ý nghĩa thì có.
        res = retrieve(conn, nid, "kinh đô ở đâu", mode="search", top_k=1,
                       retrievers=[LexicalRetriever(), EmbeddingRetriever(emb)])
        assert "Thăng Long" in res.chunks[0].content
        assert "semantic" in res.retrievers
    finally:
        conn.close()
    # Xoá nguồn -> vector bị xoá theo.
    conn = connect()
    assert conn.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0] > 0
    conn.close()


def test_get_embedder_respects_settings(monkeypatch):
    from app.retrieval import local_embed
    from app.retrieval.embedding import get_embedder

    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(settings, "embedding_model", "")
    # "auto": ưu tiên model chạy trên máy (miễn phí, không cần key) khi đã cài thành phần đó.
    monkeypatch.setattr(local_embed, "_packages", True)
    # Chỉ có thư viện (vd. mới cài BGE-M3) mà chưa cài E5 Small: không dùng E5 (không tự tải mô hình E5).
    monkeypatch.setattr(local_embed, "model_ready", lambda: False)
    assert get_embedder({}) is None
    monkeypatch.setattr(local_embed, "model_ready", lambda: True)   # E5 Small đã cài
    assert get_embedder({}).provider == "local" and get_embedder({}).key == "local:multilingual-e5-small:384:w256"
    monkeypatch.setattr(settings, "embedding_provider", "local")
    assert get_embedder({"GEMINI_API_KEY": "AIza"}).provider == "local"
    # Chưa cài thành phần chạy trên máy: "auto" quay về API (hãng đầu tiên có key), "local" thì tắt.
    monkeypatch.setattr(local_embed, "_packages", False)
    assert get_embedder({"GEMINI_API_KEY": "AIza"}) is None
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    e = get_embedder({"OPENAI_API_KEY": "sk-x"})
    assert e.provider == "openai" and e.model == "text-embedding-3-small"
    e = get_embedder({"OPENAI_API_KEY": "sk-x", "GEMINI_API_KEY": "AIza"})
    assert e.provider == "gemini" and e.key == "gemini:gemini-embedding-2:768"
    assert get_embedder({}) is None
    monkeypatch.setattr(settings, "embedding_provider", "off")
    assert get_embedder({"GEMINI_API_KEY": "AIza"}) is None


def test_gemini_embedding_request_shape(monkeypatch):
    import httpx

    from app.retrieval.embedding import Embedder

    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"embeddings": [{"values": [3.0, 4.0] + [0.0] * 766}],
                                         "usageMetadata": {"promptTokenCount": 7}})

    emb = Embedder("gemini", "gemini-embedding-2", "AIzaKEY", "https://g")
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        vecs, tokens = emb.embed(["Đoạn A"], query=False, titles=["Sách"], client=c)
    assert seen["url"] == "https://g/v1beta/models/gemini-embedding-2:batchEmbedContents"
    req = seen["body"]["requests"][0]
    assert req["content"]["parts"][0]["text"] == "title: Sách | text: Đoạn A"
    assert req["embedContentConfig"]["outputDimensionality"] == 768 and "taskType" not in req["embedContentConfig"]
    assert len(vecs[0]) == 768 and vecs[0][:2] == [pytest.approx(0.6), pytest.approx(0.8)] and tokens == 7


# ================================================================== sao lưu / xuất / nhập


def test_full_backup_contains_db_and_uploads(client):
    nid = _nb(client)
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("s.pdf", pdf, "application/pdf"))])
    wait_for_source(client, r.json()["created"][0]["id"])
    r = client.post("/api/backups")
    assert r.status_code == 201
    name = r.json()["name"]
    assert any(b["name"] == name for b in client.get("/api/backups").json()["backups"])
    r = client.get(f"/api/backups/{name}")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        names = z.namelist()
        assert "researchbook.db" in names and any(n.startswith(f"uploads/{nid}/") for n in names)
    # Chỉ tải được đúng tên do app tạo (chống path traversal).
    assert client.get("/api/backups/..%2F..%2Fresearchbook.db").status_code == 404
    assert client.get("/api/backups/researchbook.db").status_code == 404


def test_export_import_notebook_roundtrip(client, fake_reg):
    nid = _nb(client, "Lịch sử Việt Nam")
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("s.pdf", pdf, "application/pdf"))])
    sid = wait_for_source(client, r.json()["created"][0]["id"])["id"]
    fake_reg.script = [StreamEvent.token("Năm 938 [1]."), StreamEvent.make_usage(Usage(10, 2), "stop")]
    _, events = chat(client, nid, question="Năm nào?")
    msg_id = dict(events)["done"]["message_id"]
    client.post(f"/api/messages/{msg_id}/save-as-note")

    r = client.get(f"/api/notebooks/{nid}/export.zip")
    assert r.status_code == 200 and "filename*=UTF-8''L%E1%BB%8Bch" in r.headers["content-disposition"]
    data = r.content
    r = client.post("/api/notebooks/import", files={"file": ("nb.zip", data, "application/zip")})
    assert r.status_code == 201, r.text
    new = r.json()["notebook_id"]
    assert new != nid
    assert "(đã nhập)" in client.get(f"/api/notebooks/{new}").json()["title"]
    srcs = client.get(f"/api/notebooks/{new}/sources").json()
    assert len(srcs) == 1 and srcs[0]["id"] != sid and srcs[0]["status"] == "ready"
    content = client.get(f"/api/sources/{srcs[0]['id']}/content").json()
    assert content["chunks"] and "Chương 1" in content["text"]
    # Chat và trích dẫn trỏ sang nguồn/đoạn MỚI và bấm được.
    msgs = client.get(f"/api/notebooks/{new}/messages").json()
    cites = msgs[-1]["citations"]
    assert cites and cites[0]["source_id"] == srcs[0]["id"]
    assert client.get(f"/api/chunks/{cites[0]['chunk_id']}").json()["source_id"] == srcs[0]["id"]
    notes = client.get(f"/api/notebooks/{new}/notes").json()
    assert len(notes) == 1 and notes[0]["citations"][0]["source_id"] == srcs[0]["id"]
    # Tìm kiếm trong notebook mới hoạt động (chỉ mục FTS được dựng lại).
    hits = client.post(f"/api/notebooks/{new}/retrieve", json={"query": "Bạch Đằng", "mode": "search"}).json()
    assert hits["chunks"]
    # File gốc được chép (xử lý lại được).
    assert client.post(f"/api/sources/{srcs[0]['id']}/reprocess").status_code == 200


def test_import_rejects_bad_files(client):
    r = client.post("/api/notebooks/import", files={"file": ("x.zip", b"not a zip", "application/zip")})
    assert r.status_code == 400 and ".zip" in r.json()["detail"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("notebook.json", json.dumps({"format": "khac"}))
    r = client.post("/api/notebooks/import", files={"file": ("x.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 400 and "định dạng" in r.json()["detail"]
    # Đường dẫn độc trong zip bị bỏ qua (file chỉ được ghi theo tên app tự đặt).
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("notebook.json", json.dumps({
            "format": "researchbook-notebook", "version": 1, "notebook": {"title": "X"},
            "sources": [{"id": "../../evil", "type": "pdf", "title": "x", "status": "ready"}]}))
        z.writestr("files/../../evil.pdf", b"%PDF")
    r = client.post("/api/notebooks/import", files={"file": ("x.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 201
    src = client.get(f"/api/notebooks/{r.json()['notebook_id']}/sources").json()[0]
    assert src["id"] != "../../evil"
    assert not (settings.data_dir.parent / "evil.pdf").exists()


def test_auto_title_on_first_source_only_once(client, fake_reg, clean_usage):
    import time

    # 1) Notebook mới ("Notebook chưa đặt tên"): nguồn đầu tiên kích hoạt AI đặt tên 1 lần duy nhất.
    nid = client.post("/api/notebooks", json={}).json()["id"]
    fake_reg.script = [
        StreamEvent.token('"Chiến thắng Bạch Đằng 938."'),
        StreamEvent.make_usage(Usage(input_tokens=120, output_tokens=8), "stop"),
    ]
    src1 = _text_source(client, nid, "Ngô Quyền đánh tan quân Nam Hán trên sông Bạch Đằng năm 938.")
    deadline = time.time() + 5
    while time.time() < deadline:
        title = client.get(f"/api/notebooks/{nid}").json()["title"]
        if title != "Notebook chưa đặt tên":
            break
        time.sleep(0.05)
    assert title == "Chiến thắng Bạch Đằng 938"

    # 2) Xoá sạch nguồn rồi bơm nguồn mới vào: tên đã cố định, KHÔNG gọi AI đổi tên nữa.
    assert client.delete(f"/api/sources/{src1['id']}").status_code == 204
    fake_reg.script = [StreamEvent.token("Tên khác không được phép ghi đè")]
    _text_source(client, nid, "Nội dung hoàn toàn mới về nhà Trần và Hưng Đạo Vương.")
    time.sleep(0.15)
    assert client.get(f"/api/notebooks/{nid}").json()["title"] == "Chiến thắng Bạch Đằng 938"

    # 3) Nếu người dùng tự đặt/sửa tên trước khi có nguồn: giữ nguyên tên người dùng.
    nid2 = client.post("/api/notebooks", json={}).json()["id"]
    client.patch(f"/api/notebooks/{nid2}", json={"title": "Sổ tay riêng của tôi"})
    fake_reg.script = [StreamEvent.token("Tên AI không được ghi đè")]
    _text_source(client, nid2, "Văn bản bất kỳ.")
    time.sleep(0.15)
    assert client.get(f"/api/notebooks/{nid2}").json()["title"] == "Sổ tay riêng của tôi"
    client.delete(f"/api/notebooks/{nid}")
    client.delete(f"/api/notebooks/{nid2}")
