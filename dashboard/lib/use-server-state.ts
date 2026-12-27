import { useState } from "react";

/** State that starts from a server value and follows it when a live update brings a new one. */
export function useServerState<T>(value: T) {
  const [seen, setSeen] = useState(value);
  const [state, setState] = useState(value);
  if (seen !== value) {
    setSeen(value);
    setState(value);
  }
  return [state, setState] as const;
}
