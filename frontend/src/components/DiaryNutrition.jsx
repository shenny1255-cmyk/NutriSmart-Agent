import { usePageTranslation } from '../lib/pageTranslations.js';
import { nutritionChart } from '../lib/nutritionChart.js';

const colors = ['#3CBC92', '#FFBD43', '#9381E8', '#2DB6C2'];
const ringColors = [...colors.slice(0, 3), '#83938D'];

export default function DiaryNutrition({ meals, calories, today = true }) {
  const { lang, locale } = usePageTranslation();
  const i = lang === 'en' ? 1 : lang === 'zh' ? 2 : 0;
  const text = (...values) => values[i];
  const { rows, shares, unattributedCalories, inconsistent } = nutritionChart(meals, calories);
  const format = (value, digits = 1) => value == null ? '—'
    : new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(value);
  let end = 0;
  const stops = shares.map((share, index) => {
    const start = end; end += share;
    return `${ringColors[index]} ${start}% ${end}%`;
  });
  const gradient = shares.some((share) => share > 0)
    ? `conic-gradient(${stops.join(', ')})`
    : undefined;
  const labels = [
    text('Protein', 'Protein', '蛋白质'), text('Carbohydrate', 'Carbohydrate', '碳水化合物'),
    text('Chất béo', 'Fat', '脂肪'), text('Chất xơ', 'Fiber', '膳食纤维'),
  ];
  const title = today ? text('Dinh dưỡng hôm nay', "Today's nutrition", '今日营养')
    : text('Dinh dưỡng trong ngày', 'Daily nutrition', '当日营养');

  return (
    <section aria-label={title} className="rounded-xl bg-paper-2 p-4 shadow-hairline sm:p-5">
      <h2 className="font-display text-xl font-bold">{title}</h2>
      <div className="mt-4 flex flex-col items-center gap-5 sm:flex-row">
        <div className="relative h-32 w-32 shrink-0 rounded-full bg-paper-3"
          style={{ backgroundImage: gradient }}
          role="img" aria-label={inconsistent
            ? text('Kcal và dinh dưỡng chưa khớp, chưa thể phân bổ tỷ lệ', 'Calories and nutrients disagree; proportions unavailable', '热量与营养数据不一致，暂无法显示比例')
            : [labels[0], labels[1], labels[2], text('Chưa xác định', 'Unattributed', '未确定')].map((label, index) => `${label}: ${format(shares[index])}%`).join(', ')}>
          <div className="absolute inset-[14px] flex flex-col items-center justify-center rounded-full bg-paper-2">
            <strong className="font-display text-xl">{format(calories, 0)}</strong>
            <span className="text-xs text-ink-2">kcal</span>
          </div>
        </div>
        <dl className="w-full min-w-0 flex-1 space-y-3">
          {rows.map((row, index) => (
            <div key={row.field}>
              <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
                <dt>{labels[index]}</dt>
                <dd className="font-bold">{format(row.total)}{row.total == null ? '' : ' g'}{row.incomplete && row.total != null ? ' *' : ''}</dd>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-paper-3" aria-hidden="true">
                <div className="h-full rounded-full transition-[width] duration-300"
                  style={{ width: `${row.width}%`, backgroundColor: colors[index] }} />
              </div>
            </div>
          ))}
        </dl>
      </div>
      <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-xs">
        {shares.some(share => share > 0) && [labels[0], labels[1], labels[2], text('Chưa xác định', 'Unattributed', '未确定')].map((label,index) => (
          <span key={label} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{backgroundColor:ringColors[index]}} aria-hidden="true" />{label} {format(shares[index])}%</span>
        ))}
      </div>
      <p className="mt-3 text-xs text-ink-2">
        {text('Vòng tròn theo tổng kcal đã ghi; quy đổi protein/carb 4 kcal/g, chất béo 9 kcal/g. Thanh ngang so sánh gram, không phải % mục tiêu.',
          'Ring uses logged calories: protein/carbs 4 kcal/g, fat 9 kcal/g. Bars compare grams, not goal completion.',
          '圆环以已记录总热量为基准：蛋白质/碳水 4 千卡/克，脂肪 9 千卡/克。横条比较克数，并非目标完成率。')}
      </p>
      {unattributedCalories > 1 && <p className="mt-1 text-xs text-warning-strong">{text(
        `${format(unattributedCalories,0)} kcal chưa phân bổ được cho các chất (phần xám); không tự suy ra gram còn thiếu.`,
        `${format(unattributedCalories,0)} kcal cannot be assigned to nutrients (gray); missing grams are not inferred.`,
        `${format(unattributedCalories,0)} 千卡尚无法分配到营养素（灰色）；不推算缺失克数。`,
      )}</p>}
      {inconsistent && <p className="mt-1 text-xs text-warning-strong">{text('Tổng kcal quy đổi từ các chất vượt kcal đã ghi. Cần kiểm tra dữ liệu món ăn trước khi hiển thị tỷ lệ.', 'Calculated macro calories exceed logged calories. Check meal data before displaying proportions.', '营养素换算热量超过已记录热量，请核对餐食数据后再显示比例。')}</p>}
      {rows.some((row) => row.incomplete) && (
        <p className="mt-1 text-xs text-warning-strong">
          {text('* Chưa đủ dữ liệu cho một số thành phần. — là chưa xác định.',
            '* Some ingredient data is missing. — means unknown.',
            '* 部分食材数据缺失。— 表示未知。')}
        </p>
      )}
    </section>
  );
}
