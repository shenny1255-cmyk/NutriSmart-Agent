import { useReviewedHealthCopy } from '../lib/reviewedHealthCopy.js';

export default function ReviewedHealthProfile({ profile, current = false }) {
  const t = useReviewedHealthCopy();
  if (!profile) return <p className="text-sm text-muted">{t('empty')}</p>;
  const rows = [
    ['conditions', (profile.conditions || []).join(', ') || t('UNKNOWN')],
    ['allergens', profile.allergy_status === 'CONFIRMED' ? (profile.allergens || []).join(', ') : t(profile.allergy_status || 'UNKNOWN')],
    ['medications', profile.medication_notes], ['metrics', profile.clinical_metrics],
    ['nutrition', profile.nutrition_notes], ['exercise', profile.exercise_notes], ['followup', profile.followup_notes],
  ];
  return <article className="space-y-4 rounded-xl border border-rule-2 bg-paper-2 p-5 text-sm">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h3 className="font-semibold text-ink">{t('title')}</h3><p className="mt-1 text-xs text-muted">{t('version')} {profile.version}{profile.reviewer_name && ` · ${profile.reviewer_name}`}{profile.published_at && ` · ${new Date(profile.published_at).toLocaleString()}`}</p></div>
      <span className="rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-strong">{t(current ? 'current' : 'approved')}</span>
    </div>
    <dl className="grid gap-x-5 gap-y-3 sm:grid-cols-[11rem_minmax(0,1fr)]">{rows.filter(([,value]) => value).map(([key,value]) => <div key={key} className="contents"><dt className="text-muted">{t(key)}</dt><dd className="whitespace-pre-wrap break-words text-ink">{value}</dd></div>)}</dl>
    {profile.review_after && <p className="text-xs text-muted">{t('reviewAfter')}: {profile.review_after}</p>}
    <details className="border-t border-rule-2 pt-3"><summary className="cursor-pointer font-semibold text-accent-strong">{t('sourceFiles')} ({profile.document_ids?.length || 0})</summary><p className="mt-2 text-xs text-ink-2">{profile.source_label} {profile.record_date && `· ${profile.record_date}`}</p></details>
  </article>;
}
