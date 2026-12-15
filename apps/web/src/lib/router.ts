/** Hash-based routing between the library, settings, system and review screens. */

import { useEffect, useState } from "react";

export type Route =
  | { name: "library" }
  | { name: "settings" }
  | { name: "system" }
  | { name: "review"; bookId: string; blockId: string | null }
  | { name: "notes"; bookId: string };

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#/, "");
  if (path === "/settings") return { name: "settings" };
  if (path === "/system") return { name: "system" };
  const notes = /^\/books\/([0-9a-f]{32})\/notes$/.exec(path);
  if (notes) return { name: "notes", bookId: notes[1] };
  const review = /^\/books\/([0-9a-f]{32})(?:\/([\w.-]+))?$/.exec(path);
  if (review) return { name: "review", bookId: review[1], blockId: review[2] ?? null };
  return { name: "library" };
}

export function routeHash(route: Route): string {
  if (route.name === "settings") return "#/settings";
  if (route.name === "system") return "#/system";
  if (route.name === "notes") return `#/books/${route.bookId}/notes`;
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
