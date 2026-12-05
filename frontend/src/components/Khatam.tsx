/** Étoile à 8 branches du zellige (khatam) : logo et motif signature de l'application. */
export function Khatam({ size = 24, className = "", center = "var(--color-saffron)" }: {
  size?: number; className?: string; center?: string;
}) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden="true">
      <rect x="5" y="5" width="14" height="14" rx="1.5" fill="currentColor" />
      <rect x="5" y="5" width="14" height="14" rx="1.5" fill="currentColor" transform="rotate(45 12 12)" />
      <circle cx="12" cy="12" r="3.2" fill={center} />
    </svg>
  );
}

/** Pavage de zellige : étoiles à 8 branches et croix, en traits fins. */
export function ZelligePattern({ className = "", stroke = "currentColor", id = "zellige" }: {
  className?: string; stroke?: string; id?: string;
}) {
  return (
    <svg className={className} aria-hidden="true" width="100%" height="100%">
      <defs>
        <pattern id={id} width="56" height="56" patternUnits="userSpaceOnUse">
          <g fill="none" stroke={stroke} strokeWidth="1.1">
            {/* étoile centrale */}
            <rect x="16" y="16" width="24" height="24" />
            <rect x="16" y="16" width="24" height="24" transform="rotate(45 28 28)" />
            {/* quarts d'étoiles aux coins, qui se raccordent aux tuiles voisines */}
            {[[0, 0], [56, 0], [0, 56], [56, 56]].map(([x, y]) => (
              <g key={`${x}-${y}`}>
                <rect x={x - 12} y={y - 12} width="24" height="24" />
                <rect x={x - 12} y={y - 12} width="24" height="24" transform={`rotate(45 ${x} ${y})`} />
              </g>
            ))}
            <circle cx="28" cy="28" r="4" />
          </g>
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill={`url(#${id})`} />
    </svg>
  );
}
