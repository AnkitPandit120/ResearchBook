#!/usr/bin/env node
/*
 * Chuẩn bị gói npm researchbook-festive-logos (Cài đặt → Bộ cài → Logo theo dịp lễ) từ thư mục biểu tượng gốc.
 *
 *   node scripts/pack_festive_logos.mjs "D:/bieu-tuong"
 *
 * Chép từng tệp NN-ten.svg thành packages/researchbook-festive-logos/logos/NN.svg (giữ nguyên nội dung) và ghi
 * manifest.json (kích thước + SHA-256 từng tệp). In ra SHA-256 của manifest.json: chép vào MANIFEST_SHA256 trong
 * backend/app/services/festive_logos.py, đổi VERSION ở đó và "version" trong package.json của gói nếu hình đã đổi.
 */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const source = process.argv[2];
if (!source) {
  console.error('Cách dùng: node scripts/pack_festive_logos.mjs "<thư mục biểu tượng>"');
  process.exit(1);
}
const pkg = join(resolve(dirname(fileURLToPath(import.meta.url)), ".."), "packages", "researchbook-festive-logos");
const sha = (buf) => createHash("sha256").update(buf).digest("hex");

const files = {};
const logos = [];
for (const name of readdirSync(source).sort()) {
  const m = name.match(/^(\d{2})-.*\.svg$/i);
  if (!m) {
    console.error(`Bỏ qua tệp lạ: ${name}`);
    continue;
  }
  if (files[`${m[1]}.svg`]) throw new Error(`Trùng số thứ tự ${m[1]}: ${name}`);
  const buf = readFileSync(join(source, name));
  // Hình vẽ thuần: không script, không tải gì từ ngoài.
  if (/<(script|foreignObject|image|use|style)\b|\son\w+\s*=|(href|src)\s*=|url\(/i.test(buf.toString("utf8"))) {
    throw new Error(`${name} có nội dung không phải hình vẽ thuần`);
  }
  files[`${m[1]}.svg`] = { sha256: sha(buf), size: buf.length };
  logos.push([`${m[1]}.svg`, buf]);
}
if (!files["00.svg"]) throw new Error("Thiếu hình 00 (bản thường ngày)");

rmSync(join(pkg, "logos"), { recursive: true, force: true });
mkdirSync(join(pkg, "logos"), { recursive: true });
for (const [name, buf] of logos) writeFileSync(join(pkg, "logos", name), buf);
const manifest = JSON.stringify({ files }, null, 1) + "\n";
writeFileSync(join(pkg, "manifest.json"), manifest);
console.log(`${logos.length} hình, ${logos.reduce((n, [, b]) => n + b.length, 0)} byte`);
console.log(`MANIFEST_SHA256 = "${sha(Buffer.from(manifest))}"`);
