import { useCallback, useEffect, useRef, useState } from "react";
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
  return { snapshot, error, checking, check };
}
