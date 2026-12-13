import CatalogMultiSelect from './CatalogMultiSelect.jsx';
import CustomHealthTerms from './CustomHealthTerms.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { Select } from './ui.jsx';

const GOALS={MAINTAIN:'Duy trì cân nặng',LOSE_WEIGHT:'Giảm cân',GAIN_WEIGHT:'Tăng cân',GAIN_MUSCLE:'Tăng cơ',MEDICAL:'Theo chỉ định y tế'};

export default function PlanHealthSetup({value,onChange,conditions,allergens,lockedGoal,disabled,confirmed,onConfirmed}) {
  const {tr}=usePageTranslation();
  const set=(key,next) => {onConfirmed(false);onChange({...value,[key]:next});};
  return <fieldset disabled={disabled} className="space-y-4 rounded-lg border border-rule-2 p-4 text-sm">
    <legend className="font-bold">{tr('Mục tiêu, bệnh nền và dị ứng')}</legend>
    <label className="block space-y-1"><span>{tr('Mục tiêu')}</span><Select value={value.goal} disabled={lockedGoal} onChange={e => set('goal',e.target.value)}>{Object.entries(GOALS).map(([key,label]) => <option key={key} value={key}>{tr(label)}</option>)}</Select></label>
    <div><p className="mb-2 font-medium">{tr('Bệnh nền')}</p><CatalogMultiSelect kind="condition" items={conditions} selected={value.condition_ids} onChange={ids => set('condition_ids',ids)} /><CustomHealthTerms kind="condition" values={value.custom_conditions} existingNames={conditions.map(c=>c.name)} onChange={items => set('custom_conditions',items)} /></div>
    <div><p className="mb-2 font-medium">{tr('Dị ứng thực phẩm')}</p><CatalogMultiSelect kind="allergen" items={allergens} selected={value.allergen_ids} onChange={ids => set('allergen_ids',ids)} /><CustomHealthTerms kind="allergen" values={value.custom_allergens} existingNames={allergens.map(a=>a.name)} onChange={items => set('custom_allergens',items)} /></div>
    <label className="flex items-start gap-2"><input type="checkbox" checked={confirmed} onChange={e=>onConfirmed(e.target.checked)} /><span>{tr('Tôi đã kiểm tra mục tiêu, bệnh nền và dị ứng. Để trống danh sách nếu không có.')}</span></label>
  </fieldset>;
}
