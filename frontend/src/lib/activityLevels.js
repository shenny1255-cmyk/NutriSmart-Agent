// Danh mục mức độ vận động (đồng bộ db/migrations/23_activity_levels.sql) và tài liệu tham chiếu TDEE.

export const ACTIVITY_LEVELS = [
  {
    value: 1,
    name: 'Ít vận động',
    multiplier: 1.2,
    label: 'Ít vận động (×1.2 - ngồi nhiều)',
    shortDesc: 'Ngồi làm việc văn phòng, đi lại tối thiểu, hầu như không tập thể dục.',
    freqLabel: 'Hầu như không tập / < 1 buổi/tuần',
  },
  {
    value: 2,
    name: 'Vận động nhẹ',
    multiplier: 1.375,
    label: 'Vận động nhẹ (×1.375 - 1-3 buổi/tuần)',
    shortDesc: 'Tập thể dục nhẹ hoặc đi bộ nhanh 1-3 buổi/tuần (~20-40 phút/buổi).',
    freqLabel: '1-3 buổi/tuần (~20-40 phút/buổi)',
  },
  {
    value: 3,
    name: 'Vận động vừa',
    multiplier: 1.55,
    label: 'Vận động vừa (×1.55 - 3-5 buổi/tuần)',
    shortDesc: 'Tập cường độ trung bình (chạy bộ, gym, bơi...) 3-5 buổi/tuần (~45-60 phút/buổi).',
    freqLabel: '3-5 buổi/tuần (~45-60 phút/buổi)',
  },
  {
    value: 4,
    name: 'Vận động nhiều',
    multiplier: 1.725,
    label: 'Vận động nhiều (×1.725 - 6-7 buổi/tuần)',
    shortDesc: 'Tập nặng 6-7 buổi/tuần hoặc công việc đòi hỏi di chuyển, thể lực cao.',
    freqLabel: '6-7 buổi/tuần hoặc lao động vừa-nặng',
  },
  {
    value: 5,
    name: 'Vận động rất nhiều',
    multiplier: 1.9,
    label: 'Vận động rất nhiều (×1.9 - thể thao cường độ cao)',
    shortDesc: 'Tập luyện cường độ rất cao 2 buổi/ngày, vận động viên hoặc lao động chân tay nặng.',
    freqLabel: '2 buổi/ngày hoặc lao động nặng thường xuyên',
  },
];

export const GOAL_ADJUSTMENTS = {
  LOSE_WEIGHT: { label: 'Giảm cân', delta: -500, note: 'Thâm hụt ~500 kcal/ngày (~0.5 kg/tuần)' },
  MAINTAIN: { label: 'Duy trì cân nặng', delta: 0, note: 'Giữ nguyên mức TDEE' },
  GAIN_MUSCLE: { label: 'Tăng cơ', delta: 300, note: 'Thặng dư ~300 kcal/ngày hỗ trợ tổng hợp cơ' },
  MEDICAL: { label: 'Theo chỉ định y tế', delta: 0, note: 'Theo TDEE chuẩn hoặc mức kcal do chuyên gia chỉ định' },
};

export const TDEE_REFERENCES = [
  {
    id: 'mifflin-1990',
    title: 'Mifflin MD et al. (1990) - Công thức ước tính BMR (Mifflin-St Jeor)',
    journal: 'American Journal of Clinical Nutrition, 51(2):241-247',
    url: 'https://pubmed.ncbi.nlm.nih.gov/2305711/',
    note: 'Nền tảng tính tỷ lệ trao đổi chất cơ bản (BMR) theo cân nặng, chiều cao, tuổi và giới tính.',
  },
  {
    id: 'frankenfield-2005',
    title: 'Frankenfield D et al. (2005) - Kiểm chứng độ chính xác Mifflin-St Jeor',
    journal: 'Journal of the American Dietetic Association, 105(5):775-789',
    url: 'https://pubmed.ncbi.nlm.nih.gov/15883556/',
    note: 'Nghiên cứu đối chiếu cho thấy Mifflin-St Jeor có độ tin cậy cao nhất ở người trưởng thành.',
  },
  {
    id: 'fao-who-2004',
    title: 'FAO / WHO / UNU (2004) - Human Energy Requirements (PAL & TDEE)',
    journal: 'Food and Nutrition Technical Report Series No. 1',
    url: 'https://www.fao.org/4/y5686e/y5686e00.htm',
    note: 'Chuẩn quốc tế về mức hoạt động thể lực (PAL) quy đổi từ mức vận động sang tổng tiêu hao năng lượng ngày (TDEE).',
  },
  {
    id: 'compendium-met',
    title: 'Ainsworth BE et al. - Compendium of Physical Activities (MET)',
    journal: 'Physical Activity Compendium',
    url: 'https://pacompendium.com/',
    note: 'Cơ sở dữ liệu hệ số MET dùng tính lượng calo tiêu hao trong các bài tập trên lộ trình.',
  },
  {
    id: 'nin-vn-2016',
    title: 'Viện Dinh dưỡng Quốc gia - Bộ Y tế (2016)',
    journal: 'Nhu cầu dinh dưỡng khuyến nghị cho người Việt Nam',
    url: null,
    note: 'Khuyến nghị nhu cầu năng lượng theo nhóm lao động nhẹ, trung bình và nặng tại Việt Nam.',
  },
];

export function findActivityLevel(value) {
  const num = Number(value) || 3;
  return ACTIVITY_LEVELS.find((a) => a.value === num) || ACTIVITY_LEVELS[2];
}

export function calculateBmr({ gender, age, height_cm, weight_kg }) {
  const height = Number(height_cm);
  const weight = Number(weight_kg);
  const ageNumber = Number(age);
  if (!Number.isFinite(height) || !Number.isFinite(weight) || !Number.isFinite(ageNumber)) return null;
  if (height <= 0 || weight <= 0 || ageNumber <= 0) return null;
  let bmr = 10 * weight + 6.25 * height - 5 * ageNumber;
  if (gender === 'MALE') bmr += 5;
  else if (gender === 'FEMALE') bmr -= 161;
  else bmr -= 78;
  return Math.round(bmr);
}
