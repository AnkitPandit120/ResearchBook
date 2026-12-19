"""Ngân sách chi tiêu API: ghi lại chi phí mỗi lần gọi AI và chặn/cảnh báo khi vượt hạn mức.

Đặt trên web (Cài đặt → Chi phí & sao lưu), lưu trong database và có hiệu lực ngay. Khi chưa
đặt trên web, dùng giá trị trong backend/.env (USD, 0 = không giới hạn):
    BUDGET_DAILY_USD=1
    BUDGET_MONTHLY_USD=10
    BUDGET_ACTION=block      # block: không gọi AI khi đã vượt | warn: vẫn gọi, chỉ cảnh báo

Chi phí là ƯỚC TÍNH theo giá trong models.json và số token hãng báo về. Model chưa có giá
không được tính (cost_usd = NULL) - giao diện nói rõ điều này. Chốt chặn chắc chắn nhất vẫn là
giới hạn chi tiêu đặt ngay trên trang quản lý của hãng.

Hạn mức token cho nhà cung cấp tuỳ chỉnh (Custom Provider - cổng API bên thứ 3): các cổng này không
có bảng giá nên được giới hạn theo SỐ TOKEN (vào + ra, cộng chung mọi nhà cung cấp tuỳ chỉnh). Hạn
mức USD chỉ áp dụng cho hãng chính chủ; hạn mức token chỉ áp dụng cho Custom Provider.

"Ngày" tính theo giờ Việt Nam (GMT+7): từ 0:00 tới 23:59:59, đặt lại lúc 0:00. "Tháng" luôn tính từ
ngày 1 của tháng (dù hạn mức được bật giữa tháng), đặt lại lúc 0:00 ngày 1 tháng sau.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import settings
from ..db import connect, now_iso
from ..i18n import current, tr

SETTINGS_KEY = "budget"
MAX_LIMIT_USD = 100_000.0
MAX_LIMIT_TOKENS = 1_000_000_000_000
VN_TZ = timezone(timedelta(hours=7), "GMT+7")
CUSTOM_PREFIX = "custom-"


def is_custom_provider(provider: str | None) -> bool:
    """Nhà cung cấp tuỳ chỉnh (id "custom-..."): giới hạn theo token thay vì USD."""
    return str(provider or "").startswith(CUSTOM_PREFIX)


@dataclass(frozen=True)
class BudgetConfig:
    daily_limit: float      # 0 = không giới hạn
    monthly_limit: float
    action: str             # block | warn
    source: str             # "web" (đặt trên trang Cài đặt) | "env" (backend/.env, mặc định)
    token_daily_limit: int = 0      # Custom Provider, token vào + ra; 0 = không giới hạn
    token_monthly_limit: int = 0


def config(conn: sqlite3.Connection | None = None) -> BudgetConfig:
    """Hạn mức đang áp dụng: đặt trên web nếu có, không thì theo backend/.env."""
    own = conn is None
    conn = conn or connect()
    try:
        try:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (SETTINGS_KEY,)).fetchone()
        except sqlite3.OperationalError:  # bảng chưa có (migration chưa chạy)
            row = None
    finally:
        if own:
            conn.close()
    if row is not None:
        try:
            v = json.loads(row["value"])
            return BudgetConfig(
                daily_limit=_limit(v.get("daily_limit")),
                monthly_limit=_limit(v.get("monthly_limit")),
                action=v.get("action") if v.get("action") in ("block", "warn") else "block",
                source="web",
                token_daily_limit=_token_limit(v.get("token_daily_limit")),
                token_monthly_limit=_token_limit(v.get("token_monthly_limit")),
            )
        except (ValueError, AttributeError, TypeError):
            pass
    return BudgetConfig(settings.budget_daily_usd, settings.budget_monthly_usd, settings.budget_action, "env")


def _limit(v: Any) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v <= 0:
        return 0.0
    return float(min(v, MAX_LIMIT_USD))


def _token_limit(v: Any) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < 1:
        return 0
    return int(min(v, MAX_LIMIT_TOKENS))


def save_config(daily_limit: float | None, monthly_limit: float | None, action: str,
                token_daily_limit: int | None = None, token_monthly_limit: int | None = None) -> BudgetConfig:
    """Lưu hạn mức đặt trên web (None/0 = không giới hạn). Có hiệu lực ngay."""
    if action not in ("block", "warn"):
        raise ValueError(tr("action phải là block hoặc warn"))
    value = {"daily_limit": _limit(daily_limit), "monthly_limit": _limit(monthly_limit), "action": action,
             "token_daily_limit": _token_limit(token_daily_limit),
             "token_monthly_limit": _token_limit(token_monthly_limit)}
    conn = connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (SETTINGS_KEY, json.dumps(value), now_iso()),
            )
    finally:
        conn.close()
    return config()


@dataclass
class BudgetStatus:
    today_usd: float
    month_usd: float
    daily_limit: float
    monthly_limit: float
    action: str
    source: str = "env"
    today_tokens: int = 0           # Custom Provider: token vào + ra hôm nay / tháng này
    month_tokens: int = 0
    token_daily_limit: int = 0
    token_monthly_limit: int = 0

    # ---- USD: hãng chính chủ ---------------------------------------------------------

    @property
    def over_daily(self) -> bool:
        return self.daily_limit > 0 and self.today_usd >= self.daily_limit

    @property
    def over_monthly(self) -> bool:
        return self.monthly_limit > 0 and self.month_usd >= self.monthly_limit

    @property
    def over(self) -> bool:
        return self.over_daily or self.over_monthly

    @property
    def blocked(self) -> bool:
        return self.over and self.action == "block"

    def ratio(self) -> float:
        """Tỉ lệ đã dùng của hạn mức gần chạm nhất (0..1+)."""
        r = 0.0
        if self.daily_limit > 0:
            r = max(r, self.today_usd / self.daily_limit)
        if self.monthly_limit > 0:
            r = max(r, self.month_usd / self.monthly_limit)
        return r

    def message(self) -> str | None:
        if not self.over:
            if self.ratio() >= 0.8:
                return tr("Đã dùng {pct}% ngân sách API (hôm nay ≈ {today}, tháng này ≈ {month}).",
                          pct=_pct(self.ratio()), today=usd(self.today_usd), month=usd(self.month_usd))
            return None
        day = {"day_used": usd(self.today_usd), "day_limit": f"${self.daily_limit:g}"}
        month = {"month_used": usd(self.month_usd), "month_limit": f"${self.monthly_limit:g}"}
        if self.over_daily and self.over_monthly:
            head = tr("Đã vượt ngân sách API ngày ({day_used} / {day_limit}) và tháng ({month_used} / {month_limit}).",
                      **day, **month)
        elif self.over_daily:
            head = tr("Đã vượt ngân sách API ngày ({day_used} / {day_limit}).", **day)
        else:
            head = tr("Đã vượt ngân sách API tháng ({month_used} / {month_limit}).", **month)
        if self.action == "block":
            if self.over_monthly:
                return _join(head, tr("ResearchBook tạm dừng gọi AI tới 0:00 ngày 1 tháng sau (giờ Việt Nam). Muốn "
                                      "tiếp tục ngay, hãy tăng hoặc tắt hạn mức trong Cài đặt → Chi phí & sao lưu."))
            return _join(head, tr("ResearchBook tạm dừng gọi AI tới 0:00 ngày mai (giờ Việt Nam). Muốn tiếp tục ngay, "
                                  "hãy tăng hoặc tắt hạn mức trong Cài đặt → Chi phí & sao lưu."))
        return _join(head, tr("(Đang ở chế độ chỉ cảnh báo: vẫn tiếp tục gọi AI.)"))

    # ---- token: Custom Provider ------------------------------------------------------

    @property
    def tokens_over_daily(self) -> bool:
        return self.token_daily_limit > 0 and self.today_tokens >= self.token_daily_limit

    @property
    def tokens_over_monthly(self) -> bool:
        return self.token_monthly_limit > 0 and self.month_tokens >= self.token_monthly_limit

    @property
    def tokens_over(self) -> bool:
        return self.tokens_over_daily or self.tokens_over_monthly

    @property
    def tokens_blocked(self) -> bool:
        return self.tokens_over and self.action == "block"

    def tokens_ratio(self) -> float:
        r = 0.0
        if self.token_daily_limit > 0:
            r = max(r, self.today_tokens / self.token_daily_limit)
        if self.token_monthly_limit > 0:
            r = max(r, self.month_tokens / self.token_monthly_limit)
        return r

    def tokens_message(self) -> str | None:
        if not self.tokens_over:
            if self.tokens_ratio() >= 0.8:
                return tr("Đã dùng {pct}% hạn mức token của Custom Provider (hôm nay {today}, tháng này {month} token).",
                          pct=_pct(self.tokens_ratio()), today=tokens(self.today_tokens),
                          month=tokens(self.month_tokens))
            return None
        day = {"day_used": tokens(self.today_tokens), "day_limit": tokens(self.token_daily_limit)}
        month = {"month_used": tokens(self.month_tokens), "month_limit": tokens(self.token_monthly_limit)}
        if self.tokens_over_daily and self.tokens_over_monthly:
            head = tr("Đã vượt hạn mức token của Custom Provider ngày ({day_used} / {day_limit} token) và tháng "
                      "({month_used} / {month_limit} token).", **day, **month)
        elif self.tokens_over_daily:
            head = tr("Đã vượt hạn mức token của Custom Provider ngày ({day_used} / {day_limit} token).", **day)
        else:
            head = tr("Đã vượt hạn mức token của Custom Provider tháng ({month_used} / {month_limit} token).", **month)
        if self.action == "block":
            if self.tokens_over_monthly:
                return _join(head, tr("ResearchBook tạm dừng gọi các nhà cung cấp tuỳ chỉnh tới 0:00 ngày 1 tháng sau "
                                      "(giờ Việt Nam). Muốn tiếp tục ngay, hãy tăng hoặc tắt hạn mức token trong Cài "
                                      "đặt → Chi phí & sao lưu."))
            return _join(head, tr("ResearchBook tạm dừng gọi các nhà cung cấp tuỳ chỉnh tới 0:00 ngày mai (giờ Việt "
                                  "Nam). Muốn tiếp tục ngay, hãy tăng hoặc tắt hạn mức token trong Cài đặt → Chi phí & "
                                  "sao lưu."))
        return _join(head, tr("(Đang ở chế độ chỉ cảnh báo: vẫn tiếp tục gọi AI.)"))

    # ---- theo nhà cung cấp của lượt gọi ---------------------------------------------

    def blocked_for(self, provider: str | None) -> bool:
        """Lượt gọi tới nhà cung cấp này có bị chặn không: Custom Provider xét hạn mức token,
        hãng chính chủ xét hạn mức USD."""
        return self.tokens_blocked if is_custom_provider(provider) else self.blocked

    def message_for(self, provider: str | None) -> str | None:
        return self.tokens_message() if is_custom_provider(provider) else self.message()

    def as_dict(self, provider: str | None = None) -> dict[str, Any]:
        """over / blocked / ratio / message theo phạm vi của provider (mặc định: USD của hãng chính
        chủ); các trường tokens_* luôn là hạn mức token của Custom Provider."""
        in_tokens = is_custom_provider(provider)
        day_reset, month_reset = reset_times()
        return {
            "today_usd": round(self.today_usd, 6),
            "month_usd": round(self.month_usd, 6),
            "daily_limit": self.daily_limit,
            "monthly_limit": self.monthly_limit,
            "action": self.action,
            "source": self.source,
            "today_tokens": self.today_tokens,
            "month_tokens": self.month_tokens,
            "token_daily_limit": self.token_daily_limit,
            "token_monthly_limit": self.token_monthly_limit,
            "scope": "tokens" if in_tokens else "usd",
            "over": self.tokens_over if in_tokens else self.over,
            "blocked": self.blocked_for(provider),
            "ratio": round(self.tokens_ratio() if in_tokens else self.ratio(), 4),
            "message": self.message_for(provider),
            "tokens_over": self.tokens_over,
            "tokens_blocked": self.tokens_blocked,
            "tokens_ratio": round(self.tokens_ratio(), 4),
            "tokens_message": self.tokens_message(),
            "timezone": "GMT+7",
            "day_resets_at": day_reset.isoformat(),
            "month_resets_at": month_reset.isoformat(),
        }


def _pct(ratio: float) -> str:
    return f"{ratio:.0%}".rstrip("%")

def _join(*sentences: str) -> str:
    """Nối các câu đã dịch (tiếng Trung không cách sau dấu câu)."""
    return ("" if current() == "zh" else " ").join(sentences)


def tokens(n: int) -> str:
    """Số token dễ đọc: 850, 12K, 1.5M."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    if n >= 10_000:
        return f"{round(n / 1_000)}K"
    if n >= 1_000:
        return f"{n / 1_000:.1f}".rstrip("0").rstrip(".") + "K"
    return str(n)


def usd(v: float) -> str:
    """Định dạng số tiền nhỏ dễ đọc: $0.0026, $0.031, $1.25."""
    if v == 0:
        return "$0"
    if v < 0.01:
        return f"${v:.4f}"
    if v < 1:
        return f"${v:.3f}"
    return f"${v:.2f}"


def _now() -> datetime:
    return datetime.now(VN_TZ)


def _today() -> str:
    """Ngày hôm nay theo giờ Việt Nam (GMT+7), bất kể múi giờ của máy."""
    return _now().strftime("%Y-%m-%d")


def reset_times(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Lúc hạn mức ngày / tháng đặt lại: 0:00 ngày mai và 0:00 ngày 1 tháng sau (GMT+7)."""
    now = (now or _now()).astimezone(VN_TZ)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    next_month = (midnight.replace(day=1) + timedelta(days=32)).replace(day=1)
    return midnight + timedelta(days=1), next_month


def status(conn: sqlite3.Connection | None = None) -> BudgetStatus:
    own = conn is None
    conn = conn or connect()
    try:
        today = _today()
        month = today[:7]
        # Tháng luôn tính từ ngày 1 (giờ Việt Nam). Token chỉ đếm các lượt gọi Custom Provider.
        row = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN day = ? THEN cost_usd END), 0) AS d,"
            " COALESCE(SUM(cost_usd), 0) AS m,"
            " COALESCE(SUM(CASE WHEN day = ? AND provider LIKE 'custom-%' THEN input_tokens + output_tokens END), 0)"
            " AS dt,"
            " COALESCE(SUM(CASE WHEN provider LIKE 'custom-%' THEN input_tokens + output_tokens END), 0) AS mt"
            " FROM usage_log WHERE day >= ?",
            (today, today, month + "-01"),
        ).fetchone()
        cfg = config(conn)
        return BudgetStatus(
            today_usd=float(row["d"] or 0), month_usd=float(row["m"] or 0),
            daily_limit=cfg.daily_limit, monthly_limit=cfg.monthly_limit,
            action=cfg.action, source=cfg.source,
            today_tokens=int(row["dt"] or 0), month_tokens=int(row["mt"] or 0),
            token_daily_limit=cfg.token_daily_limit, token_monthly_limit=cfg.token_monthly_limit,
        )
    finally:
        if own:
            conn.close()


def record(kind: str, *, notebook_id: str | None, model_id: str | None, provider: str | None,
           usage: Mapping[str, Any] | None, conn: sqlite3.Connection | None = None) -> None:
    """Ghi một lần gọi AI (kể cả khi lỗi/bị dừng giữa chừng nhưng đã tốn token)."""
    if not usage:
        return
    inp = int(usage.get("input_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    if inp == 0 and out == 0 and usage.get("cost_usd") is None:
        return
    own = conn is None
    conn = conn or connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO usage_log (created_at, day, notebook_id, kind, model_id, provider,"
                " input_tokens, output_tokens, cached_tokens, cost_usd, credits)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (now_iso(), _today(), notebook_id, kind, model_id, provider, inp, out,
                 int(usage.get("cached_input_tokens") or 0), usage.get("cost_usd"), usage.get("credits")),
            )
    finally:
        if own:
            conn.close()


def summary(conn: sqlite3.Connection, days: int = 30, hours: int | None = None) -> dict[str, Any]:
    """Thống kê cho trang "Chi phí": theo ngày (hoặc theo giờ với hours), theo model, theo notebook.

    hours = 24: 24 giờ gần nhất, chia theo từng giờ (giờ Việt Nam). Khi đó mỗi dòng của by_day có
    "hour" = "YYYY-MM-DD HH" và "since" là giờ đầu tiên.
    """
    st = status(conn)
    if hours:
        # created_at là ISO UTC ("...Z"); đổi sang giờ Việt Nam (GMT+7) như hạn mức ngày.
        bucket = "strftime('%Y-%m-%d %H', {col}, '+7 hours')"
        since = conn.execute("SELECT strftime('%Y-%m-%d %H', 'now', '+7 hours', ?)",
                             (f"-{hours - 1} hours",)).fetchone()[0]
        where = bucket.format(col="created_at") + " >= ?"
        where_u = bucket.format(col="u.created_at") + " >= ?"
        select_key = bucket.format(col="created_at") + " AS hour"
        group = "hour"
    else:
        since = conn.execute("SELECT date('now', '+7 hours', ?)", (f"-{max(days - 1, 0)} days",)).fetchone()[0]
        where, where_u, select_key, group = "day >= ?", "u.day >= ?", "day", "day"
    by_day = [dict(r) for r in conn.execute(
        f"SELECT {select_key}, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,"
        f" SUM(output_tokens) AS output_tokens, SUM(cost_usd) AS cost_usd, SUM(credits) AS credits"
        f" FROM usage_log WHERE {where} GROUP BY {group} ORDER BY {group}", (since,))]
    by_model = [dict(r) for r in conn.execute(
        "SELECT model_id, provider, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,"
        " SUM(output_tokens) AS output_tokens, SUM(cached_tokens) AS cached_tokens,"
        " SUM(cost_usd) AS cost_usd, SUM(credits) AS credits,"
        " SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END) AS unpriced_calls"
        f" FROM usage_log WHERE {where} GROUP BY model_id, provider ORDER BY SUM(cost_usd) DESC NULLS LAST",
        (since,))]
    by_kind = [dict(r) for r in conn.execute(
        f"SELECT kind, COUNT(*) AS calls, SUM(cost_usd) AS cost_usd FROM usage_log WHERE {where}"
        " GROUP BY kind ORDER BY kind", (since,))]
    # Gom theo notebook CÒN TỒN TẠI (n.id): mọi lần gọi của notebook đã xoá hoặc không thuộc notebook
    # nào (vd. nút "Chạy thử" trong Cài đặt) rơi vào cùng một nhóm n.id = NULL -> một dòng
    # "Không rõ/Đã xóa" duy nhất, luôn ở cuối. Xoá notebook là tiền của nó tự cộng vào dòng này.
    nb_rows = [dict(r) for r in conn.execute(
        "SELECT n.id AS notebook_id, n.title, COUNT(*) AS calls, SUM(u.cost_usd) AS cost_usd,"
        " SUM(u.credits) AS credits"
        f" FROM usage_log u LEFT JOIN notebooks n ON n.id = u.notebook_id WHERE {where_u}"
        " GROUP BY n.id ORDER BY SUM(u.cost_usd) DESC NULLS LAST, COUNT(*) DESC", (since,))]
    by_notebook = [{**r, "deleted": False} for r in nb_rows if r["notebook_id"] is not None][:20]
    by_notebook += [{**r, "deleted": True} for r in nb_rows if r["notebook_id"] is None]
    return {"budget": st.as_dict(), "days": days, "hours": hours, "since": since, "by_day": by_day,
            "by_model": by_model, "by_kind": by_kind, "by_notebook": by_notebook}

__all__ = ["BudgetConfig", "BudgetStatus", "VN_TZ", "config", "is_custom_provider", "record", "reset_times",
           "save_config", "status", "summary", "tokens"]
