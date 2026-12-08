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

// Tên món, nguyên liệu và bài tập của hệ thống (chỉ dùng cho localizeFoodName)
const foodTerms = {
  'ngày nghỉ': ['Rest day', '休息日'],
  'tùy chọn:': ['Optional:', '可选：'],
  'phút': ['min', '分钟'],
  'aerobic': ['Aerobics', '有氧操'],
  'bài tập thăng bằng': ['Balance exercises', '平衡训练'],
  'bóng bàn': ['Table tennis', '乒乓球'],
  'bóng chuyền': ['Volleyball', '排球'],
  'bóng rổ': ['Basketball', '篮球'],
  'chạy bộ': ['Jogging', '慢跑'],
  'giãn cơ': ['Stretching', '拉伸'],
  'leo núi': ['Hiking', '登山'],
  'pickleball': ['Pickleball', '匹克球'],
  'hiit': ['HIIT', '高强度间歇训练'],
  'pilates': ['Pilates', '普拉提'],
  'quần vợt': ['Tennis', '网球'],
  'tập tạ': ['Weight training', '力量训练'],
  'tập tại nhà': ['Home workout', '居家锻炼'],
  'thái cực quyền': ['Tai chi', '太极拳'],
  'võ thuật': ['Martial arts', '武术'],
  'bánh mì nguyên cám': ['Whole-wheat bread', '全麦面包'],
  'bánh mì ngũ cốc': ['Multigrain bread', '杂粮面包'],
  'bánh mì trứng ốp la': ['Fried egg bánh mì', '煎蛋越式法包'],
  'bánh phở': ['Flat rice noodles', '河粉'],
  'bí xanh': ['Winter melon', '冬瓜'],
  'bí đao luộc': ['Boiled winter melon', '水煮冬瓜'],
  'bí đỏ': ['Pumpkin', '南瓜'],
  'bò áp chảo': ['Pan-seared beef', '煎牛肉'],
  'bông cải luộc': ['Boiled broccoli', '水煮西兰花'],
  'bún cá rô đồng': ['Climbing perch noodle soup', '攀鲈鱼米粉汤'],
  'bún cá thu sốt cà': ['Mackerel in tomato sauce with rice noodles', '番茄鲭鱼米粉'],
  'bún thịt heo nướng': ['Grilled pork rice noodles', '烤猪肉米粉'],
  'bơ đậu phộng': ['Peanut butter', '花生酱'],
  'bắp cải': ['Cabbage', '卷心菜'],
  'canh': ['Soup', '汤'],
  'canh bí xanh nấu thịt heo băm': ['Winter melon soup with minced pork', '冬瓜肉末汤'],
  'canh bí đao': ['Winter melon soup', '冬瓜汤'],
  'canh bầu': ['Bottle gourd soup', '葫芦瓜汤'],
  'canh chua cá lóc': ['Sour snakehead fish soup', '酸生鱼汤'],
  'canh cải xanh': ['Mustard greens soup', '芥菜汤'],
  'canh mồng tơi': ['Malabar spinach soup', '木耳菜汤'],
  'canh rau cải': ['Leafy greens soup', '青菜汤'],
  'canh rau ngót thịt heo nạc': ['Sweet leaf soup with lean pork', '守宫木瘦肉汤'],
  'cháo cá lóc đậu xanh': ['Snakehead fish and mung bean congee', '生鱼绿豆粥'],
  'cháo gạo': ['Rice congee', '白粥'],
  'cháo thịt heo băm': ['Minced pork congee', '肉末粥'],
  'cháo tôm bí đỏ': ['Shrimp and pumpkin congee', '南瓜虾仁粥'],
  'cháo đậu xanh bí đỏ': ['Mung bean and pumpkin congee', '绿豆南瓜粥'],
  'cháo ức gà băm': ['Minced chicken breast congee', '鸡胸肉末粥'],
  'cà chua': ['Tomato', '番茄'],
  'cà rốt': ['Carrot', '胡萝卜'],
  'cá': ['Fish', '鱼'],
  'cá diêu hồng hấp gừng': ['Steamed red tilapia with ginger', '姜蒸红罗非鱼'],
  'cá hồi': ['Salmon', '三文鱼'],
  'cá hồi áp chảo': ['Pan-seared salmon', '煎三文鱼'],
  'cá lóc': ['Snakehead fish', '生鱼'],
  'cá lóc kho tộ': ['Clay-pot braised snakehead fish', '砂锅炖生鱼'],
  'cá lóc nạc': ['Snakehead fish fillet', '生鱼肉'],
  'cá lọc xương': ['Boneless fish', '去骨鱼肉'],
  'cá thu': ['Mackerel', '鲭鱼'],
  'cải thìa luộc': ['Boiled bok choy', '水煮上海青'],
  'cần tây': ['Celery', '芹菜'],
  'dưa leo': ['Cucumber', '黄瓜'],
  'dầu ăn': ['Cooking oil', '食用油'],
  'gà nướng sả': ['Lemongrass grilled chicken', '香茅烤鸡'],
  'gỏi bắp cải trộn': ['Cabbage salad', '凉拌卷心菜'],
  'gừng': ['Ginger', '姜'],
  'hoa chuối': ['Banana blossom', '香蕉花'],
  'hành lá': ['Scallion', '葱'],
  'hành ngò': ['Scallion and cilantro', '葱和香菜'],
  'khoai lang hấp': ['Steamed sweet potato', '蒸红薯'],
  'miến dong': ['Canna glass noodles', '蕉芋粉丝'],
  'miến gà': ['Chicken glass noodle soup', '鸡肉粉丝汤'],
  'miến nấu thịt bò': ['Beef glass noodle soup', '牛肉粉丝汤'],
  'măng tây luộc': ['Boiled asparagus', '水煮芦笋'],
  'nước': ['Water', '水'],
  'nấm': ['Mushrooms', '蘑菇'],
  'nấm xào đậu hũ': ['Stir-fried mushrooms with tofu', '蘑菇炒豆腐'],
  'nộm dưa leo ức gà xé': ['Cucumber salad with shredded chicken breast', '黄瓜鸡丝沙拉'],
  'nộm hoa chuối thịt gà xé': ['Banana blossom salad with shredded chicken', '香蕉花鸡丝沙拉'],
  'phở bò đặc biệt': ['Special beef phở', '特色牛肉河粉'],
  'phở gà ta': ['Free-range chicken phở', '土鸡河粉'],
  'quả trứng gà': ['eggs', '个鸡蛋'],
  'rau cải': ['Leafy greens', '青菜'],
  'rau cải luộc': ['Boiled leafy greens', '水煮青菜'],
  'rau lang luộc': ['Boiled sweet potato leaves', '水煮红薯叶'],
  'rau ngót': ['Sweet leaf', '守宫木'],
  'rau sống': ['Fresh raw vegetables', '生菜蔬'],
  'rau sống thái nhỏ': ['Shredded raw vegetables', '切碎的生蔬菜'],
  'salad ức gà': ['Chicken breast salad', '鸡胸肉沙拉'],
  'sữa chua': ['Yogurt', '酸奶'],
  'sữa chua 100%': ['100% yogurt', '纯酸奶'],
  'thịt bò': ['Beef', '牛肉'],
  'thịt bò hấp gừng': ['Steamed beef with ginger', '姜蒸牛肉'],
  'thịt bò nạc': ['Lean beef', '瘦牛肉'],
  'thịt bò xào cần tây': ['Stir-fried beef with celery', '芹菜炒牛肉'],
  'thịt gà': ['Chicken', '鸡肉'],
  'thịt gà nạc': ['Lean chicken', '鸡瘦肉'],
  'thịt gà xào nấm': ['Stir-fried chicken with mushrooms', '蘑菇炒鸡肉'],
  'thịt heo nạc': ['Lean pork', '猪瘦肉'],
  'thịt heo nạc kho tiêu': ['Peppered braised lean pork', '胡椒焖瘦肉'],
  'thịt heo nạc luộc': ['Boiled lean pork', '水煮瘦肉'],
  'trứng cuộn rau củ': ['Vegetable omelette roll', '蔬菜蛋卷'],
  'trứng gà ốp la': ['Fried eggs', '煎鸡蛋'],
  'trứng hấp': ['Steamed eggs', '蒸蛋'],
  'tôm tươi băm': ['Minced fresh shrimp', '鲜虾末'],
  'tập thăng bằng': ['Balance exercises', '平衡训练'],
  'yến mạch nấu chuối': ['Banana oatmeal', '香蕉燕麦粥'],
  'đậu bắp luộc': ['Boiled okra', '水煮秋葵'],
  'đậu hũ': ['Tofu', '豆腐'],
  'đậu hũ chiên sả': ['Lemongrass fried tofu', '香茅煎豆腐'],
  'đậu hũ nhồi thịt heo hấp': ['Steamed tofu stuffed with pork', '蒸豆腐酿肉'],
  'đậu hũ non sốt cà chua': ['Silken tofu in tomato sauce', '番茄嫩豆腐'],
  'đậu hũ xào nấm đông cô': ['Stir-fried tofu with shiitake', '香菇炒豆腐'],
  'đậu xanh': ['Mung beans', '绿豆'],
  'ức gà luộc gừng': ['Ginger-poached chicken breast', '姜煮鸡胸肉'],
  'ức gà xé': ['Shredded chicken breast', '鸡丝'],
};

// Ranh giới giữa các món / nguyên liệu trong một tên ghép; dấu phẩy thập phân (1,5) không tách
const separators = /(\s*(?:\+|\[|\]|\(|\)|;|·|,(?!\d))\s*)/;

// Bản dịch máy cho tên lạ, được nạp dần từ backend (xem machineNames.js)
const machineNames = { 0: new Map(), 1: new Map() };
let requestName = null;
export function onUnknownFoodName(handler) {
  requestName = handler;
}
export function addMachineNames(lang, translations) {
  for (const [name, translated] of Object.entries(translations)) machineNames[index(lang)]?.set(name, translated);
}

// Đơn vị đo không phải tên món
const units = new Set(['kcal', 'g', 'kg', 'ml', 'l']);

// Bản dịch máy luôn kèm tên gốc trong ngoặc để người dùng đối chiếu (an toàn dị ứng)
function machineName(part, lang) {
  const name = part.trim();
  if (!/\p{L}/u.test(name) || units.has(name.toLowerCase())) return part;
  const translated = machineNames[index(lang)].get(name);
  if (translated === undefined) requestName?.(name, lang);
  if (!translated || translated.toLowerCase() === name.toLowerCase()) return part;
  return part.replace(name, () => `≈ ${translated} (${name})`);
}

// Tên món: dịch phần khớp trọn tên; tên lạ (người dùng tự nhập) dùng bản dịch máy nếu có, không dịch nửa vời
export function localizeFoodName(value, lang) {
  const i = index(lang);
  if (typeof value !== 'string' || i < 0) return value;
  return value.normalize('NFC').split(separators).map((part) => {
    const [, quantity = '', name] = /^(\d+(?:[.,]\d+)?\s*(?:(?:kg|g|ml|l)(?=\s|$))?\s*)?(.*)$/su.exec(part);
    const key = name.trim().toLowerCase();
    const found = Object.hasOwn(foodTerms, key) ? foodTerms[key] : Object.hasOwn(terms, key) ? terms[key] : null;
    if (found) return quantity + found[i];
    return quantity + machineName(name, lang);
  }).join('');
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
