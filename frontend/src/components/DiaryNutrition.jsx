import { usePageTranslation } from '../lib/pageTranslations.js';
import { nutritionChart } from '../lib/nutritionChart.js';

const colors = ['#3CBC92', '#FFBD43', '#9381E8', '#2DB6C2'];

export default function DiaryNutrition({ meals, calories, today = true }) {
  const { lang, locale } = usePageTranslation();
  const i = lang === 'en' ? 1 : lang === 'zh' ? 2 : 0;
  const text = (...values) => values[i];
  const { rows, shares } = nutritionChart(meals);
  const format = (value, digits = 1) => value == null ? '—'
    : new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(value);
  const first = shares[0], second = first + shares[1];
  const gradient = shares.some((share) => share > 0)
    ? `conic-gradient(${colors[0]} 0% ${first}%, ${colors[1]} ${first}% ${second}%, ${colors[2]} ${second}% 100%)`
    : undefined;
  const labels = [
    'Protein', text('Carbohydrate', 'Carbohydrate', '碳水化合物'),
    text('Chất béo', 'Fat', '脂肪'), text('Chất xơ', 'Fiber', '膳食纤维'),
  ];
  const title = today ? text('Dinh dưỡng hôm nay', "Today's nutrition", '今日营养')
    : text('Dinh dưỡng trong ngày', 'Daily nutrition', '当日营养');

  return (
    <section aria-label={title} className="rounded-xl bg-paper-2 p-4 shadow-hairline sm:p-5">
      <h2 className="font-display text-xl font-bold">{title}</h2>
      <div className="mt-4 flex flex-col items-center gap-5 sm:flex-row">
        <div className="relative h-28 w-28 shrink-0 rounded-full bg-paper-3"
          style={{ backgroundImage: gradient }}
          role="img" aria-label={text('Tỷ lệ năng lượng từ các chất đã có dữ liệu', 'Energy shares from known nutrients', '已知营养素的能量占比')}>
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
      <p className="mt-3 text-xs text-ink-2">
        {text('Thanh so sánh gram giữa các chất. Vòng màu biểu thị tỷ lệ kcal từ protein, carbohydrate và chất béo đã có dữ liệu.',
          'Bars compare grams across nutrients. Ring colors show calorie shares from protein, carbohydrate and fat with available data.',
          '横条比较各营养素的克数。圆环颜色显示已知蛋白质、碳水化合物和脂肪的能量占比。')}
      </p>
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
