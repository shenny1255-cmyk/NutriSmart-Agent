"""Bóc nội dung bài viết từ file Chuyên gia/Admin tải lên.

Nhận PDF, Word (.docx), TXT và Markdown. Kết quả là văn bản Markdown gọn (## tiêu đề mục, - gạch đầu
dòng, **đậm**, ![chú thích](ảnh)) để trang đọc hiển thị đúng định dạng:
- Word: giữ tiêu đề mục, danh sách, chữ đậm/nghiêng và tách ảnh trong file ra lưu riêng.
- PDF: chỉ lấy chữ (ảnh trong PDF thường là logo/mảnh vỡ), rồi làm sạch: bỏ số trang và
  dòng đầu/chân trang lặp lại, nối các dòng bị ngắt giữa câu, dòng VIẾT HOA thành tiêu đề mục (giữ nguyên chữ).
- TXT: giữ xuống dòng và thụt lề, chuẩn hóa gạch đầu dòng. Markdown: giữ nguyên cú pháp.
Chữ được chuẩn hóa NFC, không dùng NFKC: NFKC đổi 10⁵ thành 105 và 1½ thành 11⁄2.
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

DUOI_FILE_HO_TRO = (".pdf", ".docx", ".txt", ".md")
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
    goc = noi_dung or ""
    moi = _ANH_MD.sub(thay, goc)
    if moi == goc:
        return goc   # không có ảnh ngoài: giữ nguyên thụt lề và dòng trống
    return re.sub(r"\n{3,}", "\n\n", moi).strip()


def anh_trong_bai(noi_dung: str) -> list[str]:
    return [m.group(2) for m in _ANH_MD.finditer(noi_dung or "")]


# ---------- Đọc file ----------

def doc_file_bai_viet(ten_file: str, noi_dung: bytes) -> KetQuaDocFile:
    """Đọc file thành Markdown; ném LoaiFileKhongHoTro nếu không thuộc DUOI_FILE_HO_TRO."""
    ten = (ten_file or "").lower()
    if ten.endswith(".pdf"):
        return KetQuaDocFile(text=_doc_pdf(noi_dung))
    if ten.endswith(".docx"):
        return _doc_docx(noi_dung)
    if ten.endswith(".txt"):
        return _doc_van_ban(noi_dung, ".txt")
    if ten.endswith(".md"):
        return _doc_van_ban(noi_dung, ".md")
    raise LoaiFileKhongHoTro(
        f"Chỉ nhận file PDF, Word (.docx), TXT hoặc Markdown (.md) - file '{ten_file}' không dùng được. "
        "Nếu là bài ngắn, hãy chọn Tự viết bài."
    )


def doc_text_tu_file(ten_file: str, noi_dung: bytes) -> str:
    """Giữ tương thích chỗ cũ: chỉ lấy phần chữ."""
    return doc_file_bai_viet(ten_file, noi_dung).text


def _doc_van_ban(noi_dung: bytes, duoi: str) -> KetQuaDocFile:
    """Đọc .txt/.md mã UTF-8 hoặc UTF-16 có BOM. Bảng mã khác thì báo lỗi, không đoán kẻo hỏng dấu."""
    bang_ma = "utf-16" if noi_dung.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        chu = noi_dung.decode(bang_ma)
    except UnicodeDecodeError as e:
        raise LoaiFileKhongHoTro(
            "Không đọc được file chữ. Hãy mở file và lưu lại với bảng mã UTF-8 rồi tải lên."
        ) from e
    text = loc_anh_ngoai(normalize_extracted_text(chu, ext=duoi))
    # Markdown mở đầu bằng "# ..." thì gợi ý làm tiêu đề bài, nội dung vẫn giữ nguyên
    m = re.match(r"# +(\S[^\n]*)", text) if duoi == ".md" else None
    return KetQuaDocFile(text=text, title=m.group(1).strip() if m else None)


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


# ---------- Chuẩn hóa chữ theo định dạng ----------

_NGAT_DONG = re.compile("\r\n?|[\x0b\x0c\x85\u2028\u2029]")
_KY_TU_AN = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\xad\u200b\u2060\ufeff\ufffd]")
# Chữ ghép hay gặp trong PDF (ﬁ, ﬂ...): tách riêng vì NFC không đổi các ký tự này
_CHU_GHEP = str.maketrans({
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
})

# Dấu + chỉ là gạch đầu dòng khi đứng trước chữ; "+ 200 kcal" là số liệu
_BULLET_LA = re.compile(r"^\s*(?:[•●▪◦■]|\+(?=[ \t]+[^\W\d]))\s+")
_DAU_DONG_DS = re.compile(r"^\s*(?:[•●▪◦■\-–*]|\+(?=[ \t]+[^\W\d]))\s+")
_MUC_DANH_SO = re.compile(r"^\d{1,2}(?:\.\d{1,2})*\.\s+\S")
# "Phần 2:" là tiêu đề, còn "Phần lớn...", "Mục tiêu..." hay "2025. ..." là câu thường
_TIEU_DE_MUC = re.compile(
    r"^(?:#{1,6}\s+|\d{1,2}(?:\.\d{1,2})*\.\s+|[IVX]{1,6}\.\s+|"
    r"(?:Chương|CHƯƠNG|Mục|MỤC|Phần|PHẦN)\s+(?:\d{1,3}|[IVX]{1,6}|[A-Z])(?=\s*(?:[.:)–-]|$)))"
)
_KET_CAU = re.compile(r"[.!?:;…\"”)]$")


def _chuan_hoa_chung(text: str) -> str:
    """Bước an toàn cho mọi định dạng: xuống dòng, ký tự ẩn, dấu tiếng Việt (NFC)."""
    text = _KY_TU_AN.sub("", _NGAT_DONG.sub("\n", text)).replace("\xa0", " ")
    return unicodedata.normalize("NFC", text)


def _bo_dong_trong_hai_dau(text: str) -> str:
    """Bỏ dòng trống đầu/cuối nhưng giữ thụt lề của dòng nội dung đầu tiên."""
    return re.sub(r"\A(?:[ \t]*\n)+", "", text).rstrip()


def normalize_extracted_text(raw_text: str | None, ext: str = ".txt") -> str:
    """Chuẩn hóa văn bản theo từng định dạng (.pdf, .txt, .md)."""
    if not raw_text:
        return ""
    duoi = "." + (ext or ".txt").lower().lstrip(".")
    if duoi == ".pdf":
        return lam_sach_van_ban_pdf(raw_text.split("\f"))

    text = _chuan_hoa_chung(raw_text)
    if duoi == ".md":
        return _bo_dong_trong_hai_dau(text)

    # .txt: chuẩn hóa gạch đầu dòng, tách thoáng trước tiêu đề mục, giữ xuống dòng và thụt lề
    out: list[str] = []
    for raw in text.split("\n"):
        dong = raw.strip()
        if not dong:
            if out and out[-1] != "":
                out.append("")
            continue
        thut_le = raw[:len(raw) - len(raw.lstrip())].expandtabs(2)
        if _BULLET_LA.match(dong):
            dong = "- " + _BULLET_LA.sub("", dong)
        la_tieu_de = not thut_le and _TIEU_DE_MUC.match(dong)
        if la_tieu_de and out and out[-1] != "":
            # "1. ..." ngay sau "1. ..." là danh sách đánh số, không tách rời
            if not (_MUC_DANH_SO.match(dong) and _MUC_DANH_SO.match(out[-1])):
                out.append("")
        out.append(thut_le + dong)
    return _bo_dong_trong_hai_dau("\n".join(out))


# ---------- Làm sạch chữ từ PDF ----------

_TRANG_CO_NHAN = re.compile(r"(?:trang|page)\s*\d{1,4}(?:\s*(?:/|trên|of)\s*\d{1,4})?", re.IGNORECASE)
_TRANG_GIUA_GACH = re.compile(r"[-–]\s*\d{1,4}\s*[-–]")
_TRANG_TREN_TONG = re.compile(r"(\d{1,4})\s*/\s*(\d{1,4})")
_SO_DONG_MEP = 3   # số dòng đầu/cuối mỗi trang được xét là đầu trang/chân trang


def _la_chu_thuong(ky_tu: str) -> bool:
    return bool(ky_tu) and ky_tu == ky_tu.lower() and ky_tu != ky_tu.upper()


def _la_viet_hoa(dong: str) -> bool:
    chu = [c for c in dong if c.isalpha()]
    return len(chu) >= 4 and len(dong) <= 100 and dong == dong.upper() and len(dong.split()) >= 2


def _la_hang_bang(dong: str) -> bool:
    return dong.startswith("|") and dong.count("|") >= 2


def _la_so_lieu(dong: str) -> bool:
    """Dòng kiểu "100g", "1500 kcal", "5 g muối": ô số liệu, không phải đầu/chân trang."""
    return any(c.isdigit() for c in dong) and len(re.findall(r"[^\W\d_]+", dong)) <= 2


def _bo_dau_chan_trang(trang_dong: list[list[str]]) -> list[list[str]]:
    """Bỏ dòng ngắn ở mép trang, lặp lại ở >= 3 trang và >= một nửa số trang."""
    so_trang = len(trang_dong)
    mep: list[set[int]] = []
    dem: dict[str, int] = {}
    for dong in trang_dong:
        co_chu = [i for i, d in enumerate(dong) if d]
        vi_tri = set(co_chu[:_SO_DONG_MEP] + co_chu[-_SO_DONG_MEP:])
        mep.append(vi_tri)
        for d in {dong[i] for i in vi_tri if len(dong[i]) <= 80 and not _la_so_lieu(dong[i])}:
            dem[d] = dem.get(d, 0) + 1
    lap_lai = {d for d, n in dem.items() if n >= max(3, so_trang // 2)}
    return [
        [d for i, d in enumerate(dong) if not (i in vi_tri and d in lap_lai)]
        for dong, vi_tri in zip(trang_dong, mep)
    ]


def _bo_so_trang(trang_dong: list[list[str]]) -> list[list[str]]:
    """Bỏ số trang nhưng giữ số liệu.

    Số đứng một mình ("150") có thể là ô trong bảng, nên chỉ bỏ khi nằm ở mép trang và tăng đều
    theo trang. "- 2 -" chỉ bỏ khi ở mép trang, cạnh nhãn "Trang x/y" hoặc sau một câu đã kết thúc.
    """
    so_trang = len(trang_dong)
    ket_qua: list[list[str]] = []
    for trang, dong in enumerate(trang_dong, start=1):
        co_chu = [d for d in dong if d]
        giu: list[str] = []
        k = -1
        for d in dong:
            if not d:
                giu.append(d)
                continue
            k += 1
            truoc = co_chu[k - 1] if k else ""
            sau = co_chu[k + 1] if k + 1 < len(co_chu) else ""
            o_mep = not truoc or not sau
            if _TRANG_CO_NHAN.fullmatch(d):
                continue
            if _TRANG_GIUA_GACH.fullmatch(d) and (
                o_mep or _KET_CAU.search(truoc)
                or _TRANG_CO_NHAN.fullmatch(truoc) or _TRANG_CO_NHAN.fullmatch(sau)
            ):
                continue
            m = _TRANG_TREN_TONG.fullmatch(d)
            if m and o_mep and so_trang >= 2 and (int(m.group(1)), int(m.group(2))) == (trang, so_trang):
                continue
            giu.append(d)
        ket_qua.append(giu)

    # Số đứng một mình ở mép: độ lệch (số - thứ tự trang) phải giống nhau trên nhiều trang
    mep_so: list[list[tuple[int, int]]] = []   # mỗi trang: (vị trí dòng, độ lệch)
    trang_theo_lech: dict[int, set[int]] = {}
    for trang, dong in enumerate(ket_qua, start=1):
        co_chu_idx = [i for i, d in enumerate(dong) if d]
        ung_vien = []
        for i in set(co_chu_idx[:1] + co_chu_idx[-1:]):
            if re.fullmatch(r"[0-9]{1,4}", dong[i]):
                lech = int(dong[i]) - trang
                ung_vien.append((i, lech))
                trang_theo_lech.setdefault(lech, set()).add(trang)
        mep_so.append(ung_vien)
    lech_hop_le = {
        lech for lech, cac_trang in trang_theo_lech.items()
        if len(cac_trang) >= max(2 if lech == 0 else 3, so_trang // 2)
    }
    return [
        [d for i, d in enumerate(dong) if (i not in {v for v, lech in ung_vien if lech in lech_hop_le})]
        for dong, ung_vien in zip(ket_qua, mep_so)
    ]


def lam_sach_van_ban_pdf(cac_trang: list[str]) -> str:
    """Biến chữ thô của từng trang PDF thành Markdown đọc được."""
    trang_dong = [
        [d.strip() for d in _chuan_hoa_chung(t or "").translate(_CHU_GHEP).split("\n")]
        for t in cac_trang
    ]
    dong_sach: list[str] = []
    for dong in _bo_so_trang(_bo_dau_chan_trang(trang_dong)):
        dong_sach.extend(dong)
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
        dong_truoc_ngan = len(dong_truoc) < 0.7 * dai_tb
        if _la_hang_bang(d):
            xa()
            khoi.append(d)
        elif _la_viet_hoa(d):
            xa()
            khoi.append("## " + d)            # giữ chữ hoa: viết thường sẽ làm sai B12, BMI, WHO...
        elif _DAU_DONG_DS.match(d):
            xa()
            hien_tai = "- " + _DAU_DONG_DS.sub("", d)
        elif hien_tai is None:
            hien_tai = d
        elif _TIEU_DE_MUC.match(d) and (
            _KET_CAU.search(hien_tai) or hien_tai.startswith("- ")
            or _TIEU_DE_MUC.match(hien_tai) or dong_truoc_ngan
        ):
            xa()                                  # mục mới, không phải câu vắt dòng ("từ 6 đến / 12. Sau đó")
            hien_tai = d
        elif hien_tai.endswith("-") and not hien_tai.endswith(" -"):
            # Từ bị gạch nối xuống dòng; "60-/80" và "Omega-/3" thì phải giữ gạch nối
            hien_tai = (hien_tai if d[0].isdigit() else hien_tai[:-1]) + d
        elif (
            hien_tai == dong_truoc and _TIEU_DE_MUC.match(hien_tai) and dong_truoc_ngan
            and not _la_chu_thuong(d[0]) and not d[0].isdigit()
        ):
            xa()                                  # dòng tiêu đề mục ngắn, dòng sau là nội dung
            hien_tai = d
        elif _la_chu_thuong(d[0]) or not _KET_CAU.search(hien_tai):
            hien_tai += " " + d                   # câu bị ngắt giữa chừng
        elif hien_tai.startswith("- ") or dong_truoc_ngan:
            xa()                                  # dòng trước ngắn + đã hết câu → đoạn mới
            hien_tai = d
        else:
            hien_tai += " " + d
        dong_truoc = d
    xa()

    def lien_nhau(truoc: str, sau: str) -> bool:
        """Hàng cùng bảng, hoặc mục cùng danh sách: chỉ cách nhau một lần xuống dòng."""
        if _la_hang_bang(truoc) and _la_hang_bang(sau):
            return True
        return all(k.startswith("- ") or _MUC_DANH_SO.match(k) for k in (truoc, sau))

    out = ""
    for i, k in enumerate(khoi):
        if i:
            out += "\n" if lien_nhau(khoi[i - 1], k) else "\n\n"
        out += k
    return out
