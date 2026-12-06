"""Kho tài liệu y tế NỘI BỘ dùng cho nút "Xem nguồn".

Nội dung là bản tóm tắt do nhóm soạn từ khuyến nghị công khai; KHÔNG cào web ngoài lúc chạy.
Mỗi nguồn có `highlight` = đoạn quan trọng nhất để giao diện tô sáng.
Chuyên viên cần đối chiếu bản gốc (field `reference`) trước khi dùng cho báo cáo chính thức.
"""
from __future__ import annotations

SOURCES: dict[str, dict] = {
    "weight-loss-rate": {
        "id": "weight-loss-rate",
        "title": "Tốc độ giảm cân an toàn",
        "publisher": "NHLBI/NIH - Aim for a Healthy Weight; CDC - Losing Weight",
        "reference": "https://www.cdc.gov/healthy-weight-growth/losing-weight/index.html",
        "topics": ["LOSE_WEIGHT"],
        "content": (
            "Giảm cân dần và đều có xu hướng duy trì lâu dài tốt hơn giảm nhanh.\n"
            "Tốc độ thường được khuyến nghị là khoảng 0,5-1 kg (1-2 lb) mỗi tuần, tương ứng "
            "thâm hụt khoảng 500-1000 kcal/ngày.\n"
            "Giảm nhanh hơn mức này làm tăng nguy cơ mất khối cơ, sỏi mật, thiếu vi chất, mệt mỏi "
            "và hồi phục cân nặng.\n"
            "Mức giảm trên 1% trọng lượng cơ thể mỗi tuần kéo dài cần có sự giám sát của chuyên gia y tế."
        ),
        "highlight": "khoảng 0,5-1 kg (1-2 lb) mỗi tuần",
    },
    "weight-gain-rate": {
        "id": "weight-gain-rate",
        "title": "Tốc độ tăng cân lành mạnh",
        "publisher": "ACSM / Dietary Guidelines - hướng dẫn tăng cân lành mạnh",
        "reference": "https://www.nhs.uk/live-well/healthy-weight/advice-for-underweight-adults/",
        "topics": ["GAIN_WEIGHT", "GAIN_MUSCLE"],
        "content": (
            "Tăng cân lành mạnh nên diễn ra từ từ, khoảng 0,25-0,5 kg mỗi tuần.\n"
            "Thặng dư khoảng 300-500 kcal/ngày so với nhu cầu duy trì thường đủ để đạt tốc độ này.\n"
            "Tăng quá nhanh làm tỷ lệ mỡ tăng nhiều hơn khối nạc, và có thể gây khó chịu tiêu hóa.\n"
            "Nên kết hợp tập kháng lực và đủ đạm để phần cân tăng là khối nạc."
        ),
        "highlight": "khoảng 0,25-0,5 kg mỗi tuần",
    },
    "bmi-classification": {
        "id": "bmi-classification",
        "title": "Phân loại BMI cho người trưởng thành",
        "publisher": "WHO - Body mass index classification",
        "reference": "https://www.who.int/data/gho/data/themes/topics/topic-details/GHO/body-mass-index",
        "topics": ["BMI"],
        "content": (
            "BMI dưới 18,5: thiếu cân. BMI 18,5-24,9: bình thường.\n"
            "BMI 25,0-29,9: thừa cân. BMI từ 30,0: béo phì.\n"
            "Mục tiêu giảm cân không nên đưa BMI xuống dưới 18,5.\n"
            "Với người châu Á, ngưỡng thừa cân thường được áp dụng thấp hơn (từ 23)."
        ),
        "highlight": "BMI dưới 18,5: thiếu cân",
    },
    "min-energy-intake": {
        "id": "min-energy-intake",
        "title": "Năng lượng tối thiểu mỗi ngày",
        "publisher": "Dietary Guidelines for Americans; NHLBI",
        "reference": "https://www.dietaryguidelines.gov/",
        "topics": ["MIN_KCAL"],
        "content": (
            "Chế độ ăn dưới khoảng 1200 kcal/ngày ở nữ và 1500 kcal/ngày ở nam thường không được "
            "khuyến nghị nếu không có giám sát y tế, vì khó đáp ứng đủ vi chất."
        ),
        "highlight": "dưới khoảng 1200 kcal/ngày ở nữ và 1500 kcal/ngày ở nam",
    },
    "skipped-meals": {
        "id": "skipped-meals",
        "title": "Bỏ bữa và mục tiêu năng lượng ngày",
        "publisher": "Dietary Guidelines for Americans",
        "reference": "https://www.dietaryguidelines.gov/",
        "topics": ["SKIP_MEAL"],
        "content": (
            "Bỏ bữa làm tổng năng lượng và dưỡng chất trong ngày thấp hơn mục tiêu lộ trình, "
            "có thể dẫn đến ăn bù ở bữa sau và khó kiểm soát cân nặng."
        ),
        "highlight": "tổng năng lượng và dưỡng chất trong ngày thấp hơn mục tiêu",
    },
}


def _cond(sid, title, publisher, reference, content, highlight):
    SOURCES[sid] = {"id": sid, "title": title, "publisher": publisher, "reference": reference,
                    "topics": ["CONDITION"], "content": content, "highlight": highlight}


_cond("cond-gout", "Chế độ ăn cho người gút / tăng acid uric",
      "Bộ Y tế - QĐ 361/QĐ-BYT (2014), Hướng dẫn chẩn đoán và điều trị các bệnh cơ xương khớp",
      "https://kcb.vn/",
      "Người bị gút nên hạn chế thực phẩm giàu purin như nội tạng động vật, thịt đỏ, hải sản có vỏ, bia rượu.\n"
      "Nên uống đủ nước, ưu tiên rau, sữa ít béo và ngũ cốc nguyên hạt.", "hạn chế thực phẩm giàu purin")
_cond("cond-diabetes", "Chế độ ăn cho người đái tháo đường típ 2",
      "Bộ Y tế - QĐ 5481/QĐ-BYT (2020), Hướng dẫn chẩn đoán và điều trị đái tháo đường típ 2",
      "https://kcb.vn/",
      "Kiểm soát tổng năng lượng và lượng carbohydrate mỗi bữa, ưu tiên tinh bột nguyên hạt, nhiều rau, "
      "hạn chế đường tự do và đồ uống có đường.\n"
      "Chia bữa đều trong ngày để hạn chế dao động đường huyết.",
      "Kiểm soát tổng năng lượng và lượng carbohydrate mỗi bữa")
_cond("cond-hypertension", "Chế độ ăn cho người tăng huyết áp",
      "Bộ Y tế - QĐ 3192/QĐ-BYT (2010); WHO - Salt reduction",
      "https://www.who.int/news-room/fact-sheets/detail/salt-reduction",
      "Giảm muối: dưới 5 g muối (khoảng 2 g natri) mỗi ngày.\n"
      "Tăng rau, trái cây, thực phẩm giàu kali; hạn chế đồ chế biến sẵn, đồ muối chua.", "dưới 5 g muối")
_cond("cond-lipid", "Chế độ ăn cho người rối loạn lipid máu",
      "Hội Tim mạch học Quốc gia Việt Nam - Khuyến cáo rối loạn lipid máu (2015)", "https://vnha.org.vn/",
      "Hạn chế mỡ bão hòa và cholesterol từ thực phẩm; ưu tiên chất béo không bão hòa, cá, rau, chất xơ hòa tan.",
      "Hạn chế mỡ bão hòa và cholesterol")
_cond("cond-fatty-liver", "Chế độ ăn cho người gan nhiễm mỡ",
      "Viện Dinh dưỡng Quốc gia - Khuyến nghị cho người gan nhiễm mỡ", "https://viendinhduong.vn/",
      "Giảm cân dần nếu thừa cân, hạn chế đường, đồ chiên rán và rượu bia; tăng rau xanh và chất xơ.",
      "hạn chế đường, đồ chiên rán và rượu bia")
_cond("cond-ckd", "Chế độ ăn cho người bệnh thận mạn",
      "Bộ Y tế - QĐ 2388/QĐ-BYT (2024), Hướng dẫn chẩn đoán và điều trị bệnh thận mạn", "https://kcb.vn/",
      "Điều chỉnh đạm, muối, kali và phospho theo giai đoạn bệnh; cần chuyên viên dinh dưỡng cá nhân hóa.",
      "Điều chỉnh đạm, muối, kali và phospho theo giai đoạn bệnh")

_CITATION_KEYWORDS = (
    ("cơ xương khớp", "cond-gout"), ("đái tháo đường", "cond-diabetes"), ("tăng huyết áp", "cond-hypertension"),
    ("lipid", "cond-lipid"), ("gan nhiễm mỡ", "cond-fatty-liver"), ("thận mạn", "cond-ckd"),
)


def id_for_citation(citation: str | None, code: str | None = None) -> str | None:
    """Tìm nguồn nội bộ tương ứng với trích dẫn của cảnh báo (để hiện nút "Xem nguồn")."""
    if code == "KCAL_LOW":
        return "min-energy-intake"
    text = (citation or "").casefold()
    for keyword, sid in _CITATION_KEYWORDS:
        if keyword in text:
            return sid
    return None


def get_source(source_id: str) -> dict | None:
    return SOURCES.get(source_id)


def list_sources() -> list[dict]:
    return [{k: v for k, v in s.items() if k != "content"} for s in SOURCES.values()]
