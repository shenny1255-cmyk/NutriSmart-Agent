"""Bản tóm tắt đã đối chiếu với trang gốc; không thay thế chỉ định điều trị."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2] / 'data' / 'scientific_sources'
CATALOG_PATH = Path(__file__).resolve().parents[2] / 'data' / 'medical_sources_catalog.json'
REVIEWED_AT = '2026-12-07'

# Mỗi hàng gồm: id, rule_code, phạm vi, nhà xuất bản, năm, URL gốc, nội dung đối chiếu.
EVIDENCE = [
    ('bmi-classification', 'CALC_BMI_ASIA', ['BMI'], 'NHLBI/NIH', '2024',
     'https://www.nhlbi.nih.gov/health/heart-healthy-living/healthy-weight',
     'Phân loại BMI chung cho người trưởng thành: dưới 18,5 là thiếu cân; 18,5–24,9 là khoảng khỏe mạnh; 25–29,9 là thừa cân; từ 30 là béo phì. BMI là chỉ số sàng lọc, cần nhân viên y tế giải thích theo từng người; trẻ em dùng biểu đồ theo tuổi và giới.'),
    ('meal-balanced', 'PLAN_HEALTHY_DIET', ['MAINTAIN', 'MEDICAL', 'Bệnh mạch vành', 'Rối loạn lipid máu'], 'NHLBI/NIH', '2024',
     'https://www.nhlbi.nih.gov/health/heart-healthy-living/healthy-foods',
     'Ưu tiên rau, trái cây, ngũ cốc nguyên hạt, đạm và chất béo phù hợp trong chế độ ăn tốt cho tim. Giới hạn chất béo bão hòa, natri và đường bổ sung. Đây là cơ sở dinh dưỡng chung, không phải nghiên cứu chứng minh riêng món AI đề xuất.'),
    ('cond-gout', 'DISEASE_GOUT', ['Bệnh gout'], 'NICE NG219, mục 1.4', '2022',
     'https://www.nice.org.uk/guidance/ng219/chapter/Recommendations',
     'Chưa đủ bằng chứng rằng một chế độ ăn cụ thể ngăn cơn gout hoặc hạ urat máu. Khuyến khích chế độ ăn cân bằng, kiểm soát cân nặng và tránh uống rượu quá mức. Dinh dưỡng không thay thế thuốc điều trị gout.'),
    ('cond-diabetes', 'DISEASE_DIABETES', ['Đái tháo đường típ 2'], 'NIDDK/NIH', '2024',
     'https://www.niddk.nih.gov/health-information/diabetes/overview/healthy-living-with-diabetes',
     'Lập kế hoạch ăn uống cùng nhân viên y tế; phương pháp đĩa ăn và đếm carbohydrate có thể giúp quản lý đường huyết. Lượng ăn, thời điểm ăn và thuốc cần được cá nhân hóa; không tự bỏ bữa khi đang dùng thuốc có nguy cơ hạ đường huyết.'),
    ('cond-hypertension', 'DISEASE_HYPERTENSION', ['Tăng huyết áp'], 'NHLBI/NIH, DASH', '2024',
     'https://www.nhlbi.nih.gov/health/dash-eating-plan',
     'DASH ưu tiên rau, trái cây, ngũ cốc nguyên hạt và sữa ít béo. Hạn chế natri: mức 1500 mg/ngày có thể giảm huyết áp thêm so với 2300 mg/ngày. Mục tiêu cá nhân cần bác sĩ xác định, nhất là khi kèm bệnh thận.'),
    ('cond-lipid', 'DISEASE_CVD_LIPID', ['Rối loạn lipid máu', 'Bệnh mạch vành'], 'NHLBI/NIH', '2024',
     'https://www.nhlbi.nih.gov/health/heart-healthy-living/healthy-foods',
     'Chọn thực phẩm tốt cho tim và hạn chế chất béo bão hòa. Dinh dưỡng là một phần kiểm soát nguy cơ tim mạch, không thay thế thuốc được kê.'),
    ('cond-fatty-liver', 'DISEASE_FATTY_LIVER', ['Gan nhiễm mỡ'], 'NIDDK (National Institutes of Health)', '2024',
     'https://www.niddk.nih.gov/health-information/liver-disease/nafld-nash/eating-diet-nutrition',
     'Ăn uống lành mạnh, kiểm soát khẩu phần và duy trì cân nặng phù hợp hỗ trợ dự phòng gan nhiễm mỡ. Người thừa cân có bệnh gan cần trao đổi với bác sĩ về giảm cân từ từ (tránh giảm cân cấp tốc), hạn chế đường fructose và chất béo bão hòa.'),
    ('cond-ckd', 'DISEASE_CKD', ['Bệnh thận mạn'], 'NIDDK/NIH', '2024',
     'https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/healthy-eating-adults-chronic-kidney-disease',
     'Nhu cầu đạm, natri, kali, phospho và dịch phụ thuộc giai đoạn bệnh, xét nghiệm và điều trị. Cần chuyên viên dinh dưỡng cá nhân hóa; không áp dụng chế độ nhiều đạm hay tăng kali chung cho mọi bệnh nhân.'),
    ('cond-gerd', 'DISEASE_GERD', ['Trào ngược dạ dày thực quản'], 'NIDDK (National Institutes of Health)', '2024',
     'https://www.niddk.nih.gov/health-information/digestive-diseases/acid-reflux-ger-gerd-adults/eating-diet-nutrition',
     'Nếu trào ngược xuất hiện về đêm hoặc khi nằm, ăn trước lúc nằm hay ngủ ít nhất 3 giờ có thể cải thiện triệu chứng. Theo dõi và hạn chế thực phẩm kích hoạt như đồ chiên rán nhiều dầu mỡ, cay nóng, cà phê, socola và đồ uống có ga.'),
    ('cond-hypothyroid', 'DISEASE_HYPOTHYROID', ['Suy giáp'], 'NIDDK (National Institutes of Health)', '2024',
     'https://www.niddk.nih.gov/health-information/endocrine-diseases/hypothyroidism',
     'Trao đổi với bác sĩ về thực phẩm cần hạn chế và sản phẩm chứa i-ốt. Không tự dùng rong biển hay viên i-ốt liều cao để điều trị suy giáp; thuốc levothyroxine cần uống đúng thời điểm cách xa thực phẩm giàu canxi, sắt hoặc đậu nành.'),
    ('cond-hyperthyroid', 'DISEASE_HYPERTHYROID', ['Cường giáp'], 'NIDDK (National Institutes of Health)', '2024',
     'https://www.niddk.nih.gov/health-information/endocrine-diseases/hyperthyroidism',
     'Người cường giáp cần hỏi bác sĩ về thực phẩm và thuốc bổ chứa i-ốt (như rong biển, hải sản giàu i-ốt). Không tự tăng i-ốt hay áp dụng mục tiêu tăng/giảm cân khi chưa đánh giá điều trị và nhu cầu dinh dưỡng.'),
    ('cond-asthma', 'DISEASE_ASTHMA', ['Hen phế quản'], 'NHLBI (National Institutes of Health)', '2024',
     'https://www.nhlbi.nih.gov/health/asthma/living-with',
     'Duy trì thói quen lành mạnh, tăng cường rau củ quả tươi và kiểm soát cân nặng phù hợp trong kế hoạch quản lý hen. Cần tránh tác nhân dị ứng hoặc chất bảo quản sulfite gây khởi phát cơn hen ở từng người; chế độ ăn không thay thế thuốc kiểm soát hen.'),
    ('cond-copd', 'DISEASE_COPD', ['Bệnh phổi tắc nghẽn mạn tính'], 'NHLBI (National Institutes of Health)', '2024',
     'https://www.nhlbi.nih.gov/health/copd/living-with',
     'Khó thở và mệt có thể khiến người COPD không ăn đủ năng lượng và dễ sụt cân. Nên chia nhỏ 5–6 bữa mềm dễ nhai trong ngày, nghỉ ngơi trước bữa ăn và ưu tiên đủ đạm kết hợp chất béo lành mạnh theo tư vấn nhân viên y tế.'),
    ('cond-anemia', 'DISEASE_ANEMIA', ['Thiếu máu'], 'NHLBI (National Institutes of Health)', '2024',
     'https://www.nhlbi.nih.gov/health/anemia/iron-deficiency-anemia',
     'Với thiếu máu do thiếu sắt, thực phẩm giàu sắt (thịt nạc, gan, rau lá xanh đậm) kết hợp vitamin C giúp tăng hấp thu sắt, đồng thời tránh uống trà đặc hoặc cà phê ngay trong bữa ăn. Thiếu máu có nhiều nguyên nhân nên cần xét nghiệm trước khi bổ sung viên sắt.'),
    ('cond-obesity', 'REC_WEIGHT_LOSS_SAFE', ['Béo phì', 'LOSE_WEIGHT'], 'CDC', '2024',
     'https://www.cdc.gov/healthy-weight-growth/losing-weight/index.html',
     'Giảm cân đều và từ từ khoảng 1–2 pound mỗi tuần (xấp xỉ 0,45–0,9 kg) thường dễ duy trì hơn giảm nhanh. Đặt mục tiêu thực tế và theo dõi ăn uống, vận động, giấc ngủ cùng nhân viên y tế.'),
    ('cond-anxiety', 'DISEASE_ANXIETY', ['Rối loạn lo âu'], 'NIMH (National Institutes of Health)', '2024',
     'https://www.nimh.nih.gov/health/publications/generalized-anxiety-disorder-gad',
     'Giảm caffeine, hạn chế rượu bia, ăn uống đều bữa để ổn định đường huyết và ngủ đủ giấc có thể hỗ trợ giảm triệu chứng lo âu khi kết hợp chăm sóc tiêu chuẩn. Thói quen lành mạnh không thay thế tâm lý trị liệu hay thuốc điều trị.'),
    ('weight-gain-rate', 'WARN_WEIGHT_GAIN_SAFE', ['GAIN_WEIGHT', 'GAIN_MUSCLE'], 'NHS', '2024',
     'https://www.nhs.uk/live-well/healthy-weight/managing-your-weight/healthy-ways-to-gain-weight/',
     'Tăng cân từ từ bằng cách bổ sung thực phẩm giàu dinh dưỡng; người trưởng thành có thể thử thêm khoảng 300–500 kcal/ngày. Kết hợp thực phẩm giàu đạm và tập tăng sức mạnh. Nguồn này không quy định tốc độ tăng cân 0,25–0,5 kg/tuần cho mọi người.'),
]


def _pick_manifest(manifest: dict, *keys: str) -> dict:
    for key in keys:
        if key and key in manifest:
            return manifest[key]
    return {}


def supplement(sources: dict[str, dict]) -> None:
    manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8')) if (ROOT / 'manifest.json').exists() else {}

    for sid, rule_code, topics, publisher, year, reference, content in EVIDENCE:
        doc_id = f'DOC_{sid.upper().replace("-", "_")}'
        sources[sid] = dict(
            id=sid,
            doc_id=doc_id,
            rule_code=rule_code,
            title={'meal-balanced': 'Cơ sở lựa chọn bữa ăn cân bằng'}.get(sid, 'Dinh dưỡng: ' + topics[0]),
            topics=topics,
            publisher=publisher,
            year=year,
            reference=reference,
            content=content,
            highlight=content.split('.')[0],
            checked_at=REVIEWED_AT,
            review_status='DOI_CHIEU_NGUON_GOC',
            **_pick_manifest(manifest, sid),
        )

    # Nạp 15 nguồn chuẩn từ medical_sources_catalog.json (nội bộ, không cào web).
    if CATALOG_PATH.exists():
        catalog = json.loads(CATALOG_PATH.read_text(encoding='utf-8')).get('documents', [])
        for entry in catalog:
            doc_id = entry['doc_id']
            rule_code = entry['rule_code']
            alias_ids = entry.get('alias_ids', [])
            meta = _pick_manifest(manifest, doc_id, rule_code, *alias_ids)
            base_record = dict(
                doc_id=doc_id,
                rule_code=rule_code,
                topics=entry.get('topics', []),
                title=entry['title'],
                publisher=entry['publisher'],
                year=entry.get('year', ''),
                reference=entry.get('reference', ''),
                content=entry['content'],
                highlight=entry['highlight'],
                checked_at=REVIEWED_AT,
                review_status='DOI_CHIEU_NGUON_GOC',
                **meta,
            )
            for key in (doc_id, rule_code, *alias_ids):
                sources[key] = {**base_record, 'id': key}

    # Quy tắc sản phẩm: theo dõi khi người dùng bỏ bữa.
    skip_content = (
        'Khi bỏ một bữa mà không ghi nhận thực phẩm thay thế, tổng năng lượng đã ghi giảm đúng bằng kcal của bữa đó. '
        'Ứng dụng không đánh dấu ngày hoàn thành khi thiếu bữa chính. '
        'Đây là quy tắc theo dõi, không phải bằng chứng rằng mọi trường hợp bỏ bữa đều gây ăn bù hay bệnh lý.'
    )
    sources['skipped-meals'] = dict(
        id='skipped-meals',
        doc_id='RULE_SKIPPED_MEALS',
        rule_code='SKIP_MEAL',
        title='Bỏ bữa và tổng năng lượng đã ghi',
        publisher='HealthyRoute – quy tắc sản phẩm',
        year='2026',
        reference='',
        topics=['SKIP_MEAL'],
        content=skip_content,
        highlight=skip_content.split('.')[0],
        checked_at=REVIEWED_AT,
        review_status='QUY_TAC_UNG_DUNG',
    )
