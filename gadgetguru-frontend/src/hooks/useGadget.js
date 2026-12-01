import { useEffect, useRef, useState } from "react";
import { getGadgetById } from "../services/api";

export function useGadget(id, session) {
  const [resource, setResource] = useState({
    id: null,
    session: 0,
    retryKey: 0,
    data: null,
    error: "",
    loading: false,
  });
  const [retryKey, setRetryKey] = useState(0);
  const requestSequence = useRef(0);
  useEffect(() => {
    const requestId = ++requestSequence.current;
    let cancelled = false;

    if (!id) {
      return () => {
        cancelled = true;
      };
    }

    getGadgetById(id)
      .then((data) => {
        if (cancelled || requestId !== requestSequence.current) return;
        setResource({ id, session, retryKey, data, error: "", loading: false });
      })
      .catch((err) => {
        if (cancelled || requestId !== requestSequence.current) return;
        setResource({
          id,
          session,
          retryKey,
          data: null,
          error: err?.message || "Could not load detailed phone information.",
          loading: false,
        });
      });

    return () => {
      cancelled = true;
    };
  }, [id, retryKey, session]);

  const currentResource =
    resource.id === id && resource.session === session && resource.retryKey === retryKey
    ? resource
    : { data: null, error: "", loading: Boolean(id) };

  return {
    ...currentResource,
    retry: () => setRetryKey((current) => current + 1),
  };
}
