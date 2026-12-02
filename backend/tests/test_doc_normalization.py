"""Chuẩn hóa .pdf/.txt/.md và lọc rác bài web cũ: không được làm sai số liệu hay mất nội dung."""
import time
import unicodedata
from types import SimpleNamespace

import pytest

from app.routers.articles import make_excerpt, media_fields
from app.services.article_cleaner import clean_article_content, noi_dung_hien_thi
from app.services.doc_upload import (
    LoaiFileKhongHoTro, doc_file_bai_viet, lam_sach_van_ban_pdf, loc_anh_ngoai,
    normalize_extracted_text,
)

BANG = "| Nhóm | kcal |\n| --- | --- |\n| Nam | 2500 |"
DOAN = "Nội dung chuyên gia quan trọng về dinh dưỡng. " * 8


# ---------- Đọc file .txt / .md ----------

def test_doc_file_md_giu_nguyen_cu_phap_va_lay_tieu_de():
    md = f"# Nhu cầu năng lượng\n\n## Bảng\n\n{BANG}\n\n- Mục một\n  - Mục con\n\n```\na\n\n\n\nb\n```"
    kq = doc_file_bai_viet("Bai.MD", ("﻿" + md).encode("utf-8"))
    assert kq.text == md
    assert kq.title == "Nhu cầu năng lượng"


@pytest.mark.parametrize("ma_hoa", ["utf-8", "utf-8-sig", "utf-16"])
def test_doc_file_txt_cac_bang_ma_unicode(ma_hoa):
    kq = doc_file_bai_viet("a.txt", "Dinh dưỡng hợp lý\r\nĂn đủ chất".encode(ma_hoa))
    assert kq.text == "Dinh dưỡng hợp lý\nĂn đủ chất"


@pytest.mark.parametrize("du_lieu", [
    b"\xff\xfe\x00", "Giảm muố".encode("utf-8")[:-1], b"\x89PNG\r\n\x1a\n",
])
def test_txt_sai_bang_ma_bao_loi_ro_rang_thay_vi_hong_dau(du_lieu):
    with pytest.raises(LoaiFileKhongHoTro, match="UTF-8"):
        doc_file_bai_viet("a.txt", du_lieu)


def test_doc_file_md_bo_anh_link_ngoai():
    kq = doc_file_bai_viet("a.md", "Đoạn.\n\n![x](https://example.com/a.jpg)\n\nHết.".encode("utf-8"))
    assert "example.com" not in kq.text and "Hết." in kq.text


def test_loc_anh_khong_dung_den_bai_khong_co_anh_ngoai():
    md = "    thụt đầu\n\n\n\nb"
    assert loc_anh_ngoai(md) == md


# ---------- Chuẩn hóa chung: không đổi số liệu ----------

@pytest.mark.parametrize("ext", [".md", ".txt", ".pdf"])
@pytest.mark.parametrize("so_lieu", [
    "Mật độ 10⁵ CFU/g", "Khoảng 10³ kcal", "Dùng 1½ thìa", "BMI 22 kg/m²",
    "Vitamin B₁₂ và Ca²⁺", "Cần 50 µg mỗi ngày", "Nhiệt độ 4℃", "Giảm 1.500,5 kcal (≥ 10%)",
])
def test_giu_nguyen_so_mu_phan_so_don_vi(ext, so_lieu):
    assert normalize_extracted_text(so_lieu, ext) == so_lieu


@pytest.mark.parametrize("ext", [".md", ".txt", ".pdf"])
def test_nfd_thanh_nfc_va_bo_ky_tu_dieu_khien(ext):
    goc = "Dinh dưỡng hợp lý"
    assert normalize_extracted_text(unicodedata.normalize("NFD", goc), ext) == goc
    out = normalize_extracted_text("﻿A\x00\x07b\x1b\x7fc​d­e f", ext)
    assert out == "Abcde f"


def test_ky_tu_ngat_dong_la_van_la_xuong_dong():
    assert normalize_extracted_text("A\x0bB\x0cC\x85D E\rF", ".txt") == "A\nB\nC\nD\nE\nF"


@pytest.mark.parametrize("ext", [".md", ".txt", ".pdf", "md", ""])
@pytest.mark.parametrize("rong", [None, "", " \n "])
def test_chuan_hoa_none_va_rong(ext, rong):
    assert normalize_extracted_text(rong, ext) == ""


def test_md_giu_thut_le_dau_file_va_dong_trong_trong_code():
    md = "    code đầu file\n\n```\na\n\n\n\nb\n```"
    assert normalize_extracted_text("\n\n" + md + "\n", ".md") == md


# ---------- TXT ----------

def test_txt_khong_coi_cau_thuong_la_tieu_de():
    raw = "Hôm nay\nPhần lớn người Việt ăn mặn\nMục tiêu là giảm muối\n2025. Một năm mới"
    assert normalize_extracted_text(raw, ".txt") == raw


def test_txt_tieu_de_that_van_duoc_tach():
    out = normalize_extracted_text("Mở đầu\nPhần 2: Ăn uống\nNội dung\nII. Vận động", ".txt")
    assert "\n\nPhần 2: Ăn uống\n" in out and "\n\nII. Vận động" in out


def test_txt_giu_thut_le_danh_sach_con_bang_va_dau_cong():
    raw = f"- A\n  - con\n\t• cháu\n\n{BANG}\n\n1500 kcal\n+ 200 kcal"
    assert normalize_extracted_text(raw, ".txt") == raw.replace("\t• cháu", "  - cháu")


def test_txt_khong_tach_roi_danh_sach_danh_so():
    assert normalize_extracted_text("1. Ăn rau\n2. Uống nước", ".txt") == "1. Ăn rau\n2. Uống nước"


# ---------- PDF ----------

def test_pdf_giu_so_lieu_dung_rieng_mot_dong():
    out = lam_sach_van_ban_pdf(["Nam\n150\nNữ\n120\n1500\n1800"])
    assert [t for t in out.split() if t.isdigit()] == ["150", "120", "1500", "1800"]


def test_pdf_giu_so_o_cuoi_trang_khong_theo_thu_tu_trang():
    out = lam_sach_van_ban_pdf(["Năng lượng của nam\n150", "Năng lượng của nữ\n120", "Trẻ em\n90"])
    assert all(so in out for so in ("150", "120", "90"))


def test_pdf_bo_so_trang_lien_tiep_ke_ca_khong_bat_dau_tu_1():
    out = lam_sach_van_ban_pdf(["Đoạn một.\n45", "Đoạn hai.\n46", "Đoạn ba.\n47"])
    assert not any(so in out for so in ("45", "46", "47"))


def test_pdf_xoa_so_trang_co_nhan_va_giua_gach():
    out = lam_sach_van_ban_pdf([
        "Nhu cầu mỗi ngày là\n1500 kcal và đạm\n100g mỗi bữa.\nTrang 1/5", "- 2 -\nCâu tiếp theo.",
    ])
    assert out == "Nhu cầu mỗi ngày là 1500 kcal và đạm 100g mỗi bữa.\n\nCâu tiếp theo."


def test_pdf_giu_so_giua_gach_nam_giua_cau():
    assert "- 50 -" in lam_sach_van_ban_pdf(["Tuổi\n- 50 -\nđến 60"])


def test_pdf_khong_coi_o_so_lieu_lap_lai_la_dau_trang():
    trang = [f"Bản tin dinh dưỡng\nMón số {c}\n100g\nGhi chú {c}.\n100 kcal" for c in "ABC"]
    out = lam_sach_van_ban_pdf(trang)
    assert "Bản tin" not in out
    assert out.count("100g") == 3 and out.count("100 kcal") == 3


def test_pdf_giu_gach_noi_giua_hai_so():
    out = lam_sach_van_ban_pdf(["Nên ăn khoảng 60-\n80 kcal và Omega-\n3 mỗi ngày."])
    assert "60-80 kcal" in out and "Omega-3" in out


@pytest.mark.parametrize("ham", [
    lambda s: lam_sach_van_ban_pdf([s]),
    lambda s: normalize_extracted_text(s, ".pdf"),
], ids=["pipeline", "goi-thang"])
def test_pdf_giu_bang_va_khong_ngat_giua_cau(ham):
    assert BANG in ham(f"Bảng nhu cầu.\n{BANG}\nHết bảng.")
    assert ham("Giảm muối theo\nmục tiêu của WHO là 5g.") == "Giảm muối theo mục tiêu của WHO là 5g."
    assert ham("Trong bữa ăn,\nphần lớn năng lượng từ tinh bột.") == (
        "Trong bữa ăn, phần lớn năng lượng từ tinh bột."
    )


def test_pdf_giu_muc_danh_so_va_van_noi_dong_bi_ngat():
    out = lam_sach_van_ban_pdf(["1. Nguyên tắc\nĂn đa dạng.\n2. Giảm muối là việc\ncần làm mỗi ngày."])
    assert "1. Nguyên tắc\n" in out
    assert "\n2. Giảm muối là việc cần làm mỗi ngày." in out


@pytest.mark.parametrize("tieu_de", [
    "VITAMIN B12 VÀ CANXI", "CHỈ SỐ BMI VÀ HBA1C", "KHUYẾN NGHỊ CỦA WHO", "I. TỔNG QUAN", "BỔ SUNG DHA, EPA",
])
def test_pdf_tieu_de_viet_hoa_giu_nguyen_thuat_ngu(tieu_de):
    """Không đổi sang chữ thường: B12, BMI, WHO... sẽ bị sai."""
    out = lam_sach_van_ban_pdf([f"{tieu_de}\nĂn đủ bốn nhóm chất."])
    assert out == f"## {tieu_de}\n\nĂn đủ bốn nhóm chất."


def test_pdf_tach_chu_ghep():
    assert lam_sach_van_ban_pdf(["ﬁber và ﬂour"]) == "fiber và flour"


# ---------- Lọc rác bài web cũ ----------

@pytest.mark.parametrize("rong", [None, "", "   ", "\n\n"])
def test_loc_rac_none_va_rong(rong):
    assert clean_article_content(rong) == ""
    assert noi_dung_hien_thi(rong, "https://vinmec.com/a") == ""
    assert noi_dung_hien_thi(rong, None) == (rong or "")
    assert make_excerpt(rong) == ""


@pytest.mark.parametrize("bai", [
    "Dinh dưỡng\nĂn đủ chất.",
    "Tim mạch\nGiảm muối.",
    f"Vinmec Đà Nẵng phối hợp tổ chức hội thảo dinh dưỡng.\n{DOAN}",
    f"Mở đầu.\n\nVinmec Times City ghi nhận 30% ca thừa cân.\n\n{DOAN}",
    f"Mở đầu.\n\nHệ thống bệnh viện Vinmec khuyến cáo ăn ít muối.\n\n{DOAN}",
    f"Mở đầu.\n\nChấp nhận tất cả cảm xúc khi ăn kiêng là bước đầu.\n\n{DOAN}",
    f"Trang chủ của Viện có bảng kcal.\n\nMục lục thực phẩm: gạo 130 kcal.\n{DOAN}",
    f"Mở đầu.\n\nĐặt lịch qua App - MyVinmec\n\n{DOAN}{DOAN}",
    # Lời mời đặt lịch giữa bài, phần kết luận phía sau ngắn: không được cắt mất kết luận
    "Mở đầu.\nĐặt lịch qua App - MyVinmec\nCổng dịch vụ CSKH 24/7\n"
    "Kết luận: người lớn nên ăn dưới 5g muối mỗi ngày.",
    "Mở đầu.\nĐặt lịch qua App - MyVinmec\nKết luận: người lớn nên ăn dưới 5g muối mỗi ngày.",
])
def test_loc_rac_khong_cat_noi_dung_that(bai):
    assert clean_article_content(bai) == bai.strip()


def test_bai_chuyen_gia_khong_qua_bo_loc_web():
    bai = "Trang chủ\nMục lục\nBài của chuyên gia.\nTùy chỉnh cookie\nChấp nhận tất cả"
    assert noi_dung_hien_thi(bai, None) == bai
    assert noi_dung_hien_thi(bai, "https://vinmec.com/a") == "Bài của chuyên gia."


@pytest.mark.parametrize("dang", ["NFC", "NFD"])
@pytest.mark.parametrize("dau,cuoi", [
    ("Trang chủ\nChuyên trang sức khỏe\n≡\nMục lục\n", "\nTuỳ chỉnh cookie"),
    ("Trang chủ\nChuyên trang sức khoẻ\nTiểu đường\n≡ Mục lục\n", "\nTùy chỉnh cookie\nChấp nhận tất cả"),
    ("Trang chủ Chuyên trang sức khoẻ Dinh dưỡng ≡ Mục lục ",
     " Đặt lịch qua App - MyVinmec Vinmec Đà Nẵng 0236 Tùy chỉnh cookie"),
    ("", "\nHệ thống bệnh viện Đa khoa Quốc tế Vinmec\nVinmec Đà Nẵng\n0236 3711 111\nCổng dịch vụ CSKH 24/7"),
])
def test_loc_rac_cac_bien_the(dang, dau, cuoi):
    than = "Bài viết về giảm muối, mỗi ngày dưới 5g."
    assert clean_article_content(unicodedata.normalize(dang, dau + than + cuoi)) == than


def test_loc_rac_footer_khong_nuot_doan_van_nam_giua_hai_dau_hieu():
    ket_luan = "Kết luận: người lớn nên ăn dưới 5g muối mỗi ngày."
    raw = f"Mở đầu.\nĐặt lịch qua App - MyVinmec\n{ket_luan}\nCổng dịch vụ CSKH 24/7\nTùy chỉnh cookie"
    out = clean_article_content(raw)
    assert out.endswith(ket_luan) and "cookie" not in out


def test_loc_rac_toan_bo_la_rac_thi_giu_ban_goc():
    raw = "Đặt lịch qua App - MyVinmec\nTùy chỉnh cookie"
    assert clean_article_content(raw) == raw


def test_loc_rac_giu_dong_trong_thut_le_va_bang():
    raw = f"Đoạn văn.\n\n• Rau\n  • Rau xanh\n\n{BANG}"
    assert clean_article_content(raw) == f"Đoạn văn.\n\n- Rau\n  - Rau xanh\n\n{BANG}"


@pytest.mark.parametrize("khoi", [
    " ", "\n", "Trang chủ ", "Vinmec Đà Nẵng ", "cookie ", "-", "|", "≡\n", "Tùy chỉnh cookie ",
])
def test_loc_rac_va_doan_gioi_thieu_khong_cham_voi_chuoi_lap_dai(khoi):
    lap = khoi * (100_000 // len(khoi))
    bat_dau = time.perf_counter()
    make_excerpt(clean_article_content("x" + lap + "y"))
    make_excerpt(clean_article_content(lap + "y"))
    assert time.perf_counter() - bat_dau < 3


def test_doan_gioi_thieu_khong_hien_ky_hieu_bang():
    assert make_excerpt(f"Mở đầu.\n\n{BANG}") == "Mở đầu. Nhóm kcal Nam 2500"


def test_phut_doc_va_gioi_thieu_tinh_theo_noi_dung_da_loc():
    than = "Bài viết về giảm muối."
    doc = SimpleNamespace(
        raw_text=than + "\nĐặt lịch qua App - MyVinmec\nTùy chỉnh cookie\n" + "cookie " * 2000,
        source_url="https://vinmec.com/a", summary=None, cover_image_url=None, image_credit=None,
    )
    kq = media_fields(doc)
    assert kq["reading_minutes"] == 1 and kq["excerpt"] == than
