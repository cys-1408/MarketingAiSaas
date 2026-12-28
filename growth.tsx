import { useState, useEffect, useRef } from "react";
import { Button as B, useApp } from "./ui";
import "./growth.css";

const pages = [
  "Growth Overview",
  "Payment Intelligence",
  "Customer Intelligence",
  "Campaign Intelligence",
  "AI Growth Copilot",
  "Action Center",
  "Growth Experiments",
  "Merchant Settings",
];
const label = (v: string) =>
  v.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
const stamp = (time) => (time ? new Date(time * 1000).toLocaleString() : "—");
const pairs = (o) =>
  Object.entries(o).map(([name, value]) => ({ name, value }));
function Table({ data }) {
  const [limit, more] = useState(30);
  if (!data?.length) return <p>No matching records.</p>;
  const keys = Array.from(new Set<string>(data.flatMap((x) => Object.keys(x))));
  return (
    <div className="growtable">
      <table>
        <thead>
          <tr>
            {keys.map((k) => (
              <th key={k}>{label(k)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.slice(0, limit).map((r, i) => (
            <tr key={i}>
              {keys.map((k) => (
                <td key={k}>
                  {r[k] == null ? (
                    "—"
                  ) : typeof r[k] === "object" ? (
                    <details>
                      <summary>View</summary>
                      <pre>{JSON.stringify(r[k], null, 2)}</pre>
                    </details>
                  ) : [
                      "at",
                      "captured_at",
                      "executed",
                      "completed",
                      "reviewed",
                      "created",
                      "expiry",
                      "schedule_at",
                    ].includes(k) ? (
                    stamp(r[k])
                  ) : (
                    String(r[k])
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {data.length > limit && <B onClick={() => more(limit + 50)}>Show more</B>}
    </div>
  );
}
function Block({ title, children }) {
  return (
    <section>
      <h3>{title}</h3>
      {children}
    </section>
  );
}
function fields(e) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as any;
}
function input(k, value: any = "", optional = false) {
  const date = ["expiry", "schedule_at", "due"].includes(k);
  const area = k === "content" || k === "question";
  const attrs = { name: k, required: !optional, defaultValue: value };
  return (
    <label key={k}>
      {label(k)}
      {["amount", "max_amount", "high_value"].includes(k)
        ? " (subunits)"
        : date
          ? " (local time)"
          : ""}
      {area ? (
        <textarea {...attrs} rows={5} />
      ) : (
        <input
          {...attrs}
          type={
            date
              ? "datetime-local"
              : ["secret", "webhook"].includes(k)
                ? "password"
                : typeof value === "number" ||
                    ["amount", "exposure", "days"].includes(k)
                  ? "number"
                  : "text"
          }
        />
      )}
    </label>
  );
}
function pick(name, values, initial = "") {
  return (
    <label key={name}>
      {label(name)}
      <select required name={name} defaultValue={initial}>
        <option value="" disabled>
          Select
        </option>
        {values.map((v) => (
          <option key={v} value={v}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Growth() {
  const { call, ws, w, go, detail } = useApp();
  const [message, saved] = useState("");
  const [d, set] = useState<any>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [days, range] = useState(7),
    [model, mode] = useState("direct"),
    [currency, unit] = useState("INR");
  const [kind, type] = useState("link"),
    [rec, choose] = useState(""),
    [follow, reply] = useState(""),
    [nonce, renew] = useState(() => crypto.randomUUID().replaceAll("-", ""));
  const seq = useRef(0);
  const page = Math.max(0, pages.indexOf(detail)),
    admin = ["Owner", "Administrator"].includes(ws.role);
  async function load() {
    const id = ++seq.current;
    try {
      const data = await call(
        "growth?days=" + days + "&model=" + model + "&currency=" + currency,
      );
      if (id === seq.current) {
        set(data);
        fail("");
      }
    } catch (e) {
      if (id === seq.current) fail(e.message);
    }
  }
  useEffect(() => {
    saved("");
    set(undefined);
    load();
    return () => {
      seq.current++;
    };
  }, [days, model, currency, w]);
  async function run(path, data, done?) {
    saved("");
    wait(true);
    fail("");
    try {
      const r = await call("growth/" + path, data);
      done?.(r);
      await load();
      if (r.error) fail(r.error);
      else
        saved(
          path === "propose"
            ? "Submitted for review. Check the approval queue below."
            : path === "sync"
              ? "Synchronization complete."
              : path === "policy"
                ? "Policy saved."
                : "Request completed.",
        );
    } catch (e) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  const c = d?.current,
    a = d?.connection,
    conf = d?.policy;
  const options = {
    medium: ["sms", "email"],
    platform: ["Google Ads", "Meta Ads"],
    audience: conf?.audiences,
    property: conf?.properties,
    list_id: conf?.lists,
    draft_id: d?.actions
      .filter((x) => x.kind === "draft" && x.status === "completed")
      .map((x) => x.id),
  };
  const selected = d?.recommendations.find((r) => r.id === rec);
  const view = (i) => go(20, pages[i]);
  return (
    <div className="growth">
      <div className="growtabs">
        {pages.slice(0, admin ? 8 : 4).map((x, i) => (
          <B
            key={x}
            variant={page === i ? "default" : "outline"}
            onClick={() => view(i)}
          >
            {x}
          </B>
        ))}
      </div>
      <div className="growtabs">
        <select
          aria-label="Reporting period"
          value={days}
          onChange={(e) => range(+e.target.value)}
        >
          {[7, 30, 90, 365].map((n) => (
            <option key={n} value={n}>
              {n} days · UTC
            </option>
          ))}
        </select>
        <select
          aria-label="Attribution"
          value={model}
          onChange={(e) => mode(e.target.value)}
        >
          {["direct", "first_touch", "last_touch", "utm_campaign"].map((m) => (
            <option value={m} key={m}>
              {m === "direct"
                ? "Order / link references"
                : label(m) + " · modelled"}
            </option>
          ))}
        </select>
        <form onSubmit={(e) => unit(String(fields(e).currency).toUpperCase())}>
          <input
            aria-label="Currency"
            name="currency"
            pattern="[A-Za-z]{3}"
            required
            maxLength={3}
            defaultValue={currency}
          />
          <B>Set currency</B>
        </form>
        <B disabled={busy} onClick={load}>
          Refresh
        </B>
      </div>
      {message && <p role="status">{message}</p>}
      {busy && <p role="status">Processing request…</p>}
      {error && <strong role="alert">{error}</strong>}
      {!d && !error && <p>Loading ledger…</p>}
      {d && (
        <>
          <p>
            Payments in {currency} subunits · Refunds by creation date,
            processed only · Success by attempt date · Today is partial
          </p>
          {!a?.status && admin && (
            <B onClick={() => view(7)}>Connect Razorpay test account</B>
          )}
          {page < 2 && (
            <div className="growmetrics">
              {Object.entries(c.total).map(([k, v]) => (
                <section key={k}>
                  {label(k)}
                  <strong>
                    {v == null
                      ? "—"
                      : Number(v).toLocaleString() +
                        (k === "success_pct" ? "%" : "")}
                  </strong>
                  <small>Previous {d.previous.total[k] ?? "—"}</small>
                </section>
              ))}
            </div>
          )}
          {page === 0 && (
            <>
              <Block title="Payment trends">
                <Table data={c.trends} />
              </Block>
              <Block title="Product and basket revenue">
                <Table data={pairs(c.products)} />
              </Block>
              <Block title="Opportunities to investigate">
                <Table
                  data={c.campaigns.filter(
                    (x) => x.failed || (x.spend && !x.captures),
                  )}
                />
                <p>
                  Failed attempts or spend without linked captures. Check
                  tracking before changing budgets.
                </p>
              </Block>
            </>
          )}
          {page === 1 && (
            <>
              <Block title="Failure category and payment method">
                <Table data={pairs(c.failures)} />
              </Block>
              <Block title="Payment attempts">
                <Table data={d.transactions} />
              </Block>
              <Block title="Refund history">
                <Table data={d.refunds} />
              </Block>
            </>
          )}
          {page === 2 && (
            <>
              <Block title="Lifetime segments · membership can overlap">
                <Table data={pairs(d.segments)} />
              </Block>
              <Block title="Purchase history · consented references only">
                <Table
                  data={d.customers.map(
                    ({ history, refunds, segments, ...r }) => ({
                      ...r,
                      segments: segments.join(", "),
                      history,
                      refunds,
                    }),
                  )}
                />
              </Block>
              <Block title="Campaign captures by current segment">
                <Table data={d.responses} />
              </Block>
              <Block title="Engaged customers without a linked purchase">
                <Table data={d.unconverted} />
              </Block>
              <Block title="Products bought together">
                <Table data={pairs(d.pairs)} />
              </Block>
            </>
          )}
          {page === 3 && (
            <Block title="Campaign performance">
              <p>
                Spend uses source units. Payment attribution requires explicit
                references. Missing matches stay unattributed.
              </p>
              <Table data={c.campaigns} />
              <h3>Previous period</h3>
              <Table data={d.previous.campaigns} />
            </Block>
          )}
          {admin && page === 4 && (
            <Block title="Ask about revenue or prepare campaign copy">
              <form
                onSubmit={(e) =>
                  run(
                    "ask",
                    { ...fields(e), days, model, currency, follow_up: follow },
                    () => reply(""),
                  )
                }
              >
                {follow && (
                  <B type="button" onClick={() => reply("")}>
                    Clear follow-up ·{" "}
                    {d.recommendations.find((r) => r.id === follow)?.question}
                  </B>
                )}
                {input("question")}
                <B disabled={busy} variant="default">
                  Investigate
                </B>
              </form>
              <p>
                Leave out customer details. Ollama receives summary figures and
                your question.
              </p>
              {d.recommendations.map((r) => (
                <article key={r.id}>
                  <b>{r.question}</b>
                  <B
                    onClick={() => {
                      reply(r.id);
                      document
                        .querySelector<HTMLTextAreaElement>('[name="question"]')
                        ?.focus();
                    }}
                  >
                    Follow up
                  </B>
                  <p>
                    {stamp(r.created)} · {r.days} days · {r.currency} ·{" "}
                    {r.model}
                  </p>
                  <p>{r.result.answer}</p>
                  <p>{r.result.recommendation}</p>
                  <small>{r.result.basis}</small>
                  <details>
                    <summary>Inspect calculations and evidence IDs</summary>
                    <pre>{JSON.stringify(r.result, null, 2)}</pre>
                  </details>
                  <B
                    onClick={() => {
                      choose(r.id);
                      if (r.result.suggestion) type(r.result.suggestion.kind);
                      view(5);
                    }}
                  >
                    Prepare an action
                  </B>
                </article>
              ))}
            </Block>
          )}
          {admin && page === 5 && (
            <>
              <Block title="Prepare an action">
                <p>
                  Razorpay uses INR paise. Ad proposals stay internal. Sending
                  an email requires a separate approval after draft creation.
                </p>
                <select
                  aria-label="Action"
                  value={kind}
                  onChange={(e) => type(e.target.value)}
                >
                  {Object.keys(d.fields).map((k) => (
                    <option key={k} value={k}>
                      {label(k)}
                    </option>
                  ))}
                </select>
                {selected && (
                  <p>
                    {selected.result.recommendation}{" "}
                    <button onClick={() => choose("")}>
                      Clear recommendation
                    </button>
                  </p>
                )}
                <form
                  key={kind + rec}
                  onSubmit={(e) => {
                    const p = fields(e);
                    for (const k in p) {
                      if (!p[k]) delete p[k];
                      else if (k === "amount") p[k] = +p[k];
                      else if (["expiry", "due", "schedule_at"].includes(k))
                        p[k] = Date.parse(p[k]) / 1000;
                    }
                    run(
                      "propose",
                      { kind, params: p, id: nonce, recommendation: rec },
                      () => {
                        renew(crypto.randomUUID().replaceAll("-", ""));
                        choose("");
                      },
                    );
                  }}
                >
                  {d.fields[kind]
                    .split(" ")
                    .map((k) =>
                      options[k]
                        ? pick(k, options[k])
                        : input(
                            k,
                            k === "content"
                              ? selected?.result.recommendation
                              : selected?.result.suggestion?.kind === kind
                                ? selected.result.suggestion[k]
                                : "",
                          ),
                    )}
                  {["order", "link"].includes(kind) && (
                    <details>
                      <summary>Attribution and product tags</summary>
                      <p>
                        Use opaque consented IDs only. Separate basket products
                        with commas.
                      </p>
                      {d.tags.map((k) => input(k, "", true))}
                    </details>
                  )}
                  <B disabled={busy} variant="default">
                    Submit for review
                  </B>
                </form>
              </Block>
              <Block title="Approvals and execution history">
                {!d.actions.length && <p>No actions yet.</p>}
                {d.actions.map((x) => {
                  const draft = d.actions.find(
                    (y) => y.id === x.params.draft_id,
                  );
                  return (
                    <article key={x.id}>
                      <h3>
                        {label(x.kind)} · {x.provider} · {x.status}
                      </h3>
                      <small>
                        {stamp(x.created)} · {x.id}
                      </small>
                      <Table data={pairs(x.params)} />
                      {draft && <Table data={pairs(draft.params)} />}
                      {(draft || x.kind === "draft") && (
                        <blockquote>{(draft || x).params.content}</blockquote>
                      )}
                      {x.error && <strong role="alert">{x.error}</strong>}
                      {x.result && <Table data={pairs(x.result)} />}
                      {x.result?.short_url && (
                        <B
                          onClick={() =>
                            navigator.clipboard.writeText(x.result.short_url)
                          }
                        >
                          Copy payment link
                        </B>
                      )}
                      {x.status === "pending" && (
                        <div className="growtabs">
                          <B
                            disabled={busy || (!!x.params.draft_id && !draft)}
                            variant="default"
                            onClick={() => {
                              if (
                                confirm(
                                  "Approve and execute " +
                                    label(x.kind) +
                                    " through " +
                                    x.provider +
                                    "?",
                                )
                              )
                                run("actions/" + x.id + "/approve", {});
                            }}
                          >
                            Approve and execute
                          </B>
                          <B
                            disabled={busy}
                            onClick={() =>
                              run("actions/" + x.id + "/reject", {})
                            }
                          >
                            Reject
                          </B>
                        </div>
                      )}
                      <details>
                        <summary>Audit details</summary>
                        <pre>{JSON.stringify(x, null, 2)}</pre>
                      </details>
                    </article>
                  );
                })}
              </Block>
            </>
          )}
          {admin && page === 6 && (
            <Block title="Compare an intervention with its baseline">
              <p>
                INR paise · Exposure is merchant reported. The comparison covers
                the workspace. Only exact merchant references count toward
                attributed revenue. Neither measure establishes causal lift.
              </p>
              <form
                onSubmit={(e) => {
                  const v = fields(e);
                  run("experiments", {
                    action: v.action,
                    days: +v.days,
                    exposure: +v.exposure,
                  });
                }}
              >
                {pick(
                  "action",
                  d.actions
                    .filter(
                      (x) =>
                        x.status === "completed" &&
                        ["order", "link", "send", "schedule"].includes(x.kind),
                    )
                    .map((x) => x.id),
                )}
                {input("days", days)}
                {input("exposure")}
                <B disabled={busy}>Track outcomes</B>
              </form>
              {d.experiments.map((x) => (
                <article key={x.id}>
                  <b>
                    {x.kind} · {x.id} ·{" "}
                    {x.complete ? "Complete" : "Partial window"}
                  </b>
                  <p>
                    {stamp(x.executed)} · {x.exposure} exposures · Net change{" "}
                    {x.change}
                  </p>
                  <Table
                    data={[
                      { period: "Before", ...x.before },
                      { period: "After", ...x.after },
                      { period: "Reference matched", ...x.attributed },
                    ]}
                  />
                </article>
              ))}
            </Block>
          )}
          {admin && page === 7 && (
            <>
              <Block title="Razorpay · test mode">
                <p>
                  {a.status || "Disconnected"} {a.key} · Last sync{" "}
                  {stamp(a.last)} · Last verified webhook {stamp(a.verified)}
                </p>
                <code>
                  {location.origin}/api/v1/razorpay/webhook/{w}
                </code>
                <p>{a.error}</p>
                <form
                  autoComplete="off"
                  onSubmit={(e) => {
                    const form = e.currentTarget,
                      v = fields(e);
                    run(
                      "connect",
                      { ...v, same_account: v.rotate === "on" },
                      () => form.reset(),
                    );
                  }}
                >
                  {input("key")}
                  {input("secret")}
                  {input("webhook")}
                  <label>
                    <input type="checkbox" name="rotate" /> Rotate keys for the
                    same account
                  </label>
                  <B disabled={busy}>Verify and connect</B>
                </form>
                {a.status === "connected" && (
                  <div className="growtabs">
                    <B disabled={busy} onClick={() => run("sync", {})}>
                      Sync now
                    </B>
                    <B disabled={busy} onClick={() => run("disconnect", {})}>
                      Disconnect
                    </B>
                  </div>
                )}
              </Block>
              <Block title="Approval limits and customer segments">
                <p>
                  Enter approved Mailchimp audiences, HubSpot list IDs and
                  editable properties as comma-separated values. Empty lists
                  block actions.
                </p>
                <form
                  onSubmit={(e) => {
                    const v = fields(e),
                      rfm = {};
                    for (const k in conf.rfm) {
                      rfm[k] = +v[k];
                      delete v[k];
                    }
                    for (const k of ["audiences", "properties", "lists"])
                      v[k] = v[k]
                        .split(",")
                        .map((s) => s.trim())
                        .filter(Boolean);
                    run("policy", { ...v, max_amount: +v.max_amount, rfm });
                  }}
                >
                  {input("max_amount", conf.max_amount)}
                  {["audiences", "lists", "properties"].map((k) =>
                    input(k, conf[k].join(","), true),
                  )}
                  {Object.keys(conf.rfm).map((k) => input(k, conf.rfm[k]))}
                  <B disabled={busy}>Save policy</B>
                </form>
              </Block>
            </>
          )}
        </>
      )}
    </div>
  );
}
