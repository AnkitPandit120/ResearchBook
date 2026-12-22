import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Gói font Fontsource kèm mọi bảng chữ. Bỏ bớt cho bộ cài nhẹ hơn (~0,7 MB):
// - Chữ Kirin (Nga...) và Hy Lạp cổ (greek-ext): văn bản như vậy vẫn hiện đủ, bằng font có sẵn của máy.
//   Giữ Hy Lạp cơ bản vì α, β, μ, π, Σ hay gặp trong tài liệu khoa học.
// - Tệp .woff kiểu cũ: trình duyệt hiện nay đều dùng .woff2.
const DROPPED_SUBSETS = /-(cyrillic|cyrillic-ext|greek-ext)-/;

function slimFonts(): Plugin {
  return {
    name: "researchbook-slim-fonts",
    enforce: "pre",
    transform(code, id) {
      if (!/[\\/]@fontsource(-variable)?[\\/].*\.css$/.test(id)) return null;
      const out = code
        .split(/(?=\/\*[^*]*\*\/\s*@font-face)/)
        .filter((block) => !DROPPED_SUBSETS.test(block.slice(0, block.indexOf("*/") + 2)))
        .join("")
        .replace(/,\s*url\([^)]*\.woff\)\s*format\('woff'\)/g, "");
      return { code: out, map: null };
    },
  };
}

// Chế độ dev: Vite chạy ở 5173 và chuyển mọi request /api sang backend 8000.
// Chế độ start.bat: frontend được build ra dist/ và backend phục vụ trực tiếp.
export default defineConfig({
  plugins: [slimFonts(), react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      // Hình của bộ logo theo dịp lễ (Cài đặt → Bộ cài) do backend phát.
      "/holiday-logos": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
