// Đọc luồng SSE từ một request POST (EventSource chỉ hỗ trợ GET nên dùng fetch + stream).
import { ApiError, REMOTE_LOGIN_EVENT, apiHeaders, reportLocked } from "./client";
import type { ChatEvent } from "./types";
import { t } from "../i18n";

type AnyEvent = { type: string };

export async function* postSSE<E extends AnyEvent = ChatEvent>(
  url: string,
  body: unknown,
  signal: AbortSignal,
): AsyncGenerator<E> {
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream", ...apiHeaders() },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") return;
    throw new ApiError(0, t("Không kết nối được tới ResearchBook. Hãy kiểm tra ResearchBook còn đang mở không."));
  }
  if (!res.ok || !res.body) {
    let message = t("Lỗi {status}", { status: res.status });
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") message = data.detail;
      reportLocked(res.status, data);
      if (res.status === 401 && data?.code === "remote_login") window.dispatchEvent(new CustomEvent(REMOTE_LOGIN_EVENT));
    } catch {
      /* không phải JSON */
    }
    throw new ApiError(res.status, message);
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value.replace(/\r\n/g, "\n");
      let sep: number;
      while ((sep = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        const event = parseBlock(block);
        if (event) yield event as unknown as E;
      }
    }
  } catch (e) {
    if ((e as Error).name === "AbortError") return;
    throw new ApiError(0, t("Mất kết nối tới ResearchBook giữa chừng."));
  } finally {
    reader.releaseLock();
  }
}

function parseBlock(block: string): ChatEvent | null {
  let name = "";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // keep-alive
    if (line.startsWith("event:")) name = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (!name || data.length === 0) return null;
  try {
    return { type: name, ...JSON.parse(data.join("\n")) } as ChatEvent;
  } catch {
    return null;
  }
}
