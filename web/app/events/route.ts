// Server-sent events: one debounced fs.watch over the studio jobs folder. No polling loop.
import fs from "node:fs";
import { jobsDir } from "@/lib/studio";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const DEBOUNCE_MS = 400;
const HEARTBEAT_MS = 25_000;

export function GET(request: Request): Response {
  const encoder = new TextEncoder();
  let cleanup: () => void = () => undefined;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      let closed = false;
      let timer: ReturnType<typeof setTimeout> | null = null;
      const send = (chunk: string): void => {
        if (!closed) controller.enqueue(encoder.encode(chunk));
      };
      let watcher: fs.FSWatcher | null = null;
      try {
        watcher = fs.watch(jobsDir(), { recursive: true }, () => {
          if (timer) clearTimeout(timer);
          timer = setTimeout(() => send("event: change\ndata: {}\n\n"), DEBOUNCE_MS);
        });
        watcher.on("error", () => undefined);
      } catch {
        send("event: unavailable\ndata: {}\n\n");
      }
      const heartbeat = setInterval(() => send(": keep-alive\n\n"), HEARTBEAT_MS);
      send("retry: 3000\n\n");
      cleanup = () => {
        if (closed) return;
        closed = true;
        if (timer) clearTimeout(timer);
        clearInterval(heartbeat);
        watcher?.close();
        try {
          controller.close();
        } catch {
          // already closed by the client
        }
      };
      request.signal.addEventListener("abort", cleanup, { once: true });
    },
    cancel() {
      cleanup();
    },
  });
  return new Response(stream, {
    headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-store, no-transform", Connection: "keep-alive" },
  });
}
