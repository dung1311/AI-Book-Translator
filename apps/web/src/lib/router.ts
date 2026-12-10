/** Hash-based routing between the library, settings and review screens. */

import { useEffect, useState } from "react";

export type Route =
  | { name: "library" }
  | { name: "settings" }
  | { name: "review"; bookId: string; blockId: string | null };

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#/, "");
  if (path === "/settings") return { name: "settings" };
  const review = /^\/books\/([0-9a-f]{32})(?:\/([\w.-]+))?$/.exec(path);
  if (review) return { name: "review", bookId: review[1], blockId: review[2] ?? null };
  return { name: "library" };
}

export function routeHash(route: Route): string {
  if (route.name === "settings") return "#/settings";
  if (route.name === "review")
    return `#/books/${route.bookId}${route.blockId ? `/${route.blockId}` : ""}`;
  return "#/";
}

export function navigate(route: Route): void {
  window.location.hash = routeHash(route);
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
