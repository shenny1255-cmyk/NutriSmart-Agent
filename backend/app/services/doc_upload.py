"""Bóc nội dung bài viết từ file Chuyên gia/Admin tải lên.

Chỉ nhận PDF và Word (.docx). Kết quả là văn bản Markdown gọn (## tiêu đề mục, - gạch đầu
dòng, **đậm**, ![chú thích](ảnh)) để trang đọc hiển thị đúng định dạng:
- Word: giữ tiêu đề mục, danh sách, chữ đậm/nghiêng và tách ảnh trong file ra lưu riêng.
- PDF: chỉ lấy chữ (ảnh trong PDF thường là logo/mảnh vỡ), rồi làm sạch: bỏ số trang và
  dòng đầu/chân trang lặp lại, nối các dòng bị ngắt giữa câu, dòng VIẾT HOA thành tiêu đề mục.
"""
import io
import logging
import re
import statistics
import unicodedata
import uuid
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

logger = logging.getLogger(__name__)

DUOI_FILE_HO_TRO = (".pdf", ".docx")
KICH_THUOC_TOI_DA = 10 * 1024 * 1024        # 10 MB cho file bài viết
KICH_THUOC_ANH_TOI_DA = 5 * 1024 * 1024     # 5 MB cho mỗi ảnh
# Ảnh bài viết phục vụ qua API (cùng proxy /api với frontend), xem StaticFiles trong main.py
MEDIA_PREFIX = "/api/v1/media/articles/"


class LoaiFileKhongHoTro(ValueError):
    """File không thuộc DUOI_FILE_HO_TRO."""


class AnhKhongHopLe(ValueError):
    """Dữ liệu không phải ảnh JPG/PNG/WEBP hoặc quá lớn."""


@dataclass
class KetQuaDocFile:
    text: str
    images: list[str] = field(default_factory=list)
    title: str | None = None   # Heading 1 duy nhất ở đầu file Word = tiêu đề bài


# ---------- Ảnh ----------

def _duoi_anh(du_lieu: bytes) -> str | None:
    """Nhận diện ảnh theo chữ ký file (không tin đuôi tên file)."""
    if du_lieu.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if du_lieu.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(du_lieu) > 12 and du_lieu[:4] == b"RIFF" and du_lieu[8:12] == b"WEBP":
        return ".webp"
    return None


def thu_muc_anh() -> Path:
    from app.config import settings
    thu_muc = Path(settings.MEDIA_DIR) / "articles"
    thu_muc.mkdir(parents=True, exist_ok=True)
    return thu_muc


def luu_anh_bai_viet(du_lieu: bytes) -> str:
    """Lưu ảnh vào thư mục media, trả về đường dẫn công khai để chèn vào bài."""
    if len(du_lieu) > KICH_THUOC_ANH_TOI_DA:
        raise AnhKhongHopLe(f"Ảnh vượt quá {KICH_THUOC_ANH_TOI_DA // (1024 * 1024)} MB.")
    duoi = _duoi_anh(du_lieu)
    if duoi is None:
        raise AnhKhongHopLe("Chỉ nhận ảnh JPG, PNG hoặc WEBP.")
    ten = f"{uuid.uuid4().hex}{duoi}"
    (thu_muc_anh() / ten).write_bytes(du_lieu)
    return MEDIA_PREFIX + ten


def la_anh_he_thong(url: str | None) -> bool:
    """Ảnh do hệ thống lưu (không nhận link ảnh ngoài) và file vẫn còn trên đĩa."""
    if not url or not url.startswith(MEDIA_PREFIX):
        return False
    ten = url[len(MEDIA_PREFIX):]
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", ten):
        return False
    return (thu_muc_anh() / ten).is_file()


_ANH_MD = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")


def loc_anh_ngoai(noi_dung: str) -> str:
    """Bỏ ảnh trỏ ra link ngoài trong Markdown, chỉ giữ ảnh do hệ thống lưu."""
    def thay(m: re.Match) -> str:
        return m.group(0) if m.group(2).startswith(MEDIA_PREFIX) else ""
    return re.sub(r"\n{3,}", "\n\n", _ANH_MD.sub(thay, noi_dung or "")).strip()


def anh_trong_bai(noi_dung: str) -> list[str]:
    return [m.group(2) for m in _ANH_MD.finditer(noi_dung or "")]


# ---------- Đọc file ----------

def doc_file_bai_viet(ten_file: str, noi_dung: bytes) -> KetQuaDocFile:
    """Đọc file PDF/Word thành Markdown; ném LoaiFileKhongHoTro nếu không phải hai loại này."""
    ten = (ten_file or "").lower()
    if ten.endswith(".pdf"):
        return KetQuaDocFile(text=_doc_pdf(noi_dung))
    if ten.endswith(".docx"):
        return _doc_docx(noi_dung)
    raise LoaiFileKhongHoTro(
        f"Chỉ nhận file PDF (.pdf) hoặc Word (.docx) - file '{ten_file}' không dùng được. "
        "Nếu là bài ngắn, hãy chọn Tự viết bài."
    )


def doc_text_tu_file(ten_file: str, noi_dung: bytes) -> str:
    """Giữ tương thích chỗ cũ: chỉ lấy phần chữ."""
    return doc_file_bai_viet(ten_file, noi_dung).text


def _doc_pdf(noi_dung: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(noi_dung))
    cac_trang = []
    for i, trang in enumerate(reader.pages):
        try:
            cac_trang.append(trang.extract_text() or "")
        except Exception as e:
            logger.warning("Không bóc được chữ ở trang %s của PDF: %s", i + 1, e)
    return lam_sach_van_ban_pdf(cac_trang)


def _doc_docx(noi_dung: bytes) -> KetQuaDocFile:
    import mammoth

    anh: list[str] = []

    def chuyen_anh(image):
        with image.open() as f:
            du_lieu = f.read()
        try:
            url = luu_anh_bai_viet(du_lieu)
        except AnhKhongHopLe:
            # Ảnh EMF/WMF/quá lớn: bỏ qua thay vì làm hỏng cả bài
            return {"src": ""}
        anh.append(url)
        return {"src": url, "alt": (image.alt_text or "").strip()}

    try:
        ket_qua = mammoth.convert_to_html(
            io.BytesIO(noi_dung), convert_image=mammoth.images.img_element(chuyen_anh),
        )
    except Exception as e:  # file hỏng hoặc không phải docx thật
        raise LoaiFileKhongHoTro(f"Không đọc được file Word: {e}") from e
    html = ket_qua.value
    # File Word chỉ có một Heading 1 ở đầu: đó là tiêu đề bài, tách riêng để không lặp trong
    # nội dung; các Heading 2 khi đó thành tiêu đề mục (##).
    tieu_de = None
    m = re.match(r"\s*<h1[^>]*>(.*?)</h1>", html, re.S)
    if m and html.count("<h1") == 1:
        tieu_de = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip() or None
        html = html[m.end():]
    return KetQuaDocFile(text=html_sang_markdown(html), images=anh, title=tieu_de)


# ---------- HTML (từ Word) → Markdown ----------

class _HtmlSangMarkdown(HTMLParser):
    KHOI = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "td", "th"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.khoi: list[str] = []
        self.dong: list[str] = []
        self.loai: str | None = None
        self.danh_sach: list[list] = []   # mỗi cấp: [ordered, số thứ tự]
        self.trich_dan = 0
        self.hang: list[str] | None = None

    def _xa(self):
        chu = re.sub(r"\s+", " ", "".join(self.dong)).strip()
        chu = re.sub(r"\*\*\s*\*\*", "", chu)
        self.dong = []
        loai, self.loai = self.loai, None
        if not chu or chu in ("**", "*"):
            return
        if self.hang is not None and loai in ("td", "th"):
            self.hang.append(chu)
            return
        if loai == "h2like":
            self.khoi.append(f"## {chu}")
        elif loai == "h3like":
            self.khoi.append(f"### {chu}")
        elif loai == "li":
            cap = max(0, len(self.danh_sach) - 1)
            ordered, so = self.danh_sach[-1] if self.danh_sach else (False, 0)
            dau = f"{so}." if ordered else "-"
            self.khoi.append(("  " * cap) + f"{dau} {chu}")
        elif self.trich_dan:
            self.khoi.append(f"> {chu}")
        else:
            self.khoi.append(chu)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.KHOI:
            self._xa()
            self.loai = {"h1": "h2like", "h2": "h3like" if self._co_h1 else "h2like"}.get(tag, tag)
            if tag in ("h3", "h4", "h5", "h6"):
                self.loai = "h3like"
            if tag == "li" and self.danh_sach:
                self.danh_sach[-1][1] += 1
        elif tag in ("ul", "ol"):
            self._xa()
            self.danh_sach.append([tag == "ol", 0])
        elif tag == "blockquote":
            self._xa()
            self.trich_dan += 1
        elif tag == "tr":
            self._xa()
            self.hang = []
        elif tag in ("strong", "b"):
            self.dong.append("**")
        elif tag in ("em", "i"):
            self.dong.append("*")
        elif tag == "br":
            self.dong.append(" ")
        elif tag == "img":
            src = (a.get("src") or "").strip()
            if src:
                self._xa()
                self.khoi.append(f"![{(a.get('alt') or '').strip()}]({src})")

    def handle_endtag(self, tag):
        if tag in self.KHOI:
            self._xa()
        elif tag in ("ul", "ol"):
            self._xa()
            if self.danh_sach:
                self.danh_sach.pop()
        elif tag == "blockquote":
            self._xa()
            self.trich_dan = max(0, self.trich_dan - 1)
        elif tag == "tr":
            self._xa()
            if self.hang:
                self.khoi.append(" · ".join(self.hang))
            self.hang = None
        elif tag in ("strong", "b"):
            self.dong.append("**")
        elif tag in ("em", "i"):
            self.dong.append("*")

    def handle_data(self, data):
        self.dong.append(data)

    _co_h1 = False


def html_sang_markdown(html: str) -> str:
    p = _HtmlSangMarkdown()
    # Bài có cả H1 lẫn H2: H1 → ##, H2 → ###. Bài chỉ dùng H2 trở xuống: H2 → ##.
    p._co_h1 = "<h1" in html
    p.feed(html)
    p._xa()
    out: list[str] = []
    for khoi in p.khoi:
        if out and _la_muc_ds(khoi) and _la_muc_ds(out[-1]):
            out[-1] += "\n" + khoi
        else:
            out.append(khoi)
    return "\n\n".join(out).strip()

def _la_muc_ds(khoi: str) -> bool:
    return bool(re.match(r"^\s*(-|\d+\.)\s", khoi.split("\n")[-1]))


# ---------- Làm sạch chữ từ PDF ----------

_SO_TRANG = re.compile(
    r"^(?:(?:trang|page)\s*\d{1,4}(?:\s*(?:/|trên|of)\s*\d{1,4})?|-\s*\d{1,4}\s*-|\d{1,3})$",
    re.IGNORECASE,
)
_DAU_DONG_DS = re.compile(r"^\s*[•●▪◦■\-–*]\s+")
_BULLET_LA = re.compile(r"^\s*[•●▪◦■+]\s+")
_TIEU_DE_MUC = re.compile(
    r"^(?:#{1,6}\s+|\d+(?:\.\d+)*\.\s+|[IVXLCDM]+\.\s+|(?:Chương|Mục|Phần)\s+\w+)",
    re.IGNORECASE,
)
_KET_CAU = re.compile(r"[.!?:;…\"”)]$")


def normalize_extracted_text(raw_text: str, ext: str = ".txt") -> str:
    """Chuẩn hóa văn bản trích xuất theo từng định dạng (.pdf, .txt, .md)."""
    if not raw_text:
        return ""
    text = raw_text.replace("\ufeff", "").replace("\x00", "").replace("\ufffd", "")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    duoi = (ext or ".txt").lower()
    if not duoi.startswith("."):
        duoi = "." + duoi

    # File Markdown: dừng sau bước chung để bảo toàn nguyên vẹn heading #, bảng |...|, danh sách, code.
    if duoi == ".md":
        return text

    lines = text.split("\n")

    if duoi == ".pdf":
        sach: list[str] = []
        for raw in lines:
            d = raw.strip()
            if d and _SO_TRANG.match(d):
                continue
            sach.append(d)

        merged: list[str] = []
        for d in sach:
            if not d:
                if merged and merged[-1] != "":
                    merged.append("")
                continue
            if _BULLET_LA.match(d):
                d = "- " + _BULLET_LA.sub("", d)
            if (
                merged
                and merged[-1] != ""
                and not _KET_CAU.search(merged[-1])
                and not _TIEU_DE_MUC.match(d)
                and not re.match(r"^\s*[-*•●▪+]\s+", d)
                and not _TIEU_DE_MUC.match(merged[-1])
            ):
                merged[-1] = merged[-1].rstrip() + " " + d.lstrip()
            else:
                if _TIEU_DE_MUC.match(d) and merged and merged[-1] != "":
                    merged.append("")
                merged.append(d)

        ket_qua = "\n".join(merged)
        return re.sub(r"\n{3,}", "\n\n", ket_qua).strip()

    # Mặc định .txt: chuẩn hóa bullet và tách thoáng trước các tiêu đề mục lớn, giữ nguyên xuống dòng có chủ đích
    out_txt: list[str] = []
    for raw in lines:
        d = raw.rstrip()
        stripped = d.strip()
        if not stripped:
            if out_txt and out_txt[-1] != "":
                out_txt.append("")
            continue
        if _BULLET_LA.match(stripped):
            stripped = "- " + _BULLET_LA.sub("", stripped)
        if _TIEU_DE_MUC.match(stripped) and out_txt and out_txt[-1] != "":
            out_txt.append("")
        out_txt.append(stripped)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out_txt)).strip()


def _la_chu_thuong(ky_tu: str) -> bool:
    return bool(ky_tu) and ky_tu == ky_tu.lower() and ky_tu != ky_tu.upper()


def _la_viet_hoa(dong: str) -> bool:
    chu = [c for c in dong if c.isalpha()]
    return len(chu) >= 4 and len(dong) <= 100 and dong == dong.upper() and len(dong.split()) >= 2


def lam_sach_van_ban_pdf(cac_trang: list[str]) -> str:
    """Biến chữ thô của từng trang PDF thành Markdown đọc được."""
    trang_dong = [[d.strip() for d in (t or "").replace("\r", "").split("\n")] for t in cac_trang]

    # Dòng ngắn lặp lại ở >= 3 trang (và >= một nửa số trang) là đầu/chân trang
    dem: dict[str, int] = {}
    for dong in trang_dong:
        for d in set(x for x in dong if x and len(x) <= 80):
            dem[d] = dem.get(d, 0) + 1
    so_trang = len(trang_dong)
    lap_lai = {d for d, n in dem.items() if so_trang >= 3 and n >= max(3, so_trang // 2)}

    dong_sach: list[str] = []
    for dong in trang_dong:
        for d in dong:
            if d in lap_lai or _SO_TRANG.match(d):
                continue
            dong_sach.append(d)
        dong_sach.append("")   # hết trang

    do_dai = [len(d) for d in dong_sach if len(d) > 20]
    dai_tb = statistics.median(do_dai) if do_dai else 80

    khoi: list[str] = []
    hien_tai: str | None = None      # khối đang gom (đoạn văn hoặc mục danh sách)
    dong_truoc = ""

    def xa():
        nonlocal hien_tai
        if hien_tai:
            khoi.append(hien_tai.strip())
        hien_tai = None

    for d in dong_sach:
        if not d:
            # Trống/hết trang: chỉ ngắt khi câu trước đã kết thúc (câu có thể vắt sang trang sau)
            if hien_tai and _KET_CAU.search(hien_tai):
                xa()
            dong_truoc = ""
            continue
        if _la_viet_hoa(d):
            xa()
            khoi.append("## " + d[0] + d[1:].lower())
            dong_truoc = d
            continue
        if _DAU_DONG_DS.match(d):
            xa()
            hien_tai = "- " + _DAU_DONG_DS.sub("", d)
            dong_truoc = d
            continue
        if hien_tai is None:
            hien_tai = d
        elif hien_tai.endswith("-") and not hien_tai.endswith(" -"):
            hien_tai = hien_tai[:-1] + d          # từ bị gạch nối xuống dòng
        elif _la_chu_thuong(d[0]) or not _KET_CAU.search(hien_tai):
            hien_tai += " " + d                   # câu bị ngắt giữa chừng
        elif hien_tai.startswith("- ") or len(dong_truoc) < 0.7 * dai_tb:
            xa()                                  # dòng trước ngắn + đã hết câu → đoạn mới
            hien_tai = d
        else:
            hien_tai += " " + d
        dong_truoc = d
    xa()

    out: list[str] = []
    for k in khoi:
        if out and k.startswith("- ") and out[-1].split("\n")[-1].startswith("- "):
            out[-1] += "\n" + k
        else:
            out.append(k)
    return normalize_extracted_text("\n\n".join(out).strip(), ext=".pdf")
