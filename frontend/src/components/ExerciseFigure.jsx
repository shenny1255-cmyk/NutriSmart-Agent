import { useState } from 'react';
import { usePageTranslation } from '../lib/pageTranslations.js';
import artwork from '../data/trainingArtwork.json';
// Hình minh họa động tác do nhóm tự vẽ bằng SVG (hai tư thế đầu và cuối), không dùng ảnh bên ngoài.
// Mỗi tư thế: [đầu, vai, hông, gối, bàn chân, khuỷu, bàn tay] trong khung 120×110.
const STAND = [[60, 16], [60, 30], [60, 60], [60, 80], [60, 100], [62, 46], [63, 60]];
const POSES = {
  stand: [STAND, [[60, 10], [60, 24], [60, 54], [60, 74], [62, 94], [62, 40], [63, 54]]],
  squat: [STAND, [[66, 34], [62, 47], [46, 72], [70, 76], [60, 100], [72, 58], [84, 52]]],
  hinge: [STAND, [[88, 40], [76, 46], [46, 60], [58, 78], [58, 100], [76, 62], [76, 80]]],
  lunge: [STAND, [[60, 28], [60, 42], [58, 70], [80, 74], [82, 100], [62, 57], [62, 70]]],
  overhead: [[[60, 20], [60, 34], [60, 62], [60, 81], [60, 100], [72, 36], [70, 22]], [[60, 24], [60, 36], [60, 62], [60, 81], [60, 100], [66, 18], [66, 4]]],
  raise: [STAND, [[60, 16], [60, 30], [60, 60], [60, 80], [60, 100], [76, 32], [92, 32]]],
  curl: [STAND, [[60, 16], [60, 30], [60, 60], [60, 80], [60, 100], [62, 48], [74, 36]]],
  pull: [[[60, 40], [60, 52], [60, 78], [64, 92], [60, 104], [66, 32], [68, 12]], [[60, 18], [60, 30], [60, 56], [66, 72], [60, 86], [76, 30], [68, 12]]],
  row: [[[88, 40], [76, 46], [46, 60], [58, 78], [58, 100], [76, 62], [76, 80]], [[88, 40], [76, 46], [46, 60], [58, 78], [58, 100], [62, 36], [70, 54]]],
  press: [[[22, 66], [36, 70], [66, 70], [84, 60], [92, 92], [40, 50], [38, 30]], [[22, 66], [36, 70], [66, 70], [84, 60], [92, 92], [46, 84], [40, 62]]],
  pushup: [[[22, 50], [34, 56], [64, 68], [82, 78], [102, 90], [36, 74], [34, 92]], [[22, 74], [34, 78], [64, 82], [82, 86], [102, 92], [48, 72], [34, 92]]],
  plank: [[[22, 66], [34, 72], [64, 78], [84, 84], [104, 90], [34, 92], [20, 92]], [[22, 66], [34, 72], [64, 78], [84, 84], [104, 90], [34, 92], [20, 92]]],
  crunch: [[[20, 88], [32, 90], [60, 90], [78, 70], [92, 92], [34, 78], [24, 78]], [[34, 62], [42, 72], [60, 90], [78, 70], [92, 92], [48, 62], [38, 56]]],
  bridge: [[[20, 88], [32, 90], [60, 90], [78, 68], [84, 94], [44, 94], [56, 94]], [[20, 88], [32, 90], [58, 68], [80, 66], [84, 94], [44, 94], [56, 94]]],
  superman: [[[26, 84], [38, 88], [68, 90], [86, 91], [104, 92], [26, 90], [12, 92]], [[26, 70], [38, 80], [68, 90], [86, 82], [104, 72], [24, 72], [10, 66]]],
  deadbug: [[[20, 88], [32, 90], [60, 90], [64, 68], [84, 68], [32, 72], [32, 54]], [[20, 88], [32, 90], [60, 90], [82, 84], [104, 82], [18, 78], [6, 72]]],
  dip: [[[50, 22], [50, 36], [54, 66], [78, 68], [80, 98], [40, 50], [40, 66]], [[50, 38], [50, 52], [56, 80], [80, 72], [80, 98], [30, 58], [40, 70]]],
  run: [[[66, 16], [62, 30], [56, 60], [76, 72], [72, 94], [76, 44], [86, 34]], [[66, 16], [62, 30], [56, 60], [46, 80], [26, 88], [48, 42], [40, 56]]],
  bike: [[[76, 26], [68, 38], [46, 62], [70, 68], [62, 90], [80, 52], [90, 56]], [[76, 26], [68, 38], [46, 62], [66, 56], [74, 76], [80, 52], [90, 56]]],
  jack: [STAND, [[60, 16], [60, 30], [60, 60], [76, 78], [88, 98], [78, 22], [76, 4]]],
};

function Figure({ points, weighted, pose }) {
  const [head, shoulder, hip, knee, foot, elbow, hand] = points;
  const line = (list) => list.map((p) => p.join(',')).join(' ');
  return (
    <svg viewBox="0 0 120 110" className="h-full w-full" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round">
      <line x1="4" y1="104" x2="116" y2="104" strokeWidth="2" opacity="0.35" />
      {pose === 'press' && <line x1="18" y1="78" x2="72" y2="78" strokeWidth="3" opacity="0.45" />}
      {pose === 'dip' && <path d="M24 70h22M28 70v32M42 70v32" strokeWidth="3" opacity="0.45" />}
      {pose === 'pull' && <line x1="40" y1="10" x2="96" y2="10" strokeWidth="3" opacity="0.45" />}
      {pose === 'bike' && <g strokeWidth="3" opacity="0.45"><circle cx="30" cy="88" r="15" /><circle cx="94" cy="88" r="15" /><path d="M30 88 46 64h40l8 24M46 64l20 24h-36" /></g>}
      <polyline points={line([shoulder, hip, knee, foot])} />
      <polyline points={line([shoulder, elbow, hand])} />
      <circle cx={head[0]} cy={head[1]} r="7" fill="currentColor" stroke="none" />
      {weighted && <circle cx={hand[0]} cy={hand[1]} r="7" className="text-warning-strong" stroke="currentColor" strokeWidth="4" />}
    </svg>
  );
}

export default function ExerciseFigure({ exerciseId, pose, weighted, labels = ['Tư thế đầu','Tư thế cuối'], alt, compact = false }) {
  const { tr } = usePageTranslation();
  const [failed, setFailed] = useState(false);
  const art = artwork[exerciseId];
  if (art && !failed) {
    const frameLabel = frame => tr(({start:'Tư thế đầu',mid:'Bước giữa',end:'Tư thế cuối',hold:'Tư thế giữ'})[frame.label] || frame.label);
    if (compact) return <div aria-hidden="true" className="h-14 w-14 shrink-0 overflow-hidden rounded-md bg-[#192629]"><img src={art.frames.at(-1).src} alt="" loading="lazy" className="h-full w-full object-contain" onError={() => setFailed(true)} /></div>;
    return <div className="space-y-2" aria-label={alt}>
      <div className={`grid gap-2 ${art.frames.length === 3 ? 'grid-cols-3' : art.frames.length === 1 ? 'grid-cols-1' : 'grid-cols-2'}`}>
        {art.frames.map(frame => <figure key={frame.src} className="overflow-hidden rounded-lg border border-rule-2 bg-paper-3">
          <div className="bg-[#192629]"><img src={frame.src} alt={`${alt || exerciseId} · ${frameLabel(frame)}`} loading="lazy" className="mx-auto h-56 w-full object-contain sm:h-72" onError={() => setFailed(true)} /></div>
          <figcaption className="p-2 text-center text-xs font-semibold text-muted">{frameLabel(frame)}</figcaption>
        </figure>)}
      </div>
      <p className="text-xs text-muted">{art.license === 'CC0-1.0'
        ? <><a href={art.source} target="_blank" rel="noreferrer" className="underline">Open Exercise Illustrations</a> · <a href="/training/open-exercise/LICENSE-CC0.txt" target="_blank" rel="noreferrer" className="underline">CC0 1.0</a> · {tr('Ảnh minh họa tạo bằng AI.')}</>
        : tr(art.ai_generated ? 'Minh họa 3D do HealthyRoute tạo bằng AI.' : 'Minh họa vector do HealthyRoute tự vẽ.')} {tr('Đối chiếu mô tả kỹ thuật khi tập.')}</p>
    </div>;
  }
  const [start, end] = POSES[pose] || POSES.stand;
  if (compact) {
    return <div aria-hidden="true" className="h-12 w-12 shrink-0 text-accent-strong"><Figure points={end} weighted={weighted} pose={pose} /></div>;
  }
  return (
    <div role="img" aria-label={alt} className="grid grid-cols-2 gap-2">
      {[start, end].map((points, index) => (
        <figure key={index} className="rounded-md bg-paper-3 p-2 text-center">
          <div className="mx-auto aspect-[12/11] max-w-[11rem] text-accent-strong"><Figure points={points} weighted={weighted} pose={pose} /></div>
          <figcaption className="text-xs font-semibold text-muted">{labels[index]}</figcaption>
        </figure>
      ))}
    </div>
  );
}
