import { useEffect, useState, useRef } from "react";
import * as I from "lucide-react";
import { ReactFlow, Controls, Background, Position } from "@xyflow/react";
import { motion } from "framer-motion";
import {
  useApp,
  Button as B,
  Form,
  Card,
  Citation,
  Select,
  Field,
  Empty,
  date,
  values,
  download,
  names,
  defs,
  total,
} from "./ui";
import { Admin } from "./admin";
function Mapping({ s }) {
  const { act, me } = useApp(),
    [rules, set] = useState({});
  return (
    <Card title={s.name}>
      <p>
        Unresolved fields keep this source out of analytics. Skip to defer
        review, or leave a column unmapped to omit it.
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Original</th>
              <th>Sample</th>
              <th>Canonical field</th>
              <th>Validation</th>
            </tr>
          </thead>
          <tbody>
            {s.review.map((x) => (
              <tr key={x.original}>
                <td>{x.original}</td>
                <td>{x.sample}</td>
                <td>
                  <Select
                    label="Leave unmapped"
                    value={rules[x.original] ?? x.field}
                    options={me.fields}
                    onChange={(v) => set({ ...rules, [x.original]: v })}
                  />
                </td>
                <td>
                  {x.confidence * 100}% · {x.reason}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <B
        variant="default"
        onClick={() =>
          act(
            "sources/" + s._id + "/retry",
            {
              rules: Object.fromEntries(
                s.review.map((x) => [x.original, rules[x.original] ?? x.field]),
              ),
            },
            "Revalidating",
          )
        }
      >
        Confirm mapping
      </B>
    </Card>
  );
}
function Sources({ review }) {
  const { sources, go, act, refresh, me, w, notify } = useApp(),
    [uploads, set] = useState<any[]>([]),
    [hover, over] = useState(false);
  function upload(file) {
    let xhr = new XMLHttpRequest(),
      fd = new FormData();
    fd.append("file", file);
    let id = crypto.randomUUID(),
      edit = (p) =>
        set((a) => a.map((x) => (x.id === id ? { ...x, ...p } : x)));
    set((a) => [...a, { id, file, xhr, progress: 0 }]);
    if (file.size > 1e7 || !file.size) {
      edit({ error: "Expected 1 byte to 10 MB" });
      return;
    }
    xhr.open("POST", "/api/v1/" + w + "/upload");
    xhr.setRequestHeader("X-Copilot", "1");
    xhr.upload.onprogress = (e) =>
      edit({ progress: (100 * e.loaded) / e.total });
    xhr.onerror = () => edit({ error: "Network error" });
    xhr.onabort = () => edit({ error: "Cancelled" });
    xhr.onload = () => {
      if (xhr.status === 200) {
        set((a) => a.filter((x) => x.id !== id));
        refresh(true);
        notify("Registered " + file.name);
      } else
        edit({ error: xhr.responseText.slice(0, 180) || "Upload rejected" });
    };
    xhr.send(fd);
  }
  if (review) {
    let list = sources.filter((s) => s.status === "Review");
    return (
      <>
        <Card title={list.length + " awaiting review"}>
          <B onClick={() => go(9)}>Skip to sources</B>
        </Card>
        {list.map((s) => (
          <Mapping key={s._id + s.version} s={s} />
        ))}
      </>
    );
  }
  return (
    <>
      <Card>
        <label
          className={"drop " + (hover ? "hover" : "")}
          onDragOver={(e) => {
            e.preventDefault();
            over(true);
          }}
          onDragLeave={() => over(false)}
          onDrop={(e) => {
            e.preventDefault();
            over(false);
            Array.from(e.dataTransfer.files).forEach(upload);
          }}
        >
          <motion.div whileHover={{ scale: 1.1, y: -4 }}>
            <I.FolderUp size={56} />
          </motion.div>
          <h3>Drop files here or browse</h3>
          <p>CSV · TSV · XLSX · PDF · DOCX · MD · TXT · HTML · JSON</p>
          <small>10 MB per file · 10,000 records</small>
          <input
            type="file"
            hidden
            multiple
            onChange={(e) => {
              Array.from(e.target.files).forEach(upload);
              e.target.value = "";
            }}
          />
        </label>
        {uploads.map((x) => (
          <div className="item" key={x.id}>
            {x.file.name} · {x.file.size} bytes{" "}
            <div className="transfer">
              <motion.div animate={{ width: x.progress + "%" }}>
                <I.FileText size={16} />
              </motion.div>
            </div>
            <small>{Math.round(x.progress)}% transferred</small>
            {x.error ? (
              <>
                {x.error}
                <B
                  onClick={() => {
                    set((a) => a.filter((y) => y !== x));
                    upload(x.file);
                  }}
                >
                  Retry
                </B>
              </>
            ) : (
              <B onClick={() => x.xhr.abort()}>Cancel</B>
            )}
          </div>
        ))}
      </Card>
      <Card
        title="Source history"
        action={<B onClick={() => go(11)}>Mapping review</B>}
      >
        {!sources.length && <Empty />}
        {sources.map((s) => {
          let busy = ["Processing", "Queued"].includes(s.status),
            change = (a) =>
              act("sources/" + s._id + "/" + a, {}, "Source updated");
          return (
            <div className="item" key={s._id}>
              <div className="row">
                <h3>{s.name}</h3>
                <b className={s.status === "Ready" ? "good" : "warn"}>
                  {s.status}
                </b>
              </div>
              <p>
                {date(s._at)} · v{s.version} · {s.count ?? "—"} records ·{" "}
                {s.duplicates || 0} duplicates removed
              </p>
              <div
                className="transfer"
                role="progressbar"
                aria-label={s.name}
                aria-valuenow={s.stage}
                aria-valuemax={19}
              >
                <motion.div
                  initial={false}
                  animate={{ width: (s.stage / 19) * 100 + "%" }}
                  className={s.status === "Ready" ? "ready" : ""}
                />
              </div>
              <p>
                {s.stage}/19 complete ·{" "}
                {s.error ||
                  (s.status === "Queued" ? "Queued" : me.stages[s.stage - 1])}
              </p>
              <details>
                <summary>Processing stages & preview</summary>
                {me.stages.map((k, i) => (
                  <p key={k}>
                    {s.stage > i ? "✓" : "○"} {k}
                  </p>
                ))}
                {s.review?.map((x) => (
                  <p key={x.original}>
                    {x.original} → {x.field} · {x.sample}
                  </p>
                ))}
              </details>
              <div className="actions">
                {busy ? (
                  <B onClick={() => change("cancel")}>Cancel</B>
                ) : (
                  <>
                    {s.status === "Review" && (
                      <B onClick={() => go(11)}>Review</B>
                    )}
                    <B onClick={() => change("retry")}>Reprocess</B>
                    {s.status === "Ready" && (
                      <B onClick={() => change("approve")}>
                        {s.approved ? "Revoke approval" : "Approve for studio"}
                      </B>
                    )}
                    <B
                      onClick={() =>
                        confirm(
                          "Delete this source and its indexed evidence?",
                        ) && change("delete")
                      }
                    >
                      Delete
                    </B>
                  </>
                )}
              </div>
            </div>
          );
        })}
      </Card>
    </>
  );
}
function Graph() {
  const { data, call, notify, experiments, chats, filters } = useApp(),
    [edges, put] = useState<any[]>([]),
    [selected, choose] = useState(""),
    [q, set] = useState(""),
    [kind, type] = useState("");
  useEffect(() => {
    call("graph")
      .then(put)
      .catch((e) => notify(e.message));
  }, [data.map((x) => x.id).join(",")]);
  let records = new Map(data.map((a) => [a.id, a])),
    links = edges.filter((e) => records.has(e[3]));
  for (let a of experiments) {
    let row = data.find((x) => x.campaign === a.campaign);
    if (row)
      links.push([
        "Campaign · " + a.campaign,
        "Experiment · " + a.name,
        "Direct",
        row.id,
      ]);
  }
  for (let a of chats)
    if (a.recommendation && a.citations.some((i) => records.has(i))) {
      let id = a.citations.find((i) => records.has(i)),
        x = data.find((r) => r.id === id);
      links.push([
        x.objection
          ? "Objection · " + x.objection
          : "Campaign · " + (x.campaign || "Unassigned"),
        "Recommendation · " + a.recommendation,
        "Inferred",
        id,
      ]);
    }
  let all: string[] = Array.from(
      new Set<string>(links.flatMap((e) => e.slice(0, 2))),
    ),
    root = all.includes(selected)
      ? selected
      : all.find((a) => a.startsWith("Campaign · ")) || all[0],
    related = links.filter(
      (e) => (e[0] === root || e[1] === root) && (!kind || kind === e[2]),
    ),
    near: string[] = Array.from(
      new Set<string>(related.map((e) => (e[0] === root ? e[1] : e[0]))),
    );
  let node = (a, i) => ({
    id: a,
    data: { label: a },
    position: {
      x: i < 0 ? 0 : i % 2 ? 340 : -340,
      y:
        i < 0
          ? 0
          : Math.floor(i / 2) * 100 - Math.floor((near.length - 1) / 2) * 50,
    },
    sourcePosition: Position.Right,
    targetPosition: Position.Left,
    style: {
      width: 210,
      borderRadius: 14,
      padding: 15,
      border: "1px solid #AB92BC",
      background: i < 0 ? "#6B587C" : "white",
      color: i < 0 ? "white" : "#29242E",
      fontWeight: 600,
    },
  });
  let ids = [...new Set(related.map((a) => a[3]))],
    sentiments = values(
      data.filter((a) => ids.includes(a.id)),
      "sentiment",
    );
  return (
    <>
      <Card
        title="Evidence paths"
        action={
          <Select
            label="All relationships"
            options={["Direct", "Inferred"]}
            value={kind}
            onChange={type}
          />
        }
      >
        <div className="actions">
          <input
            placeholder="Find an entity"
            value={q}
            onChange={(e) => set(e.target.value)}
          />
          <Select
            value={root || ""}
            options={all.filter(
              (a) => a.toLowerCase().includes(q.toLowerCase()) || a === root,
            )}
            onChange={choose}
          />
        </div>
      </Card>
      {root ? (
        <div className="split">
          <section className="graph">
            <ReactFlow
              key={root + kind + near.length}
              fitView
              nodes={[node(root, -1), ...near.map(node)]}
              edges={near.map((a, i) => {
                let k = related.find((e) => e.includes(a))[2];
                return {
                  id: String(i),
                  source: i % 2 ? root : a,
                  target: i % 2 ? a : root,
                  label: k,
                  animated: k === "Inferred",
                  style: { stroke: "#AB92BC" },
                };
              })}
              onNodeClick={(_, n) => choose(n.id)}
              onEdgeClick={(_, e) =>
                choose(e.target === root ? e.source : e.target)
              }
              nodesConnectable={false}
              nodesDraggable={false}
            >
              <Background />
              <Controls />
            </ReactFlow>
          </section>
          <Card title={root} className="evidence">
            {sentiments.includes("Positive") &&
              sentiments.includes("Negative") && (
                <p className="warn">Mixed sentiment in related evidence</p>
              )}
            <p>Select a neighbor to expand its relationships.</p>
            <p>
              {Object.entries(total(data.filter((a) => ids.includes(a.id))))
                .filter(([k]) =>
                  ["clicks", "purchases", "revenue", "spend"].includes(k),
                )
                .map(([k, v]) => k + " " + Number(v).toLocaleString())
                .join(" · ")}
            </p>
            {near.map((a) => (
              <button className="link" key={a} onClick={() => choose(a)}>
                {a}
              </button>
            ))}
            <h3>Supporting records</h3>
            {ids.map((id) => (
              <Citation key={String(id)} id={id} />
            ))}
          </Card>
        </div>
      ) : (
        <Empty />
      )}
    </>
  );
}
function Chat() {
  const { chats, call, act, refresh, notify, filters, model, go, all } =
      useApp(),
    [id, select] = useState(""),
    [q, set] = useState(""),
    [busy, wait] = useState(false),
    [text, stream] = useState(""),
    requestId = useRef(""),
    controller = useRef<AbortController>(null);
  const a = chats.find((x) => x._id === id);
  async function send(e) {
    e.preventDefault();
    wait(true);
    stream("");
    requestId.current = crypto.randomUUID();
    controller.current = new AbortController();
    try {
      let answer = await call(
        "chat",
        { question: q, filters, parent: a?._id, requestId: requestId.current },
        controller.current.signal,
        stream,
      );
      let s = await call("state");
      select(s.chats.find((x) => x.answer === answer)?._id);
      await refresh();
      set("");
    } catch (e) {
      notify(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="split">
      <Card
        title="Campaign investigation"
        action={
          <B
            onClick={() => {
              select("");
              set("");
            }}
          >
            New investigation
          </B>
        }
      >
        <p>
          {model.status === "Online"
            ? "Local model · " + model.model
            : "Model " + model.status + " · evidence and rules only"}
        </p>
        {busy ? (
          <pre>{text || "Retrieving and checking evidence…"}</pre>
        ) : a ? (
          <>
            {a.parent && chats.some((x) => x._id === a.parent) && (
              <button className="link" onClick={() => select(a.parent)}>
                ← Previous question
              </button>
            )}
            <h3>{a.question}</h3>
            {a.usage && (
              <small>
                {a.usage.latency} ms ·{" "}
                {a.usage.tokens != null
                  ? a.usage.tokens + " output tokens"
                  : "Calculated response"}
              </small>
            )}
            <pre>{a.answer}</pre>
            {a.citations.map((id) => {
              let x = all.find((r) => r.id === id);
              return (
                <div key={id} className="item">
                  <b>
                    {x?.feedback || x?.document?.slice(0, 110) || x?.campaign}
                  </b>
                  <p>
                    {x?.date} · {x?.channel}
                  </p>
                  <Citation id={id} />
                </div>
              );
            })}
            <div className="actions">
              <B
                onClick={() =>
                  navigator.clipboard
                    .writeText(a.answer)
                    .then(() => notify("Copied"))
                }
              >
                Copy
              </B>
              <B
                onClick={() =>
                  download(
                    "investigation.txt",
                    a.answer + "\n" + a.citations.join("\n"),
                  )
                }
              >
                Export
              </B>
              <B onClick={() => go(6)}>Evidence graph</B>
              {[true, false].map((value) => (
                <B
                  key={String(value)}
                  onClick={() => act("actions/feedback", { id, value })}
                >
                  {a.feedback === value ? "✓ " : ""}
                  {value ? "Helpful" : "Unhelpful"}
                </B>
              ))}
            </div>
          </>
        ) : (
          [
            "Why did email generate clicks but few purchases?",
            "Which channel has the highest acquisition cost?",
            "Compare the top three campaigns",
            "What are the common objections?",
          ].map((x) => (
            <button key={x} className="suggest" onClick={() => set(x)}>
              {x}
              <I.ArrowUpRight />
            </button>
          ))
        )}
        <form onSubmit={send}>
          <textarea
            required
            value={q}
            placeholder={
              a
                ? "Ask a follow-up about this investigation…"
                : "Ask about campaign evidence…"
            }
            onChange={(e) => set(e.target.value)}
          />
          {busy ? (
            <B
              type="button"
              onClick={() => {
                controller.current.abort();
                act("actions/cancel", { requestId: requestId.current });
              }}
            >
              Cancel inference
            </B>
          ) : (
            <B variant="default">
              <I.Send />
              Investigate
            </B>
          )}
        </form>
      </Card>
      <Card title="History">
        {chats.map((x) => (
          <button className="suggest" key={x._id} onClick={() => select(x._id)}>
            {x.question}
          </button>
        ))}
      </Card>
    </div>
  );
}
function Experiments() {
  const { act, experiments, results, go, detail } = useApp(),
    a = experiments.find((x) => x._id === detail);
  if (a)
    return (
      <>
        <Card title={a.name} action={<B onClick={() => go(12)}>Back</B>}>
          {Object.entries(a)
            .filter(([k]) => !k.startsWith("_"))
            .map(([k, v]) => (
              <p key={k}>
                {k} · {String(v)}
              </p>
            ))}
        </Card>
        <Card title="Record observed results">
          <Form
            fields={[
              "control:number",
              "variant:number",
              "sample_size:number",
              "status",
              "notes",
            ]}
            send={(p) => act("actions/results", { ...p, experiment: detail })}
          />
          {results
            .filter((x) => x.experiment === detail)
            .map((x) => (
              <div className="item" key={x._id}>
                {date(x._at)} · {x.status} · n={x.sample_size} · {x.notes}
                {["control", "variant"].map((k) => (
                  <p key={k}>
                    {k} · {x[k]}{" "}
                    <meter
                      min={0}
                      max={Math.max(1, x.control, x.variant)}
                      value={x[k]}
                    />
                  </p>
                ))}
              </div>
            ))}
        </Card>
      </>
    );
  return (
    <>
      <Card title="Experiment register">
        <div className="scroll">
          <table>
            <tbody>
              {experiments.map((x) => (
                <tr key={x._id}>
                  <td>
                    <button className="link" onClick={() => go(12, x._id)}>
                      {x.name}
                    </button>
                  </td>
                  <td>{x.campaign}</td>
                  <td>{x.metric}</td>
                  <td>
                    {results.find((r) => r.experiment === x._id)?.status ||
                      x.status}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card title="Design an experiment">
        <Form
          fields={[
            "name",
            "campaign",
            "hypothesis",
            "control",
            "variant",
            "audience",
            "metric",
            "guardrails",
            "sample_size",
            "duration",
            "stopping_rule",
            "success_criteria",
          ]}
          submit="Create experiment"
          send={(p) => act("actions/experiments", { ...p, status: "Planned" })}
        />
      </Card>
    </>
  );
}
function Studio() {
  const { drafts, act } = useApp(),
    [body, edit] = useState(""),
    [type, set] = useState("Email subjects");
  return (
    <>
      <Card title="Generate two variants">
        <Select
          options={[
            "Email subjects",
            "Email campaign",
            "Landing page",
            "Advertising concept",
            "Social copy",
            "Product messaging",
          ]}
          value={type}
          onChange={set}
        />
        <p>
          Requires an approved product row with product and document fields, a
          separate brand document and a paired model. Review every draft before
          use.
        </p>
        <Form
          fields={[
            "product",
            "campaign",
            "channel",
            "segment",
            "guidelines",
            "objective",
          ]}
          submit="Generate variants"
          send={(p) => act("actions/generate", { ...p, type })}
        />
      </Card>
      <Card title="Draft editor">
        <textarea value={body} onChange={(e) => edit(e.target.value)} />
        <B
          disabled={!body.trim()}
          onClick={() => act("actions/drafts", { body, type })}
        >
          Save version
        </B>
      </Card>
      <div className="paired">
        {drafts.map((d) => (
          <Card
            key={d._id}
            title={d.type || d.brief?.type}
            action={<B onClick={() => edit(d.body)}>Edit</B>}
          >
            <p>
              {date(d._at)} · {d.status}
            </p>
            <pre>{d.body}</pre>
            {d.citations?.map((id) => (
              <Citation id={id} key={id} />
            ))}
          </Card>
        ))}
      </div>
    </>
  );
}
function Reports() {
  const { filters, act, reports, data, chats, sources, ws } = useApp(),
    [type, set] = useState("Campaign performance"),
    [id, choose] = useState("");
  let report = reports.find((a) => a._id === id) || reports[0];
  async function generate() {
    let r = await act("actions/reports", { type, filters });
    if (r) choose(r._id);
  }
  let meta = report
      ? [
          report.workspace,
          report.type,
          date(report._at),
          JSON.stringify(report.filters),
          JSON.stringify(report.metrics),
          ...Object.entries(report.groups || {}).map(
            ([k, v]) => k + " · " + JSON.stringify(v),
          ),
          JSON.stringify(defs),
          "Attribution and coverage may vary. Undated records included.",
          report.summary || "",
        ]
      : [],
    csv = () =>
      download(
        "report.csv",
        [...meta.map((x) => [x]), ...report.lines]
          .map((line) =>
            line
              .map(
                (x) =>
                  '"' +
                  (/^[=+@-]/.test(String(x)) ? "'" : "") +
                  String(x).replaceAll('"', '""') +
                  '"',
              )
              .join(","),
          )
          .join("\n"),
      );
  return (
    <>
      <Card title="Create report" className="noprint">
        <div className="actions">
          <Select
            options={[
              "Campaign performance",
              "Channel performance",
              "Customer feedback",
              "Funnel analysis",
              "Campaign comparison",
              "AI investigation",
            ]}
            value={type}
            onChange={set}
          />
          <B variant="default" onClick={generate}>
            Generate report
          </B>
        </div>
        {reports.map((r) => (
          <button key={r._id} className="link" onClick={() => choose(r._id)}>
            {r.type} · {date(r._at)}
          </button>
        ))}
      </Card>
      {report && (
        <Card
          title={report.type}
          action={
            <div className="actions noprint">
              <B onClick={csv}>CSV</B>
              <B onClick={() => window.print()}>Print / PDF</B>
            </div>
          }
        >
          {meta.map((x, i) => (
            <p key={i}>{x}</p>
          ))}
          <div className="scroll">
            <table>
              <tbody>
                {report.lines.map((a, i) => (
                  <tr key={i}>
                    {a.map((x, j) => (
                      <td key={j}>
                        {i && j === a.length - 1 ? (
                          <>
                            <Citation id={x} />
                            <small>{x}</small>
                          </>
                        ) : (
                          x
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
export function Tools({ index }) {
  switch (index) {
    case 5:
      return <Chat />;
    case 6:
      return <Graph />;
    case 9:
    case 11:
      return <Sources review={index === 11} />;
    case 12:
      return <Experiments />;
    case 13:
      return <Studio />;
    case 14:
      return <Reports />;
    default:
      return <Admin index={index} />;
  }
}
