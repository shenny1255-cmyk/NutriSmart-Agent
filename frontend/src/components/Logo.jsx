// HealthyRoute shared logo: vòng lộ trình có mũi tên quanh chấm đích. Màu đổi theo chế độ sáng/tối (biến --logo-* trong index.css).
export function LogoMark({ size = 40, className = '' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 128 128" aria-hidden="true" focusable="false"
      data-brand-logo="true" className={`shrink-0 ${className}`} style={{ width: size, height: size }}>
      <rect width="128" height="128" rx="28" style={{ fill: 'var(--logo-bg)' }} />
      <circle cx="64" cy="64" r="34" fill="none" strokeWidth="8" style={{ stroke: 'var(--logo-ring)' }} />
      <circle cx="64" cy="64" r="16" style={{ fill: 'var(--logo-ring)' }} />
      <path d="M64 30a34 34 0 0 1 34 34" fill="none" strokeWidth="8" strokeLinecap="round" style={{ stroke: 'var(--logo-arc)' }} />
      <path d="M92 46l8 14-15 3z" style={{ fill: 'var(--logo-arc)' }} />
    </svg>
  );
}

export function Logo({ size = 40, subtitle, dark = false, className = '' }) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <LogoMark size={size} />
      <div>
        <p className={`font-display text-xl font-bold leading-tight tracking-tight ${dark ? 'text-white' : 'text-ink'}`}>
          Healthy<span className={dark ? 'text-[#c9f5de]' : 'text-accent-strong'}>Route</span>
        </p>
        {subtitle && <p className={`text-[13px] font-semibold ${dark ? 'text-[#e3f4ec]' : 'text-muted'}`}>{subtitle}</p>}
      </div>
    </div>
  );
}
