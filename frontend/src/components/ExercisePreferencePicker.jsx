// Sở thích luyện tập - mã phải khớp EXERCISE_PREFERENCE_LABELS ở backend/app/schemas.py
const EXERCISE_PREFERENCES = [
  { value: 'WALKING', label: 'Đi bộ' },
  { value: 'RUNNING', label: 'Chạy bộ' },
  { value: 'CYCLING', label: 'Đạp xe' },
  { value: 'SWIMMING', label: 'Bơi lội' },
  { value: 'YOGA', label: 'Yoga, giãn cơ' },
  { value: 'GYM', label: 'Gym, tập tạ' },
  { value: 'HOME_WORKOUT', label: 'Tập tại nhà' },
  { value: 'TEAM_SPORTS', label: 'Thể thao đồng đội' },
];

// Chọn nhiều môn bằng các nút bật/tắt; dùng ở form Đăng ký và trang Hồ sơ
export default function ExercisePreferencePicker({ selected, onChange }) {
  const toggle = (value) => onChange(selected.includes(value)
    ? selected.filter((v) => v !== value)
    : [...selected, value]);
  return (
    <div className="flex flex-wrap gap-2">
      {EXERCISE_PREFERENCES.map((item) => {
        const on = selected.includes(item.value);
        return (
          <button
            key={item.value}
            type="button"
            aria-pressed={on}
            onClick={() => toggle(item.value)}
            className={`min-h-9 rounded-full px-3 py-1.5 text-sm font-medium shadow-hairline transition-[background-color,color] duration-short ease-out focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus ${
              on ? 'bg-accent-strong text-accent-ink' : 'bg-paper-2 text-ink-2 hover:bg-accent-soft'
            }`}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
