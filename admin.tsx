import { useState } from "react";
import {
  useApp,
  Field,
  Card,
  Form,
  Button as B,
  Select,
  Citation,
  date,
  Empty,
} from "./ui";
export function Admin({ index }) {
  const {
      chats,
      scheduled,
      googleOAuth,
      ws,
      me,
      act,
      init,
      all,
      notify,
      switchTo,
      model,
      team,
      config,
      integrations,
      syncs,
      sources,
      evaluations,
      audit,
    } = useApp(),
    [abstain, expectAbstention] = useState(false),
    [intent, intend] = useState("analysis"),
    [expected, expect] = useState(""),
    [code, set] = useState(""),
    [q, search] = useState(""),
    [ids, pick] = useState<string[]>([]),
    [role, change] = useState("Analyst");
  const admin = ["Owner", "Administrator"].includes(ws.role);
  async function join(p) {
    let r = await fetch("/api/v1/workspaces", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Copilot": "1" },
      body: JSON.stringify(p),
    });
    if (r.ok) await init(await r.json());
    else notify("Could not create or join workspace");
  }
  if (index === 10)
    return (
      <div className="paired">
        {Object.entries({
          "Google Analytics":
            "GA4 property ID · sessions, ecommerce purchases and revenue · analytics.readonly",
          "Google Ads":
            "Customer ID without dashes · campaign spend, impressions and clicks · adwords and a server developer token",
          "Meta Ads":
            "Ad account number without act_ · daily campaign clicks, impressions and spend · ads_read",
          Mailchimp:
            "Server prefix such as us1 · campaign clicks and linked store orders by send date · reports access",
          HubSpot:
            "Portal ID for display · new contacts counted as leads by date · crm.objects.contacts.read. Use a token issued by this portal.",
        }).map(([name, description]) => (
          <Provider
            key={name}
            provider={name}
            description={description}
            admin={admin}
          />
        ))}
      </div>
    );
  if (index === 15)
    return (
      <Card title={"Local inference · " + model.status}>
        <p>
          Inference runs on your machine. The SaaS stores workspace data,
          retrieval indexes and investigation results. No hosted fallback.
        </p>
        <h3>{model.model || "Ollama connector"}</h3>
        <p>
          Model context · {model.context || "Unknown"} · Output tokens ·{" "}
          {model.tokens ?? "—"} · Last response{" "}
          {model.latency ? Math.round(model.latency) + " ms" : "—"} · Health
          check {model.seen ? date(model.seen) : "—"}
        </p>
        <p>{model.error}</p>
        {model.direct && (
          <p>The desktop launcher manages Ollama. No pairing code is needed.</p>
        )}
        {admin && !model.direct && (
          <>
            <pre>python connector.py {location.origin} llama3.2:1b</pre>
            <p>
              Run on the Ollama computer with httpx installed. Replace the model
              name with an installed completion model. Pairing replaces the
              current connector.
            </p>
            <B
              variant="default"
              onClick={async () =>
                set(
                  (await act("actions/pair", {}, "Code valid for 10 minutes"))
                    ?.code,
                )
              }
            >
              Create pairing code
            </B>{" "}
            <B
              onClick={() => {
                set("");
                act("actions/revoke");
              }}
            >
              Disconnect & revoke
            </B>
            {code && <pre>{code}</pre>}
          </>
        )}
      </Card>
    );
  if (index === 16)
    return (
      <>
        <Card title="Investigation usage">
          <p>
            Per response · Input and output tokens are reported by the
            connector. Hosted cost excludes local electricity and hardware.
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Investigation</th>
                  <th>Latency</th>
                  <th>Input</th>
                  <th>Output</th>
                  <th>Hosted fees</th>
                </tr>
              </thead>
              <tbody>
                {chats
                  .filter((x) => x.usage)
                  .map((x) => (
                    <tr key={x._id}>
                      <td>{x.question}</td>
                      <td>{x.usage.latency} ms</td>
                      <td>{x.usage.prompt_tokens ?? "—"}</td>
                      <td>{x.usage.tokens ?? "—"}</td>
                      <td>{x.usage.hosted_cost === 0 ? "$0" : "—"}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          {!chats.length && <Empty />}
        </Card>
        <Card title="Retrieval benchmark · K = 5">
          <p>
            Choose relevant evidence to create a ground truth set. Scores use
            your labels and the deterministic investigation path. Human review
            is required for faithfulness.
          </p>
          <input
            placeholder="Find records"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
          <div className="choices">
            {all
              .filter((a) =>
                JSON.stringify(a).toLowerCase().includes(q.toLowerCase()),
              )
              .slice(0, 60)
              .map((a) => (
                <div key={a.id}>
                  <input
                    type="checkbox"
                    checked={ids.includes(a.id)}
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...ids, a.id]
                          : ids.filter((i) => i !== a.id),
                      )
                    }
                  />
                  {a.feedback || a.document?.slice(0, 60) || a.campaign}{" "}
                  <Citation id={a.id} />
                </div>
              ))}
          </div>
          <Select
            value={intent}
            onChange={intend}
            options={["analysis", "feedback"]}
          />
          <Field
            label="Expected revenue (optional)"
            type="number"
            value={expected}
            onChange={(e) => expect(e.target.value)}
          />
          <label>
            <span>
              <input
                type="checkbox"
                checked={abstain}
                onChange={(e) => expectAbstention(e.target.checked)}
              />
              Expect abstention due to missing evidence
            </span>
          </label>
          <Form
            fields={["query"]}
            send={(p) =>
              act("actions/evaluate", {
                ...p,
                ids,
                intent,
                abstain,
                expected: expected ? { revenue: +expected } : {},
              })
            }
            submit={"Evaluate against " + ids.length + " records"}
          />
        </Card>
        {evaluations.map((x) => (
          <Card key={x._id} title={x.query}>
            <p>
              {date(x._at)} · {x.latency} ms
            </p>
            {[
              "precision",
              "recall",
              "MRR",
              "nDCG",
              "coverage",
              "citation_correctness",
              "numeric_accuracy",
              "tool_accuracy",
              "faithfulness",
              "abstention",
            ]
              .filter((k) => x[k] != null)
              .map((k) => (
                <b key={k}>
                  {k} {x[k].toFixed(3)}　
                </b>
              ))}
            <details>
              <summary>Checked answer</summary>
              <pre>{x.answer}</pre>
              {x.citations.map((id) => (
                <Citation key={id} id={id} />
              ))}
              <p>Human faithfulness assessment · {x.reviewer || "Pending"}</p>
              <div className="actions">
                {[true, false].map((supported) => (
                  <B
                    key={String(supported)}
                    onClick={() =>
                      act("actions/review_score", { id: x._id, supported })
                    }
                  >
                    {supported ? "Supported" : "Unsupported claim"}
                  </B>
                ))}
              </div>
            </details>
            {x.hits.map((id) => (
              <div key={id}>
                {x.expected.includes(id) ? "Relevant" : "Outside set"}{" "}
                <Citation id={id} />
              </div>
            ))}
          </Card>
        ))}
      </>
    );
  if (index === 17)
    return (
      <Card title="Workspace activity">
        {admin
          ? audit.map((a) => (
              <div className="item" key={a._id}>
                <b>{a.event}</b>
                <p>
                  {date(a._at)} · {a.actor}
                </p>
              </div>
            ))
          : "Administrator access required"}
      </Card>
    );
  if (index === 18)
    return admin ? (
      <>
        <Card title="Team">
          {team.map((a) => (
            <div className="row item" key={a.id}>
              {a.name} · {a.email}
              {a.role === "Owner" ? (
                a.role
              ) : (
                <Select
                  value={a.role}
                  options={me.roles.slice(1)}
                  onChange={(role) => act("actions/role", { id: a.id, role })}
                />
              )}
            </div>
          ))}
        </Card>
        <Card title="Invite a member">
          <Select options={me.roles.slice(1)} value={role} onChange={change} />
          <Form
            fields={["email:email"]}
            submit="Create invite code"
            send={async (p) =>
              set((await act("actions/invite", { ...p, role }))?.code)
            }
          />
          {code && (
            <>
              <p>Share privately. Redeem in Settings within seven days.</p>
              <pre>{code}</pre>
            </>
          )}
        </Card>
      </>
    ) : (
      <Card>Administrator access required</Card>
    );
  return (
    <>
      {admin && (
        <Card title="Workspace and profile">
          <Form
            fields={[
              "profile",
              "name",
              "organization",
              "domain",
              "industry",
              "goal",
              "retention:number",
            ]}
            defaults={{
              profile: me.name,
              name: ws.name,
              domain: config.domain,
              industry: config.industry,
              goal: config.goal,
              organization: config.organization || ws.name,
              retention: config.retention || 0,
            }}
            send={async (p) => {
              if (
                +p.retention &&
                scheduled &&
                +p.retention !== config.retention &&
                !confirm(
                  "Permanently delete stored sources and generated results older than " +
                    p.retention +
                    " days on the next worker sweep?",
                )
              )
                return;
              if (await act("actions/settings", p)) await init();
            }}
          />
          <p>
            Retention preference in days · 0 for indefinite. Manual deletion in
            Data Sources.
          </p>
        </Card>
      )}
      <Card title="Data usage">
        {sources.length} / 50 sources · {all.length} published records ·{" "}
        <a className="link" href="/docs" target="_blank">
          API documentation
        </a>
      </Card>
      <Card title="New workspace">
        <Form fields={["name"]} submit="Create workspace" send={join} />
      </Card>
      <Card title="Join by invitation">
        <Form fields={["invite"]} submit="Join" send={join} />
      </Card>
    </>
  );
}

function Provider({ provider, description, admin }) {
  const { integrations, syncs, act, googleOAuth, sources, scheduled } =
    useApp();
  const a = integrations.find((x) => x.provider === provider),
    [busy, set] = useState(false);
  async function run(action, p = {}) {
    set(true);
    try {
      const result = await act(
        "integrations/" + action,
        { ...p, provider },
        action === "disconnect" ? "Disconnected" : "Request processed",
      );
      if (result?.url) location.assign(result.url);
      return result;
    } finally {
      set(false);
    }
  }
  return (
    <Card
      title={provider}
      action={
        <small className="badge">
          {a?.error
            ? "Needs attention"
            : a?.last
              ? "Connected"
              : "Not connected"}
        </small>
      }
    >
      <p>{description}</p>
      {a && (
        <>
          <b>{a.account}</b> · {a.scope}
          <p>
            Last import {a.last ? date(a.last) : "—"} · {a.records ?? "—"} rows
            · Next {a.next ? date(a.next) : "manual"}
          </p>
          {a.error && <p role="alert">{a.error}</p>}
          {a.source && (
            <p>
              Source ·{" "}
              {sources.find((x) => x._id === a.source)?.status || "Removed"}
            </p>
          )}
          {admin && (
            <div className="actions">
              <B disabled={busy} onClick={() => run("sync")}>
                Sync now
              </B>
              <B disabled={busy} onClick={() => run("disconnect")}>
                Disconnect
              </B>
            </div>
          )}
        </>
      )}
      {admin && (
        <details open={!a}>
          <summary>{a ? "Reconnect" : "Configure import"}</summary>
          <form
            className="connection"
            onSubmit={async (e) => {
              e.preventDefault();
              let form = e.currentTarget,
                values = Object.fromEntries(new FormData(form));
              let r = await run("connect", {
                ...values,
                schedule: values.schedule === "on",
              });
              if (r) form.reset();
            }}
          >
            <Field
              label={
                provider === "Mailchimp"
                  ? "Server prefix"
                  : "Account or property ID"
              }
              name="account"
              required
              defaultValue={a?.account}
            />
            <Field
              label="OAuth access token"
              name="token"
              type="password"
              autoComplete="off"
              required
            />
            {scheduled && (
              <label>
                <span>
                  <input type="checkbox" name="schedule" />
                  Daily sync through the worker
                </span>
              </label>
            )}
            <B disabled={busy} variant="default">
              {busy ? "Working…" : "Import through yesterday"}
            </B>
          </form>
          {provider === "Google Analytics" && googleOAuth && (
            <Form
              fields={["account"]}
              submit="Authorize with Google"
              send={(p) => run("oauth", p)}
            />
          )}
        </details>
      )}
      {syncs.some((x) => x.provider === provider) && (
        <details>
          <summary>Synchronization history</summary>
          {syncs
            .filter((x) => x.provider === provider)
            .map((x) => (
              <p key={x._id}>
                {date(x._at)} · {x.error || x.records + " rows"}
              </p>
            ))}
        </details>
      )}
    </Card>
  );
}
