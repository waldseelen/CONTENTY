"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** Refreshes the server-rendered page when the studio jobs folder changes. Closes its stream on unmount. */
export function LiveRefresh(): null {
  const router = useRouter();
  useEffect(() => {
    const source = new EventSource("/events");
    const onChange = (): void => router.refresh();
    source.addEventListener("change", onChange);
    return () => {
      source.removeEventListener("change", onChange);
      source.close();
    };
  }, [router]);
  return null;
}
