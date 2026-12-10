/** Root application component: top bar and the screen of the current route. */

import { Suspense, lazy } from "react";
import { TopBar, ToastProvider } from "../components/ui";
import { LibraryPage } from "../features/library/LibraryPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { useRoute } from "../lib/router";

const ReviewPage = lazy(() =>
  import("../features/review/ReviewPage").then((module) => ({ default: module.ReviewPage })),
);

export function App() {
  const route = useRoute();
  return (
    <ToastProvider>
      {route.name === "review" ? (
        <Suspense fallback={<div className="loading">Đang tải…</div>}>
          <ReviewPage key={route.bookId} bookId={route.bookId} blockId={route.blockId} />
        </Suspense>
      ) : (
        <>
          <TopBar route={route} />
          {route.name === "settings" ? <SettingsPage /> : <LibraryPage />}
        </>
      )}
    </ToastProvider>
  );
}
