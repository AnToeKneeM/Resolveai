import { useCallback, useEffect, useState } from "react";

/** Load data when a page opens or `version` changes, with a function to load it again. */
export function useLoad<T>(
  fetcher: () => Promise<T>,
  describeError: (error: unknown) => string,
  version = 0,
) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(() => {
    setError("");
    fetcher().then(setData, (e) => setError(describeError(e)));
  }, [fetcher, describeError]);

  useEffect(reload, [reload, version]);
  return { data, error, reload };
}
