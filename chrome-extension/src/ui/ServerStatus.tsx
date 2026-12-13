import { useEffect, useState } from "react";
import { sendToBackground } from "../services/messaging";

type Status = { state: "checking" } | { state: "ok" } | { state: "degraded" } | { state: "down"; message: string };

export function useServerStatus(): [Status, () => void] {
  const [status, setStatus] = useState<Status>({ state: "checking" });
  const check = () => {
    setStatus({ state: "checking" });
    sendToBackground({ type: "health" }).then((r) => {
      if (!r.ok) setStatus({ state: "down", message: r.error.message });
      else setStatus({ state: r.data.status === "ok" ? "ok" : "degraded" });
    });
  };
  useEffect(check, []);
  return [status, check];
}

export function ServerStatus({ status, onRetry }: { status: Status; onRetry: () => void }) {
  const [dot, label] =
    status.state === "ok" ? ["ok", "Server ready"]
    : status.state === "degraded" ? ["warn", "Server starting / degraded"]
    : status.state === "down" ? ["bad", status.message]
    : ["", "Checking server…"];
  return (
    <span className="tc-row tc-note" title={label} role="status">
      <span className={`tc-dot ${dot}`} aria-hidden="true" />
      <span>{label}</span>
      {status.state === "down" && (
        <button type="button" className="tc-btn link" onClick={onRetry}>Retry</button>
      )}
    </span>
  );
}
