// Đặt giao diện sáng/tối trước khi trang hiển thị (tránh nháy trắng). Tách file riêng để
// Content-Security-Policy không cần cho phép script viết thẳng trong HTML.
(function () {
  try {
    var t = localStorage.getItem("rb-theme");
    var dark = t === "dark" || (t !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    if (dark) document.documentElement.classList.add("dark");
    var f = localStorage.getItem("rb-font");
    if (f === "vietnam" || f === "lora" || f === "times" || f === "arial" || f === "system") document.documentElement.setAttribute("data-font", f);
  } catch (e) {}
})();
