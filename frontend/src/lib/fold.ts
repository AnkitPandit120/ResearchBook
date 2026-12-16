/** Bỏ dấu tiếng Việt, chữ thường: tìm "can choi" vẫn ra "Căn chòi". */
export function fold(s: string): string {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[đĐ]/g, "d").toLowerCase();
}
