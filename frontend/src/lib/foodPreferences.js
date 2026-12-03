// Danh mục mã cố định cho Món ăn yêu thích (food_preferences) và Không ăn (food_dislikes).
// MỌI mã phải khớp 100% với FOOD_PREFERENCE_CATALOG trong backend/app/services/food_preferences.py.

export const MAX_FOOD_PREFERENCE_ITEMS = 10;

export const FOOD_PREFERENCE_GROUPS = [
  { key: 'protein', label: 'Nhóm đạm' },
  { key: 'carb', label: 'Nhóm tinh bột' },
  { key: 'style', label: 'Kiểu chế biến' },
  { key: 'diet', label: 'Chế độ ăn' },
];

export const FOOD_PREFERENCE_ITEMS = [
  { id: 'CHICKEN', name: 'Thịt gà', group: 'protein' },
  { id: 'PORK', name: 'Thịt heo', group: 'protein' },
  { id: 'BEEF', name: 'Thịt bò', group: 'protein' },
  { id: 'FISH', name: 'Cá', group: 'protein' },
  { id: 'SHRIMP', name: 'Tôm', group: 'protein' },
  { id: 'EGG', name: 'Trứng', group: 'protein' },
  { id: 'TOFU', name: 'Đậu hũ', group: 'protein' },
  { id: 'RICE', name: 'Cơm', group: 'carb' },
  { id: 'NOODLE', name: 'Bún / Phở / Miến', group: 'carb' },
  { id: 'BREAD', name: 'Bánh mì', group: 'carb' },
  { id: 'SWEET_POTATO', name: 'Khoai lang', group: 'carb' },
  { id: 'OATS', name: 'Yến mạch', group: 'carb' },
  { id: 'SOUP', name: 'Món nước / Canh / Cháo', group: 'style' },
  { id: 'STEAMED', name: 'Món hấp / Luộc', group: 'style' },
  { id: 'GRILLED', name: 'Món nướng / Áp chảo', group: 'style' },
  { id: 'STIR_FRY', name: 'Món xào', group: 'style' },
  { id: 'SALAD', name: 'Gỏi / Salad / Trộn', group: 'style' },
  { id: 'VEGETARIAN_DAY', name: 'Đạm thực vật / Chay nhẹ', group: 'diet' },
];

export const FOOD_PREFERENCE_LABELS = Object.fromEntries(
  FOOD_PREFERENCE_ITEMS.map((item) => [item.id, item.name]),
);
