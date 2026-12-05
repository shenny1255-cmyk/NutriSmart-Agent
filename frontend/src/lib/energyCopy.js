// Giải thích phép tính có đủ ba ngôn ngữ; tham số giữ nguyên số liệu của hồ sơ.
const copy = {
  title: ['Hiểu cách tính năng lượng mỗi ngày', 'Understand your daily energy estimate', '了解每日能量的计算方式'],
  intro: ['Từ thông tin cơ thể đến mức ăn tham khảo — xem từng bước bên dưới.', 'From body measurements to a reference intake — follow each step below.', '从身体数据到参考摄入量，逐步查看计算过程。'],
  inputs: ['Dữ liệu đang dùng', 'Inputs used', '使用的数据'],
  years: ['tuổi', 'years', '岁'],
  rest: ['1. Năng lượng lúc nghỉ (BMR ước tính)', '1. Energy at rest (estimated BMR)', '1. 静息能量（估算BMR）'],
  restHelp: ['Năng lượng cơ thể dùng khi nghỉ. Mifflin–St Jeor thực chất ước tính REE/RMR, thường được gọi là BMR trong ứng dụng.', 'Energy used at rest. Mifflin–St Jeor estimates REE/RMR, often labelled BMR in apps.', '身体在静息状态下消耗的能量。Mifflin–St Jeor估算的是REE/RMR，应用中常称为BMR。'],
  daily: ['2. Tổng tiêu hao trong ngày (TDEE)', '2. Total daily energy expenditure (TDEE)', '2. 每日总能量消耗（TDEE）'],
  activityHelp: ['Hệ số phản ánh cả sinh hoạt và tập luyện thường lệ. Không cộng thêm buổi tập đó vào TDEE lần nữa.', 'The factor includes daily living and habitual exercise. Do not add that exercise to TDEE again.', '系数已考虑日常生活和常规运动，不应再次把这些运动消耗加到TDEE中。'],
  target: ['3. Mức ăn khởi đầu tham khảo', '3. Initial reference intake', '3. 初始参考摄入量'],
  medicalTarget: ['3. Tham khảo trước khi chuyên viên duyệt', '3. Reference before specialist review', '3. 专家审核前的参考值'],
  raw: ['Trước ngưỡng tối thiểu', 'Before the minimum threshold', '应用最低阈值前'],
  result: ['Kết quả ước tính', 'Estimated result', '估算结果'],
  unit: ['kcal/ngày', 'kcal/day', '千卡/天'],
  rounding: ['Giữ phần lẻ của BMR và TDEE khi tính; chỉ lấy phần nguyên ở kết quả cuối, giống máy chủ.', 'BMR and TDEE retain decimals during calculation; only the final result is truncated, matching the server.', '计算时保留BMR和TDEE的小数，仅在最终结果取整数，与服务器一致。'],
  floor: ['Ngưỡng ứng dụng: {0} kcal/ngày. Đây là giới hạn hỗ trợ kiểm tra, không bảo đảm đủ dinh dưỡng cho mọi người.', 'App threshold: {0} kcal/day. This supports checks; it does not guarantee adequate nutrition for everyone.', '应用阈值：每天{0}千卡。这是辅助检查阈值，不保证适合每个人的营养需求。'],
  floorApplied: ['Đã nâng lên ngưỡng tối thiểu. Chênh lệch thực tế so với TDEE: {0} kcal/ngày.', 'Raised to the minimum threshold. Actual difference from TDEE: {0} kcal/day.', '已提高至最低阈值。相对TDEE的实际差值：每天{0}千卡。'],
  loss: ['Ứng dụng bắt đầu với −500 kcal/ngày, sau đó áp ngưỡng tối thiểu. Cân nặng thay đổi không tuyến tính và không được bảo đảm giảm 0,5 kg/tuần.', 'The app starts at −500 kcal/day, then applies the minimum threshold. Weight changes are not linear; losing 0.5 kg/week is not guaranteed.', '应用初始减少每天500千卡，再应用最低阈值。体重变化并非线性，不保证每周减重0.5公斤。'],
  gain: ['+300 kcal/ngày là điểm khởi đầu của ứng dụng, không phải mức tăng cơ tối ưu cho mọi người. Cần theo dõi cân nặng, tập kháng lực và điều chỉnh.', '+300 kcal/day is an app starting point, not an optimal muscle-gain prescription for everyone. Monitor weight, resistance training and adjust.', '每天增加300千卡是应用的初始设置，并非适合所有人的最佳增肌处方。需结合体重、抗阻训练并调整。'],
  maintain: ['Duy trì cân nặng: bắt đầu gần TDEE, rồi điều chỉnh theo xu hướng cân nặng và nhật ký thực tế.', 'Maintenance starts near TDEE, then adjusts to weight trends and actual diary data.', '维持体重从接近TDEE开始，再根据体重趋势和实际日记调整。'],
  medical: ['Số trên chỉ để tham khảo. Mức chuyên viên phê duyệt được ưu tiên; AI chỉ tạo lộ trình sau duyệt hồ sơ và cần duyệt lại trước khi kích hoạt.', 'This is a reference only. The specialist-approved target takes priority; AI creates a plan after record review, with another review before activation.', '此数值仅供参考，专家批准的目标优先。AI在档案审核后生成计划，激活前还需再次审核。'],
  other: ['Công thức gốc chỉ có hệ số Nam/Nữ. Với hồ sơ Khác, ứng dụng tạm dùng −161 như máy chủ, thay vì hệ số −78 tự suy ra trước đây. Cần chuyên viên xác định mức phù hợp.', 'The original equation has male/female coefficients only. For Other profiles, the app provisionally uses −161, matching the server, rather than the previous invented −78. A specialist should determine a suitable target.', '原公式只有男性和女性系数。其他性别档案暂用与服务器一致的−161，取代之前自行推算的−78，具体目标需由专家确定。'],
  scope: ['Dành để tham khảo cho người trưởng thành; không phải công thức cá nhân hóa cho người dưới 18 tuổi, thai kỳ, cho con bú hoặc bệnh lý đặc biệt.', 'For adult reference; this is not an individualized equation for under-18s, pregnancy, breastfeeding or special clinical conditions.', '仅供成年人参考，不是为未满18岁、孕期、哺乳期或特殊疾病情况制定的个体化公式。'],
  minor: ['Bạn dưới 18 tuổi: số minh họa này chưa tính nhu cầu tăng trưởng. Hãy nhờ chuyên viên xác định mục tiêu trước khi dùng để thay đổi khẩu phần.', 'You are under 18: this illustration does not include growth needs. Ask a specialist to set a target before changing intake.', '您未满18岁：此示例未计入生长需求。调整摄入前请由专家设定目标。'],
  levels: ['Hệ số vận động đang dùng trong ứng dụng', 'Activity factors used by the app', '应用使用的活动系数'],
  levelHelp: ['5 mức là quy ước ước tính của ứng dụng, không phải bảng 5 mức chính thức của WHO. Số buổi tập chỉ là gợi ý; cần xét cả công việc và sinh hoạt.', 'These five levels are an app estimation convention, not an official five-level WHO table. Session counts are a guide; work and daily life also matter.', '这五级是应用的估算约定，并非WHO官方五级表。训练次数仅供参考，还需考虑工作和日常生活。'],
  selected: ['Đang chọn', 'Selected', '已选择'],
  sources: ['Nguồn & giới hạn áp dụng', 'Sources & limitations', '来源与适用限制'],
  sourceLink: ['Xem nguồn', 'Read source', '查看来源'],
  missing: ['Nhập đủ chiều cao, cân nặng, tuổi và giới tính để xem phép tính của bạn.', 'Enter height, weight, age and sex to see your calculation.', '请输入身高、体重、年龄和性别以查看您的计算过程。'],
  saved: ['Mục tiêu đang lưu trong hồ sơ: {0} kcal/ngày.', 'Target currently saved in your profile: {0} kcal/day.', '档案中当前保存的目标：每天{0}千卡。'],
  saveHelp: ['Thay đổi đang nhập chưa tự thay thế mức đã lưu; với hồ sơ y tế, cần đối chiếu chỉ định đã duyệt.', 'Unsaved edits do not replace the stored target; medical profiles must follow the approved directive.', '尚未保存的修改不会替换已保存目标；医疗档案须遵循已批准的指示。'],
  mifflinNote: ['Nghiên cứu gốc ở người trưởng thành khỏe mạnh; dự đoán năng lượng lúc nghỉ, không trực tiếp đo TDEE.', 'Original study in healthy adults; predicts resting energy, not a direct TDEE measurement.', '健康成年人原始研究，预测静息能量，并非直接测量TDEE。'],
  validationNote: ['Trong các phương trình được so sánh, Mifflin thường gần số đo hơn; sai số cá nhân vẫn có thể đáng kể.', 'Among equations compared, Mifflin was more often close to measurements; individual error can still be substantial.', '在比较的公式中，Mifflin更常接近测量值，但个体误差仍可能较大。'],
  palNote: ['FAO mô tả PAL theo các khoảng (1,40–1,69; 1,70–1,99; 2,00–2,40), không xác nhận chính xác 5 hệ số của ứng dụng.', 'FAO describes PAL ranges (1.40–1.69; 1.70–1.99; 2.00–2.40), not the app’s exact five factors.', 'FAO给出PAL范围（1.40–1.69、1.70–1.99、2.00–2.40），并未规定本应用的五个具体系数。'],
  deficitNote: ['Hướng dẫn cho người trưởng thành thừa cân/béo phì: thâm hụt 500–750 kcal/ngày hoặc mức ăn cá nhân hóa. Ngưỡng 1.200/1.500 không phải chuẩn đủ dinh dưỡng chung.', 'Guidance for adults with overweight/obesity: a 500–750 kcal/day deficit or individualized intake. 1,200/1,500 thresholds are not universal adequacy standards.', '针对超重或肥胖成年人的指南：每天减少500–750千卡或采用个体化摄入目标。1200/1500阈值并非普遍适用的营养充足标准。'],
  surplusNote: ['Thử nghiệm mức dư năng lượng khác nhau ở người tập kháng lực; không chứng minh +300 kcal/ngày tối ưu cho tất cả.', 'Trial of different energy surpluses in resistance-trained adults; does not establish +300 kcal/day as optimal for everyone.', '比较抗阻训练成年人不同热量盈余的试验，并未证明每天增加300千卡对所有人都最佳。'],
};

export function energyCopy(lang) {
  const index = {vi:0, en:1, zh:2}[lang] ?? 0;
  return (key, ...values) => (copy[key]?.[index] || key).replace(/\{(\d+)\}/g, (_, i) => values[Number(i)] ?? '');
}
