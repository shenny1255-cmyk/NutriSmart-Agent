import CatalogMultiSelect from './CatalogMultiSelect.jsx';
import CustomHealthTerms from './CustomHealthTerms.jsx';
import FoodPreferencePicker from './FoodPreferencePicker.jsx';
import ExercisePreferencePicker from './ExercisePreferencePicker.jsx';
import PreferenceTerms from './PreferenceTerms.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { Select } from './ui.jsx';

const GOALS={MAINTAIN:'Duy trì cân nặng',LOSE_WEIGHT:'Giảm cân',GAIN_WEIGHT:'Tăng cân',GAIN_MUSCLE:'Tăng cơ',MEDICAL:'Theo chỉ định y tế'};

export default function PlanHealthSetup({value,onChange,conditions,allergens,lockedGoal,disabled,confirmed,onConfirmed}) {
  const {tr}=usePageTranslation();
  const set=(key,next) => {onConfirmed(false);onChange({...value,[key]:next});};
  const conditionNames=[...conditions.filter(c=>(value.condition_ids||[]).map(String).includes(String(c.id))).map(c=>c.name),...(value.custom_conditions||[]).map(c=>typeof c==='string'?c:c.name).filter(Boolean)];
  const allergenNames=[...allergens.filter(a=>(value.allergen_ids||[]).map(String).includes(String(a.id))).map(a=>a.name),...(value.custom_allergens||[]).map(a=>typeof a==='string'?a:a.name).filter(Boolean)];
  return <fieldset disabled={disabled} className="space-y-4 rounded-lg border border-rule-2 p-4 text-sm">
    <legend className="font-bold">{tr('Mục tiêu, bệnh nền, dị ứng và sở thích')}</legend>
    <label className="block space-y-1"><span>{tr('Mục tiêu')}</span><Select value={value.goal} disabled={lockedGoal} onChange={e => set('goal',e.target.value)}>{Object.entries(GOALS).map(([key,label]) => <option key={key} value={key}>{tr(label)}</option>)}</Select></label>
    <div><p className="mb-2 font-medium">{tr('Bệnh nền')}</p><CatalogMultiSelect kind="condition" items={conditions} selected={value.condition_ids} onChange={ids => set('condition_ids',ids)} /><CustomHealthTerms kind="condition" values={value.custom_conditions} existingNames={conditions.map(c=>c.name)} onChange={items => set('custom_conditions',items)} /></div>
    <div><p className="mb-2 font-medium">{tr('Dị ứng thực phẩm')}</p><CatalogMultiSelect kind="allergen" items={allergens} selected={value.allergen_ids} onChange={ids => set('allergen_ids',ids)} /><CustomHealthTerms kind="allergen" allowAdd={false} values={value.custom_allergens} existingNames={allergens.map(a=>a.name)} onChange={items => set('custom_allergens',items)} /></div>

    <div>
      <p className="mb-2 font-medium">{tr('Sở thích ăn uống & nhóm không ăn')}</p>
      <p className="mb-2 text-xs text-muted">{tr("Không bắt buộc. Lộ trình sẽ ưu tiên món ăn yêu thích phù hợp và an toàn; nhóm không ăn sẽ được tránh.")}</p>
      <FoodPreferencePicker
        healthConditions={conditionNames}
        healthAllergens={allergenNames}
        foodPreferences={value.food_preferences||[]}
        foodDislikes={value.food_dislikes||[]}
        onChangePreferences={v => set('food_preferences',v)}
        onChangeDislikes={v => set('food_dislikes',v)}
        favoriteItems={value.food_favorite_items||[]}
        dislikeItems={value.food_dislike_items||[]}
        onChangeFavoriteItems={v => set('food_favorite_items',v)}
        onChangeDislikeItems={v => set('food_dislike_items',v)}
      />
    </div>

    <div>
      <p className="mb-2 font-medium">{tr('Hoạt động yêu thích')}</p>
      <p className="mb-2 text-xs text-muted">{tr("Lộ trình sẽ ưu tiên bài tập thuộc các môn này.")}</p>
      <ExercisePreferencePicker selected={value.exercise_preferences||[]} onChange={v => set('exercise_preferences',v)} />
      <PreferenceTerms label={tr('Hoạt động yêu thích khác')} values={value.custom_exercise_preferences||[]} onChange={v => set('custom_exercise_preferences',v)} />
    </div>
  </fieldset>;
}
