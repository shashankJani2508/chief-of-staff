/** Brand: a brick monogram tile (serif "C") and the serif wordmark. Small on purpose. */
export function Monogram({ size = 28 }: { size?: number }) {
  return (
    <span
      aria-hidden
      className="inline-flex shrink-0 items-center justify-center rounded-[8px] bg-accent text-accent-contrast"
      style={{ width: size, height: size }}
    >
      <span className="font-display font-medium italic leading-none" style={{ fontSize: size * 0.7, transform: "translate(-0.5px, 0.5px)" }}>
        C
      </span>
    </span>
  );
}

export function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`font-display text-[17px] leading-none tracking-[-0.01em] ${className}`}>
      Chief <span className="italic text-muted">of</span> Staff
    </span>
  );
}

export function Brand({ size = 28 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <Monogram size={size} />
      <Wordmark />
    </span>
  );
}
