/** Khung thiết kế (px, trước khi phóng theo bề rộng thật) của từng ảnh minh hoạ: [rộng, cao]. */
export const SIZE = {
  keys: [400, 234],
  create: [400, 250],
  add: [340, 300],
  ask: [400, 260],
  cite: [400, 232],
  style: [340, 300],
  embed: [340, 300],
  studio: [340, 322],
  deck: [400, 250],
  cards: [400, 230],
} as const satisfies Record<string, readonly [number, number]>;

/** Khung của các ảnh minh hoạ ở Cài đặt → MCP (McpScenes.tsx). */
export const MCP_SIZE = {
  terminal: [400, 244],
  run: [400, 244],
  paste: [400, 244],
  reopen: [400, 244],
  ask: [400, 244],
} as const satisfies Record<string, readonly [number, number]>;
