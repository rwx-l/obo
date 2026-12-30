import { useMemo, useCallback, useEffect, useRef, useState } from "react";
import { call, type Info } from "./api";

function readQueue(project: string, source: string) {
  return call("verification_queue", project, source);
}
export type Queue = Awaited<ReturnType<typeof readQueue>>;

// Keep checks independent of the active tab and of the opt-in model schedule.
export function useVerification(info: Info) {
  const { project, source } = info.config;
  const ready = !!info.report && !info.needs_setup;
  const [snapshot, save] = useState<Queue>();
  const [checking, setChecking] = useState(false);
  const [error, warn] = useState("");
  const sequence = useRef(0);
  const pending = useRef(false);
  const check = useCallback(async () => {
    if (!ready || !project || !source) return;
    const request = ++sequence.current;
    pending.current = true;
    setChecking(true);
    try {
      const queue = await readQueue(project, source);
      if (request === sequence.current) {
        save(queue);
        warn("");
      }
      return queue;
    } catch (e) {
      if (request === sequence.current)
        warn(
          e instanceof Error
            ? e.message
            : "Could not check the verification queue.",
        );
    } finally {
      if (request === sequence.current) {
        pending.current = false;
        setChecking(false);
      }
    }
  }, [project, source, ready]);

  useEffect(() => {
    save(undefined);
    warn("");
    if (!ready) return;
    const timer = window.setInterval(() => {
      if (!pending.current && !document.querySelector('[role="dialog"]'))
        void check();
    }, 60000);
    return () => {
      sequence.current++;
      pending.current = false;
      window.clearInterval(timer);
    };
  }, [check, ready]);
  const work = useMemo(() => {
    const cards = snapshot?.cards ?? [];
    const ready = cards.filter(
      (c) => c.bucket === "inbox" || c.bucket === "verify",
    );
    const linked = new Set(ready.map((c) => c.id));
    const decisions = (snapshot?.entries ?? []).filter(
      (e) =>
        ["accepted", "proposed"].includes(e.status) &&
        (!e.pattern || !linked.has(e.pattern)),
    );
    const follow = cards.filter((c) => c.bucket === "followup");
    const resolved = cards.filter((c) => c.bucket === "resolved");
    const checks = snapshot?.reviews ?? [];
    const pending = follow.length + checks.length;
    const attention = ready.length + decisions.length;
    return { ready, decisions, follow, resolved, checks, pending, attention };
  }, [snapshot]);
  return { snapshot, error, checking, check, work };
}
