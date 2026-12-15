import { jobFileUrl } from "@/lib/paths";

export function VideoPlayer({ jobId, rel, label }: { jobId: string; rel: string; label: string }): React.JSX.Element {
  return <video className="player" controls preload="metadata" src={jobFileUrl(jobId, rel)} aria-label={label} />;
}

export function ImagePreview({ jobId, rel, alt }: { jobId: string; rel: string; alt: string }): React.JSX.Element {
  return <img className="preview" src={jobFileUrl(jobId, rel)} alt={alt} loading="lazy" />;
}

