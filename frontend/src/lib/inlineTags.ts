/**
 * Gạch chân / gạch ngang viết bằng thẻ HTML trong Markdown của ghi chú: <u>…</u>, <ins>…</ins> (gạch chân) và
 * <s>…</s>, <del>…</del>, <strike>…</strike> (gạch ngang; ~~chữ~~ do remark-gfm lo). react-markdown không hiển thị HTML
 * thô (an toàn), nên plugin remark này chỉ đổi ĐÚNG các cặp thẻ trên thành phần tử <u> / <s>; thẻ HTML khác giữ nguyên
 * như trước. Cùng cú pháp với thanh định dạng của ô sửa ghi chú (components/studio/noteFormat.ts) và bản xuất
 * .docx / .pptx (backend/app/studio/mdblocks.py).
 *
 * Hàm thuần để test bằng node --test (tests/inlineTags.test.mjs).
 */

interface MdNode {
  type: string;
  value?: string;
  children?: MdNode[];
  data?: Record<string, unknown>;
}

const OPEN = /^<(u|ins|s|del|strike)>$/i;
const CLOSE = /^<\/(u|ins|s|del|strike)>$/i;
const TAGS: Record<string, "u" | "s"> = { u: "u", ins: "u", s: "s", del: "s", strike: "s" };

function wrap(children: MdNode[]): MdNode[] {
  const root: MdNode[] = [];
  const open: { tag: "u" | "s"; node: MdNode; parent: MdNode[] }[] = [];
  const current = () => (open.length ? open[open.length - 1].node.children! : root);
  for (const child of children) {
    if (child.type === "html" && typeof child.value === "string") {
      const value = child.value.trim();
      const o = value.match(OPEN);
      if (o) {
        const tag = TAGS[o[1].toLowerCase()];
        const node: MdNode = { type: "rbInlineTag", children: [], data: { hName: tag } };
        const parent = current();
        parent.push(node);
        open.push({ tag, node, parent });
        continue;
      }
      const c = value.match(CLOSE);
      if (c && open.length && open[open.length - 1].tag === TAGS[c[1].toLowerCase()]) {
        open.pop();
        continue;
      }
    }
    current().push(child);
  }
  // Thẻ mở không có thẻ đóng: bỏ khung, giữ nguyên chữ bên trong (từ trong ra ngoài).
  for (let i = open.length - 1; i >= 0; i--) {
    const { node, parent } = open[i];
    parent.splice(parent.indexOf(node), 1, ...(node.children ?? []));
  }
  return root;
}

function transform(node: MdNode): void {
  if (!node.children) return;
  node.children = wrap(node.children);
  for (const child of node.children) transform(child);
}

/** Plugin remark: <u>/<ins> -> gạch chân, <s>/<del>/<strike> -> gạch ngang. */
export function remarkInlineTags() {
  return (tree: MdNode) => transform(tree);
}
