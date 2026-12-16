import { useEffect, useState, type ReactNode } from "react";
import {
  BookOpen,
  BookOpenCheck,
  BrainCircuit,
  FileDown,
  FilePlus2,
  Gauge,
  HandHeart,
  KeyRound,
  LifeBuoy,
  ListOrdered,
  Lock,
  MessageSquareQuote,
  Quote,
  ScanText,
  Repeat,
  SlidersHorizontal,
  Smartphone,
  Sparkles,
  Wand2,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useRemoteView } from "../remote/RemoteLoginGate";

/**
 * Tab "Giới thiệu" trong Cài đặt: ResearchBook là gì, hướng dẫn nhanh cho người mới (có ảnh chụp
 * giao diện) và ảnh ủng hộ tác giả. Ảnh nằm trong public/about (chạy offline).
 */

const IMG = (name: string) => `${import.meta.env.BASE_URL}about/${name}`;

const FEATURES = [
  {
    icon: Quote,
    title: "Trả lời có trích dẫn",
    text: "Mỗi ý trong câu trả lời có số [1], [2]… Bấm vào là mở đúng đoạn gốc trong tài liệu để kiểm tra.",
  },
  {
    icon: BookOpenCheck,
    title: "Chỉ dựa trên nguồn của bạn",
    text: "AI chỉ đọc những nguồn bạn bật. Thông tin không có trong tài liệu sẽ được nói rõ, không bịa.",
  },
  {
    icon: Lock,
    title: "Dữ liệu ở trên máy bạn",
    text: "Tài liệu, ghi chú và API key lưu trên máy tính này. Chỉ đoạn cần thiết được gửi tới hãng AI khi bạn hỏi.",
  },
  {
    icon: Sparkles,
    title: "Nhiều hãng AI, một chỗ",
    text: "Gemini, OpenAI, Claude, DeepSeek, Grok, Kimi, Qwen, GLM, MiniMax, Meta Muse, OpenRouter, Groq hoặc cổng API bên thứ 3.",
  },
  {
    icon: BrainCircuit,
    title: "Hiểu theo ý nghĩa, không chỉ từ khoá",
    text: "Hỏi bằng lời của mình, AI vẫn tìm ra đúng đoạn liên quan. Có bộ đọc hiểu chạy ngay trên máy, miễn phí (tải ở Bộ cài).",
  },
  {
    icon: Repeat,
    title: "Chọn bộ đọc hiểu cho từng notebook",
    text: "Tài liệu dài, nhiều chương? Dùng bộ của Gemini, OpenAI, Voyage AI, Cohere, Jina AI… Đổi qua lại không phải đọc lại.",
  },
  {
    icon: ScanText,
    title: "Gọi tên chương là đọc trọn chương",
    text: "Hỏi về “Chương 3”, “Điều 5” hay “Phần II”, AI đọc trọn phần đó thay vì vài đoạn rời rạc.",
  },
  {
    icon: Smartphone,
    title: "Mở trên điện thoại",
    text: "Bật ở Cài đặt → Điện thoại: điện thoại cùng WiFi quét mã QR, nhập mật khẩu là dùng được. Kết nối được mã hoá.",
  },
  {
    icon: ListOrdered,
    title: "Đoạn sát câu hỏi nhất lên đầu",
    text: "Bật Xếp hạng lại: AI đọc lại các đoạn tìm được cùng câu hỏi rồi đưa đoạn đúng ý nhất lên trước.",
  },
];

interface Step {
  icon: typeof KeyRound;
  title: string;
  body: ReactNode;
  img?: { src: string; alt: string; caption: string; narrow?: boolean };
}

const STEPS: Step[] = [
  {
    icon: KeyRound,
    title: "Kết nối một nhà cung cấp AI",
    body: (
      <>
        Vào <b>Cài đặt → AI &amp; API key</b>, mở một nhà cung cấp (ví dụ Google Gemini có gói miễn phí), bấm{" "}
        <b>Lấy key</b> để tạo key trên trang của hãng rồi dán vào ô và bấm <b>Lưu key</b>. Thấy dấu{" "}
        <span className="text-ok">✓ Đã có key</span> là xong. Dùng cổng API bên thứ 3? Bấm <b>Add OpenAI Compatible</b>{" "}
        hoặc <b>Add Anthropic Compatible</b>, nhập Tên, Base URL, API key rồi <b>Kiểm tra kết nối</b>.
      </>
    ),
    img: { src: "02-settings-keys.jpg", alt: "Trang Cài đặt, mục AI & API key", caption: "Chỉ cần một nhà cung cấp có key là dùng được." },
  },
  {
    icon: BookOpen,
    title: "Tạo một notebook",
    body: (
      <>
        Ở trang đầu, bấm <b>Tạo notebook</b>. Mỗi notebook là một bộ tài liệu riêng cho một chủ đề (một môn học, một dự
        án, một luận văn…). Có thể xem dạng thẻ hoặc danh sách, và tìm nhanh bằng ô tìm kiếm (phím <kbd>/</kbd>).
      </>
    ),
    img: { src: "01-dashboard.jpg", alt: "Danh sách notebook", caption: "Danh sách notebook của bạn." },
  },
  {
    icon: FilePlus2,
    title: "Thêm nguồn tài liệu",
    body: (
      <>
        Trong notebook, bấm <b>Thêm nguồn</b> ở cột trái: kéo thả tệp (PDF, Word, PowerPoint, Excel, TXT, ảnh…), dán văn
        bản hoặc nhập đường dẫn trang web. Tích chọn nguồn nào thì AI chỉ đọc nguồn đó; phải bật{" "}
        <b>ít nhất 1 nguồn</b> mới hỏi được.
      </>
    ),
    img: { src: "04-add-source.jpg", alt: "Hộp thoại Thêm nguồn tài liệu", caption: "Ba cách thêm nguồn: tệp, văn bản, trang web.", narrow: true },
  },
  {
    icon: BrainCircuit,
    title: "Để AI đọc hiểu nguồn",
    body: (
      <>
        Thêm nguồn xong, dòng cuối cột Nguồn hiện <b>AI đang đọc hiểu nguồn…</b> rồi <b>AI đã đọc hiểu xong nguồn</b>: từ
        đó bạn hỏi bằng lời của mình, AI vẫn tìm đúng đoạn. Muốn AI đọc hiểu ngay trên máy (miễn phí): tải{" "}
        <b>Bộ đọc hiểu chạy trên máy</b> ở <b>Cài đặt → Bộ cài</b>. Tài liệu dài? Bấm vào dòng đó để chọn bộ của <b>Gemini</b>, <b>OpenAI</b>, <b>Voyage AI</b>, <b>Cohere</b>, <b>Jina AI</b>{" "}
        hoặc <b>OpenRouter</b>; bộ <b>đọc theo ngữ cảnh</b> hợp với tài liệu dài nhiều chương, nhiều mục. Mỗi bộ giữ phần đã đọc nên đổi
        qua lại không tốn thêm, chỉ nguồn mới thêm mới phải đọc. Key của Voyage AI, Cohere, Jina AI nhập ở{" "}
        <b>Cài đặt → Đọc hiểu nguồn</b>; có key rồi thì bật thêm <b>Xếp hạng lại kết quả tìm</b> ở cùng trang để AI chọn
        đoạn sát câu hỏi hơn.
      </>
    ),
    img: {
      src: "08-embedding.jpg",
      alt: "Bảng chọn bộ đọc hiểu của notebook",
      caption: "Bộ đã đọc xong thì đổi qua không tốn gì.",
      narrow: true,
    },
  },
  {
    icon: MessageSquareQuote,
    title: "Đặt câu hỏi và kiểm tra trích dẫn",
    body: (
      <>
        Gõ câu hỏi vào ô dưới cùng, nhấn <kbd>Enter</kbd> để gửi (<kbd>Shift</kbd>+<kbd>Enter</kbd> để xuống dòng). Chọn
        model ở góc dưới ô chat. Câu trả lời có các số nhỏ như <span className="rounded bg-accent-soft px-1 text-[11px] text-accent-text">1</span>
        : rê chuột để xem nhanh, bấm để mở đúng đoạn gốc ở cột trái. Bấm <b>Lưu vào ghi chú</b> để giữ lại câu trả lời
        hay.
      </>
    ),
    img: { src: "03-notebook.jpg", alt: "Notebook với nguồn, câu trả lời có trích dẫn và Studio", caption: "Nguồn bên trái, trò chuyện ở giữa, Studio bên phải." },
  },
  {
    icon: Quote,
    title: "Đọc lại đoạn gốc",
    body: (
      <>
        Khi bấm vào số trích dẫn, cột trái mở đúng tài liệu và tô sáng đoạn được dùng. Kéo vạch giữa các cột để mở rộng
        vùng đọc. Bấm mũi tên <b>←</b> để quay lại danh sách nguồn.
      </>
    ),
    img: { src: "05-citation.jpg", alt: "Đoạn gốc được tô sáng trong nguồn", caption: "Đoạn gốc được tô sáng để bạn đối chiếu." },
  },
  {
    icon: SlidersHorizontal,
    title: "Tuỳ chỉnh cách AI trả lời",
    body: (
      <>
        Bấm biểu tượng thanh trượt trên khung Trò chuyện: chọn độ dài (<b>Ngắn hơn / Vừa / Dài hơn / Linh hoạt</b>, AI tự đo theo câu hỏi) và kiểu trả lời —{" "}
        <b>Mặc định</b>, <b>Hướng dẫn học tập</b> (giảng giải dễ hiểu, kèm câu hỏi ôn tập) hoặc <b>Tuỳ chỉnh</b> (bạn tự
        viết vai trò, giọng văn cho AI; AI giữ đúng chỉ dẫn ở mọi câu trả lời).
      </>
    ),
    img: { src: "06-chat-style.jpg", alt: "Hộp thoại Tuỳ chỉnh cuộc trò chuyện", caption: "Mỗi notebook có cách trả lời riêng.", narrow: true },
  },
  {
    icon: Sparkles,
    title: "Studio: tóm tắt, ôn tập, bài kiểm tra, sơ đồ tư duy",
    body: (
      <>
        Ở cột phải, chọn một tác vụ — <b>Tóm tắt nguồn</b>, <b>Ôn tập &amp; Câu hỏi</b> (câu hỏi thường gặp hoặc hướng dẫn
        ôn tập theo chủ đề bạn mô tả), <b>Mục lục chủ đề</b>, <b>Dòng thời gian</b>, <b>Bài kiểm tra</b> (trắc nghiệm 5-50
        câu, làm và chấm điểm ngay) hay <b>Sơ đồ tư duy</b> (vẽ nhánh ý theo chủ đề). Kết quả được lưu thành ghi chú, có
        trích dẫn, sửa được và tải về dạng .md; bấm ⤢ để mở ghi chú to ngang khung trò chuyện.
      </>
    ),
    img: { src: "07-studio-note.jpg", alt: "Ghi chú tóm tắt do Studio tạo", caption: "Ghi chú Studio vẫn giữ trích dẫn.", narrow: true },
  },
  {
    icon: Gauge,
    title: "Kiểm soát chi phí",
    body: (
      <>
        Vào <b>Cài đặt → Chi phí &amp; sao lưu</b> để xem chi phí theo ngày, theo model, theo notebook; đặt hạn mức USD
        (hãng chính chủ) hoặc hạn mức token (Custom Provider) theo ngày / tháng (giờ Việt Nam). Trong notebook, xem nhanh ở{" "}
        <b>Tuỳ chỉnh → Hạn mức sử dụng</b>. Ở đây cũng có <b>sao lưu</b> toàn bộ dữ liệu và <b>nhập notebook</b> từ tệp .zip.
      </>
    ),
  },
];

const TIPS = [
  "Câu hỏi càng cụ thể, câu trả lời càng sát: nêu rõ chương, mục hay khái niệm bạn muốn hỏi.",
  "Tắt bớt nguồn không liên quan để AI tập trung và tốn ít token hơn.",
  "Tài liệu dài nhiều chương (giáo trình, sách, báo cáo, luận văn…): chọn bộ đọc hiểu “đọc theo ngữ cảnh” (Voyage Context 4) để AI tìm đúng đoạn hơn.",
  "Câu trả lời chưa ưng ý? Đổi model ở góc dưới ô chat rồi hỏi lại. Gặp lỗi thì bấm tên một model khác ngay dưới thông báo lỗi.",
  "Muốn chuyển notebook sang máy khác: Tuỳ chỉnh → Xuất .zip, rồi nhập lại ở Cài đặt → Chi phí & sao lưu.",
];

export function AboutPanel() {
  const remoteView = useRemoteView();
  const [zoom, setZoom] = useState<{ src: string; alt: string } | null>(null);

  return (
    <div className="space-y-6">
      {/* 1. Giới thiệu */}
      <section className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
        <div className="border-b border-line bg-linear-to-br from-accent-soft/70 via-surface to-surface px-5 py-6 sm:px-7 sm:py-8">
          <div className="flex items-center gap-3">
            <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" aria-hidden className="size-12 shrink-0" />
            <div>
              <h2 className="font-serif text-[24px] font-medium leading-tight tracking-tight text-fg">ResearchBook</h2>
              <p className="text-[13px] text-fg-3">Sổ tay nghiên cứu chạy trên máy tính của bạn</p>
            </div>
          </div>
          <p className="mt-4 max-w-2xl text-[14.5px] leading-relaxed text-fg-2">
            ResearchBook giúp bạn <b className="font-medium text-fg">đọc hiểu và hỏi đáp trên chính tài liệu của mình</b>:
            giáo trình, bài báo, báo cáo, ghi chép… Bạn gom tài liệu vào một notebook, đặt câu hỏi, và AI trả lời như một
            nhà nghiên cứu cẩn thận — mỗi ý đều kèm trích dẫn để bạn bấm vào kiểm tra lại đoạn gốc. Không phải đoán xem AI
            “lấy thông tin ở đâu”.
          </p>
        </div>
        <div className="grid gap-px bg-line sm:grid-cols-2">
          {FEATURES.map(({ icon: Icon, title, text }, i) => (
            <div
              key={title}
              // Số ô lẻ: ô cuối trải hết hàng (không để lộ ô trống trong lưới 2 cột).
              className={`flex gap-3 bg-surface px-5 py-4 sm:px-7 ${
                i === FEATURES.length - 1 && FEATURES.length % 2 ? "sm:col-span-2" : ""
              }`}
            >
              <Icon className="mt-0.5 size-[18px] shrink-0 text-accent-text" aria-hidden />
              <div>
                <h3 className="text-[14px] font-medium text-fg">{title}</h3>
                <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 2. Hướng dẫn sử dụng */}
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-serif text-[21px] font-medium tracking-tight text-fg">Bắt đầu trong 5 phút</h2>
            <p className="mt-1 text-sm text-fg-3">Làm lần lượt các bước dưới đây. Bấm vào ảnh để xem to.</p>
          </div>
          <Link
            to="/?welcome=1"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
          >
            <Wand2 className="size-4 text-accent-text" /> Mở hướng dẫn từng bước
          </Link>
        </div>
        <ol className="mt-6 space-y-8">
          {STEPS.map((s, i) => (
            <li key={s.title} className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] md:gap-6">
              <div className="flex gap-3.5">
                <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent text-[13px] font-semibold text-white tabular-nums">
                  {i + 1}
                </span>
                <div className="min-w-0 pt-0.5">
                  <h3 className="flex items-center gap-2 text-[15px] font-medium text-fg">
                    <s.icon className="size-4 shrink-0 text-accent-text" aria-hidden /> {s.title}
                  </h3>
                  <p className="mt-1.5 text-[13.5px] leading-relaxed text-fg-2 [&_b]:font-medium [&_b]:text-fg [&_kbd]:rounded [&_kbd]:border [&_kbd]:border-line [&_kbd]:bg-subtle [&_kbd]:px-1.5 [&_kbd]:font-mono [&_kbd]:text-[11px] [&_kbd]:text-fg-2">{s.body}</p>
                </div>
              </div>
              {s.img && (
                <figure className={s.img.narrow ? "md:max-w-[22rem] md:justify-self-center" : ""}>
                  <button
                    type="button"
                    onClick={() => setZoom({ src: IMG(s.img!.src), alt: s.img!.alt })}
                    className="block w-full cursor-zoom-in overflow-hidden rounded-xl border border-line bg-subtle shadow-[0_1px_3px_rgba(25,24,21,0.08)] transition hover:border-line-strong hover:shadow-[0_4px_14px_rgba(25,24,21,0.12)]"
                    aria-label={`Xem to ảnh: ${s.img.alt}`}
                  >
                    <img src={IMG(s.img.src)} alt={s.img.alt} loading="lazy" decoding="async" className="block h-auto w-full" />
                  </button>
                  <figcaption className="mt-1.5 text-center text-xs text-fg-3">{s.img.caption}</figcaption>
                </figure>
              )}
            </li>
          ))}
        </ol>

        <div className="mt-8 rounded-xl border border-line bg-subtle/45 p-4 sm:p-5">
          <h3 className="text-[14px] font-medium text-fg">Mẹo nhỏ</h3>
          <ul className="mt-2 space-y-1.5 text-[13px] leading-relaxed text-fg-2">
            {TIPS.map((t) => (
              <li key={t} className="flex gap-2">
                <span className="mt-[7px] size-1.5 shrink-0 rounded-full bg-accent/70" aria-hidden />
                <span>{t}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Gặp sự cố: tệp báo lỗi để gửi người hỗ trợ (chỉ trên máy tính chạy ResearchBook) */}
      {!remoteView && <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
              <LifeBuoy className="size-5 text-accent-text" /> Gặp sự cố?
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
              Bấm <b className="font-medium text-fg">Tạo tệp báo lỗi</b> rồi gửi tệp đó cho người hỗ trợ bạn. Tệp gồm phiên
              bản, cấu hình và nhật ký gần đây; <b className="font-medium text-fg">không</b> có nội dung tài liệu, câu hỏi
              hay API key (đã tự xoá). Mở xem trước khi gửi nếu muốn. ResearchBook không mở được thì gõ{" "}
              <code className="rounded bg-subtle px-1 py-0.5 font-mono text-[12px]">rsbook report</code> trong Command Prompt.
            </p>
          </div>
          <a
            href="/api/system/report"
            download
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
          >
            <FileDown className="size-4 text-accent-text" /> Tạo tệp báo lỗi
          </a>
        </div>
      </section>}

      {/* 3. Ủng hộ */}
      <section className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
        <div className="grid gap-0 md:grid-cols-[minmax(0,1fr)_17rem] lg:grid-cols-[minmax(0,1fr)_21rem]">
          <div className="flex flex-col justify-center p-6 sm:p-8">
            <h2 className="flex items-center gap-2.5 font-serif text-[26px] font-medium tracking-tight text-fg">
              <HandHeart className="size-6 text-accent-text" /> Donate cho vua
            </h2>
            <div className="mt-3 space-y-3 text-[16px] leading-relaxed text-fg-2 [&_b]:font-semibold [&_b]:text-fg">
              <p>
                Chào bạn, mình là Huy, <b>sinh viên năm cuối sắp ra trường</b>. Chưa phải ông cụ râu tóc bạc phơ đâu nha 😎.
              </p>
              <p>
                ResearchBook được code trong những đêm lẽ ra phải ôn thi, đổi bằng vài chục ly cà phê, một nắm tóc và vô số
                lần thốt lên <i>“ơ, máy mình chạy được mà?”</i>.
              </p>
              <p>
                Nếu app giúp bạn qua môn, kịp deadline, hay đỡ phải đọc 300 trang PDF lúc 2 giờ sáng, thì quét mã cho mình
                xin <b>ly trà sữa</b> nhé 🧋. Bạn được tiếng thơm, mình có động lực fix bug, còn con cún thì có cơm ăn 🐶.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setZoom({ src: IMG("donate.webp"), alt: "Mã QR ủng hộ tác giả" })}
            className="group relative block cursor-zoom-in overflow-hidden border-t border-line bg-[#cfcdc9] max-md:aspect-[768/922] md:min-h-[20.4rem] md:border-l md:border-t-0 lg:min-h-[25.2rem]"
            aria-label="Xem to ảnh mã QR ủng hộ"
          >
            {/* Ảnh lấp kín cột, không còn dải trống hai bên. Cột ảnh có bề rộng cố định và luôn cao tối thiểu
                bằng chiều cao tự nhiên của ảnh (768 x 922): phần chữ dài hơn thì ảnh chỉ bị cắt bớt phần tường
                xám hai bên - không bao giờ cắt mất mã QR hay dòng chữ phía dưới. */}
            <img
              src={IMG("donate.webp")}
              alt="Chú cún cầm mã QR VietQR: “Nếu các nhà hảo tâm có tấm lòng, cho cháu ít tiền mua thức ăn”"
              loading="lazy"
              decoding="async"
              className="absolute inset-0 size-full object-cover object-center transition duration-300 group-hover:scale-[1.02]"
            />
          </button>
        </div>
      </section>

      <p className="pb-2 text-center text-[13px] text-fg-3">2026 Edition - Made in Phạm Quang Huy</p>

      {zoom && <Lightbox src={zoom.src} alt={zoom.alt} onClose={() => setZoom(null)} />}
    </div>
  );
}

/** Xem ảnh to: bấm ra ngoài, nút X hoặc phím Esc để đóng. */
function Lightbox({ src, alt, onClose }: { src: string; alt: string; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={alt}
      onClick={onClose}
      className="fixed inset-0 z-[90] flex items-center justify-center bg-black/75 p-3 backdrop-blur-[2px] sm:p-8"
    >
      <button
        type="button"
        onClick={onClose}
        aria-label="Đóng"
        className="absolute right-3 top-3 inline-flex size-9 cursor-pointer items-center justify-center rounded-full bg-white/15 text-white transition hover:bg-white/25"
      >
        <X className="size-5" />
      </button>
      <img
        src={src}
        alt={alt}
        onClick={(e) => e.stopPropagation()}
        className="max-h-full max-w-full rounded-xl object-contain shadow-2xl"
      />
    </div>
  );
}
