import { useEffect } from "react";

export function useDocumentTitle(title: string) {
  useEffect(() => {
    document.title = title ? `${title} · Employee 360°` : "Employee 360°";
  }, [title]);
}
