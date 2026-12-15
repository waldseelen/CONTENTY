import { Badge } from "../Badge";
import { Markdown } from "../Markdown";
import type { StrategyView } from "@/lib/strategy";

function Field({ label, value }: { label: string; value: string | null }): React.JSX.Element | null {
  if (!value) return null;
  return (
    <div className="field">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

export function Strategy({ view }: { view: StrategyView }): React.JSX.Element {
  const { card, scores, outline } = view;
  return (
    <div className="stack">
      <section className="section">
        <h2 className="h-section">Strategy</h2>
        {card.status === "ok" ? (
          <dl className="fields">
            <Field label="Viewer" value={card.data.viewer} />
            <Field label="Problem" value={card.data.problem} />
            <Field label="Why now" value={card.data.whyNow} />
            <Field label="Promise" value={card.data.promise} />
            <Field label="Hook" value={card.data.hook} />
            <div className="field">
              <dt>Titles</dt>
              <dd>
                <ul className="plain">
                  {card.data.titleCandidates.map((t) => (
                    <li key={t} className={t === card.data.title ? "chosen" : undefined}>
                      {t === card.data.title ? <Badge tone="accent">chosen</Badge> : null} {t}
                    </li>
                  ))}
                  {card.data.title && !card.data.titleCandidates.includes(card.data.title) ? <li className="chosen"><Badge tone="warning">not in candidates</Badge> {card.data.title}</li> : null}
                </ul>
              </dd>
            </div>
            <Field label="Thumbnail text" value={card.data.thumbnailText} />
            <Field label="Thumbnail concept" value={card.data.thumbnailConcept} />
            <Field label="Description opening" value={card.data.descriptionOpening} />
            <Field label="Payoff" value={card.data.payoff} />
          </dl>
        ) : (
          <p className="subtle">{card.status === "missing" ? "00-source/strategy.json has not been written." : `strategy.json is not readable: ${card.reason}`}</p>
        )}
      </section>
      <section className="section">
        <h2 className="h-section">Scores</h2>
        {scores ? (
          <dl className="fields fields-inline">
            <Field label="Title score" value={scores.titleScore === null ? null : String(scores.titleScore)} />
            <Field label="Hook verdict" value={scores.hookVerdict === null ? null : String(scores.hookVerdict)} />
            <Field label="Band" value={scores.hookBand} />
            <Field label="Weakest property" value={scores.hookWeakest} />
          </dl>
        ) : (
          <p className="subtle">No strategy report yet.</p>
        )}
      </section>
      <section className="section">
        <h2 className="h-section">Outline</h2>
        {outline.status === "ok" ? <Markdown source={outline.data} /> : <p className="subtle">00-source/outline.md is not there yet.</p>}
      </section>
    </div>
  );
}
