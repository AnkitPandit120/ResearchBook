# researchbook-festive-logos – holiday logos for ResearchBook

Bộ "Logo theo dịp lễ" của [ResearchBook](https://www.npmjs.com/package/researchbook). ResearchBook tự tải gói này khi người dùng bấm **Tải về** ở *Cài đặt → Bộ cài*; không cần cài tay.

- `logos/NN.svg`: 63 hình SVG, `00` là bản ngày thường. Hình nào hiện vào ngày nào do ResearchBook quyết định (`frontend/src/lib/holidays.ts`).
- `manifest.json` ghi SHA-256 của từng hình; ResearchBook kiểm tra khi tải.
- Tạo lại bằng [scripts/pack_festive_logos.mjs](https://github.com/researchbook-team/ResearchBook/blob/main/scripts/pack_festive_logos.mjs).

---

Holiday versions of the [ResearchBook](https://github.com/researchbook-team/ResearchBook) logo. ResearchBook downloads this
data package when you choose **Settings → Add-ons → Holiday logo**, then picks the logo of the day on your device from the
date and your country. Without it, the app keeps its default logo.
