import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import {
  BookOpen,
  BookOpenCheck,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  Contact,
  ExternalLink,
  FileDown,
  FilePlus2,
  Gauge,
  Globe,
  HandHeart,
  HardDrive,
  Headphones,
  Keyboard,
  KeyRound,
  LifeBuoy,
  ListOrdered,
  Lock,
  Mail,
  Maximize2,
  MessageSquareQuote,
  PenLine,
  Presentation,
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
import { N, t, tr } from "../../i18n";
import { SCENES, sceneRatio, type SceneId } from "./guide";

/**
 * Tab "Giới thiệu" trong Cài đặt: ResearchBook là gì, hướng dẫn dùng sổ tay theo chương (mỗi bước có ảnh
 * minh hoạ động vẽ bằng giao diện thu gọn - chữ tự đổi theo ngôn ngữ, xem ./guide) và ảnh ủng hộ tác giả
 * (public/about, chạy offline).
 */

const IMG = (name: string) => `${import.meta.env.BASE_URL}about/${name}`;

/** <b> trong câu dịch giữ nguyên thẻ <b> (khung chữ định dạng [&_b], không phải <strong>). */
const bold = { b: (c: ReactNode) => <b>{c}</b> };

const FEATURES = [
  {
    icon: Quote,
    title: N("Trả lời có trích dẫn"),
    text: N("Mỗi ý trong câu trả lời có số [1], [2]… Bấm vào là mở đúng đoạn gốc trong tài liệu để kiểm tra."),
  },
  {
    icon: BookOpenCheck,
    title: N("Chỉ dựa trên nguồn của bạn"),
    text: N("AI chỉ đọc những nguồn bạn bật. Thông tin không có trong tài liệu sẽ được nói rõ, không bịa."),
  },
  {
    icon: Lock,
    title: N("Dữ liệu ở trên máy bạn"),
    text: N("Tài liệu, ghi chú và API key lưu trên máy tính này. Chỉ đoạn cần thiết được gửi tới hãng AI khi bạn hỏi."),
  },
  {
    icon: Sparkles,
    title: N("Nhiều hãng AI, một chỗ"),
    text: N("Gemini, OpenAI, Claude, DeepSeek, Grok, Kimi, Qwen, GLM, MiniMax, Meta Muse, Mistral, Microsoft MAI, OpenRouter, Groq, Perplexity, Command Code hoặc cổng API bên thứ 3."),
  },
  {
    icon: BrainCircuit,
    title: N("Hiểu theo ý nghĩa, không chỉ từ khoá"),
    text: N("Hỏi bằng lời của mình, AI vẫn tìm ra đúng đoạn liên quan. Có bộ đọc hiểu chạy ngay trên máy, miễn phí (tải ở Bộ cài)."),
  },
  {
    icon: Repeat,
    title: N("Chọn bộ đọc hiểu cho từng notebook"),
    text: N("Tài liệu dài, nhiều chương? Dùng bộ của Gemini, OpenAI, Voyage AI, Cohere, Jina AI… Đổi qua lại không phải đọc lại."),
  },
  {
    icon: ScanText,
    title: N("Gọi tên chương là đọc trọn chương"),
    text: N("Hỏi về “Chương 3”, “Điều 5” hay “Phần II”, AI đọc trọn phần đó thay vì vài đoạn rời rạc."),
  },
  {
    icon: Smartphone,
    title: N("Mở trên điện thoại"),
    text: N("Bật ở Cài đặt → Điện thoại: điện thoại cùng WiFi quét mã QR, nhập mật khẩu là dùng được. Kết nối được mã hoá."),
  },
  {
    icon: ListOrdered,
    title: N("Đoạn sát câu hỏi nhất lên đầu"),
    text: N("Bật Xếp hạng lại: AI đọc lại các đoạn tìm được cùng câu hỏi rồi đưa đoạn đúng ý nhất lên trước."),
  },
];

interface Step {
  icon: typeof KeyRound;
  title: string;
  /** Hàm: dịch lúc hiển thị (tr), không dịch sẵn ở cấp module. */
  body: () => ReactNode;
  /** Ảnh minh hoạ động (guide/), alt: mô tả cho trình đọc màn hình; narrow: cảnh dạng cột / hộp thoại. */
  fig?: { scene: SceneId; alt: string; caption: string; narrow?: boolean };
}

interface Chapter {
  id: string;
  title: string;
  lead: string;
  steps: Step[];
}

/** Hướng dẫn dùng sổ tay: chia theo chương, mỗi bước vài câu ngắn kèm ảnh minh hoạ động (guide/). */
const CHAPTERS: Chapter[] = [
  {
    id: "bat-dau",
    title: N("Bắt đầu"),
    lead: N("Ba việc đầu tiên: kết nối AI, tạo notebook, thêm tài liệu."),
    steps: [
      {
        icon: KeyRound,
        title: N("Kết nối một hãng AI"),
        body: () =>
          tr(
            "Vào <b>Cài đặt → AI & API key</b>, chọn một hãng rồi bấm <b>Lấy key</b>. Dán key vào ô, bấm <b>Lưu key</b>. Google Gemini có gói miễn phí, dễ bắt đầu nhất. Dùng cổng API bên thứ 3 thì bấm <b>Add OpenAI Compatible</b> hoặc <b>Add Anthropic Compatible</b>.",
            bold,
          ),
        fig: { scene: "keys", alt: N("Trang Cài đặt, mục AI & API key"), caption: N("Chỉ cần một hãng có key là dùng được.") },
      },
      {
        icon: BookOpen,
        title: N("Tạo notebook"),
        body: () =>
          tr(
            "Ở trang đầu, bấm <b>Tạo notebook</b> (phím <kbd>N</kbd>). Mỗi notebook là một bộ tài liệu cho một chủ đề: một môn học, một dự án, một luận văn. Bấm biểu tượng ghim để đưa notebook hay dùng lên đầu danh sách.",
            bold,
          ),
        fig: { scene: "create", alt: N("Danh sách notebook"), caption: N("Danh sách notebook của bạn.") },
      },
      {
        icon: FilePlus2,
        title: N("Thêm tài liệu"),
        body: () =>
          tr(
            "Bấm <b>Thêm nguồn</b> (phím <kbd>A</kbd>) hoặc kéo thả tệp vào bất kỳ đâu trong notebook. Nhận PDF, Word, PowerPoint, Excel, EPUB, OpenDocument (ODT/ODS/ODP), HTML, TXT, ảnh, văn bản dán vào và trang web. Nhiều nguồn thì gom vào <b>thư mục</b>: tick một thư mục là bật hoặc tắt cả thư mục.",
            bold,
          ),
        fig: { scene: "add", alt: N("Hộp thoại Thêm nguồn tài liệu"), caption: N("Ba cách thêm nguồn: tệp, văn bản, trang web."), narrow: true },
      },
    ],
  },
  {
    id: "hoi-dap",
    title: N("Hỏi đáp có trích dẫn"),
    lead: N("AI chỉ trả lời dựa trên các nguồn bạn đang tick ở cột trái."),
    steps: [
      {
        icon: MessageSquareQuote,
        title: N("Đặt câu hỏi"),
        body: () =>
          tr(
            "Gõ câu hỏi ở ô dưới cùng (phím <kbd>C</kbd>), nhấn <kbd>Enter</kbd> để gửi. Đổi model ở góc dưới ô chat. Câu trả lời hay thì bấm <b>Lưu vào ghi chú</b>.",
            bold,
          ),
        fig: { scene: "ask", alt: N("Notebook với nguồn, câu trả lời có trích dẫn và Studio"), caption: N("Nguồn bên trái, trò chuyện ở giữa, Studio bên phải.") },
      },
      {
        icon: Quote,
        title: N("Kiểm tra trích dẫn"),
        body: () =>
          tr(
            "Mỗi ý có số nhỏ như {num}. Rê chuột để xem nhanh, bấm để mở đúng đoạn gốc được tô sáng ở cột trái. Bấm <b>←</b> để quay lại danh sách nguồn.",
            { ...bold, num: <span className="rounded bg-accent-soft px-1 text-[11px] text-accent-text">1</span> },
          ),
        fig: { scene: "cite", alt: N("Đoạn gốc được tô sáng trong nguồn"), caption: N("Đoạn gốc được tô sáng để bạn đối chiếu.") },
      },
      {
        icon: SlidersHorizontal,
        title: N("Chọn cách AI trả lời"),
        body: () =>
          tr(
            "Bấm biểu tượng thanh trượt trên khung Trò chuyện. Chọn độ dài (Ngắn hơn, Vừa, Dài hơn, Linh hoạt) và kiểu trả lời: <b>Mặc định</b>, <b>Hướng dẫn học tập</b> hoặc <b>Tuỳ chỉnh</b> (bạn tự viết vai trò cho AI).",
            bold,
          ),
        fig: { scene: "style", alt: N("Hộp thoại Tuỳ chỉnh cuộc trò chuyện"), caption: N("Mỗi notebook có cách trả lời riêng."), narrow: true },
      },
      {
        icon: BrainCircuit,
        title: N("Để AI hiểu theo ý nghĩa"),
        body: () =>
          tr(
            "Cuối cột Nguồn có dòng <b>AI đã đọc hiểu xong nguồn</b>: từ đó hỏi bằng lời của mình AI vẫn tìm đúng đoạn. Muốn chạy miễn phí ngay trên máy thì tải bộ đọc hiểu ở <b>Cài đặt → Bộ cài</b>. Tài liệu dài nhiều chương thì bấm vào dòng đó, chọn bộ <b>đọc theo ngữ cảnh</b>.",
            bold,
          ),
        fig: { scene: "embed", alt: N("Bảng chọn bộ đọc hiểu của notebook"), caption: N("Bộ đã đọc xong thì đổi qua không tốn gì."), narrow: true },
      },
    ],
  },
  {
    id: "studio",
    title: N("Studio: ôn tập, báo cáo và slide"),
    lead: N("Cột phải biến nguồn thành ghi chú, báo cáo, slide, bài kiểm tra, thẻ ghi nhớ hay bản nghe."),
    steps: [
      {
        icon: Sparkles,
        title: N("Chọn tác vụ, nêu yêu cầu"),
        body: () =>
          tr(
            "Bấm một ô: <b>Tóm tắt nguồn</b>, <b>Ôn tập & Câu hỏi</b>, <b>Báo cáo</b>, <b>Sơ đồ tư duy</b>… Tác vụ nào cũng hỏi yêu cầu trước khi tạo; nút <b>Nguồn</b> trong hộp thoại thu hẹp nguồn cho riêng lần này. <b>Báo cáo</b> có ba độ dài: <b>Ngắn hơn</b>, <b>Mặc định</b>, <b>Dài hơn</b>.",
            bold,
          ),
        fig: {
          scene: "studio",
          alt: N("Tạo báo cáo trong Studio rồi tải về"),
          caption: N("Kết quả thành ghi chú có trích dẫn, tải về được."),
          narrow: true,
        },
      },
      {
        icon: PenLine,
        title: N("Sửa và tải ghi chú về"),
        body: () =>
          tr(
            "Kết quả lưu vào <b>Ghi chú đã lưu</b>, giữ nguyên trích dẫn. Bấm <b>Sửa nội dung</b> để chỉnh, thanh công cụ nhỏ có in đậm (<kbd>Ctrl+B</kbd>), in nghiêng (<kbd>Ctrl+I</kbd>), gạch chân (<kbd>Ctrl+U</kbd>) và gạch ngang. Nút <b>Tải về</b> lưu ra .md, .txt hoặc Word (.docx); bản .md và Word giữ nguyên các kiểu chữ đó.",
            bold,
          ),
      },
      {
        icon: Presentation,
        title: N("Bản trình bày"),
        body: () =>
          tr(
            "Nêu yêu cầu, chọn 5–20 slide và một <b>Giao diện slide</b>: <b>Tinh gọn</b>, <b>Đêm</b>, <b>Tạp chí</b>, <b>Rực rỡ</b>, hoặc <b>Tuỳ chỉnh</b> - tả màu sắc, phong cách, người xem để AI tự phối màu, chọn font và viết slide theo đúng mô tả. Slide tự đổi bố cục (thẻ, số liệu lớn, các bước, trích dẫn, hai cột) chứ không chỉ gạch đầu dòng. Xem trước ngay trong ghi chú, đổi giao diện nếu muốn rồi bấm <b>Tải về PowerPoint (.pptx)</b>.",
            bold,
          ),
        fig: { scene: "deck", alt: N("Chọn giao diện cho bản trình bày"), caption: N("Đổi giao diện là cả bộ slide đổi theo.") },
      },
      {
        icon: ListOrdered,
        title: N("Bài kiểm tra và thẻ ghi nhớ"),
        body: () =>
          tr(
            "<b>Bài kiểm tra</b>: 5–50 câu trắc nghiệm, làm và chấm điểm ngay. <b>Thẻ ghi nhớ</b>: 5–50 thẻ hỏi–đáp, lật thẻ để tự kiểm tra.",
            bold,
          ),
        fig: { scene: "cards", alt: N("Làm bài kiểm tra và lật thẻ ghi nhớ"), caption: N("Chọn đáp án là biết ngay đúng sai, bấm thẻ để lật.") },
      },
      {
        icon: Headphones,
        title: N("Tóm tắt âm thanh"),
        body: () =>
          t(
            "Nghe nội dung nguồn như podcast: hai người trò chuyện hoặc một người đọc, dài 2, 5 hoặc 10 phút. Tệp MP3 tải về được. Cần API key Google Gemini.",
          ),
      },
      {
        icon: Wand2,
        title: N("Mẫu prompt"),
        body: () =>
          tr(
            "Ô <b>Mẫu prompt</b> có sẵn các mẫu như <b>Phân tích bài báo khoa học</b>, <b>Phản biện lập luận</b>, <b>Thuật ngữ và khái niệm</b>; bấm <b>Tạo mẫu</b> để lưu yêu cầu hay dùng của bạn và dùng lại ở mọi notebook. Chọn mẫu, ghi thêm phần cần <b>Tập trung vào</b> nếu muốn rồi bấm <b>Chạy mẫu</b>. Chọn mẫu ở <b>Tự chạy với mỗi nguồn mới</b> thì mỗi nguồn thêm vào sẽ tự có ghi chú theo mẫu đó.",
            bold,
          ),
      },
    ],
  },
  {
    id: "quan-ly",
    title: N("Quản lý và mẹo"),
    lead: N("Chi phí, dung lượng, sao lưu và vài cách dùng nhanh hơn."),
    steps: [
      {
        icon: Gauge,
        title: N("Kiểm soát chi phí"),
        body: () =>
          tr(
            "<b>Cài đặt → Chi phí & sao lưu</b> cho xem chi phí theo ngày, model, notebook. Đặt hạn mức theo ngày hoặc tháng để không tiêu quá tay.",
            bold,
          ),
      },
      {
        icon: HardDrive,
        title: N("Dung lượng và sao lưu"),
        body: () =>
          tr(
            "<b>Cài đặt → Lưu trữ</b> cho biết ResearchBook chiếm bao nhiêu và phần nào dọn được. Bấm <b>Dọn dẹp</b> để lấy lại chỗ mà không mất gì. Sao lưu toàn bộ hoặc xuất một notebook (.zip) ở tab Chi phí & sao lưu.",
            bold,
          ),
      },
      {
        icon: Smartphone,
        title: N("Mở trên điện thoại"),
        body: () =>
          tr("Bật ở <b>Cài đặt → Điện thoại</b>, đặt mật khẩu. Điện thoại cùng WiFi quét mã QR là dùng được.", bold),
      },
      {
        icon: Keyboard,
        title: N("Phím tắt"),
        body: () =>
          tr(
            "<kbd>N</kbd> tạo notebook, <kbd>A</kbd> thêm nguồn, <kbd>C</kbd> tới ô hỏi, <kbd>/</kbd> tìm, <kbd>[</kbd> <kbd>]</kbd> ẩn / hiện cột. Nhấn <kbd>?</kbd> để xem tất cả.",
          ),
      },
    ],
  },
];

/** Logo thương hiệu (Simple Icons, CC0) vẽ thẳng bằng SVG: chạy offline, không tải ảnh ngoài. */
function BrandIcon({ d, className }: { d: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="currentColor" aria-hidden>
      <path d={d} />
    </svg>
  );
}

const GITHUB_PATH =
  "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12";
const DISCORD_PATH =
  "M20.317 4.3698a19.7913 19.7913 0 00-4.8851-1.5152.0741.0741 0 00-.0785.0371c-.211.3753-.4447.8648-.6083 1.2495-1.8447-.2762-3.68-.2762-5.4868 0-.1636-.3933-.4058-.8742-.6177-1.2495a.077.077 0 00-.0785-.037 19.7363 19.7363 0 00-4.8852 1.515.0699.0699 0 00-.0321.0277C.5334 9.0458-.319 13.5799.0992 18.0578a.0824.0824 0 00.0312.0561c2.0528 1.5076 4.0413 2.4228 5.9929 3.0294a.0777.0777 0 00.0842-.0276c.4616-.6304.8731-1.2952 1.226-1.9942a.076.076 0 00-.0416-.1057c-.6528-.2476-1.2743-.5495-1.8722-.8923a.077.077 0 01-.0076-.1277c.1258-.0943.2517-.1923.3718-.2914a.0743.0743 0 01.0776-.0105c3.9278 1.7933 8.18 1.7933 12.0614 0a.0739.0739 0 01.0785.0095c.1202.099.246.1981.3728.2924a.077.077 0 01-.0066.1276 12.2986 12.2986 0 01-1.873.8914.0766.0766 0 00-.0407.1067c.3604.698.7719 1.3628 1.225 1.9932a.076.076 0 00.0842.0286c1.961-.6067 3.9495-1.5219 6.0023-3.0294a.077.077 0 00.0313-.0552c.5004-5.177-.8382-9.6739-3.5485-13.6604a.061.061 0 00-.0312-.0286zM8.02 15.3312c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9555-2.4189 2.157-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.9555 2.4189-2.1569 2.4189zm7.9748 0c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9554-2.4189 2.1569-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.946 2.4189-2.1568 2.4189Z";
const NPM_PATH =
  "M1.763 0C.786 0 0 .786 0 1.763v20.474C0 23.214.786 24 1.763 24h20.474c.977 0 1.763-.786 1.763-1.763V1.763C24 .786 23.214 0 22.237 0zM5.13 5.323l13.837.019-.009 13.836h-3.464l.01-10.382h-3.456L12.04 19.17H5.113z";

/**
 * Kênh liên hệ (tab Giới thiệu, dưới "Gặp sự cố?"). Website chính thức nằm riêng một hàng, bốn kênh còn lại xếp 2 x 2.
 * text: địa chỉ hiện ra (tên miền / tài khoản, không dịch); label: tên kênh (dịch lúc hiển thị).
 */
const CONTACTS: {
  label: string;
  text: string;
  href: string;
  icon: (p: { className?: string }) => ReactNode;
  tint: string;
  wide?: boolean;
}[] = [
  {
    label: N("Website chính thức"),
    text: "huyrsbook.dev",
    href: "https://huyrsbook.dev/",
    icon: Globe,
    tint: "text-accent-text",
    wide: true,
  },
  {
    label: N("Email"),
    text: "khongcobiet1049@gmail.com",
    href: "mailto:khongcobiet1049@gmail.com",
    icon: Mail,
    tint: "text-accent-text",
  },
  {
    label: "Discord",
    text: "discord.com/invite/8KA7KvGEp",
    href: "https://discord.com/invite/8KA7KvGEp",
    icon: ({ className }) => <BrandIcon d={DISCORD_PATH} className={className} />,
    tint: "text-[#5865F2]",
  },
  {
    label: "GitHub",
    text: "researchbook-team/ResearchBook",
    href: "https://github.com/researchbook-team/ResearchBook.git",
    icon: ({ className }) => <BrandIcon d={GITHUB_PATH} className={className} />,
    tint: "text-fg",
  },
  {
    label: "npm",
    text: "npmjs.com/package/researchbook",
    href: "https://www.npmjs.com/package/researchbook",
    icon: ({ className }) => <BrandIcon d={NPM_PATH} className={className} />,
    tint: "text-[#CB3837]",
  },
];

const TIPS = [
  N("Hỏi càng cụ thể càng sát: nêu rõ chương, mục hay khái niệm bạn muốn hỏi."),
  N("Tắt bớt nguồn không liên quan để AI tập trung hơn và tốn ít token hơn."),
  N("Câu trả lời chưa ưng ý? Đổi model ở góc dưới ô chat rồi hỏi lại."),
  N("Chuyển notebook sang máy khác: Tuỳ chỉnh → Xuất .zip, rồi nhập ở Cài đặt → Chi phí & sao lưu."),
];

export function AboutPanel() {
  const remoteView = useRemoteView();
  // Xem to: ảnh (src) hoặc ảnh minh hoạ động của một bước (scene).
  const [zoom, setZoom] = useState<Zoom | null>(null);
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
              <p className="text-[13px] text-fg-3">{t("Sổ tay nghiên cứu chạy trên máy tính của bạn")}</p>
            </div>
          </div>
          <p className="mt-4 max-w-2xl text-[14.5px] leading-relaxed text-fg-2">
            {tr(
              "ResearchBook giúp bạn <b>đọc hiểu và hỏi đáp trên chính tài liệu của mình</b>: giáo trình, bài báo, báo cáo, ghi chép… Bạn gom tài liệu vào một notebook, đặt câu hỏi, và AI trả lời như một nhà nghiên cứu cẩn thận — mỗi ý đều kèm trích dẫn để bạn bấm vào kiểm tra lại đoạn gốc. Không phải đoán xem AI “lấy thông tin ở đâu”.",
              { b: (c) => <b className="font-medium text-fg">{c}</b> },
            )}
          </p>
        </div>
        <div className="grid gap-px bg-line sm:grid-cols-2 xl:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }, i) => (
            <div
              key={title}
              // Số ô lẻ: ô cuối trải hết hàng (không để lộ ô trống trong lưới 2 cột). Màn rộng 3 cột: 9 ô vừa đủ 3 hàng.
              className={`flex gap-3 bg-surface px-5 py-4 sm:px-7 ${
                i === FEATURES.length - 1 && FEATURES.length % 2 ? "sm:col-span-2" : ""
              } ${i === FEATURES.length - 1 && FEATURES.length % 3 === 0 ? "xl:col-span-1" : ""}`}
            >
              <Icon className="mt-0.5 size-[18px] shrink-0 text-accent-text" aria-hidden />
              <div>
                <h3 className="text-[14px] font-medium text-fg">{t(title)}</h3>
                <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{t(text)}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 2. Hướng dẫn dùng sổ tay */}
      <section ref={guideRef} id="huong-dan" className="rb-card scroll-mt-20 rounded-2xl border border-line bg-surface p-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-serif text-[21px] font-medium tracking-tight text-fg">{t("Hướng dẫn dùng sổ tay")}</h2>
            <p className="mt-1 text-sm text-fg-3">{t("Chọn một chương để xem. Bấm vào ảnh để xem to.")}</p>
          </div>
          <Link
            to="/?welcome=1"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
          >
            <Wand2 className="size-4 text-accent-text" /> {t("Mở hướng dẫn từng bước")}
          </Link>
        </div>

        <div role="tablist" aria-label={t("Các chương")} onKeyDown={onTabKey} className="mt-4 flex flex-wrap gap-2">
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
                <span className={`tabular-nums ${selected ? "" : "text-accent-text"}`}>{i + 1}</span> {t(c.title)}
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
              {t(chapter.title)}
            </h3>
            <p className="mt-0.5 text-[13px] text-fg-3">{t(chapter.lead)}</p>
          </div>
          <ol className="mt-5 space-y-7">
            {chapter.steps.map((s) => (
              <li
                key={s.title}
                className={s.fig ? "grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] md:gap-6" : ""}
              >
                <div className="flex gap-3">
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-text">
                    <s.icon className="size-4" aria-hidden />
                  </span>
                  <div className="min-w-0 pt-0.5">
                    <h4 className="text-[15px] font-medium text-fg">{t(s.title)}</h4>
                    <p className="mt-1 text-[13.5px] leading-relaxed text-fg-2 [&_b]:font-medium [&_b]:text-fg [&_kbd]:rounded [&_kbd]:border [&_kbd]:border-line [&_kbd]:bg-subtle [&_kbd]:px-1.5 [&_kbd]:font-mono [&_kbd]:text-[11px] [&_kbd]:text-fg-2">
                      {s.body()}
                    </p>
                  </div>
                </div>
                {s.fig && (
                  <GuideFigure
                    {...s.fig}
                    paused={zoom !== null}
                    onZoom={() => setZoom({ scene: s.fig!.scene, alt: t(s.fig!.alt) })}
                  />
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
                <ChevronLeft className="size-4" aria-hidden /> {t(CHAPTERS[active - 1].title)}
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
                {t("Tiếp: {title}", { title: t(CHAPTERS[active + 1].title) })} <ChevronRight className="size-4" aria-hidden />
              </button>
            )}
          </div>
        </div>

        <div className="mt-10 rounded-xl border border-line bg-subtle/45 p-4 sm:p-5">
          <h3 className="text-[14px] font-medium text-fg">{t("Mẹo nhỏ")}</h3>
          <ul className="mt-2 space-y-1.5 text-[13px] leading-relaxed text-fg-2">
            {TIPS.map((tip) => (
              <li key={tip} className="flex gap-2">
                <span className="mt-[7px] size-1.5 shrink-0 rounded-full bg-accent/70" aria-hidden />
                <span>{t(tip)}</span>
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
              <LifeBuoy className="size-5 text-accent-text" /> {t("Gặp sự cố?")}
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
              {tr(
                "Bấm <b>Tạo tệp báo lỗi</b> rồi gửi tệp đó cho người hỗ trợ bạn. Tệp gồm phiên bản, cấu hình và nhật ký gần đây; <b>không</b> có nội dung tài liệu, câu hỏi hay API key (đã tự xoá). Mở xem trước khi gửi nếu muốn. ResearchBook không mở được thì gõ {cmd} trong Command Prompt.",
                {
                  b: (c) => <b className="font-medium text-fg">{c}</b>,
                  cmd: <code className="rounded bg-subtle px-1 py-0.5 font-mono text-[12px]">rsbook report</code>,
                },
              )}
            </p>
          </div>
          <a
            href="/api/system/report"
            download
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
          >
            <FileDown className="size-4 text-accent-text" /> {t("Tạo tệp báo lỗi")}
          </a>
        </div>
      </section>}

      {/* Liên hệ: website, email, cộng đồng Discord, mã nguồn, gói npm (cả trên điện thoại) */}
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
          <Contact className="size-5 text-accent-text" /> {t("Liên hệ")}
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
          {t("Góp ý, báo lỗi hay muốn trò chuyện về ResearchBook? Liên hệ qua một trong các kênh dưới đây.")}
        </p>
        <ul className="mt-4 grid gap-2.5 sm:grid-cols-2">
          {CONTACTS.map(({ label, text, href, icon: Icon, tint, wide }) => {
            const external = !href.startsWith("mailto:");
            return (
              <li key={href} className={wide ? "sm:col-span-2" : ""}>
                <a
                  href={href}
                  {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
                  className="group flex h-full items-center gap-3 rounded-xl border border-line bg-subtle/35 px-3.5 py-3 transition hover:border-line-strong hover:bg-subtle focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                >
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line bg-raised">
                    <Icon className={`size-[18px] ${tint}`} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13.5px] font-medium text-fg">{t(label)}</span>
                    <span className="block truncate text-[12.5px] text-fg-3 group-hover:text-fg-2">{text}</span>
                  </span>
                  {external ? (
                    <ExternalLink className="size-3.5 shrink-0 text-fg-3 opacity-60 transition group-hover:opacity-100" aria-hidden />
                  ) : (
                    <Mail className="size-3.5 shrink-0 text-fg-3 opacity-60 transition group-hover:opacity-100" aria-hidden />
                  )}
                </a>
              </li>
            );
          })}
        </ul>
      </section>

      {/* 3. Ủng hộ */}
      <section className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
        <div className="grid gap-0 md:grid-cols-[minmax(0,1fr)_17rem] lg:grid-cols-[minmax(0,1fr)_21rem]">
          <div className="flex flex-col justify-center p-6 sm:p-8">
            <h2 className="flex items-center gap-2.5 font-serif text-[26px] font-medium tracking-tight text-fg">
              <HandHeart className="size-6 text-accent-text" /> {t("Donate cho vua")}
            </h2>
            <div className="mt-3 space-y-3 text-[16px] leading-relaxed text-fg-2 [&_b]:font-semibold [&_b]:text-fg">
              <p>
                {tr("Chào bạn, mình là Huy, <b>sinh viên năm cuối sắp ra trường</b>. Chưa phải ông cụ râu tóc bạc phơ đâu nha 😎.", bold)}
              </p>
              <p>
                {tr(
                  "ResearchBook được code trong những đêm lẽ ra phải ôn thi, đổi bằng vài chục ly cà phê, một nắm tóc và vô số lần thốt lên <i>“ơ, máy mình chạy được mà?”</i>.",
                  { i: (c) => <i>{c}</i> },
                )}
              </p>
              <p>
                {tr(
                  "Nếu app giúp bạn qua môn, kịp deadline, hay đỡ phải đọc 300 trang PDF lúc 2 giờ sáng, thì quét mã cho mình xin <b>ly trà sữa</b> nhé 🧋. Bạn được tiếng thơm, mình có động lực fix bug, còn con cún thì có cơm ăn 🐶.",
                  bold,
                )}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setZoom({ src: IMG("donate.webp"), alt: t("Mã QR ủng hộ tác giả") })}
            className="group relative flex cursor-zoom-in flex-col justify-end overflow-hidden border-t border-line bg-[#c4c2c2] md:border-l md:border-t-0"
            aria-label={t("Xem to ảnh mã QR ủng hộ")}
          >
            {/* Ảnh luôn hiện trọn, đúng tỉ lệ (768 x 922): lấp kín bề rộng cột, không bao giờ bị cắt hay đè (mã QR
                và dòng chữ phía dưới còn nguyên). Chữ bên trái dài hơn ảnh (ngôn ngữ khác, màn hẹp) thì ảnh nằm sát
                đáy, phần trên cột là nền cùng màu tường xám của ảnh; mép trên ảnh mờ dần vài px để không lộ đường nối. */}
            <img
              src={IMG("donate.webp")}
              alt={t("Chú cún cầm mã QR VietQR: “Nếu các nhà hảo tâm có tấm lòng, cho cháu ít tiền mua thức ăn”")}
              width={768}
              height={922}
              loading="lazy"
              decoding="async"
              className="block h-auto w-full [mask-image:linear-gradient(to_bottom,transparent,#000_2.5%)]"
            />
            <span className="absolute right-2 top-2 flex size-7 items-center justify-center rounded-lg border border-line bg-raised/90 text-fg-2 opacity-0 shadow-sm transition group-hover:opacity-100 group-focus-visible:opacity-100">
              <Maximize2 className="size-3.5" aria-hidden />
            </span>
          </button>
        </div>
      </section>

      {/* i18n-ignore: chữ ký tác giả (tên riêng, đã là tiếng Anh) */}
      <p className="pb-2 text-center text-[13px] text-fg-3">2026 Edition - Made in Phạm Quang Huy</p>

      {zoom && <Lightbox zoom={zoom} onClose={() => setZoom(null)} />}
    </div>
  );
}

type Zoom = { alt: string } & ({ src: string; scene?: undefined } | { scene: SceneId; src?: undefined });

/**
 * Ảnh minh hoạ động của một bước. Cả khung là nút "xem to" (nút phủ lên trên, không lồng trong nút) để người
 * dùng không tưởng nhầm các nút vẽ trong ảnh là nút thật.
 */
function GuideFigure({
  scene,
  alt,
  caption,
  narrow,
  paused,
  onZoom,
}: {
  scene: SceneId;
  alt: string;
  caption: string;
  narrow?: boolean;
  paused: boolean;
  onZoom: () => void;
}) {
  const C = SCENES[scene];
  return (
    <figure className={narrow ? "md:w-full md:max-w-[22rem] md:justify-self-center" : ""}>
      <div className="group relative overflow-hidden rounded-xl border border-line shadow-[0_1px_3px_rgba(25,24,21,0.08)] transition hover:border-line-strong hover:shadow-[0_4px_14px_rgba(25,24,21,0.12)]">
        <C paused={paused} />
        <button
          type="button"
          onClick={onZoom}
          aria-label={t("Xem to ảnh: {name}", { name: t(alt) })}
          className="absolute inset-0 cursor-zoom-in rounded-xl focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
        >
          <span className="absolute right-2 top-2 flex size-7 items-center justify-center rounded-lg border border-line bg-raised/90 text-fg-2 opacity-0 shadow-sm transition group-hover:opacity-100 group-focus-within:opacity-100">
            <Maximize2 className="size-3.5" aria-hidden />
          </span>
        </button>
      </div>
      <figcaption className="mt-1.5 text-center text-xs text-fg-3">{t(caption)}</figcaption>
    </figure>
  );
}

/** Xem to (ảnh hoặc ảnh minh hoạ động): bấm ra ngoài, nút X hoặc phím Esc để đóng. */
function Lightbox({ zoom, onClose }: { zoom: Zoom; onClose: () => void }) {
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
      aria-label={zoom.alt}
      onClick={onClose}
      className="fixed inset-0 z-[90] flex items-center justify-center bg-black/75 p-3 backdrop-blur-[2px] sm:p-8"
    >
      <button
        type="button"
        onClick={onClose}
        aria-label={t("Đóng")}
        className="absolute right-3 top-3 inline-flex size-9 cursor-pointer items-center justify-center rounded-full bg-white/15 text-white transition hover:bg-white/25"
      >
        <X className="size-5" />
      </button>
      {zoom.scene ? (
        <ZoomScene id={zoom.scene} />
      ) : (
        <img
          src={zoom.src}
          alt={zoom.alt}
          onClick={(e) => e.stopPropagation()}
          className="max-h-full max-w-full rounded-xl object-contain shadow-2xl"
        />
      )}
    </div>
  );
}

/** Ảnh minh hoạ động phóng to vừa màn hình (giữ tỉ lệ khung, vẽ lại nên vẫn sắc nét). */
function ZoomScene({ id }: { id: SceneId }) {
  const C = SCENES[id];
  return (
    <div
      onClick={(e) => e.stopPropagation()}
      className="overflow-hidden rounded-xl border border-line shadow-2xl"
      style={{ width: `min(100%, 60rem, calc((100dvh - 4rem) * ${sceneRatio(id)}))` }}
    >
      <C />
    </div>
  );
}
