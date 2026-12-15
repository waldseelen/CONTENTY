"use client";

/** A plain GET form that resubmits when a select or checkbox changes, so the selection stays in the URL. Enter submits the topic. */
export function AutoForm({ children }: { children: React.ReactNode }): React.JSX.Element {
  return (
    <form
      method="get"
      action="/new"
      className="stack"
      onChange={(e) => {
        if (e.target instanceof HTMLInputElement && e.target.type === "text") return;
        e.currentTarget.requestSubmit();
      }}
    >
      {children}
      <div>
        <button type="submit" className="btn">Update command</button>
      </div>
    </form>
  );
}
