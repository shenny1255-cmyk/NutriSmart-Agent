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
  LOSE_WEIGHT: { label: 'Giảm cân', delta: -500 },
  MAINTAIN: { label: 'Duy trì cân nặng', delta: 0, note: 'Giữ nguyên mức TDEE' },
  GAIN_MUSCLE: { label: 'Tăng cơ', delta: 300 },
  GAIN_WEIGHT: { label: 'Tăng cân', delta: 400 },
  MEDICAL: { label: 'Theo chỉ định y tế', delta: 0, note: 'Theo TDEE chuẩn hoặc mức kcal do chuyên gia chỉ định' },
};

export const TDEE_REFERENCES = [
  {
    id: 'mifflin-1990',
    sourceId: 'CALC_BMR_MIFFLIN',
    title: 'Mifflin MD et al. (1990) - Công thức ước tính BMR (Mifflin-St Jeor)',
    journal: 'American Journal of Clinical Nutrition, 51(2):241-247',
    url: 'https://pubmed.ncbi.nlm.nih.gov/2305711/',
    noteKey: 'mifflinNote',
  },
  {
    id: 'frankenfield-2005',
    title: 'Frankenfield D et al. (2005) - Kiểm chứng độ chính xác Mifflin-St Jeor',
    journal: 'Journal of the American Dietetic Association, 105(5):775-789',
    url: 'https://pubmed.ncbi.nlm.nih.gov/15883556/',
    noteKey: 'validationNote',
  },
  {
    id: 'fao-who-2004',
    sourceId: 'CALC_MACRO_VN',
    title: 'FAO / WHO / UNU (2004) & Viện Dinh dưỡng Quốc gia (2016) - Nhu cầu năng lượng (PAL & TDEE)',
    journal: 'Food and Nutrition Technical Report Series No. 1 / QĐ 2615/QĐ-BYT',
    url: 'https://www.fao.org/4/y5686e/y5686e07.htm',
    noteKey: 'palNote',
  },
  {
    id: 'weight-guideline',
    sourceId: 'REC_WEIGHT_LOSS_SAFE',
    title: 'CDC / NHLBI / Bộ Y tế (QĐ 2892/QĐ-BYT)',
    journal: 'Hướng dẫn chẩn đoán, điều trị béo phì & giảm cân an toàn',
    url: 'https://www.cdc.gov/healthy-weight-growth/losing-weight/index.html',
    noteKey: 'deficitNote',
  },
  {
    id: 'surplus-2023',
    sourceId: 'WARN_WEIGHT_GAIN_SAFE',
    title: 'NHS UK & Helms et al. (2019 / 2023)',
    journal: 'Healthy ways to gain weight & Energy Surplus for Hypertrophy',
    url: 'https://pmc.ncbi.nlm.nih.gov/articles/PMC6710320/',
    noteKey: 'surplusNote',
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
  if (height <= 0 || weight <= 0 || ageNumber <= 0 || !['MALE', 'FEMALE', 'OTHER'].includes(gender)) return null;
  let bmr = 10 * weight + 6.25 * height - 5 * ageNumber;
  if (gender === 'MALE') bmr += 5;
  else if (gender === 'FEMALE') bmr -= 161;
  // Đồng bộ quy ước tạm của backend; không bịa hệ số trung bình cho giới tính Khác.
  else bmr -= 161;
  return bmr > 0 ? bmr : null;
}

export function calculateEnergyEstimate(profile) {
  const bmr = calculateBmr(profile);
  if (bmr === null) return null;
  const level = findActivityLevel(profile.activity_level);
  const goal = GOAL_ADJUSTMENTS[profile.goal] || GOAL_ADJUSTMENTS.MAINTAIN;
  const tdee = bmr * level.multiplier;
  const floor = profile.gender === 'MALE' ? 1500 : 1200;
  const unclampedTarget = tdee + goal.delta;
  // Backend dùng int(max(...)): giữ phần lẻ khi tính, chỉ lấy phần nguyên cuối cùng.
  const target = Math.trunc(Math.max(unclampedTarget, floor));
  return {bmr, tdee, floor, target, unclampedTarget, level, goal,
    coefficient: profile.gender === 'MALE' ? 5 : -161,
    provisionalSex: profile.gender === 'OTHER', adult: Number(profile.age) >= 18,
    floorApplied: unclampedTarget < floor, actualAdjustment: target - tdee,
    medicalReference: profile.goal === 'MEDICAL'};
}
