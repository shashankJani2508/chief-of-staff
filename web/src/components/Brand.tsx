/** Brand: a glowing gradient monogram tile and the display wordmark. */
export function Monogram({ size = 28 }: { size?: number }) {
  return (
    <span
      aria-hidden
      className="bg-grad relative inline-flex shrink-0 items-center justify-center overflow-hidden text-white"
      style={{
        width: size,
        height: size,
        borderRadius: size * 0.32,
        boxShadow: "inset 0 1px 0 rgb(255 255 255 / 0.45), 0 8px 22px -8px var(--glow), 0 4px 14px -6px var(--glow-2)",
      }}
    >
      <span
        aria-hidden
        className="absolute inset-0"
        style={{ background: "radial-gradient(120% 100% at 20% 0%, rgb(255 255 255 / 0.4), transparent 50%)" }}
      />
      <span className="font-display relative leading-none" style={{ fontSize: size * 0.62, fontWeight: 800, transform: "translateY(-0.5px)" }}>
        C
      </span>
    </span>
  );
}

export function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`font-display text-[17px] leading-none tracking-[-0.03em] ${className}`}>
      Chief <span className="font-quote text-muted">of</span> Staff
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
