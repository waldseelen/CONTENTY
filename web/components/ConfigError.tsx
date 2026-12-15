export function ConfigError({ reason }: { reason: string }): React.JSX.Element {
  return (
    <div className="page">
      <h1 className="h-page">Factory templates unreadable</h1>
      <p className="subtle">The viewer labels stages and targets from templates/factory. {reason}.</p>
    </div>
  );
}
