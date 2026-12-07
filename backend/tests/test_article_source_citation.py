from app.routers.articles import display_source
from app.services import source_library


def test_internal_source_shows_title_section_and_author():
    cite = source_library.citation("Kho nguồn nội bộ HealthyRoute [DOC_CKD_KDIGO_2024]")
    assert cite["title"].startswith("KDIGO 2024 Clinical Practice Guideline")
    assert cite["author"] == "Kidney Disease: Improving Global Outcomes (KDIGO)"
    assert cite["year"] == "2024" and cite["section"] is None

    liver = source_library.citation("Kho nguồn nội bộ HealthyRoute [DOC_COND_FATTY_LIVER]")
    assert liver["section"].startswith("Eating, Diet")


def test_internal_code_is_never_displayed_and_other_sources_are_unchanged():
    assert "DOC_" not in display_source("Kho nguồn nội bộ HealthyRoute [DOC_CKD_KDIGO_2024]", "")
    assert source_library.citation("Báo Sức khỏe") is None
    assert display_source("Báo Sức khỏe", None) == "Báo Sức khỏe"


def test_body_footer_with_internal_codes_is_removed():
    text = "Nội dung.\n\nXuất xứ tài liệu: KDIGO (2024)\nMã quy tắc: DISEASE_CKD\nNgày đối chiếu nội bộ: 2026-12-07"
    assert source_library.strip_internal_footer(text) == "Nội dung.\n\nNgày đối chiếu nội bộ: 2026-12-07"
