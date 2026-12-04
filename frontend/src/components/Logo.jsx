// HealthyRoute shared logo — supplied brand artwork.
export function LogoMark({ size = 40, className = '' }) {
  return (
    <img src={`${import.meta.env.BASE_URL}healthyroute-logo.png`} width={size} height={size}
      alt="" aria-hidden="true" draggable={false}
      className={`shrink-0 rounded-xl object-contain ${className}`}
      style={{ width: size, height: size }} />
  );
}

export function Logo({ size = 40, subtitle, dark = false, className = '' }) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <LogoMark size={size} />
      <div>
        <p className={`font-display text-lg font-bold leading-tight tracking-tight ${dark ? 'text-white' : 'text-ink'}`}>
          Healthy<span className="text-accent-strong">Route</span>
        </p>
        {subtitle && <p className={`text-xs ${dark ? 'text-[#a0b8ad]' : 'text-muted'}`}>{subtitle}</p>}
      </div>
    </div>
  );
}
