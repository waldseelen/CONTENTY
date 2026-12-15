export type Tone = "neutral" | "accent" | "success" | "warning" | "danger";

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: React.ReactNode; title?: string }): React.JSX.Element {
  return (
    <span className={`badge badge-${tone}`} title={title}>
      {children}
    </span>
  );
}
