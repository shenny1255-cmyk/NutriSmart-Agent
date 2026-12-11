import FavoriteFoodSafety from './FavoriteFoodSafety.jsx';
import SpecificFoods from './SpecificFoods.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';
// Bộ chọn 2 nhóm mã cố định: Món ăn yêu thích (food_preferences) và Không ăn (food_dislikes).
// Dùng chung cho trang Đăng ký và Hồ sơ; không cho nhập tự do ở Pha 2 và chặn chọn trùng hai nhóm.
import {
  FOOD_PREFERENCE_GROUPS,
  FOOD_PREFERENCE_ITEMS,
  MAX_FOOD_PREFERENCE_ITEMS,
} from '../lib/foodPreferences.js';

function CodeGroupList({
  title,
  hint,
  selected,
  blocked,
  blockedLabel,
  accentClass,
  onToggle,
  children,
}) {
  const { tr, lang, locale, trf } = usePageTranslation();
  return (
    <div className="space-y-2 rounded-sm border border-rule-2 bg-paper p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-semibold text-ink">
          {title} ({selected.length}/{MAX_FOOD_PREFERENCE_ITEMS})
        </span>
      </div>
      {hint && <p className="text-xs text-muted">{hint}</p>}
      <div className="space-y-2 pt-1">
        {FOOD_PREFERENCE_GROUPS.map((group) => {
          const items = FOOD_PREFERENCE_ITEMS.filter((item) => item.group === group.key);
          if (!items.length) return null;
          return (
            <div key={group.key}>
              <p className="mb-1 text-xs font-medium text-ink-2">{tr(group.label)}</p>
              <div className="flex flex-wrap gap-1.5">
                {items.map((item) => {
                  const isSelected = selected.includes(item.id);
                  const isBlocked = blocked.includes(item.id);
                  const atLimit = !isSelected && selected.length >= MAX_FOOD_PREFERENCE_ITEMS;
                  const disabled = isBlocked || atLimit;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      disabled={disabled}
                      onClick={() => onToggle(item.id)}
                      title={
                        isBlocked
                          ? blockedLabel
                          : atLimit
                            ? trf('Tối đa {0} mục', MAX_FOOD_PREFERENCE_ITEMS)
                            : undefined
                      }
                      aria-pressed={isSelected}
                      className={[
                        'rounded-full border px-2.5 py-1 text-xs font-medium transition-colors',
                        isSelected
                          ? accentClass
                          : 'border-rule bg-paper-2 text-ink-2 hover:bg-paper-3',
                        disabled ? 'cursor-not-allowed opacity-45' : 'cursor-pointer',
                      ].join(' ')}
                    >
                      {tr(item.name)}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
      {children}
    </div>
  );
}

export default function FoodPreferencePicker({
  foodPreferences = [],
  foodDislikes = [],
  onChangePreferences,
  onChangeDislikes,
  healthConditions = [],
  healthAllergens = [],
  favoriteItems = [],
  dislikeItems = [],
  onChangeFavoriteItems, // chỉ trang Cài đặt cho chọn món cụ thể
  onChangeDislikeItems,
}) {
  const { tr } = usePageTranslation();
  const toggleCode = (list, code, onChange) => {
    if (list.includes(code)) {
      onChange(list.filter((c) => c !== code));
    } else if (list.length < MAX_FOOD_PREFERENCE_ITEMS) {
      onChange([...list, code]);
    }
  };

  return (
    <div className="mt-3 space-y-3">
      <CodeGroupList
        title={tr("Món ăn yêu thích")}
        hint={tr("Ưu tiên món ăn yêu thích phù hợp và an toàn")}
        selected={foodPreferences}
        blocked={foodDislikes}
        blockedLabel={tr("Đang chọn trong danh sách Không ăn")}
        accentClass="border-accent-strong bg-accent-soft text-accent-strong"
        onToggle={(code) => toggleCode(foodPreferences, code, onChangePreferences)}
      >
        {onChangeFavoriteItems && <SpecificFoods addLabel={tr('Thêm món yêu thích')} items={favoriteItems} blockedItems={dislikeItems}
          onChange={onChangeFavoriteItems} max={MAX_FOOD_PREFERENCE_ITEMS} accentClass="border-accent-strong bg-accent-soft text-accent-strong" />}
      </CodeGroupList>
      <FavoriteFoodSafety foodPreferences={foodPreferences} healthConditions={healthConditions} healthAllergens={healthAllergens} />
      <CodeGroupList
        title={tr("Nhóm thực phẩm không ăn")}
        hint={tr("Bắt buộc tránh khi tạo lộ trình (xếp sau dị ứng, chỉ định y tế và bệnh nền).")}
        selected={foodDislikes}
        blocked={foodPreferences}
        blockedLabel={tr("Đang chọn trong danh sách Món ăn yêu thích")}
        accentClass="border-warning-strong bg-warning-soft text-warning-strong"
        onToggle={(code) => toggleCode(foodDislikes, code, onChangeDislikes)}
      >
        {onChangeDislikeItems && <SpecificFoods addLabel={tr('Tự thêm món hoặc nhóm không ăn')} items={dislikeItems} blockedItems={favoriteItems}
          onChange={onChangeDislikeItems} max={MAX_FOOD_PREFERENCE_ITEMS} accentClass="border-warning-strong bg-warning-soft text-warning-strong" />}
      </CodeGroupList>
      {onChangeDislikeItems && (
        <div className="space-y-1 rounded-sm bg-paper-3 p-3 text-xs text-ink-2">
          <p><strong>{tr('Mục này lưu gì:')}</strong> {tr('Nhóm món và món cụ thể bạn tự chọn.')}</p>
          <p><strong>{tr('Dùng để:')}</strong> {tr('Ưu tiên món yêu thích, tránh món không ăn khi tạo lộ trình và khi Trợ lý AI tư vấn. Đây không thay cho khai báo dị ứng.')}</p>
          <p><strong>{tr('Nguồn:')}</strong> {tr('Nhóm món là danh mục của HealthyRoute. Món cụ thể và số liệu trên 100 g lấy từ')}{' '}
            <a className="font-semibold text-accent-strong underline" target="_blank" rel="noopener noreferrer"
              href="https://www.fao.org/fileadmin/templates/food_composition/documents/pdf/VTN_FCT_2007.pdf">
              {tr('Bảng thành phần thực phẩm Việt Nam, Viện Dinh dưỡng (2007)')} · Nguyễn Công Khẩn, Hà Thị Anh Đào…
            </a>. {tr('Số liệu nhập từ bảng, chưa được chuyên gia đối chiếu hết.')}{' '}{tr('Món ngoài bảng được tra ở USDA FoodData Central (chỉ gửi tên món); số liệu là của món tương tự theo tên mục ghi kèm, có thể khác món bạn ăn.')}</p>
        </div>
      )}
    </div>
  );
}
