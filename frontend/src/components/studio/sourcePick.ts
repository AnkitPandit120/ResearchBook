/**
 * Thu hẹp nguồn cho MỘT lần chạy Studio (nút "Nguồn" trong hộp thoại Studio / Mẫu prompt).
 *
 * - Danh sách chọn gồm các nguồn đã xử lý xong (status "ready") của notebook, kể cả nguồn đang tắt ở cột Nguồn.
 * - Mặc định tích sẵn đúng các nguồn đang bật ở cột Nguồn (hoặc chỉ một nguồn khi chạy mẫu trên một nguồn).
 * - Bỏ tích chỉ ảnh hưởng lần chạy này (gửi `source_ids`), KHÔNG đổi trạng thái bật / tắt ở cột Nguồn.
 * - Chọn y như mặc định thì không gửi `source_ids` (máy chủ tự dùng các nguồn đang bật) - trừ khi bắt buộc gửi.
 *
 * Chỉ hàm thuần (không React, không i18n) để test bằng node --test (tests/sourcePick.test.mjs).
 */

/** Máy chủ nhận tối đa 50 mã nguồn mỗi lần chạy (StudioRunBody.source_ids). */
export const MAX_PICK = 50;

export interface PickSource {
  id: string;
  title: string;
  status: string;
  enabled: boolean;
}

export interface PickFolder {
  id: string;
  name: string;
  source_ids: string[];
}

export interface PickGroup<S extends PickSource = PickSource> {
  /** null = "Chưa xếp thư mục" (hoặc cả danh sách khi notebook chưa có thư mục). */
  folder: PickFolder | null;
  items: S[];
}

export function readyOnly<S extends PickSource>(list: readonly S[]): S[] {
  return list.filter((s) => s.status === "ready");
}

/** Các nguồn đang bật ở cột Nguồn (đã xử lý xong), theo thứ tự danh sách. */
export function enabledIds(ready: readonly PickSource[]): string[] {
  return ready.filter((s) => s.enabled).map((s) => s.id);
}

/** Lựa chọn mặc định: một nguồn cố định (chạy mẫu trên nguồn đó) hoặc các nguồn đang bật. */
export function defaultPick(ready: readonly PickSource[], onlyId?: string | null): string[] {
  if (onlyId) return ready.some((s) => s.id === onlyId) ? [onlyId] : [];
  return enabledIds(ready);
}

/**
 * Lựa chọn hiện tại theo thứ tự danh sách. `chosen` = null: người dùng chưa đụng tới -> theo mặc định (danh sách nguồn
 * đổi trong lúc mở hộp thoại thì vẫn đúng). Mã không còn trong danh sách (nguồn bị xoá...) tự rơi ra.
 */
export function resolvePick(ready: readonly PickSource[], chosen: readonly string[] | null, defaults: readonly string[]): string[] {
  const want = new Set(chosen ?? defaults);
  return ready.filter((s) => want.has(s.id)).map((s) => s.id);
}

export function sameIds(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  const set = new Set(a);
  return b.every((id) => set.has(id));
}

/** Bật / tắt nhiều nguồn một lúc (cả thư mục, "Chọn tất cả"...), giữ thứ tự danh sách. */
export function togglePick(ready: readonly PickSource[], selected: readonly string[], ids: readonly string[], on: boolean): string[] {
  const next = new Set(selected);
  for (const id of ids) {
    if (on) next.add(id);
    else next.delete(id);
  }
  return ready.filter((s) => next.has(s.id)).map((s) => s.id);
}

/**
 * Mã nguồn gửi kèm lần chạy: null = không gửi (lựa chọn trùng các nguồn đang bật, máy chủ tự dùng chúng);
 * `force` = luôn gửi (chạy mẫu trên một nguồn cụ thể - nguồn đó có thể đang tắt).
 */
export function pickPayload(selected: readonly string[], enabled: readonly string[], force = false): string[] | null {
  if (!selected.length) return null;
  if (!force && sameIds(selected, enabled)) return null;
  return [...selected];
}

export type PickProblem = "empty" | "too_many" | null;

/** Lý do chưa chạy được: chưa chọn nguồn nào / gửi quá MAX_PICK mã. */
export function pickProblem(selected: readonly string[], payload: readonly string[] | null): PickProblem {
  if (!selected.length) return "empty";
  if (payload && payload.length > MAX_PICK) return "too_many";
  return null;
}

/**
 * Nhóm theo thư mục giống cột Nguồn: mỗi thư mục một nhóm (một nguồn có thể nằm ở nhiều thư mục), cuối cùng là nhóm
 * "Chưa xếp thư mục". Chưa có thư mục -> một nhóm duy nhất (folder = null). Nhóm rỗng bị bỏ.
 */
export function groupByFolder<S extends PickSource>(items: readonly S[], folders: readonly PickFolder[]): PickGroup<S>[] {
  if (!folders.length) return items.length ? [{ folder: null, items: [...items] }] : [];
  const filed = new Set<string>();
  const groups: PickGroup<S>[] = [];
  for (const f of folders) {
    const ids = new Set(f.source_ids);
    const inFolder = items.filter((s) => ids.has(s.id));
    inFolder.forEach((s) => filed.add(s.id));
    if (inFolder.length) groups.push({ folder: f, items: inFolder });
  }
  const rest = items.filter((s) => !filed.has(s.id));
  if (rest.length) groups.push({ folder: null, items: rest });
  return groups;
}
