/** Root application component: top bar and the screen of the current route. */

import { Suspense, lazy } from "react";
import { TopBar, ToastProvider } from "../components/ui";
import { LibraryPage } from "../features/library/LibraryPage";
import { NotesPage } from "../features/notes/NotesPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { SystemPage } from "../features/system/SystemPage";
import { useRoute } from "../lib/router";
import { useNotifications } from "./useNotifications";

const ReviewPage = lazy(() =>
  import("../features/review/ReviewPage").then((module) => ({ default: module.ReviewPage })),
);

function Notifications() {
  useNotifications();
  return null;
}

export function App() {
  const route = useRoute();
  return (
    <ToastProvider>
      <Notifications />
      {route.name === "review" ? (
        <Suspense fallback={<div className="loading">Đang tải…</div>}>
          <ReviewPage key={route.bookId} bookId={route.bookId} blockId={route.blockId} />
        </Suspense>
      ) : (
        <>
          <TopBar route={route} />
          {route.name === "settings" ? (
            <SettingsPage />
          ) : route.name === "system" ? (
            <SystemPage />
          ) : route.name === "notes" ? (
            <NotesPage key={route.bookId} bookId={route.bookId} />
          ) : (
            <LibraryPage />
          )}
        </>
      )}
    </ToastProvider>
  );
}
