"""Bản tóm tắt nội bộ đã đối chiếu; chỉ lưu và hiển thị trong hệ thống, không gắn link web ngoài."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2] / 'data' / 'scientific_sources'
CATALOG_PATH = Path(__file__).resolve().parents[2] / 'data' / 'medical_sources_catalog.json'
REVIEWED_AT = '2026-12-07'
# Bài đọc bổ sung (tóm tắt từ MedlinePlus) cho kho bài viết và trợ lý AI; không gắn với quy tắc nào.
LIBRARY_PATH = Path(__file__).resolve().parents[2] / 'data' / 'library_articles.json'

# Mỗi hàng gồm: id, rule_code, phạm vi, nhà xuất bản, năm, URL tham chiếu (trống), nội dung đối chiếu.
EVIDENCE = [
    ('bmi-classification', 'CALC_BMI_ASIA', ['BMI'], 'NHLBI/NIH', '2024', '',
     'Phân loại BMI chung cho người trưởng thành: dưới 18,5 là thiếu cân; 18,5–24,9 là khoảng khỏe mạnh; 25–29,9 là thừa cân; từ 30 là béo phì. BMI là chỉ số sàng lọc, cần nhân viên y tế giải thích theo từng người; trẻ em dùng biểu đồ theo tuổi và giới.'),
    ('meal-balanced', 'PLAN_HEALTHY_DIET', ['MAINTAIN', 'MEDICAL', 'Bệnh mạch vành', 'Rối loạn lipid máu'], 'NHLBI/NIH', '2024', '',
     'Ưu tiên rau, trái cây, ngũ cốc nguyên hạt, đạm và chất béo phù hợp trong chế độ ăn tốt cho tim. Giới hạn chất béo bão hòa, natri và đường bổ sung. Đây là cơ sở dinh dưỡng chung, không phải nghiên cứu chứng minh riêng món AI đề xuất.'),
    ('cond-gout', 'DISEASE_GOUT', ['Bệnh gout'], 'NICE NG219, mục 1.4', '2022', '',
     'Chưa đủ bằng chứng rằng một chế độ ăn cụ thể ngăn cơn gout hoặc hạ urat máu. Khuyến khích chế độ ăn cân bằng, kiểm soát cân nặng và tránh uống rượu quá mức. Dinh dưỡng không thay thế thuốc điều trị gout.'),
    ('cond-diabetes', 'DISEASE_DIABETES', ['Đái tháo đường típ 2'], 'NIDDK/NIH', '2024', '',
     'Lập kế hoạch ăn uống cùng nhân viên y tế; phương pháp đĩa ăn và đếm carbohydrate có thể giúp quản lý đường huyết. Lượng ăn, thời điểm ăn và thuốc cần được cá nhân hóa; không tự bỏ bữa khi đang dùng thuốc có nguy cơ hạ đường huyết.'),
    ('cond-hypertension', 'DISEASE_HYPERTENSION', ['Tăng huyết áp'], 'NHLBI/NIH, DASH', '2024', '',
     'DASH ưu tiên rau, trái cây, ngũ cốc nguyên hạt và sữa ít béo. Hạn chế natri: mức 1500 mg/ngày có thể giảm huyết áp thêm so với 2300 mg/ngày. Mục tiêu cá nhân cần bác sĩ xác định, nhất là khi kèm bệnh thận.'),
    ('cond-lipid', 'DISEASE_CVD_LIPID', ['Rối loạn lipid máu', 'Bệnh mạch vành'], 'NHLBI/NIH', '2024', '',
     'Chọn thực phẩm tốt cho tim và hạn chế chất béo bão hòa. Dinh dưỡng là một phần kiểm soát nguy cơ tim mạch, không thay thế thuốc được kê.'),
    ('cond-fatty-liver', 'DISEASE_FATTY_LIVER', ['Gan nhiễm mỡ'], 'NIDDK (National Institutes of Health) – Eating, Diet, & Nutrition for NAFLD/MASLD', '2024', '',
     'Ăn uống lành mạnh, kiểm soát khẩu phần và duy trì cân nặng phù hợp giúp cải thiện tình trạng gan nhiễm mỡ và hạn chế tiến triển xơ hóa gan.\n\n'
     'Ngưỡng và mục tiêu kiểm soát:\n'
     '- Nếu thừa cân hoặc béo phì, giảm từ từ khoảng 5% - 10% cân nặng cơ thể ở tốc độ an toàn (0,45 - 0,9 kg/tuần) giúp giảm rõ rệt lượng mỡ trong tế bào gan.\n'
     '- Hạn chế đường tự do (đặc biệt fructose từ nước ngọt, trà sữa, bánh kẹo) xuống dưới 10% tổng năng lượng ngày và giảm chất béo bão hòa.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Ưu tiên chất béo không bão hòa (dầu ô liu, cá béo giàu omega-3, các loại hạt), rau lá xanh, ngũ cốc nguyên cám và nguồn đạm nạc.\n'
     '- Tránh rượu bia tuyệt đối hoặc hạn chế tối đa theo khuyến cáo của bác sĩ vì rượu làm nặng thêm tổn thương gan.\n\n'
     'Lưu ý an toàn:\n'
     '- Tránh nhịn ăn cực đoan hoặc giảm cân cấp tốc (> 1 kg/tuần) vì có thể huy động ồ ạt acid béo về gan và làm tăng men gan.'),
    ('cond-ckd', 'DISEASE_CKD', ['Bệnh thận mạn'], 'NIDDK/NIH', '2024', '',
     'Nhu cầu đạm, natri, kali, phospho và dịch phụ thuộc giai đoạn bệnh, xét nghiệm và điều trị. Cần chuyên viên dinh dưỡng cá nhân hóa; không áp dụng chế độ nhiều đạm hay tăng kali chung cho mọi bệnh nhân.'),
    ('cond-gerd', 'DISEASE_GERD', ['Trào ngược dạ dày thực quản'], 'NIDDK (National Institutes of Health) – Diet & Nutrition for GER/GERD', '2024', '',
     'Điều chỉnh thói quen ăn uống, chia bữa vừa phải và ăn cách giờ đi ngủ ít nhất 3 giờ giúp giảm áp lực lên cơ thắt thực quản dưới và cải thiện triệu chứng trào ngược.\n\n'
     'Thực phẩm dễ kích hoạt trào ngược cần hạn chế:\n'
     '- Đồ ăn chiên rán nhiều dầu mỡ, thịt mỡ (làm chậm làm rỗng dạ dày).\n'
     '- Trái cây họ cam quýt chua, cà chua đặc, ớt cay nồng, tỏi sống, bạc hà, socola.\n'
     '- Đồ uống chứa caffeine (cà phê, trà đặc), rượu bia và nước ngọt có ga.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Chia 4 - 5 bữa nhỏ vừa bụng thay vì ăn quá no một bữa; ưu tiên các món hấp, luộc, cháo, súp nhẹ và đạm dễ tiêu (ức gà, cá hấp, đậu phụ).\n'
     '- Không nằm ngay hay cúi gập người sau khi ăn.\n\n'
     'Lưu ý an toàn:\n'
     '- Thực đơn chỉ mang tính hỗ trợ giảm kích thích niêm mạc; trường hợp nuốt nghẹn, sụt cân hay đau rát kéo dài cần thăm khám chuyên khoa tiêu hóa.'),
    ('cond-hypothyroid', 'DISEASE_HYPOTHYROID', ['Suy giáp'], 'NIDDK (National Institutes of Health) – Hypothyroidism Guidelines', '2024', '',
     'Người bệnh suy giáp cần phối hợp chế độ ăn cân bằng năng lượng và dùng thuốc đúng thời điểm để ổn định chuyển hóa cơ bản.\n\n'
     'Nguyên tắc về i-ốt và tương tác thuốc:\n'
     '- Không tự ý bổ sung rong biển, tảo bẹ hoặc viên uống chứa i-ốt liều cao khi chưa có xét nghiệm và chỉ định của bác sĩ vì thừa i-ốt có thể làm rối loạn chức năng tuyến giáp thêm.\n'
     '- Thuốc levothyroxine nên uống lúc bụng đói (trước ăn sáng 30 - 60 phút) và cách ít nhất 4 giờ với thực phẩm/viên bổ sung giàu Canxi, Sắt hoặc chế phẩm đậm đặc từ đậu nành.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Do chuyển hóa cơ bản thường giảm nhẹ khi suy giáp chưa kiểm soát ổn định, nên kiểm soát tổng calo vừa phải kết hợp chất xơ (rau xanh, ngũ cốc nguyên hạt) để hạn chế táo bón và tăng cân.\n'
     '- Các loại rau họ cải (bông cải xanh, bắp cải) nên nấu chín kỹ với lượng bình thường.\n\n'
     'Lưu ý an toàn:\n'
     '- Không tự thay đổi liều hormon giáp hoặc áp dụng chế độ ăn kiêng cực đoan nếu chưa đánh giá TSH định kỳ.'),
    ('cond-hyperthyroid', 'DISEASE_HYPERTHYROID', ['Cường giáp'], 'NIDDK (National Institutes of Health) – Hyperthyroidism Guidelines', '2024', '',
     'Người bệnh cường giáp cần hạn chế thực phẩm giàu i-ốt quá mức và đảm bảo đủ năng lượng, đạm để ngăn sụt cân và mất khối cơ do chuyển hóa tăng cao.\n\n'
     'Ngưỡng kiểm soát thực phẩm & năng lượng:\n'
     '- Tránh tự ý dùng rong biển, tảo biển, muối i-ốt liều cao hoặc thực phẩm chức năng chứa i-ốt khi đang điều trị cường giáp.\n'
     '- Bổ sung đủ năng lượng, đạm (thịt nạc, trứng, các loại đậu) và nguồn Canxi, Vitamin D phù hợp vì cường giáp kéo dài làm tăng nguy cơ loãng xương.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Tránh cà phê đặc, trà đặc, nước tăng lực và rượu bia vì caffeine kích thích nhịp tim nhanh và run tay.\n'
     '- Không áp dụng các bài tập gắng sức cường độ cao (HIIT) khi nhịp tim lúc nghỉ còn cao.\n\n'
     'Lưu ý an toàn:\n'
     '- Mục tiêu tăng hoặc giảm cân cần chờ chuyên viên y tế và bác sĩ nội tiết xác nhận dựa trên kết quả FT4, TSH và nhịp tim hiện tại.'),
    ('cond-asthma', 'DISEASE_ASTHMA', ['Hen phế quản'], 'NHLBI (National Institutes of Health) – Living With Asthma', '2024', '',
     'Duy trì chế độ ăn giàu rau củ quả tươi, kiểm soát cân nặng hợp lý và tránh tác nhân dị ứng thực phẩm góp phần hỗ trợ kiểm soát triệu chứng hen phế quản.\n\n'
     'Tác nhân thực phẩm cần thận trọng:\n'
     '- Lưu ý chất bảo quản sulfite có thể xuất hiện trong thực phẩm sấy khô, rượu vang, đồ muối chua hoặc hải sản chế biến sẵn ở những người nhạy cảm.\n'
     '- Tránh tuyệt đối các nhóm thực phẩm gây dị ứng đã biết (hải sản có vỏ, đậu phộng, trứng, sữa...) vì phản ứng dị ứng có thể khởi phát cơn co thắt phế quản.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Tăng cường rau xanh, trái cây giàu vitamin C, E và cá béo giàu omega-3 hỗ trợ giảm phản ứng viêm đường thở.\n'
     '- Duy trì cân nặng khỏe mạnh giúp giảm gánh nặng cơ học lên lồng ngực và cải thiện đáp ứng điều trị.\n\n'
     'Lưu ý an toàn:\n'
     '- Chế độ ăn không thay thế thuốc cắt cơn hoặc thuốc dự phòng hen dạng hít theo toa bác sĩ.'),
    ('cond-copd', 'DISEASE_COPD', ['Bệnh phổi tắc nghẽn mạn tính'], 'NHLBI (National Institutes of Health) – COPD Nutrition & Living', '2024', '',
     'Người bệnh COPD thường tiêu hao nhiều năng lượng cho công hô hấp nhưng dễ mệt và no sớm, nên cần chia bữa nhỏ giàu dinh dưỡng để phòng ngừa suy dinh dưỡng và teo cơ.\n\n'
     'Nguyên tắc phân bổ bữa ăn và năng lượng:\n'
     '- Chia 5 - 6 bữa nhỏ mỗi ngày thay vì 3 bữa quá no (bụng quá căng gây đẩy cơ hoành, làm tăng cảm giác khó thở).\n'
     '- Chọn món ăn mềm, dễ nhai nuốt (cháo thịt băm, súp, cá kho mềm, trứng hấp) và nghỉ ngơi trước bữa ăn nếu vừa vận động.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Đảm bảo đủ đạm chất lượng cao để duy trì sức cơ hô hấp; cân đối chất béo lành mạnh và hạn chế đồ uống có ga gây chướng bụng.\n'
     '- Uống đủ nước rải đều trong ngày (tránh uống dồn nhiều ngay trong bữa ăn) để giúp làm loãng đờm, trừ khi có hạn chế dịch.\n\n'
     'Lưu ý an toàn:\n'
     '- Mục tiêu cân nặng và bài tập phục hồi chức năng hô hấp ở người COPD cần được chuyên viên y tế phê duyệt phù hợp mức SpO2 và mức độ khó thở.'),
    ('cond-anemia', 'DISEASE_ANEMIA', ['Thiếu máu'], 'NHLBI (National Institutes of Health) – Iron-Deficiency Anemia', '2024', '',
     'Với thiếu máu thiếu sắt, phối hợp thực phẩm giàu sắt dễ hấp thu cùng nguồn vitamin C trong bữa ăn giúp nâng cao hiệu quả tạo hồng cầu.\n\n'
     'Nguyên tắc tăng hấp thu sắt từ thực phẩm:\n'
     '- Nguồn sắt heme dễ hấp thu từ thịt đỏ nạc (lượng phù hợp bệnh nền đi kèm), thịt gia cầm, cá; kết hợp sắt non-heme từ rau lá xanh đậm (rau ngót, cải bó xôi, rau muống) và các loại đậu.\n'
     '- Dùng kèm thực phẩm giàu vitamin C (cam, ổi, cà chua, ớt chuông) để tăng hấp thu sắt từ thực vật.\n\n'
     'Yếu tố cản trở cần tránh gần bữa ăn:\n'
     '- Tránh uống trà đặc, cà phê hoặc dùng sữa/thực phẩm quá giàu canxi ngay trong hoặc sát bữa ăn chính chứa sắt vì tanin và canxi làm giảm hấp thu sắt.\n\n'
     'Lưu ý an toàn:\n'
     '- Thiếu máu có nhiều nguyên nhân khác nhau (thiếu B12, folate, thalassemia, mất máu tiêu hóa...); cần xét nghiệm máu xác định nguyên nhân trước khi tự uống viên sắt.'),
    ('cond-obesity', 'REC_WEIGHT_LOSS_SAFE', ['Béo phì', 'LOSE_WEIGHT'], 'CDC', '2024', '',
     'Giảm cân đều và từ từ khoảng 1–2 pound mỗi tuần (xấp xỉ 0,45–0,9 kg) thường dễ duy trì hơn giảm nhanh. Đặt mục tiêu thực tế và theo dõi ăn uống, vận động, giấc ngủ cùng nhân viên y tế.'),
    ('cond-anxiety', 'DISEASE_ANXIETY', ['Rối loạn lo âu'], 'NIMH (National Institutes of Health) – Generalized Anxiety Disorder', '2024', '',
     'Ổn định giờ ăn, hạn chế caffeine cùng chất kích thích và duy trì giấc ngủ đều đặn giúp giảm kích thích thần kinh và hỗ trợ cải thiện triệu chứng lo âu.\n\n'
     'Các yếu tố ăn uống cần chú ý:\n'
     '- Cắt giảm cà phê đậm đặc, trà đặc, nước tăng lực, rượu bia và đồ uống nhiều đường vì caffeine và dao động đường huyết dễ làm tăng hồi hộp, tim đập nhanh.\n'
     '- Ăn đủ bữa đúng giờ giúp tránh tụt đường huyết thoáng qua — tình trạng dễ gây run tay, vã mồ hôi giống cơn lo âu.\n\n'
     'Nguyên tắc áp dụng thực tế:\n'
     '- Ưu tiên thực phẩm giàu magie, vitamin nhóm B và omega-3 (cá béo, yến mạch, hạt óc chó, chuối, rau lá xanh) cùng vận động nhẹ nhàng (đi bộ, yoga, hít thở sâu).\n\n'
     'Lưu ý an toàn:\n'
     '- Thói quen ăn uống lành mạnh chỉ đóng vai trò hỗ trợ, không thay thế tâm lý trị liệu hoặc thuốc điều trị theo chỉ định của bác sĩ chuyên khoa tâm thần.'),
    ('weight-gain-rate', 'WARN_WEIGHT_GAIN_SAFE', ['GAIN_WEIGHT', 'GAIN_MUSCLE'], 'NHS', '2024', '',
     'Tăng cân từ từ bằng cách bổ sung thực phẩm giàu dinh dưỡng; người trưởng thành có thể thử thêm khoảng 300–500 kcal/ngày. Kết hợp thực phẩm giàu đạm và tập tăng sức mạnh. Nguồn này không quy định tốc độ tăng cân 0,25–0,5 kg/tuần cho mọi người.'),
]


# (id, rule_code, tiêu đề, nội dung). Đoạn đầu tiên là phần được tô sáng.
_APP_RULES = [
    ('duration-change', 'RULE_DURATION_CHANGE', 'Đổi thời lượng lộ trình quá gấp',
     'Rút ngắn thời lượng làm mức tăng hoặc giảm cân mỗi tuần cao lên, nên hệ thống tính lại rủi ro cho số tuần còn lại.\n\n'
     'Ngưỡng đang áp dụng:\n'
     '- Giảm cân: tối đa 0,5 kg/tuần và 0,75% cân nặng là mức xanh; tới 1 kg/tuần và 1% là mức cam; cao hơn là mức đỏ.\n'
     '- Tăng cân: tối đa 0,4 kg/tuần và 0,75% cân nặng là mức xanh; tới 0,75 kg/tuần và 1% là mức cam; cao hơn là mức đỏ.\n'
     '- Mức đỏ không được đổi. Mức cam phải xác nhận chấp nhận rủi ro. Mọi yêu cầu đổi đều cần Expert duyệt.'),
    ('goal-progress', 'RULE_GOAL_PROGRESS', 'Dừng chương trình khi chưa đạt mục tiêu',
     'Chương trình được coi là đạt khi cân nặng hiện tại đã chạm cân nặng mục tiêu; mục tiêu duy trì cho phép lệch tối đa 1 kg.\n\n'
     'Dừng sớm không xóa dữ liệu đã ghi. Chương trình được lưu trong Lịch sử lộ trình cùng kết quả đạt hoặc chưa đạt.'),
    ('checkin-safety', 'RULE_CHECKIN_SAFETY', 'Dấu hiệu cần chú ý khi báo cáo tiến độ',
     'Hệ thống đánh dấu khi cân nặng đổi hơn 4% trong một đợt, năng lượng ở mức thấp nhất, rất đói hoặc ngủ rất kém.\n\n'
     'Hồ sơ theo chỉ định y tế luôn được nhắc trao đổi với chuyên gia trước khi thay đổi lộ trình. '
     'Đây là quy tắc sàng lọc của ứng dụng, không phải chẩn đoán.'),
    ('plan-checks', 'RULE_PLAN_CHECKS', 'Kiểm tra tự động trên thực đơn và lịch tập',
     'Thực đơn chỉ được dùng khi qua kiểm tra cấu trúc ngày và bữa, mức năng lượng, dị ứng, nhóm món không ăn và chỉ định đã duyệt.\n\n'
     'Khi một mục không đạt, hệ thống cảnh báo và yêu cầu sửa hoặc tạo lại. Kiểm tra tự động không thay thế đánh giá của chuyên viên.'),
    ('ai-limits', 'RULE_AI_LIMITS', 'Giới hạn của kết quả do AI tạo',
     'Nhận diện ảnh, khẩu phần ước tính và câu trả lời của trợ lý AI có thể sai, nhất là khi độ tin cậy thấp hoặc không có tài liệu đối chiếu.\n\n'
     'Hãy kiểm tra lại tên món và khối lượng trước khi lưu. Không có cảnh báo không có nghĩa là món chắc chắn an toàn.'),
]


def _pick_manifest(manifest: dict, *keys: str) -> dict:
    for key in keys:
        if key and key in manifest:
            row = dict(manifest[key])
            row.pop('original_url', None)
            return row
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

    # Nạp 15 nguồn chuẩn từ medical_sources_catalog.json (nội bộ hoàn toàn, không gắn URL ngoài).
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
                author=entry.get('author', ''),
                organization=entry.get('organization', ''),
                year=entry.get('year', ''),
                reference='',
                content=entry['content'],
                highlight=entry['highlight'],
                checked_at=REVIEWED_AT,
                review_status='DOI_CHIEU_NGUON_GOC',
                **meta,
            )
            for key in (doc_id, rule_code, *alias_ids):
                sources[key] = {**base_record, 'id': key}

    if LIBRARY_PATH.exists():
        library = json.loads(LIBRARY_PATH.read_text(encoding='utf-8'))
        for entry in library['articles']:
            sources[entry['doc_id']] = dict(
                entry, id=entry['doc_id'], rule_code=None, reference='',
                checked_at=library['checked_at'], review_status='DOI_CHIEU_NGUON_GOC',
            )

    # Quy tắc sản phẩm: theo dõi khi người dùng bỏ bữa.
    skip_content = (
        'Khi bỏ một bữa mà không ghi nhận thực phẩm thay thế, tổng năng lượng đã ghi giảm đúng bằng kcal của bữa đó. '
        'Ứng dụng không đánh dấu ngày hoàn thành khi thiếu bữa chính. '
        'Đây là quy tắc theo dõi, không phải bằng chứng rằng mọi trường hợp bỏ bữa đều gây ăn bù hay bệnh lý. '
        'Ngưỡng ứng dụng: 3 bữa chính liên tiếp được đánh dấu bỏ chuyển cam; 4 bữa chuyển đỏ và khóa bỏ thêm. '
        'Ngưỡng này không do tài liệu y tế quy định, không chẩn đoán hạ đường huyết và không chứng minh bỏ dưới 3 bữa là an toàn. '
        'Không có log không được tự coi là bỏ bữa. Thực phẩm ghi vào bữa chính ngắt chuỗi; hủy dấu bỏ bữa luôn được phép. '
        'Bữa phụ bù kcal không xóa cảnh báo hành vi bỏ bữa chính. Hãy ghi đúng thực phẩm đã ăn, không đánh dấu ăn chỉ để mở khóa.'
    )
    sources['skip-hypoglycemia'] = dict(
        id='skip-hypoglycemia',doc_id='NIDDK_SKIP_HYPO',rule_code='SKIP_HYPO',
        title='Bỏ bữa và nguy cơ hạ đường huyết ở người đái tháo đường',
        publisher='NIDDK (National Institutes of Health)',year='2021',reference='',
        original_url='https://www.niddk.nih.gov/health-information/diabetes/overview/preventing-problems/low-blood-glucose-hypoglycemia',
        topics=['SKIP_MEAL','DIABETES'],
        content='Bỏ hoặc trì hoãn bữa, hoặc ăn thiếu carbohydrate có thể làm đường huyết giảm ở người đái tháo đường, nhất là khi dùng insulin hoặc một số thuốc. Cần tuân thủ hướng dẫn điều trị cá nhân. Hạ đường huyết nặng có thể gây bất tỉnh hoặc co giật và cần xử trí khẩn cấp. Nguồn không đưa ra số bữa cố định để phân mức cảnh báo cam/đỏ.',
        highlight='Nguồn không đưa ra số bữa cố định để phân mức cảnh báo cam/đỏ.',
        checked_at='2026-12-15',review_status='DOI_CHIEU_NGUON_GOC',
    )
    for sid, rule_code, title, content in _APP_RULES:
        sources[sid] = dict(
            id=sid, doc_id=f'RULE_{sid.upper().replace("-", "_")}', rule_code=rule_code, title=title,
            publisher='HealthyRoute – quy tắc sản phẩm', year='2026', reference='', topics=[rule_code],
            content=content, highlight=content.split('\n')[0], checked_at=REVIEWED_AT,
            review_status='QUY_TAC_UNG_DUNG',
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
