// Sở thích luyện tập - mã phải khớp EXERCISE_PREFERENCE_LABELS ở backend/app/schemas.py
// Giữ nguyên 8 mã cũ để không mất dữ liệu đã lưu; chỉ thêm mã mới ở cuối.
import CatalogMultiSelect from './CatalogMultiSelect.jsx';

export const EXERCISE_PREFERENCES = [
  { id: 'WALKING', name: 'Đi bộ' },
  { id: 'RUNNING', name: 'Chạy bộ' },
  { id: 'CYCLING', name: 'Đạp xe' },
  { id: 'SWIMMING', name: 'Bơi lội' },
  { id: 'YOGA', name: 'Yoga, giãn cơ' },
  { id: 'GYM', name: 'Gym, tập tạ' },
  { id: 'HOME_WORKOUT', name: 'Tập tại nhà' },
  { id: 'TEAM_SPORTS', name: 'Thể thao đồng đội' },
  { id: 'FOOTBALL', name: 'Bóng đá' },
  { id: 'BADMINTON', name: 'Cầu lông' },
  { id: 'PICKLEBALL', name: 'Pickleball' },
  { id: 'TENNIS', name: 'Quần vợt (tennis)' },
  { id: 'TABLE_TENNIS', name: 'Bóng bàn' },
  { id: 'BASKETBALL', name: 'Bóng rổ' },
  { id: 'VOLLEYBALL', name: 'Bóng chuyền' },
  { id: 'AEROBICS', name: 'Aerobic, Zumba, nhảy' },
  { id: 'PILATES', name: 'Pilates' },
  { id: 'HIIT', name: 'HIIT cường độ cao' },
  { id: 'MARTIAL_ARTS', name: 'Võ thuật, boxing' },
  { id: 'HIKING', name: 'Leo núi, trekking' },
  { id: 'JUMP_ROPE', name: 'Nhảy dây' },
  { id: 'STAIRS', name: 'Leo cầu thang' },
  { id: 'TAI_CHI', name: 'Thái cực quyền, dưỡng sinh' },
];

// Danh sách có ô tìm kiếm + tích chọn nhiều mục, giống phần Bệnh nền.
// Dùng ở form Đăng ký và trang Hồ sơ (props giữ nguyên nên 2 trang đó không phải sửa).
export default function ExercisePreferencePicker({ selected, onChange }) {
  return (
    <CatalogMultiSelect
      kind="exercise"
      label="môn thể thao yêu thích"
      items={EXERCISE_PREFERENCES}
      selected={selected}
      onChange={onChange}
    />
  );
}
