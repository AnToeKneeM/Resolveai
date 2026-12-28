import { useCallback, useEffect, useState } from "react";

/** Load data when a page opens, with a function to load it again. */
export function useLoad<T>(fetcher: () => Promise<T>, describeError: (error: unknown) => string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(() => {
    setError("");
    fetcher().then(setData, (e) => setError(describeError(e)));
  }, [fetcher, describeError]);

  useEffect(reload, [reload]);
  return { data, error, reload };
}
