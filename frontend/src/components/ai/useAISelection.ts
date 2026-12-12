import { useCallback, useEffect, useRef, useState } from "react";
import { useAISettings, useModels, useUpdateAISettings } from "../../api/hooks";
import type { ModelOption, ReasoningLevel } from "../../api/types";
import { effectiveLevel, resolveModel } from "../../lib/models";

/**
 * Lựa chọn model + mức suy luận cho một "bề mặt" (chat hoặc studio) của notebook.
 *
 * - Mặc định lấy từ cài đặt đã lưu của notebook (ai-settings), nếu không có thì mặc định
 *   chung (chat: model mặc định; studio: model rẻ + mức thấp).
 * - Đổi model / mức suy luận được TỰ LƯU vào notebook (riêng cho chat và studio): tải lại trang
 *   vẫn giữ đúng lựa chọn (trước đây chỉ giữ trong bộ nhớ nên mức suy luận quay về mặc định).
 * - "Đặt làm mặc định" (saveDefault) vẫn dùng được để lưu ngay một model cụ thể.
 */
export function useAISelection(notebookId: string, surface: "chat" | "studio") {
  const models = useModels();
  const settings = useAISettings(notebookId);
  const update = useUpdateAISettings(notebookId);

  const savedModelId = surface === "chat" ? settings.data?.chat_model : settings.data?.studio_model;
  const savedLevel = surface === "chat" ? settings.data?.chat_reasoning : settings.data?.studio_reasoning;

  const [modelId, setModelId] = useState<string | null>(null);
  const [level, setLevel] = useState<ReasoningLevel | null>(null);

  // Khởi tạo từ cài đặt đã lưu khi dữ liệu về.
  useEffect(() => {
    if (!models.data || !settings.data) return;
    setModelId((cur) => cur ?? resolveModel(models.data, savedModelId, surface)?.id ?? null);
    setLevel((cur) => cur ?? savedLevel ?? (surface === "studio" ? "low" : null));
  }, [models.data, settings.data, savedModelId, savedLevel, surface]);

  const model: ModelOption | undefined = resolveModel(models.data, modelId ?? savedModelId, surface);
  /** Mức suy luận sẽ dùng nếu gửi bằng model m (giữ mức người dùng đã chọn, quy về mức gần nhất). */
  const levelFor = useCallback(
    (m: ModelOption | undefined) =>
      effectiveLevel(m, level ?? savedLevel ?? (surface === "studio" ? "low" : m?.default_reasoning)),
    [level, savedLevel, surface],
  );
  const reasoning = levelFor(model);

  // Tự lưu lựa chọn (gộp các lần đổi liên tiếp, vd. kéo thanh mức suy luận).
  const persistTimer = useRef<number | undefined>(undefined);
  const pending = useRef<{ model?: string; level?: ReasoningLevel | null }>({});
  const mutate = update.mutate;
  const persist = useCallback(
    (patch: { model?: string; level?: ReasoningLevel | null }) => {
      pending.current = { ...pending.current, ...patch };
      window.clearTimeout(persistTimer.current);
      persistTimer.current = window.setTimeout(() => {
        const p = pending.current;
        pending.current = {};
        const body: Record<string, string | null> = {};
        if (p.model !== undefined) body[surface === "chat" ? "chat_model" : "studio_model"] = p.model;
        if (p.level !== undefined) body[surface === "chat" ? "chat_reasoning" : "studio_reasoning"] = p.level;
        if (Object.keys(body).length) mutate(body);
      }, 400);
    },
    [mutate, surface],
  );
  useEffect(() => () => window.clearTimeout(persistTimer.current), []);

  const selectModel = useCallback(
    (m: ModelOption) => {
      setModelId(m.id);
      // Lưu kèm mức suy luận quy về mức hợp lệ của model mới (vd. model không có "Tức thì").
      persist({ model: m.id, level: effectiveLevel(m, level ?? savedLevel ?? m.default_reasoning) });
    },
    [persist, level, savedLevel],
  );
  const selectLevel = useCallback(
    (lv: ReasoningLevel) => {
      setLevel(lv);
      persist({ level: lv });
    },
    [persist],
  );

  const saveDefault = useCallback(
    (m?: ModelOption) => {
      const target = m ?? model;
      if (!target) return;
      const lv = effectiveLevel(target, level ?? savedLevel);
      update.mutate(
        surface === "chat"
          ? { chat_model: target.id, chat_reasoning: lv }
          : { studio_model: target.id, studio_reasoning: lv },
      );
    },
    [model, level, savedLevel, surface, update],
  );

  return {
    models: models.data,
    modelsLoading: models.isPending || settings.isPending,
    modelsError: models.error ?? settings.error,
    reload: () => {
      void models.refetch();
      void settings.refetch();
    },
    model,
    reasoning,
    levelFor,
    savedModelId: savedModelId ?? null,
    selectModel,
    selectLevel,
    saveDefault,
  };
}
