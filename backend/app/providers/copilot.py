"""GitHub Copilot - qua GitHub Copilot SDK (thử nghiệm), xác thực bằng GITHUB_TOKEN.

Bối cảnh: GitHub Models (API gọi model bằng Personal Access Token) đã bị GitHub khai tử
ngày 30/07/2026. Cách duy nhất còn dùng token GitHub để gọi model là Copilot SDK
(pip: github-copilot-sdk, GA 06/2026). SDK chạy một "runtime" riêng (~100 MB, tải lần đầu
vào backend/.venv/copilot-runtime - xem runtime_dir()) và nói chuyện với nó qua stdio.

Token: fine-grained PAT (github_pat_...) của tài khoản cá nhân, có quyền tài khoản
"Copilot Requests". Token classic (ghp_...) bị Copilot từ chối.

An toàn: runtime vốn là một "agent" có công cụ (chạy lệnh, đọc/ghi file, tải web...). Ở đây:
    - mode="empty": tắt ngữ cảnh môi trường, custom instructions, skills, memory, plugin,
      session store, telemetry; dữ liệu runtime để trong data/copilot (không phải ~/.copilot).
    - available_tools=[]: không có công cụ nào (runtime chuyển sang đường gọi model đơn giản).
    - included_builtin_agents=[]: không có agent con.
    - on_permission_request luôn TỪ CHỐI (phòng hờ).
    - working_directory là một thư mục rỗng riêng.
    - system_message mode "replace": chỉ dùng system prompt của ResearchBook.
    - Mỗi lượt một phiên mới, xoá phiên ngay khi xong (không lưu lịch sử trên đĩa).

Hạn chế: không truyền được lượt "assistant" cũ vào phiên -> lịch sử hội thoại được ghép
thành văn bản trong tin nhắn. Gói Copilot Free/Student chỉ dùng được model "auto". Chi phí
tính bằng AI credits của Copilot (không phải USD theo models.json).
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import threading
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from .base import ChatMessage, LLMProvider, ReasoningLevel, StreamEvent, Usage
from .model_info import ModelInfo
from .reasoning import map_reasoning

log = logging.getLogger("researchbook.providers")

# Mã lỗi của Copilot (session.error.error_type) -> mã lỗi chung của ResearchBook.
_ERROR_TYPES = {
    "authentication": "auth",
    "authorization": "permission",
    "quota": "quota",
    "rate_limit": "rate_limit",
    "model_not_found": "model_not_found",
    "context_length": "context_too_long",
    "content_filter": "refused",
    "timeout": "timeout",
    "network": "connection",
}
SDK_VERSION = "1.0.34"   # API 1.x; bản 2.0 đổi tên gói và phá vỡ tương thích


def sdk_installed() -> bool:
    try:
        import copilot  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def runtime_dir() -> Path:
    """Nơi để runtime Copilot (~100 MB): backend/.venv/copilot-runtime/<phiên bản>.

    Không dùng thư mục mặc định %LOCALAPPDATA%: với Python cài từ Microsoft Store, Windows
    "ảo hoá" %LOCALAPPDATA% - file tải về chỉ Python nhìn thấy, còn tiến trình runtime thì
    không nạp được runtime.node (lỗi "LoadLibraryExW failed")."""
    from copilot._cli_version import CLI_VERSION

    from ..config import BACKEND_DIR

    return BACKEND_DIR / ".venv" / "copilot-runtime" / (CLI_VERSION or "dev")


def use_local_runtime() -> None:
    os.environ.setdefault("COPILOT_CLI_EXTRACT_DIR", str(runtime_dir()))


def ensure_runtime() -> str:
    """Tải runtime (nếu chưa có) vào runtime_dir(). start.bat gọi hàm này khi có GITHUB_TOKEN."""
    use_local_runtime()
    from copilot._cli_download import ensure_runtime_wrapper

    return ensure_runtime_wrapper()


def _flatten(messages: list[ChatMessage]) -> str:
    """Ghép lịch sử thành một tin nhắn (Copilot SDK không nhận lượt assistant có sẵn)."""
    if len(messages) == 1:
        return messages[0].text
    parts = ["<conversation_history>"]
    for m in messages[:-1]:
        who = "Người dùng" if m.role == "user" else "Trợ lý"
        safe = m.text.replace("<", "&lt;").replace(">", "&gt;")
        parts.append(f"[{who}]\n{safe}")
    parts.append("</conversation_history>\n")
    parts.append(messages[-1].text)
    return "\n\n".join(parts)


class CopilotProvider(LLMProvider):
    id = "copilot"
    label = "GitHub Copilot"
    key_env = "GITHUB_TOKEN"
    attachment_types = ("image/png", "image/jpeg", "image/webp", "image/gif")

    def __init__(self, api_key: str | None, *, timeout: float = 300, base_url: str | None = None,
                 data_dir: Path | None = None):
        super().__init__(api_key)
        self.timeout = timeout
        self.data_dir = data_dir
        self._client: Any = None
        self._lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def available(self) -> bool:
        return bool(self.api_key) and sdk_installed()

    def _dirs(self) -> tuple[str, str]:
        from ..config import settings

        root = (self.data_dir or settings.data_dir) / "copilot"
        home, work = root / "home", root / "empty"
        home.mkdir(parents=True, exist_ok=True)
        work.mkdir(parents=True, exist_ok=True)
        return str(home), str(work)

    async def _get_client(self):
        """Một runtime dùng chung cho cả app (khởi động lần đầu mất vài giây)."""
        loop = asyncio.get_running_loop()
        async with self._lock:
            if self._client is not None and self._loop is loop:
                return self._client
            use_local_runtime()
            from copilot import CopilotClient

            home, work = self._dirs()
            client = CopilotClient(
                github_token=self.api_key,
                use_logged_in_user=False,      # không dùng tài khoản đã đăng nhập / biến môi trường
                mode="empty",
                base_directory=home,
                working_directory=work,
                log_level="warning",
            )
            try:
                await client.start()
            except BaseException:
                # Runtime không lên được: dọn tiến trình con, lần sau thử lại từ đầu.
                try:
                    await asyncio.wait_for(client.force_stop(), 5)
                except BaseException:  # noqa: BLE001
                    pass
                raise
            self._client, self._loop = client, loop
            return client

    async def aclose(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await asyncio.wait_for(client.stop(), 10)
            except Exception:  # noqa: BLE001
                log.debug("Không dừng được runtime Copilot", exc_info=True)

    @staticmethod
    def _deny(request, invocation):
        from copilot.generated.rpc import PermissionDecisionReject

        return PermissionDecisionReject(feedback="ResearchBook không cho phép dùng công cụ.")

    async def _session(self, client, model: ModelInfo, system: str, effort: str | None, streaming: bool):
        _, work = self._dirs()
        kwargs: dict[str, Any] = dict(
            model=model.model,
            streaming=streaming,
            system_message={"mode": "replace", "content": system or "You are a helpful assistant."},
            available_tools=[],
            included_builtin_agents=[],
            on_permission_request=self._deny,
            working_directory=work,
            infinite_sessions={"enabled": False},
            skip_custom_instructions=True,
            enable_config_discovery=False,
            enable_session_telemetry=False,
        )
        if effort:
            kwargs["reasoning_effort"] = effort
        return await client.create_session(**kwargs)

    @staticmethod
    def _special(text: str) -> str | None:
        """Lỗi riêng của Copilot nằm trong nội dung chữ (runtime gói lỗi HTTP vào chuỗi)."""
        low = text.lower()
        if "copilot requests" in low and "permission" in low:
            return "copilot_permission"
        if "classic" in low and "token" in low and "not supported" in low:
            return "auth"
        if ("not enabled" in low or "no access" in low or "not have access" in low
                or "not subscribed" in low) and "copilot" in low:
            return "copilot_no_plan"
        if "bad credentials" in low or "not authenticated" in low or "failed to validate sdk token" in low:
            return "auth"
        return None

    def _code(self, data: Any) -> str:
        etype = str(getattr(data, "error_type", "") or "").lower()
        status = getattr(data, "status_code", None)
        msg = str(getattr(data, "message", "") or "").lower()
        special = self._special(msg)
        if special:
            return special
        if etype in _ERROR_TYPES:
            return _ERROR_TYPES[etype]
        if status == 401 or "not authenticated" in msg or "bad credentials" in msg:
            return "auth"
        if status == 403:
            return "permission"
        if status == 429:
            return "rate_limit"
        if status == 402 or "credit" in msg or "quota" in msg:
            return "quota"
        if "model" in msg and ("not available" in msg or "not supported" in msg or "not found" in msg):
            return "model_not_found"
        return "unknown"

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        system: str,
        model: ModelInfo,
        reasoning_level: ReasoningLevel | None = None,
        *,
        max_output_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        if not self.api_key:
            yield StreamEvent.make_error(self.error("missing_key", model.model))
            return
        if not sdk_installed():
            yield StreamEvent.make_error(self.error("runtime_missing", model.model))
            return
        plan = map_reasoning(self.id, model, reasoning_level)
        effort = plan.native if isinstance(plan.native, str) and model.model != "auto" else None

        try:
            client = await self._get_client()
            session = await self._session(client, model, system, effort, streaming=True)
        except Exception as exc:  # noqa: BLE001
            yield StreamEvent.make_error(self._start_error(exc, model.model))
            return

        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        on_loop = threading.get_ident()

        def push(kind: str, value: Any) -> None:
            if threading.get_ident() == on_loop:
                queue.put_nowait((kind, value))
            else:
                loop.call_soon_threadsafe(queue.put_nowait, (kind, value))

        usage = Usage()
        seen_usage = False

        def on_event(ev) -> None:
            nonlocal seen_usage
            if getattr(ev, "agent_id", None):
                return  # sự kiện của agent con (không có, nhưng phòng hờ)
            kind = getattr(ev.type, "value", str(ev.type))
            data = ev.data
            if kind == "assistant.message_delta":
                if data.delta_content:
                    push("token", data.delta_content)
            elif kind == "assistant.reasoning_delta":
                if data.delta_content:
                    push("thinking", data.delta_content)
            elif kind == "assistant.usage":
                seen_usage = True
                usage.input_tokens += int(data.input_tokens or 0)
                usage.output_tokens += int(data.output_tokens or 0)
                if data.reasoning_tokens is not None:
                    usage.thinking_tokens = (usage.thinking_tokens or 0) + int(data.reasoning_tokens)
                if data.cache_read_tokens is not None:
                    usage.cached_input_tokens = (usage.cached_input_tokens or 0) + int(data.cache_read_tokens)
                cu = getattr(data, "copilot_usage", None)
                if cu is not None and getattr(cu, "total_nano_aiu", None) is not None:
                    usage.credits = (usage.credits or 0) + float(cu.total_nano_aiu) / 1e9
            elif kind == "session.error":
                push("error", data)
            elif kind == "session.idle":
                push("idle", bool(getattr(data, "aborted", False)))

        unsubscribe = session.on(on_event)
        finished = False
        try:
            attachments = self._attachments(messages[-1])
            await session.send(_flatten(messages), attachments=attachments or None)
            while True:
                try:
                    kind, value = await asyncio.wait_for(queue.get(), timeout=self.timeout)
                except TimeoutError:
                    yield StreamEvent.make_error(self.error("timeout", model.model))
                    return
                if kind == "token":
                    yield StreamEvent.token(value)
                elif kind == "thinking":
                    yield StreamEvent.thinking(value)
                elif kind == "error":
                    finished = True
                    detail = f"{getattr(value, 'error_type', '')} {getattr(value, 'status_code', '')}: " \
                             f"{getattr(value, 'message', '')}"
                    err = self.error(self._code(value), model.model, detail=detail)
                    log.warning("copilot/%s lỗi %s: %s", model.model, err.code, err.detail[:600])
                    yield StreamEvent.make_error(err)
                    return
                elif kind == "idle":
                    finished = True
                    if not seen_usage:
                        log.debug("Copilot không báo usage cho lượt này")
                    yield StreamEvent.make_usage(usage, "stop")
                    return
        except Exception as exc:  # noqa: BLE001
            yield StreamEvent.make_error(self._start_error(exc, model.model))
        finally:
            unsubscribe()
            await self._cleanup(client, session, abort=not finished)

    async def _cleanup(self, client, session, *, abort: bool) -> None:
        # Người dùng bấm Dừng: huỷ lượt đang chạy; luôn xoá phiên khỏi đĩa.
        async def run() -> None:
            if abort:
                try:
                    await session.abort()
                except Exception:  # noqa: BLE001
                    pass
            try:
                await session.disconnect()
            finally:
                await client.delete_session(session.session_id)

        try:
            await asyncio.shield(asyncio.wait_for(run(), 10))
        except BaseException:  # noqa: BLE001 - đang dọn dẹp
            log.debug("Không dọn được phiên Copilot", exc_info=True)

    def _attachments(self, m: ChatMessage) -> list[dict]:
        out = []
        for a in m.attachments:
            if a.mime in self.attachment_types:
                out.append({"type": "blob", "mimeType": a.mime, "displayName": a.name,
                            "data": base64.b64encode(a.data).decode("ascii")})
        return out

    def _start_error(self, exc: Exception, model: str):
        text = f"{type(exc).__name__}: {exc}"
        low = text.lower()
        special = self._special(text)
        if special:
            code = special
        elif "not authenticated" in low or "401" in low or "bad credentials" in low:
            code = "auth"
        elif "failed to load runtime" in low or "loadlibrary" in low or "process exited" in low:
            code = "runtime_failed"
        elif "download" in low or "runtime" in low and "not found" in low:
            code = "runtime_missing"
        elif "model" in low and ("not available" in low or "not supported" in low):
            code = "model_not_found"
        elif isinstance(exc, (ConnectionError, OSError)):
            code = "connection"
        else:
            code = "unknown"
        err = self.error(code, model, detail=text)
        log.warning("Copilot lỗi khi bắt đầu (%s): %s", code, err.detail[:600])
        return err

    async def list_remote_models(self) -> list[dict[str, Any]]:
        client = await self._get_client()
        out = []
        for m in await client.list_models():
            caps = getattr(m, "capabilities", None)
            limits = getattr(caps, "limits", None)
            supports = getattr(caps, "supports", None)
            policy = getattr(m, "policy", None)
            if policy is not None and getattr(policy, "state", "enabled") == "disabled":
                continue
            out.append({
                "model": m.id,
                "label": m.name or m.id,
                "context_window": getattr(limits, "max_context_window_tokens", None)
                or getattr(limits, "max_prompt_tokens", None),
                "max_output_tokens": getattr(limits, "max_output_tokens", None),
                "supports_reasoning": bool(getattr(supports, "reasoning_effort", False)),
            })
        # Gói Copilot Free / Student: GitHub không liệt kê model nào - chỉ có chế độ "auto".
        if not any(m["model"] == "auto" for m in out):
            out.insert(0, {"model": "auto", "label": "Auto (Copilot tự chọn model)", "context_window": None,
                           "max_output_tokens": None, "supports_reasoning": False})
        return out


__all__ = ["CopilotProvider", "SDK_VERSION", "sdk_installed"]
