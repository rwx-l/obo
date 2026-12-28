import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronUp, Gauge, RefreshCw } from "lucide-react";
import { call, type CodexUsage, type LimitWindow } from "./api";
import { Dialog } from "./common";

const day = 86400;
const clock = () => Math.floor(Date.now() / 1000);
const date = (stamp: number) =>
  new Date(stamp * 1000).toISOString().slice(0, 10);
const local = (stamp: number) =>
  new Date(stamp * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const format = (n?: number | null) => n?.toLocaleString() ?? "—";
const compact = new Intl.NumberFormat(undefined, {
  notation: "compact",
  maximumFractionDigits: 1,
});

function countdown(seconds: number) {
  const mins = Math.ceil(seconds / 60);
  if (mins >= 1440)
    return (
      Math.floor(mins / 1440) + "d " + Math.floor((mins % 1440) / 60) + "h"
    );
  if (mins >= 60) return Math.floor(mins / 60) + "h " + (mins % 60) + "m";
  return mins + "m";
}

function windowName({ minutes, bucket }: LimitWindow) {
  const name =
    minutes === 10080
      ? "Weekly"
      : minutes === 60
        ? "Hourly"
        : !minutes
          ? "Allowance"
          : minutes % 60 === 0
            ? minutes / 60 + "h"
            : minutes + "m";
  return bucket === "codex" ? name : bucket + " · " + name;
}

function pace(w: LimitWindow, checked: number) {
  if (!w.minutes || !w.reset) return "No pace estimate";
  if (!w.remaining) return "Limit reached";
  const elapsed = w.minutes * 60 - (w.reset - checked);
  if (elapsed < 60 || w.remaining === 100)
    return "Waiting for usage to estimate pace";
  const rate = (100 - w.remaining) / elapsed;
  const unit = w.minutes >= 1440 ? day : 3600;
  const end = checked + w.remaining / rate;
  return `Average ${(rate * unit).toFixed(1)}% per ${unit === day ? "day" : "hour"} · ${end < w.reset ? "May run out " + local(end) : "On track to reset before running out"}`;
}

function Activity({ usage, now }: { usage: CodexUsage; now: number }) {
  const [weekly, setWeekly] = useState(false);
  const days = usage.account?.days ?? {};
  const size = weekly ? 7 : 1;
  const buckets = Array.from({ length: weekly ? 4 : 7 }, (_, i) => {
    const end = now - ((weekly ? 3 : 6) - i) * size * day;
    const from = date(end - (size - 1) * day);
    const dates = Array.from({ length: size }, (_, j) => date(end - j * day));
    const values = dates.map((d) => days[d]).filter((n) => n !== undefined);
    return {
      label: from.slice(5) + (weekly ? " – " + date(end).slice(5) : ""),
      count: values.length,
      total: values.reduce((a, b) => a + b, 0),
    };
  });
  const max = Math.max(1, ...buckets.map((b) => b.total));
  const recent = Array.from({ length: 7 }, (_, i) => date(now - i * day));
  const total = recent.reduce((s, d) => s + (days[d] ?? 0), 0);
  const reported = recent.filter((d) => days[d] !== undefined).length;
  const rows = recent.map((d) => usage.project[d]).filter(Boolean);
  const tokens = rows.reduce((s, row) => s + row.tokens, 0);
  const counted = rows.reduce((s, row) => s + row.metered, 0);
  const requests = rows.reduce((s, row) => s + row.requests, 0);
  const comparable =
    reported === 7 &&
    total > 0 &&
    counted > 0 &&
    requests === counted &&
    tokens <= total;
  return (
    <section>
      <div className="row">
        <strong>Account tokens</strong>
        <div
          className="segment"
          role="group"
          aria-label="Token activity interval"
        >
          <button aria-pressed={!weekly} onClick={() => setWeekly(false)}>
            Daily
          </button>
          <button aria-pressed={weekly} onClick={() => setWeekly(true)}>
            Weekly
          </button>
        </div>
      </div>
      <div className="usageChart">
        {buckets.map((b) => (
          <div
            key={b.label}
            title={`${b.label} · ${format(b.total)} tokens · ${b.count} of ${size} days reported`}
          >
            <strong>
              {b.count
                ? compact.format(b.total) + (b.count < size ? "*" : "")
                : "—"}
            </strong>
            <div>
              <div style={{ height: (b.total * 100) / max + "%" }} />
            </div>
            <small>{b.label}</small>
          </div>
        ))}
      </div>
      <div className="row">
        <span>Last 7 days · {reported}/7 reported</span>
        <strong>{reported ? format(total) : "—"}</strong>
      </div>
      <div className="row">
        <span>
          Obo · active project · {counted}/{requests} replies metered
        </span>
        <strong>
          {counted ? format(tokens) : "—"}
          {comparable &&
            " · ≈" +
              ((100 * tokens) / total).toLocaleString(undefined, {
                maximumSignificantDigits: 2,
              }) +
              "%"}
        </strong>
      </div>
      <small>
        UTC dates including today.{" "}
        {weekly && "Each bar spans 7 days. * Partial week. "}Obo counts recorded
        Codex replies from this project, excluding terminal sessions. Share
        assumes the same account and comparable token counts.
      </small>
    </section>
  );
}

function Reserve({
  value,
  project,
  saved,
}: {
  value: number;
  project: string;
  saved: (n: number) => void;
}) {
  const [draft, edit] = useState(String(value));
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      saved(await call("set_codex_reserve", project, Number(draft)));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section>
      <div className="row">
        <strong>
          Quota protection · {value ? value + "% reserve" : "Off"}
        </strong>
        <div className="actions">
          <input
            type="number"
            min="0"
            max="99"
            step="1"
            aria-label="Codex reserve percent"
            value={draft}
            onChange={(e) => edit(e.target.value)}
          />
          %
          <button
            disabled={
              busy ||
              !draft ||
              !Number.isInteger(Number(draft)) ||
              Number(draft) < 0 ||
              Number(draft) > 99 ||
              Number(draft) === value
            }
            onClick={save}
          >
            Save reserve
          </button>
        </div>
      </div>
      <small>
        Pause this project’s automatic discovery when a Codex window reaches the
        reserve or limits cannot be checked. Use 0 to turn off. Resume in
        Discoveries. Manual requests stay available.
      </small>
    </section>
  );
}

export function useSubscription(project: string | undefined, enabled: boolean) {
  const [open, show] = useState(false);
  const [now, tick] = useState(clock);
  const [usage, set] = useState<CodexUsage>();
  const [loading, load] = useState(false);
  const [error, fail] = useState("");
  const pending = useRef<symbol | undefined>(undefined);
  const refresh = useCallback(async () => {
    if (!project || pending.current) return;
    const token = Symbol();
    pending.current = token;
    load(true);
    fail("");
    try {
      const result = await call("codex_usage", project);
      if (pending.current === token) {
        set(result);
        tick(clock());
      }
    } catch (e) {
      if (pending.current === token) {
        set(undefined);
        fail((e as Error).message);
      }
    } finally {
      if (pending.current === token) {
        load(false);
        pending.current = undefined;
      }
    }
  }, [project]);
  useEffect(() => {
    set(undefined);
    show(false);
    load(false);
    fail("");
    if (enabled) void refresh();
    return () => {
      pending.current = undefined;
    };
  }, [refresh, enabled]);
  const account = usage?.account;
  useEffect(() => {
    if (!enabled && !open) return;
    const timer = window.setInterval(() => {
      const t = clock();
      tick(t);
      if (
        !document.hidden &&
        (!account ||
          t - account.checked >= 300 ||
          account.windows.some((w) => w.reset && w.reset <= t))
      )
        void refresh();
    }, 60000);
    return () => window.clearInterval(timer);
  }, [enabled, open, refresh, account]);
  useEffect(() => {
    if (!open) return;
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") show(false);
    }
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [open]);
  const windows =
    account?.windows.filter((w) => !w.reset || w.reset > now) ?? [];
  const primary = windows
    .filter((w) => w.bucket === "codex")
    .sort((a, b) => a.remaining - b.remaining)[0];
  if (!project) return {};
  const button = (
    <button
      className="link subscriptionButton"
      aria-expanded={open}
      aria-label="Codex usage"
      onClick={() => {
        show(true);
        tick(clock());
        if (!account || clock() - account.checked >= 60) void refresh();
      }}
    >
      <Gauge />
      {primary && enabled ? (
        <>
          {windowName(primary)} · {format(primary.remaining)}% left
          {primary.reset && " · resets in " + countdown(primary.reset - now)}
        </>
      ) : enabled ? (
        "Codex subscription"
      ) : (
        "Codex usage"
      )}
      <ChevronUp />
    </button>
  );
  const panel = open && (
    <Dialog
      title="Codex usage"
      className="subscriptionPanel"
      close={() => show(false)}
    >
      <div className="pad scroll">
        <div className="row">
          <strong>
            {account?.plan ?? "ChatGPT"}
            {account && " · Checked " + local(account.checked)}
          </strong>
          <button disabled={loading} onClick={refresh}>
            <RefreshCw />
            {loading ? "Checking…" : "Refresh usage"}
          </button>
        </div>
        {(error || (usage && !account)) && (
          <p className="notice" role="status">
            {error ||
              "Codex usage unavailable. Check your ChatGPT sign-in, CLI version and connection."}
          </p>
        )}
        {account && (
          <>
            {windows.map((w, i) => (
              <section key={i}>
                <div className="row">
                  <strong>
                    {windowName(w)} · {format(w.remaining)}% left
                  </strong>
                  <span>
                    {w.reset
                      ? "Resets " +
                        local(w.reset) +
                        " · " +
                        countdown(w.reset - now)
                      : "Reset unavailable"}
                  </span>
                </div>
                <progress
                  aria-label={windowName(w) + " remaining"}
                  max={100}
                  value={w.remaining}
                />
                <small>{pace(w, account.checked)}</small>
              </section>
            ))}
            {!windows.length && <p>No current allowance window reported.</p>}
            <dl>
              <div>
                <dt>Credit balance</dt>
                <dd>{account.credits ?? "—"}</dd>
              </div>
              <div>
                <dt>Available resets</dt>
                <dd>{format(account.resets)}</dd>
              </div>
              <div>
                <dt>Lifetime tokens</dt>
                <dd>{format(account.lifetime)}</dd>
              </div>
              <div>
                <dt>Peak daily tokens</dt>
                <dd>{format(account.peak)}</dd>
              </div>
            </dl>
          </>
        )}
        {usage && <Activity usage={usage} now={now} />}
        {enabled && usage && (
          <Reserve
            value={usage.reserve}
            project={project}
            saved={(reserve) => set({ ...usage, reserve })}
          />
        )}
      </div>
    </Dialog>
  );
  return { button, panel };
}
