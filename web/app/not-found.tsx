import Link from "next/link";

export default function NotFound(): React.JSX.Element {
  return (
    <div className="page">
      <h1 className="h-page">Not found</h1>
      <p className="subtle">Nothing at this address in the studio. <Link href="/">Back to the studio</Link>.</p>
    </div>
  );
}
