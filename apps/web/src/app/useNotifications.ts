/** Subscription to job notifications pushed by the notifier consumer. */

import { useEffect } from "react";
import { urls, type Notice } from "../api/client";
import { useToast } from "../components/ui";

/** Show a toast for every job notification received while the app is open. */
export function useNotifications(): void {
  const toast = useToast();
  useEffect(() => {
    const seen = new Set<string>();
    const source = new EventSource(urls.notifications);
    source.addEventListener("notice", (event) => {
      const notice = JSON.parse((event as MessageEvent<string>).data) as Notice;
      if (seen.has(notice.event_id)) return;
      seen.add(notice.event_id);
      toast(notice.text, notice.level !== "success");
    });
    return () => source.close();
  }, [toast]);
}
