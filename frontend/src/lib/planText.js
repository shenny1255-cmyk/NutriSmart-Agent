// Chỉ dịch phần hiển thị. Tên gốc, định lượng và mã món luôn giữ nguyên khi gửi API.
const terms = {
  'sáng': ['Breakfast', '早餐'], 'trưa': ['Lunch', '午餐'], 'tối': ['Dinner', '晚餐'], 'phụ': ['Snack', '加餐'],
  'bánh cuốn': ['Steamed rice rolls', '越式蒸米卷'], 'bánh mì đen': ['Dark bread', '黑面包'],
  'bánh mì thịt': ['Pork bánh mì', '猪肉越式法包'], 'bánh mì trứng': ['Egg bánh mì', '鸡蛋越式法包'],
  'bún bò huế': ['Huế beef noodle soup', '顺化牛肉米粉'], 'bún chả': ['Grilled pork with rice noodles', '烤猪肉拌米粉'],
  'bún mọc thịt heo': ['Pork meatball noodle soup', '猪肉丸米粉汤'],
  'cá kho tộ': ['Clay-pot braised fish', '砂锅炖鱼'], 'canh chua cá': ['Sour fish soup', '酸鱼汤'],
  'cà phê sữa đá': ['Iced coffee with condensed milk', '越式冰奶咖啡'], 'cháo gà': ['Chicken congee', '鸡肉粥'],
  'cơm gà xối mỡ': ['Crispy chicken with rice', '脆皮鸡饭'], 'cơm rang dưa bò': ['Beef and pickled greens fried rice', '牛肉酸菜炒饭'],
  'cơm tấm sườn': ['Broken rice with pork chop', '猪排碎米饭'], 'cơm trắng': ['White rice', '白米饭'],
  'cơm gạo lứt': ['Cooked brown rice', '糙米饭'], 'gạo lứt': ['Brown rice', '糙米'],
  'đậu hũ sốt cà': ['Tofu in tomato sauce', '番茄豆腐'], 'hủ tiếu': ['Rice noodle soup', '越式粿条汤'],
  'mì quảng': ['Quảng-style noodles', '广南米粉'], 'phở bò': ['Beef phở', '牛肉河粉'], 'phở gà': ['Chicken phở', '鸡肉河粉'],
  'xôi đậu xanh': ['Mung bean sticky rice', '绿豆糯米饭'], 'xôi gà': ['Chicken sticky rice', '鸡肉糯米饭'], 'xôi': ['Sticky rice', '糯米饭'],
  'gạo nếp': ['Glutinous rice', '糯米'], 'đậu xanh hấp': ['Steamed mung beans', '蒸绿豆'],
  'hành phi': ['Fried shallots', '炸红葱头'], 'bún tươi': ['Fresh rice noodles', '鲜米粉'],
  'giò sống thịt heo': ['Raw pork paste', '生猪肉糜'], 'nước dùng': ['Broth', '高汤'],
  'ức gà áp chảo': ['Pan-seared chicken breast', '煎鸡胸肉'], 'ức gà luộc': ['Boiled chicken breast', '水煮鸡胸肉'],
  'ức gà': ['Chicken breast', '鸡胸肉'], 'bông cải xanh luộc': ['Boiled broccoli', '水煮西兰花'],
  'bông cải xanh': ['Broccoli', '西兰花'], 'tôm rim thịt heo': ['Braised shrimp and pork', '焖虾和猪肉'],
  'thịt heo': ['Pork', '猪肉'], 'tôm': ['Shrimp', '虾'], 'bầu luộc': ['Boiled bottle gourd', '水煮葫芦瓜'],
  'rau muống luộc': ['Boiled water spinach', '水煮空心菜'], 'thịt kho trứng': ['Braised pork and eggs', '卤猪肉鸡蛋'],
  'trứng luộc': ['Boiled egg', '水煮蛋'], 'sữa chua không đường': ['Unsweetened yogurt', '无糖酸奶'],
  'sữa tươi không đường': ['Unsweetened milk', '无糖鲜奶'], 'chuối': ['Banana', '香蕉'], 'táo': ['Apple', '苹果'],
  'yến mạch': ['Oats', '燕麦'], 'trà sữa trân châu': ['Bubble milk tea', '珍珠奶茶'],
  'đi bộ nhanh': ['Brisk walking', '快走'], 'đi bộ': ['Walking', '步行'], 'chạy bền': ['Distance running', '耐力跑'],
  'đạp xe': ['Cycling', '骑行'], 'bơi lội': ['Swimming', '游泳'], 'nhảy dây': ['Jump rope', '跳绳'],
  'yoga': ['Yoga', '瑜伽'], 'gym toàn thân': ['Full-body workout', '全身训练'],
  'chống đẩy': ['Push-ups', '俯卧撑'], 'cầu lông': ['Badminton', '羽毛球'], 'bóng đá': ['Football', '足球'],
  'leo cầu thang': ['Stair climbing', '爬楼梯'], 'ngày': ['Day', '第'],
  'đái tháo đường típ 2': ['Type 2 diabetes', '2 型糖尿病'], 'tăng huyết áp': ['Hypertension', '高血压'],
  'gan nhiễm mỡ': ['Fatty liver disease', '脂肪肝'], 'rối loạn lipid máu': ['Dyslipidemia', '血脂异常'],
  'bệnh thận mạn': ['Chronic kidney disease', '慢性肾病'],
};

const keys = Object.keys(terms).sort((a, b) => b.length - a.length);
const pattern = new RegExp(`(?<![\\p{L}])(?:${keys.join('|')})(?![\\p{L}])`, 'giu');
const index = (lang) => lang === 'en' ? 0 : lang === 'zh' ? 1 : -1;

export function localizePlanText(value, lang) {
  const i = index(lang);
  if (typeof value !== 'string' || i < 0) return value;
  return value.replace(pattern, (term) => terms[term.toLowerCase()]?.[i] || term);
}

const advice = {
  'người đái tháo đường típ 2 nên hạn chế đường đơn và thực phẩm có chỉ số đường huyết cao': [
    'people with type 2 diabetes should limit simple sugars and high-glycemic-index foods', '2 型糖尿病患者应限制单糖和高升糖指数食物',
  ],
  'người bệnh gout nên hạn chế thực phẩm giàu purin (nội tạng, hải sản, bia rượu)': [
    'people with gout should limit high-purine foods and drinks (organ meats, seafood and alcohol)', '痛风患者应限制高嘌呤食物和饮品（动物内脏、海鲜及酒类）',
  ],
  'người tăng huyết áp nên giảm muối/natri (dưới 5 g muối mỗi ngày)': [
    'people with hypertension should reduce salt and sodium (less than 5 g of salt per day)', '高血压患者应减少盐和钠的摄入（每天食盐少于 5 克）',
  ],
  'người rối loạn lipid máu nên hạn chế chất béo bão hòa, đồ chiên rán và nội tạng': [
    'people with dyslipidemia should limit saturated fat, fried foods and organ meats', '血脂异常患者应限制饱和脂肪、油炸食品和动物内脏',
  ],
  'người gan nhiễm mỡ nên tránh rượu bia, hạn chế đồ ngọt và đồ chiên rán': [
    'people with fatty liver disease should avoid alcohol and limit sweets and fried foods', '脂肪肝患者应避免饮酒，并限制甜食和油炸食品',
  ],
  'người bệnh thận mạn cần kiểm soát kali, phospho, natri và lượng đạm': [
    'people with chronic kidney disease need to manage potassium, phosphorus, sodium and protein intake', '慢性肾病患者需要管理钾、磷、钠和蛋白质的摄入量',
  ],
};

export function localizePlanWarning(message, lang) {
  const i = index(lang);
  if (typeof message !== 'string' || i < 0) return message;
  const allergy = /^Món (?:(?:có “([^”]+)”)|(?:“([^”]+)” thường có “([^”]+)” \(theo công thức phổ biến\))) - bạn khai báo dị ứng (.+?)\.( Hãy hỏi lại người nấu\.)?$/.exec(message);
  if (allergy) {
    const keyword = localizePlanText(allergy[1] || allergy[3], lang);
    const dish = localizePlanText(allergy[2], lang);
    const allergen = localizePlanText(allergy[4], lang);
    if (i === 0) return `${dish ? `“${dish}” typically contains “${keyword}”` : `This meal contains “${keyword}”`}. Reported allergy: ${allergen}.${allergy[5] ? ' Check with the person preparing the meal.' : ''}`;
    return `${dish ? `“${dish}”通常含有“${keyword}”` : `该餐含有“${keyword}”`}。已申报的过敏原：${allergen}。${allergy[5] ? '请向烹饪者确认。' : ''}`;
  }
  const match = /^Món (?:(?:có “([^”]+)”)|(?:“([^”]+)” thường có “([^”]+)”)) - (.+) \(bệnh nền: (.+)\)\.$/.exec(message);
  if (!match || !Object.hasOwn(advice, match[4])) return message;
  const keyword = localizePlanText(match[1] || match[3], lang);
  const dish = localizePlanText(match[2], lang);
  const condition = localizePlanText(match[5], lang);
  const opening = i === 0
    ? dish ? `“${dish}” usually contains “${keyword}”` : `This meal contains “${keyword}”`
    : dish ? `“${dish}”通常含有“${keyword}”` : `该餐含有“${keyword}”`;
  return i === 0 ? `${opening} — ${advice[match[4]][i]} (condition: ${condition}).`
    : `${opening}。 ${advice[match[4]][i]}（基础疾病：${condition}）。`;
}

export function localizePlanContext(context, lang) {
  if (typeof context !== 'string' || index(lang) < 0) return context;
  if (lang !== 'zh') return localizePlanText(context, lang);
  return localizePlanText(context.replace(/\bngày\s+([\d,–\-\s]+\d|\d)/giu, '第 $1 天'), lang);
}

export function localizePlanSource(source, lang) {
  const i = index(lang);
  if (typeof source !== 'string' || i < 0) return source;
  return source
    .replace('Bộ Y tế - QĐ', ['Vietnam Ministry of Health — Decision', '越南卫生部 — 决定'][i])
    .replace('Hướng dẫn chẩn đoán và điều trị đái tháo đường típ 2',
      ['Guidelines for diagnosis and treatment of type 2 diabetes', '2 型糖尿病诊断与治疗指南'][i]);
}
