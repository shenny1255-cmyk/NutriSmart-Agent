import { usePageTranslation } from '../lib/pageTranslations.js';
import { nutritionChart } from '../lib/nutritionChart.js';
import SourceButton from './SourceButton.jsx';

const colors = ['#3CBC92', '#FFBD43', '#9381E8', '#2DB6C2'];

export default function DiaryNutrition({ meals, calories, today = true }) {
  const { lang, locale } = usePageTranslation();
  const i = lang === 'en' ? 1 : lang === 'zh' ? 2 : 0;
  const text = (...values) => values[i];
  const { rows, segments } = nutritionChart(meals);
  const format = (value, digits = 1) => value == null ? '—'
    : new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(value);
  let end = 0;
  const arcs = segments.map((segment, index) => {
    const start = end;
    end = index === segments.length - 1 ? 100 : end + segment.share;
    return { ...segment, start, length: end - start };
  });
  const labels = [
    text('Protein', 'Protein', '蛋白质'), text('Carbohydrate', 'Carbohydrate', '碳水化合物'),
    text('Chất béo', 'Fat', '脂肪'), text('Chất xơ', 'Fiber', '膳食纤维'),
  ];
  const title = today ? text('Dinh dưỡng hôm nay', "Today's nutrition", '今日营养')
    : text('Dinh dưỡng trong ngày', 'Daily nutrition', '当日营养');

  return (
    <section aria-label={title} className="rounded-xl bg-paper-2 p-4 shadow-hairline sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-xl font-bold">{title}</h2>
        <div className="flex flex-wrap items-center gap-3">
          <SourceButton sourceId="CALC_MACRO_VN" label={text('Nguồn khuyến nghị', 'Dietary reference', '参考摄入量')} />
          <SourceButton sourceId="FOOD_DB_VN" label={text('Bảng thực phẩm', 'Food table', '食物成分表')} />
        </div>
      </div>
      <div className="mt-4 flex flex-col items-center gap-5 sm:flex-row">
        <div className="relative h-44 w-44 shrink-0"
          role="img" aria-label={segments.length
            ? segments.map(segment => `${labels[segment.index]}: ${format(segment.total)} g (${format(segment.share)}%)`).join(', ')
            : text('Chưa có số liệu dinh dưỡng để vẽ vòng', 'No nutrient data to draw the ring', '暂无营养数据可绘制圆环')}>
          <svg viewBox="0 0 180 180" width="176" height="176" className="h-full w-full" aria-hidden="true">
            <circle cx="90" cy="90" r="72" fill="none" stroke="currentColor" strokeOpacity="0.15" strokeWidth="22" className="text-ink" />
            {arcs.map(segment => (
              <circle key={segment.field} cx="90" cy="90" r="72" pathLength="100"
                fill="none" stroke={colors[segment.index]} strokeWidth="22"
                strokeDasharray={`${segment.length} ${100 - segment.length}`}
                strokeDashoffset={-segment.start} transform="rotate(-90 90 90)" />
            ))}
          </svg>
          <div className="absolute inset-8 flex flex-col items-center justify-center rounded-full">
            <strong className="font-display text-2xl tabular-nums">{format(calories, 0)}</strong>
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
        {segments.map(segment => (
          <span key={segment.field} className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{backgroundColor:colors[segment.index]}} aria-hidden="true" />{labels[segment.index]} {format(segment.share)}%</span>
        ))}
      </div>
      <p className="mt-3 text-xs text-ink-2">
        {text('Vòng tròn so sánh tỷ lệ gram của các chất có dữ liệu lớn hơn 0. Số kcal ở giữa là tổng năng lượng đã ghi; thanh ngang so sánh gram.',
          'Ring compares gram proportions of nutrients with positive recorded values. Center kcal is logged energy; bars compare grams.',
          '圆环按已有且大于 0 的营养素克数比较占比。中心千卡为已记录总能量，横条比较克数。')}
      </p>
      {!segments.length && <p className="mt-1 text-xs text-ink-2">{text('Chưa có số liệu dinh dưỡng để vẽ vòng.', 'No nutrient data to draw the ring.', '暂无营养数据可绘制圆环。')}</p>}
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
