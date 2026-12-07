"""Bản tóm tắt đã đối chiếu với trang gốc; không thay thế chỉ định điều trị."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2] / 'data' / 'scientific_sources'
REVIEWED_AT = '2026-12-07'

# Mỗi hàng gồm: id, phạm vi, nhà xuất bản, URL gốc, nội dung đối chiếu.
EVIDENCE = [
    ('bmi-classification', ['BMI'], 'NHLBI/NIH',
     'https://www.nhlbi.nih.gov/health/heart-healthy-living/healthy-weight',
     'Phân loại BMI chung cho người trưởng thành: dưới 18,5 là thiếu cân; 18,5–24,9 là khoảng khỏe mạnh; 25–29,9 là thừa cân; từ 30 là béo phì. BMI là chỉ số sàng lọc, cần nhân viên y tế giải thích theo từng người; trẻ em dùng biểu đồ theo tuổi và giới.'),
    ('meal-balanced', ['MAINTAIN', 'MEDICAL', 'Bệnh mạch vành', 'Rối loạn lipid máu'], 'NHLBI/NIH',
     'https://www.nhlbi.nih.gov/health/heart-healthy-living/healthy-foods',
     'Ưu tiên rau, trái cây, ngũ cốc nguyên hạt, đạm và chất béo phù hợp trong chế độ ăn tốt cho tim. Giới hạn chất béo bão hòa, natri và đường bổ sung. Đây là cơ sở dinh dưỡng chung, không phải nghiên cứu chứng minh riêng món AI đề xuất.'),
    ('cond-gout', ['Bệnh gout'], 'NICE NG219, mục 1.4',
     'https://www.nice.org.uk/guidance/ng219/chapter/Recommendations',
     'Chưa đủ bằng chứng rằng một chế độ ăn cụ thể ngăn cơn gout hoặc hạ urat máu. Khuyến khích chế độ ăn cân bằng, kiểm soát cân nặng và tránh uống rượu quá mức. Dinh dưỡng không thay thế thuốc điều trị gout.'),
    ('cond-diabetes', ['Đái tháo đường típ 2'], 'NIDDK/NIH',
     'https://www.niddk.nih.gov/health-information/diabetes/overview/healthy-living-with-diabetes',
     'Lập kế hoạch ăn uống cùng nhân viên y tế; phương pháp đĩa ăn và đếm carbohydrate có thể giúp quản lý đường huyết. Lượng ăn, thời điểm ăn và thuốc cần được cá nhân hóa; không tự bỏ bữa khi đang dùng thuốc có nguy cơ hạ đường huyết.'),
    ('cond-hypertension', ['Tăng huyết áp'], 'NHLBI/NIH, DASH',
     'https://www.nhlbi.nih.gov/health/dash-eating-plan',
     'DASH ưu tiên rau, trái cây, ngũ cốc nguyên hạt và sữa ít béo. Hạn chế natri: mức 1500 mg/ngày có thể giảm huyết áp thêm so với 2300 mg/ngày. Mục tiêu cá nhân cần bác sĩ xác định, nhất là khi kèm bệnh thận.'),
    ('cond-lipid', ['Rối loạn lipid máu', 'Bệnh mạch vành'], 'NHLBI/NIH',
     'https://www.nhlbi.nih.gov/health/heart-healthy-living/healthy-foods',
     'Chọn thực phẩm tốt cho tim và hạn chế chất béo bão hòa. Dinh dưỡng là một phần kiểm soát nguy cơ tim mạch, không thay thế thuốc được kê.'),
    ('cond-fatty-liver', ['Gan nhiễm mỡ'], 'NIDDK/NIH',
     'https://www.niddk.nih.gov/health-information/liver-disease/nafld-nash/eating-diet-nutrition',
     'Ăn uống lành mạnh, kiểm soát khẩu phần và duy trì cân nặng phù hợp hỗ trợ dự phòng gan nhiễm mỡ. Người thừa cân có bệnh gan cần trao đổi với bác sĩ về giảm cân từ từ và chế độ ăn thích hợp.'),
    ('cond-ckd', ['Bệnh thận mạn'], 'NIDDK/NIH',
     'https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/healthy-eating-adults-chronic-kidney-disease',
     'Nhu cầu đạm, natri, kali, phospho và dịch phụ thuộc giai đoạn bệnh, xét nghiệm và điều trị. Cần chuyên viên dinh dưỡng cá nhân hóa; không áp dụng chế độ nhiều đạm hay tăng kali chung cho mọi bệnh nhân.'),
    ('cond-gerd', ['Trào ngược dạ dày thực quản'], 'NIDDK/NIH',
     'https://www.niddk.nih.gov/health-information/digestive-diseases/acid-reflux-ger-gerd-adults/eating-diet-nutrition',
     'Nếu trào ngược xuất hiện về đêm hoặc khi nằm, ăn trước lúc nằm hay ngủ ít nhất 3 giờ có thể cải thiện triệu chứng. Theo dõi và hạn chế thực phẩm kích hoạt triệu chứng của từng người.'),
    ('cond-hypothyroid', ['Suy giáp'], 'NIDDK/NIH',
     'https://www.niddk.nih.gov/health-information/endocrine-diseases/hypothyroidism',
     'Trao đổi với bác sĩ về thực phẩm cần hạn chế và sản phẩm chứa i-ốt. Không tự dùng rong biển hay viên i-ốt để điều trị suy giáp. Thuốc và thời điểm dùng cần theo hướng dẫn điều trị.'),
    ('cond-hyperthyroid', ['Cường giáp'], 'NIDDK/NIH',
     'https://www.niddk.nih.gov/health-information/endocrine-diseases/hyperthyroidism',
     'Người cường giáp cần hỏi bác sĩ về thực phẩm và thuốc bổ chứa i-ốt. Không tự tăng i-ốt hay áp dụng mục tiêu tăng/giảm cân khi chưa đánh giá điều trị và nhu cầu dinh dưỡng.'),
    ('cond-asthma', ['Hen phế quản'], 'NHLBI/NIH',
     'https://www.nhlbi.nih.gov/health/asthma/living-with',
     'Duy trì thói quen lành mạnh và cân nặng phù hợp trong kế hoạch quản lý hen. Cần tránh tác nhân gây hen của từng người; chế độ ăn không thay thế thuốc kiểm soát hen.'),
    ('cond-copd', ['Bệnh phổi tắc nghẽn mạn tính'], 'NHLBI/NIH',
     'https://www.nhlbi.nih.gov/health/copd/living-with',
     'Khó thở và mệt có thể khiến người COPD không ăn đủ năng lượng. Có thể chia bữa nhỏ thường xuyên hơn và nghỉ trước bữa ăn theo tư vấn của nhân viên y tế.'),
    ('cond-anemia', ['Thiếu máu'], 'NHLBI/NIH',
     'https://www.nhlbi.nih.gov/health/anemia/iron-deficiency-anemia',
     'Với thiếu máu do thiếu sắt, thực phẩm giàu sắt và vitamin C có thể hỗ trợ. Trà đen có thể giảm hấp thu sắt. Thiếu máu có nhiều nguyên nhân; cần chẩn đoán trước khi dùng viên sắt.'),
    ('cond-obesity', ['Béo phì', 'LOSE_WEIGHT'], 'CDC',
     'https://www.cdc.gov/healthy-weight-growth/losing-weight/index.html',
     'Giảm cân đều và từ từ khoảng 1–2 pound mỗi tuần (xấp xỉ 0,45–0,9 kg) thường dễ duy trì hơn giảm nhanh. Đặt mục tiêu thực tế và theo dõi ăn uống, vận động, giấc ngủ cùng nhân viên y tế.'),
    ('cond-anxiety', ['Rối loạn lo âu'], 'NIMH/NIH',
     'https://www.nimh.nih.gov/health/publications/generalized-anxiety-disorder-gad',
     'Giảm caffeine và ngủ đủ có thể hỗ trợ giảm triệu chứng khi kết hợp chăm sóc tiêu chuẩn. Thói quen lành mạnh không thay thế tâm lý trị liệu hay thuốc điều trị lo âu.'),
    ('weight-gain-rate', ['GAIN_WEIGHT', 'GAIN_MUSCLE'], 'NHS',
     'https://www.nhs.uk/live-well/healthy-weight/managing-your-weight/healthy-ways-to-gain-weight/',
     'Tăng cân từ từ bằng cách bổ sung thực phẩm giàu dinh dưỡng; người trưởng thành có thể thử thêm khoảng 300–500 kcal/ngày. Kết hợp thực phẩm giàu đạm và tập tăng sức mạnh. Nguồn này không quy định tốc độ tăng cân 0,25–0,5 kg/tuần cho mọi người.'),
]


def supplement(sources):
    manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8')) if (ROOT / 'manifest.json').exists() else {}
    for sid, topics, publisher, reference, content in EVIDENCE:
        sources[sid] = dict(id=sid, title={'meal-balanced': 'Cơ sở lựa chọn bữa ăn cân bằng'}.get(sid, 'Dinh dưỡng: ' + topics[0]), topics=topics,
                            publisher=publisher, reference=reference, content=content, highlight=content.split('.')[0],
                            checked_at=REVIEWED_AT, review_status='DOI_CHIEU_NGUON_GOC', **manifest.get(sid, {}))
    # Giữ ID cũ của cảnh báo mục tiêu, dùng đúng nguồn đã đối chiếu.
    sources['weight-loss-rate'] = {**sources['cond-obesity'], 'id': 'weight-loss-rate'}
    # Đây là quy tắc sản phẩm, không gán thành kết luận của một hướng dẫn y khoa.
    for sid, title, content in [
        ('min-energy-intake', 'Ngưỡng năng lượng kiểm tra của ứng dụng',
         'NutriSmart dùng 1200 kcal/ngày ở nữ và 1500 kcal/ngày ở nam làm ngưỡng chặn thực đơn tự động. Đây là quy tắc sản phẩm, không phải mức tối thiểu áp dụng cho mọi người. Người có chỉ định điều trị cần Expert xem xét riêng.'),
        ('skipped-meals', 'Bỏ bữa và tổng năng lượng đã ghi',
         'Khi bỏ một bữa mà không ghi nhận thực phẩm thay thế, tổng năng lượng đã ghi giảm đúng bằng kcal của bữa đó. Ứng dụng không đánh dấu ngày hoàn thành khi thiếu bữa chính. Đây là quy tắc theo dõi, không phải bằng chứng rằng mọi trường hợp bỏ bữa đều gây ăn bù hay bệnh lý.'),
    ]:
        sources[sid] = dict(id=sid, title=title, publisher='NutriSmart – quy tắc sản phẩm', reference='',
                            topics=['MIN_KCAL' if sid == 'min-energy-intake' else 'SKIP_MEAL'],
                            content=content, highlight=content.split('.')[0], checked_at=REVIEWED_AT,
                            review_status='QUY_TAC_UNG_DUNG')
