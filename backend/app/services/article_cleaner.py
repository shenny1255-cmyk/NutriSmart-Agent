"""Lọc rác điều hướng/cookie/footer của bài web cũ khi đọc và khi index RAG (không sửa DB).

Nguyên tắc: thà sót rác còn hơn mất nội dung y khoa.
- Chỉ bài lấy từ web (có source_url) mới qua bộ lọc; bài chuyên gia đăng giữ nguyên.
- Đầu bài: chỉ cắt khi dòng đầu chắc chắn là thanh điều hướng.
- Cuối bài: chỉ cắt cụm nhiều dấu hiệu footer nằm sát cuối; chỉ nhắc tên Vinmec thì không cắt,
  và không bao giờ cắt qua một câu văn hoàn chỉnh.
- Mọi regex đều có giới hạn độ dài lặp để không bị chậm với văn bản bất thường.
"""
import re
import unicodedata

_CHUYEN_TRANG = r"Chuyên trang sức (?:kho[eẻ]|khỏe)"

# Thanh điều hướng dồn trên một dòng: "Trang chủ ... ≡ Mục lục <nội dung>", không vắt qua dấu hết câu
_DIEU_HUONG_MOT_DONG = re.compile(
    rf"Trang chủ\b[^\n.!?]{{0,200}}?(?:≡|{_CHUYEN_TRANG}[^\n.!?]{{0,200}}?)[ \t]{{0,3}}Mục lục\b[ \t:]{{0,5}}",
    re.IGNORECASE,
)
_DONG_DIEU_HUONG = re.compile(rf"(?:Trang chủ|{_CHUYEN_TRANG}|≡|(?:≡ ?)?Mục lục)", re.IGNORECASE)
_DONG_MUC_LUC = re.compile(r"(?:≡ ?)?Mục lục", re.IGNORECASE)
# Tên chuyên mục: chỉ bị coi là điều hướng khi nằm giữa "Trang chủ" và "Mục lục"
_DONG_CHUYEN_MUC = re.compile(
    r"(?:Sức (?:kho[eẻ]|khỏe) tổng quát|Sống (?:kho[eẻ]|khỏe)|Dinh dưỡng|Tim mạch|Chia sẻ|In bài viết)",
    re.IGNORECASE,
)
_DONG_TAC_GIA = re.compile(r"bài viết|tác giả|tham vấn|bác sĩ|\bBS|\bThS|\bTS\b", re.IGNORECASE)
_SO_DONG_DIEU_HUONG_TOI_DA = 12

_DAU_HIEU_CUOI = re.compile(
    r"(?P<dat_lich>Đặt lịch qua App {0,3}[-–] {0,3}MyVinmec)"
    r"|(?P<cskh>Cổng dịch vụ CSKH {0,3}24/7)"
    r"|(?P<tuy_chinh>T(?:ùy|uỳ) chỉnh cookie)"
    r"|(?P<chon_loai>Chọn các loại cookie)"
    r"|(?P<chap_nhan>Chấp nhận tất cả)"
    r"|(?P<he_thong>Hệ thống bệnh viện(?: Đa khoa Quốc tế)? Vinmec)"
    r"|(?P<co_so>Vinmec (?:Times City|Central Park|Đà Nẵng|Nha Trang|Phú Quốc|Hạ Long|Hải Phòng|Cần Thơ)\b)"
    r"|(?P<cookie>\bcookies?\b)",
    re.IGNORECASE,
)
# Câu chữ chỉ có trong giao diện web; các dấu hiệu còn lại có thể xuất hiện trong bài thật
_DAU_HIEU_MANH = {"dat_lich", "cskh", "tuy_chinh", "chon_loai"}
_KHOANG_CACH_TOI_DA = 300   # ký tự giữa hai dấu hiệu liền nhau, và từ dấu hiệu cuối đến hết bài
_DUOI_DONG_DON = 100        # ký tự tối đa sau dấu hiệu mạnh duy nhất


def _co_cau_van(doan: str) -> bool:
    """Có câu văn hoàn chỉnh (không nói về cookie) thì là nội dung bài, không được cắt."""
    return any(
        re.search(r"[.!?…]$", dong) and len(dong.split()) >= 6 and "cookie" not in dong.lower()
        for dong in (d.strip() for d in doan.split("\n"))
    )


def _la_dong_nhan(text: str, m: re.Match) -> bool:
    """Dấu hiệu đứng đầu dòng và phía sau chỉ là hết dòng, số điện thoại hoặc địa chỉ, không phải câu văn."""
    truoc = text[max(0, m.start() - 40):m.start()]
    dau_dong = truoc.rpartition("\n")[2].strip() == "" and ("\n" in truoc or m.start() <= 40)
    sau = text[m.end():m.end() + 200].partition("\n")[0]
    return dau_dong and re.match(r"[ \t]{0,5}(?:$|[-–:,(|\d])", sau) is not None


def _cat_dieu_huong_dau_bai(text: str) -> str:
    m = _DIEU_HUONG_MOT_DONG.match(text)
    if m:
        return text[m.end():]

    lines = text.split("\n")
    if not _DONG_DIEU_HUONG.fullmatch(lines[0].strip()):
        return text

    # "Trang chủ" ... "Mục lục": các dòng ngắn ở giữa là tên chuyên mục, trừ dòng ghi tác giả
    bat_dau = 0
    if lines[0].strip().lower() == "trang chủ":
        for i, raw in enumerate(lines[1:_SO_DONG_DIEU_HUONG_TOI_DA], start=1):
            dong = raw.strip()
            if _DONG_MUC_LUC.fullmatch(dong):
                bat_dau = i
                break
            if len(dong) > 40 or re.search(r"[.!?:]$", dong) or _DONG_TAC_GIA.search(dong):
                break

    da_qua_muc_luc = False
    for i in range(bat_dau, len(lines)):
        dong = lines[i].strip()
        if not dong or _DONG_DIEU_HUONG.fullmatch(dong):
            da_qua_muc_luc = da_qua_muc_luc or bool(_DONG_MUC_LUC.fullmatch(dong))
            continue
        if not da_qua_muc_luc and _DONG_CHUYEN_MUC.fullmatch(dong):
            continue
        return "\n".join(lines[i:])
    return ""


def _cat_cuoi_bai(text: str) -> str:
    tat_ca = list(_DAU_HIEU_CUOI.finditer(text))
    dau_hieu = [m for m in tat_ca if m.lastgroup != "cookie"]
    if not dau_hieu:
        return text

    # Phần đuôi sau dấu hiệu cuối phải ngắn; riêng bảng cookie dài thì được nối theo các chữ "cookie"
    cuoi = dau_hieu[-1].end()
    for m in tat_ca:
        if m.start() >= cuoi:
            if m.start() - cuoi > _KHOANG_CACH_TOI_DA:
                break
            cuoi = m.end()
    duoi = len(text) - cuoi
    if duoi > _KHOANG_CACH_TOI_DA or _co_cau_van(text[dau_hieu[-1].end():]):
        return text

    # Gom ngược từ cuối bài các dấu hiệu nằm sát nhau
    i = len(dau_hieu) - 1
    while i > 0:
        giua = (dau_hieu[i - 1].end(), dau_hieu[i].start())
        if giua[1] - giua[0] > _KHOANG_CACH_TOI_DA or _co_cau_van(text[giua[0]:giua[1]]):
            break
        i -= 1
    # Không bắt đầu cắt từ một câu văn chỉ tình cờ nhắc tên bệnh viện
    while i < len(dau_hieu) and dau_hieu[i].lastgroup not in _DAU_HIEU_MANH and not _la_dong_nhan(text, dau_hieu[i]):
        i += 1
    cum = dau_hieu[i:]
    loai = {m.lastgroup for m in cum}
    if not loai & _DAU_HIEU_MANH:
        return text
    if len(loai) == 1 and not (_la_dong_nhan(text, cum[0]) and duoi <= _DUOI_DONG_DON):
        return text
    return text[:cum[0].start()]


def clean_article_content(raw_text: str | None) -> str:
    """Làm sạch rác điều hướng/cookie/footer của bài web cũ. Nếu lọc xong rỗng thì giữ bản gốc."""
    if not raw_text:
        return ""
    text = raw_text.replace("﻿", "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFC", text).strip()

    sach = _cat_cuoi_bai(_cat_dieu_huong_dau_bai(text)).strip() or text
    # Chỉ ăn khoảng trắng trong dòng: giữ thụt lề danh sách con và dòng trống phía trước
    sach = re.sub(r"(?m)^([ \t]*)[•●▪◦■][ \t]+", r"\1- ", sach)
    return re.sub(r"\n{3,}", "\n\n", sach)


def noi_dung_hien_thi(raw_text: str | None, source_url: str | None) -> str:
    """Nội dung để đọc và index: bài web cũ được lọc rác, bài chuyên gia đăng giữ nguyên."""
    if (source_url or "").strip():
        return clean_article_content(raw_text)
    return raw_text or ""
