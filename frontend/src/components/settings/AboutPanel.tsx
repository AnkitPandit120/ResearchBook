import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import {
  BookOpen,
  BookOpenCheck,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  FileDown,
  FilePlus2,
  Gauge,
  HandHeart,
  HardDrive,
  Headphones,
  Keyboard,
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
 * Tab "Giới thiệu" trong Cài đặt: ResearchBook là gì, hướng dẫn dùng sổ tay theo chương (có ảnh chụp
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
    text: "Gemini, OpenAI, Claude, DeepSeek, Grok, Kimi, Qwen, GLM, MiniMax, Meta Muse, Mistral, Microsoft MAI, OpenRouter, Groq, Perplexity, Command Code hoặc cổng API bên thứ 3.",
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

interface Chapter {
  id: string;
  title: string;
  lead: string;
  steps: Step[];
}

/** Hướng dẫn dùng sổ tay: chia theo chương, mỗi bước vài câu ngắn (ảnh chụp ở public/about). */
const CHAPTERS: Chapter[] = [
  {
    id: "bat-dau",
    title: "Bắt đầu",
    lead: "Ba việc đầu tiên: kết nối AI, tạo notebook, thêm tài liệu.",
    steps: [
      {
        icon: KeyRound,
        title: "Kết nối một hãng AI",
        body: (
          <>
            Vào <b>Cài đặt → AI &amp; API key</b>, chọn một hãng rồi bấm <b>Lấy key</b>. Dán key vào ô, bấm{" "}
            <b>Lưu key</b>. Google Gemini có gói miễn phí, dễ bắt đầu nhất. Dùng cổng API bên thứ 3 thì bấm{" "}
            <b>Add OpenAI Compatible</b> hoặc <b>Add Anthropic Compatible</b>.
          </>
        ),
        img: { src: "02-settings-keys.jpg", alt: "Trang Cài đặt, mục AI & API key", caption: "Chỉ cần một hãng có key là dùng được." },
      },
      {
        icon: BookOpen,
        title: "Tạo notebook",
        body: (
          <>
            Ở trang đầu, bấm <b>Tạo notebook</b> (phím <kbd>N</kbd>). Mỗi notebook là một bộ tài liệu cho một chủ đề:
            một môn học, một dự án, một luận văn. Bấm biểu tượng ghim để đưa notebook hay dùng lên đầu danh sách.
          </>
        ),
        img: { src: "01-dashboard.jpg", alt: "Danh sách notebook", caption: "Danh sách notebook của bạn." },
      },
      {
        icon: FilePlus2,
        title: "Thêm tài liệu",
        body: (
          <>
            Bấm <b>Thêm nguồn</b> (phím <kbd>A</kbd>) hoặc kéo thả tệp vào bất kỳ đâu trong notebook. Nhận PDF, Word,
            PowerPoint, Excel, TXT, ảnh, văn bản dán vào và trang web. Nhiều nguồn thì gom vào <b>thư mục</b>: tick một
            thư mục là bật hoặc tắt cả thư mục.
          </>
        ),
        img: { src: "04-add-source.jpg", alt: "Hộp thoại Thêm nguồn tài liệu", caption: "Ba cách thêm nguồn: tệp, văn bản, trang web.", narrow: true },
      },
    ],
  },
  {
    id: "hoi-dap",
    title: "Hỏi đáp có trích dẫn",
    lead: "AI chỉ trả lời dựa trên các nguồn bạn đang tick ở cột trái.",
    steps: [
      {
        icon: MessageSquareQuote,
        title: "Đặt câu hỏi",
        body: (
          <>
            Gõ câu hỏi ở ô dưới cùng (phím <kbd>C</kbd>), nhấn <kbd>Enter</kbd> để gửi. Đổi model ở góc dưới ô chat.
            Câu trả lời hay thì bấm <b>Lưu vào ghi chú</b>.
          </>
        ),
        img: { src: "03-notebook.jpg", alt: "Notebook với nguồn, câu trả lời có trích dẫn và Studio", caption: "Nguồn bên trái, trò chuyện ở giữa, Studio bên phải." },
      },
      {
        icon: Quote,
        title: "Kiểm tra trích dẫn",
        body: (
          <>
            Mỗi ý có số nhỏ như <span className="rounded bg-accent-soft px-1 text-[11px] text-accent-text">1</span>. Rê
            chuột để xem nhanh, bấm để mở đúng đoạn gốc được tô sáng ở cột trái. Bấm <b>←</b> để quay lại danh sách
            nguồn.
          </>
        ),
        img: { src: "05-citation.jpg", alt: "Đoạn gốc được tô sáng trong nguồn", caption: "Đoạn gốc được tô sáng để bạn đối chiếu." },
      },
      {
        icon: SlidersHorizontal,
        title: "Chọn cách AI trả lời",
        body: (
          <>
            Bấm biểu tượng thanh trượt trên khung Trò chuyện. Chọn độ dài (Ngắn hơn, Vừa, Dài hơn, Linh hoạt) và kiểu
            trả lời: <b>Mặc định</b>, <b>Hướng dẫn học tập</b> hoặc <b>Tuỳ chỉnh</b> (bạn tự viết vai trò cho AI).
          </>
        ),
        img: { src: "06-chat-style.jpg", alt: "Hộp thoại Tuỳ chỉnh cuộc trò chuyện", caption: "Mỗi notebook có cách trả lời riêng.", narrow: true },
      },
      {
        icon: BrainCircuit,
        title: "Để AI hiểu theo ý nghĩa",
        body: (
          <>
            Cuối cột Nguồn có dòng <b>AI đã đọc hiểu xong nguồn</b>: từ đó hỏi bằng lời của mình AI vẫn tìm đúng đoạn.
            Muốn chạy miễn phí ngay trên máy thì tải bộ đọc hiểu ở <b>Cài đặt → Bộ cài</b>. Tài liệu dài nhiều chương thì
            bấm vào dòng đó, chọn bộ <b>đọc theo ngữ cảnh</b>.
          </>
        ),
        img: { src: "08-embedding.jpg", alt: "Bảng chọn bộ đọc hiểu của notebook", caption: "Bộ đã đọc xong thì đổi qua không tốn gì.", narrow: true },
      },
    ],
  },
  {
    id: "studio",
    title: "Studio: học và ôn tập",
    lead: "Cột phải biến tài liệu thành ghi chú, bài kiểm tra, thẻ ghi nhớ hay bản nghe.",
    steps: [
      {
        icon: Sparkles,
        title: "Tóm tắt, ôn tập, sơ đồ tư duy",
        body: (
          <>
            Chọn một tác vụ: <b>Tóm tắt nguồn</b>, <b>Ôn tập &amp; Câu hỏi</b>, <b>Mục lục chủ đề</b>,{" "}
            <b>Dòng thời gian</b> hoặc <b>Sơ đồ tư duy</b>. Kết quả lưu thành ghi chú có trích dẫn, sửa được và tải về
            dạng .md.
          </>
        ),
        img: { src: "07-studio-note.jpg", alt: "Ghi chú tóm tắt do Studio tạo", caption: "Ghi chú Studio vẫn giữ trích dẫn.", narrow: true },
      },
      {
        icon: ListOrdered,
        title: "Bài kiểm tra và thẻ ghi nhớ",
        body: (
          <>
            <b>Bài kiểm tra</b>: 5–50 câu trắc nghiệm, làm và chấm điểm ngay. <b>Thẻ ghi nhớ</b>: 5–50 thẻ hỏi–đáp,
            lật thẻ để tự kiểm tra.
          </>
        ),
      },
      {
        icon: Headphones,
        title: "Tóm tắt âm thanh",
        body: (
          <>
            Nghe nội dung nguồn như podcast: hai người trò chuyện hoặc một người đọc, dài 2, 5 hoặc 10 phút. Tệp MP3 tải
            về được. Cần API key Google Gemini.
          </>
        ),
      },
    ],
  },
  {
    id: "quan-ly",
    title: "Quản lý và mẹo",
    lead: "Chi phí, dung lượng, sao lưu và vài cách dùng nhanh hơn.",
    steps: [
      {
        icon: Gauge,
        title: "Kiểm soát chi phí",
        body: (
          <>
            <b>Cài đặt → Chi phí &amp; sao lưu</b> cho xem chi phí theo ngày, model, notebook. Đặt hạn mức theo ngày
            hoặc tháng để không tiêu quá tay.
          </>
        ),
      },
      {
        icon: HardDrive,
        title: "Dung lượng và sao lưu",
        body: (
          <>
            <b>Cài đặt → Lưu trữ</b> cho biết ResearchBook chiếm bao nhiêu và phần nào dọn được. Bấm <b>Dọn dẹp</b> để
            lấy lại chỗ mà không mất gì. Sao lưu toàn bộ hoặc xuất một notebook (.zip) ở tab Chi phí &amp; sao lưu.
          </>
        ),
      },
      {
        icon: Smartphone,
        title: "Mở trên điện thoại",
        body: (
          <>
            Bật ở <b>Cài đặt → Điện thoại</b>, đặt mật khẩu. Điện thoại cùng WiFi quét mã QR là dùng được.
          </>
        ),
      },
      {
        icon: Keyboard,
        title: "Phím tắt",
        body: (
          <>
            <kbd>N</kbd> tạo notebook, <kbd>A</kbd> thêm nguồn, <kbd>C</kbd> tới ô hỏi, <kbd>/</kbd> tìm,{" "}
            <kbd>[</kbd> <kbd>]</kbd> ẩn / hiện cột. Nhấn <kbd>?</kbd> để xem tất cả.
          </>
        ),
      },
    ],
  },
];

const TIPS = [
  "Hỏi càng cụ thể càng sát: nêu rõ chương, mục hay khái niệm bạn muốn hỏi.",
  "Tắt bớt nguồn không liên quan để AI tập trung hơn và tốn ít token hơn.",
  "Câu trả lời chưa ưng ý? Đổi model ở góc dưới ô chat rồi hỏi lại.",
  "Chuyển notebook sang máy khác: Tuỳ chỉnh → Xuất .zip, rồi nhập ở Cài đặt → Chi phí & sao lưu.",
];

export function AboutPanel() {
  const remoteView = useRemoteView();
  const [zoom, setZoom] = useState<{ src: string; alt: string } | null>(null);
  // Mỗi chương là một trang riêng: bấm nhãn chương để xem, không phải cuộn qua cả 4 chương.
  const [active, setActive] = useState(0);
  const guideRef = useRef<HTMLElement>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const chapter = CHAPTERS[active];

  const openChapter = (i: number, { focus = false, scroll = false } = {}) => {
    setActive(i);
    if (focus) tabRefs.current[i]?.focus();
    // Từ nút "Chương tiếp" ở cuối trang: đưa đầu phần hướng dẫn về lại tầm nhìn.
    if (scroll && guideRef.current && guideRef.current.getBoundingClientRect().top < 0) {
      guideRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const onTabKey = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    const last = CHAPTERS.length - 1;
    const next =
      e.key === "ArrowRight" ? (active === last ? 0 : active + 1)
      : e.key === "ArrowLeft" ? (active === 0 ? last : active - 1)
      : e.key === "Home" ? 0
      : e.key === "End" ? last
      : null;
    if (next === null) return;
    e.preventDefault();
    openChapter(next, { focus: true });
  };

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

      {/* 2. Hướng dẫn dùng sổ tay */}
      <section ref={guideRef} id="huong-dan" className="rb-card scroll-mt-20 rounded-2xl border border-line bg-surface p-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-serif text-[21px] font-medium tracking-tight text-fg">Hướng dẫn dùng sổ tay</h2>
            <p className="mt-1 text-sm text-fg-3">Chọn một chương để xem. Bấm vào ảnh để xem to.</p>
          </div>
          <Link
            to="/?welcome=1"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
          >
            <Wand2 className="size-4 text-accent-text" /> Mở hướng dẫn từng bước
          </Link>
        </div>

        <div role="tablist" aria-label="Các chương" onKeyDown={onTabKey} className="mt-4 flex flex-wrap gap-2">
          {CHAPTERS.map((c, i) => {
            const selected = i === active;
            return (
              <button
                key={c.id}
                ref={(el) => {
                  tabRefs.current[i] = el;
                }}
                type="button"
                role="tab"
                id={`tab-${c.id}`}
                aria-selected={selected}
                aria-controls={`chuong-${c.id}`}
                tabIndex={selected ? 0 : -1}
                onClick={() => openChapter(i)}
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-[13px] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                  selected
                    ? "border-accent/50 bg-accent-soft font-medium text-accent-text"
                    : "border-line bg-subtle/50 text-fg-2 hover:border-line-strong hover:text-fg"
                }`}
              >
                <span className={`tabular-nums ${selected ? "" : "text-accent-text"}`}>{i + 1}</span> {c.title}
              </button>
            );
          })}
        </div>

        <div
          key={chapter.id}
          role="tabpanel"
          id={`chuong-${chapter.id}`}
          aria-labelledby={`tab-${chapter.id}`}
          className="mt-7"
        >
          <div className="border-b border-line pb-2">
            <h3 className="font-serif text-[18px] font-medium tracking-tight text-fg">
              <span className="mr-2 text-accent-text tabular-nums">{active + 1}.</span>
              {chapter.title}
            </h3>
            <p className="mt-0.5 text-[13px] text-fg-3">{chapter.lead}</p>
          </div>
          <ol className="mt-5 space-y-7">
            {chapter.steps.map((s) => (
              <li
                key={s.title}
                className={s.img ? "grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] md:gap-6" : ""}
              >
                <div className="flex gap-3">
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-text">
                    <s.icon className="size-4" aria-hidden />
                  </span>
                  <div className="min-w-0 pt-0.5">
                    <h4 className="text-[15px] font-medium text-fg">{s.title}</h4>
                    <p className="mt-1 text-[13.5px] leading-relaxed text-fg-2 [&_b]:font-medium [&_b]:text-fg [&_kbd]:rounded [&_kbd]:border [&_kbd]:border-line [&_kbd]:bg-subtle [&_kbd]:px-1.5 [&_kbd]:font-mono [&_kbd]:text-[11px] [&_kbd]:text-fg-2">
                      {s.body}
                    </p>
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

          {/* Chuyển chương ở cuối trang: đọc hết chương này thì sang chương kế, không phải cuộn lên. */}
          <div className="mt-8 flex items-center justify-between gap-3 border-t border-line pt-4">
            {active > 0 ? (
              <button
                type="button"
                onClick={() => openChapter(active - 1, { scroll: true })}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-2 py-1 text-[13px] text-fg-2 transition hover:bg-subtle hover:text-fg"
              >
                <ChevronLeft className="size-4" aria-hidden /> {CHAPTERS[active - 1].title}
              </button>
            ) : (
              <span />
            )}
            {active < CHAPTERS.length - 1 && (
              <button
                type="button"
                onClick={() => openChapter(active + 1, { scroll: true })}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-2 py-1 text-[13px] font-medium text-accent-text transition hover:bg-accent-soft"
              >
                Tiếp: {CHAPTERS[active + 1].title} <ChevronRight className="size-4" aria-hidden />
              </button>
            )}
          </div>
        </div>

        <div className="mt-10 rounded-xl border border-line bg-subtle/45 p-4 sm:p-5">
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
