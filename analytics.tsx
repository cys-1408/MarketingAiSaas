import { useState } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import * as I from "lucide-react";
import {
  useApp,
  Card,
  Button as B,
  Select,
  Empty,
  Citation,
  defs,
  names,
  total,
  grouped,
  values,
  fmt,
} from "./ui";
const colors = [
  "#6B587C",
  "#F3BF4C",
  "#AB92BC",
  "#453B50",
  "#D6C7DD",
  "#D99A35",
];
const keys = [
  "spend",
  "revenue",
  "ROAS",
  "CVR",
  "impressions",
  "clicks",
  "CAC",
  "active",
];
const icons = [
  I.Wallet,
  I.CircleDollarSign,
  I.TrendingUp,
  I.MousePointerClick,
  I.Eye,
  I.MousePointer2,
  I.UserRoundPlus,
  I.Megaphone,
];
const short = (n) =>
  new Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(n);
function Spark({ k, data, i }) {
  return (
    <div className="spark">
      <ResponsiveContainer>
        <AreaChart data={data}>
          <defs>
            <linearGradient id={"s" + i} x1="0" y1="0" x2="0" y2="1">
              <stop stopColor={colors[i % 2]} stopOpacity=".35" />
              <stop offset="100%" stopColor={colors[i % 2]} stopOpacity="0" />
            </linearGradient>
          </defs>
          <YAxis hide domain={["dataMin", "dataMax"]} />
          <Area
            isAnimationActive={false}
            dataKey={k}
            strokeWidth={1.8}
            stroke={colors[i % 2]}
            fill={"url(#s" + i + ")"}
            type="monotone"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
function KPIs({ a, series }) {
  const { prev, sources } = useApp(),
    t = total(a),
    old = total(prev);
  return (
    <div className="kpis">
      {keys.map((k, i) => {
        let Icon = icons[i],
          diff = old[k] && t[k] != null ? 100 * (t[k] / old[k] - 1) : null;
        return (
          <section
            key={k}
            title={
              (defs[k] || "Total " + names[k]) +
              " · " +
              sources
                .filter((s) => a.some((x) => x.source === s._id))
                .map((s) => s.name)
                .join(", ") +
              " · Previous " +
              fmt(k, old[k])
            }
          >
            <div className="metric">
              <i>
                <Icon />
              </i>
              {names[k]}
              <I.Info size={13} />
            </div>
            <div className="row">
              <h2>{fmt(k, t[k])}</h2>
              <Spark k={k} i={i} data={series} />
            </div>
            <div className="comparison">
              {diff != null ? (
                <>
                  <b className={diff >= 0 !== (k === "CAC") ? "good" : "bad"}>
                    {diff >= 0 ? "↗" : "↘"} {Math.abs(diff).toFixed(1)}%
                  </b>{" "}
                  vs previous period
                </>
              ) : (
                "No previous comparison"
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}
function Trend({ series }) {
  const [option, set] = useState("Spend & revenue");
  const lines =
    option === "Spend & revenue"
      ? ["revenue", "spend"]
      : option === "Reach & clicks"
        ? ["impressions", "clicks"]
        : ["CVR"];
  return (
    <Card
      title="Campaign performance"
      action={
        <Select
          value={option}
          onChange={set}
          options={["Spend & revenue", "Reach & clicks", "Conversion rate"]}
        />
      }
    >
      <div className="legend">
        {lines.map((k, i) => (
          <span key={k}>
            <i style={{ background: colors[i] }} />
            {names[k]}
          </span>
        ))}
      </div>
      <div className="plot">
        {series.length ? (
          <ResponsiveContainer>
            <AreaChart
              data={series}
              margin={{ top: 12, right: 14, left: -10, bottom: 0 }}
            >
              <defs>
                {lines.map((k, i) => (
                  <linearGradient key={k} id={k} x1="0" y1="0" x2="0" y2="1">
                    <stop stopColor={colors[i]} stopOpacity=".26" />
                    <stop
                      offset="100%"
                      stopColor={colors[i]}
                      stopOpacity=".01"
                    />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid
                vertical={false}
                stroke="var(--border)"
                strokeDasharray="4 4"
              />
              <XAxis
                dataKey="name"
                tickFormatter={(s) =>
                  new Date(s + "T12:00").toLocaleDateString("en-US", {
                    month: "short",
                    day: "numeric",
                  })
                }
                minTickGap={24}
                axisLine={false}
                tickLine={false}
                dy={8}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tickFormatter={(n) =>
                  (option === "Spend & revenue" ? "$" : "") +
                  short(n) +
                  (lines.length === 1 ? "%" : "")
                }
              />
              <Tooltip
                contentStyle={{
                  background: "var(--surface)",
                  borderRadius: 12,
                }}
                formatter={((v, k) => [fmt(k, v), names[k]]) as any}
              />
              {lines.map((k, i) => (
                <Area
                  isAnimationActive={false}
                  key={k}
                  type="monotone"
                  dot={series.length === 1}
                  activeDot={{ r: 4 }}
                  dataKey={k}
                  strokeWidth={2.6}
                  stroke={colors[i]}
                  fill={"url(#" + k + ")"}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <Empty />
        )}
      </div>
    </Card>
  );
}
function Channels({ a }) {
  const { filter, filters } = useApp(),
    [key, set] = useState("revenue");
  const g = grouped(a, "channel")
      .filter((x) => x[key] > 0)
      .sort((x, y) => y[key] - x[key]),
    sum = g.reduce((s, x) => s + x[key], 0);
  return (
    <Card
      title="Channel performance"
      action={
        <Select
          value={key}
          options={["revenue", "spend", "clicks"].map((id) => ({
            id,
            name: names[id],
          }))}
          onChange={set}
        />
      }
    >
      {!sum ? (
        <Empty />
      ) : (
        <>
          <div className="donut">
            <ResponsiveContainer>
              <PieChart>
                <Pie
                  isAnimationActive={false}
                  data={g}
                  dataKey={key}
                  innerRadius={55}
                  outerRadius={73}
                  cornerRadius={4}
                  paddingAngle={2}
                  stroke="none"
                  startAngle={90}
                  endAngle={-270}
                >
                  {g.map((x, i) => (
                    <Cell key={x.name} fill={colors[i % 6]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div>
              <h3>
                {key === "clicks" ? "" : "$"}
                {short(sum)}
              </h3>
              {names[key]}
            </div>
          </div>
          <div className="channels">
            {g.map((x, i) => (
              <button
                title={fmt(key, x[key])}
                key={x.name}
                onClick={() => filter({ ...filters, channel: x.name })}
              >
                <i style={{ background: colors[i % 6] }} />
                {x.name}
                <b>{((x[key] / sum) * 100).toFixed(1)}%</b>
              </button>
            ))}
          </div>
        </>
      )}
    </Card>
  );
}
export function Table({
  a,
  dimension = "campaign",
  heading = "Campaign comparison",
}) {
  const { go } = useApp(),
    [sort, set] = useState("revenue"),
    [q, search] = useState(""),
    [picked, pick] = useState<string[]>([]);
  let list = grouped(a, dimension)
    .filter((x) => x.name.toLowerCase().includes(q.toLowerCase()))
    .sort((x, y) => (y[sort] || 0) - (x[sort] || 0));
  return (
    <Card
      title={heading}
      action={
        <input
          value={q}
          placeholder={"Search " + dimension}
          onChange={(e) => search(e.target.value)}
        />
      }
    >
      {values(a, "attribution").length > 1 && (
        <p>Multiple attribution definitions. Compare cautiously.</p>
      )}
      {picked.length > 0 && (
        <button className="link" onClick={() => pick([])}>
          Comparing {picked.length} · Reset
        </button>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>{dimension.replace("_", " ")}</th>
              {["spend", "CTR", "CPC", "CVR", "revenue", "ROAS", "CAC"].map(
                (k) => (
                  <th key={k}>
                    <button onClick={() => set(k)}>
                      {k === "revenue" || k === "spend" ? names[k] : k}
                      {k === sort ? " ↓" : ""}
                    </button>
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {list.map((x) => (
              <tr
                key={x.name}
                style={{
                  opacity: !picked.length || picked.includes(x.name) ? 1 : 0.48,
                }}
              >
                <td>
                  <input
                    type="checkbox"
                    checked={picked.includes(x.name)}
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...picked, x.name]
                          : picked.filter((k) => k !== x.name),
                      )
                    }
                  />
                  {dimension === "campaign" ? (
                    <button className="link" onClick={() => go(1, x.name)}>
                      {x.name}
                    </button>
                  ) : (
                    x.name
                  )}
                </td>
                {["spend", "CTR", "CPC", "CVR", "revenue", "ROAS", "CAC"].map(
                  (k) => (
                    <td key={k} title={defs[k]}>
                      {fmt(k, x[k])}
                    </td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!list.length && <Empty />}
      {picked.length > 0 && (
        <Bars
          title="Selected revenue"
          items={list
            .filter((x) => picked.includes(x.name))
            .map((x) => [x.name, x.revenue])}
        />
      )}
    </Card>
  );
}
function Bars({ items, title }: any) {
  let max = Math.max(1, ...items.map((x) => x[1] || 0));
  return (
    <Card title={title}>
      {!items.length && <Empty />}
      {items.map(([k, v, caption]) => (
        <div className="bar" key={k}>
          <div className="row">
            <b>{k}</b>
            <span>
              {caption} {v == null ? "—" : v.toLocaleString()}
            </span>
          </div>
          <div>
            <i style={{ width: ((v || 0) * 100) / max + "%" }} />
          </div>
        </div>
      ))}
    </Card>
  );
}
function Funnel({ a }) {
  let d = total(a),
    ks = ["impressions", "clicks", "sessions", "leads", "purchases"];
  return (
    <Bars
      title="Marketing funnel"
      items={ks.map((k, i) => [
        names[k],
        d[k],
        d[ks[i - 1]] && d[k] != null
          ? ((100 * d[k]) / d[ks[i - 1]]).toFixed(1) +
            "% through · " +
            (100 - (100 * d[k]) / d[ks[i - 1]]).toFixed(1) +
            "% loss  /  "
          : "",
      ])}
    />
  );
}
function Feedback({ a }) {
  const [q, set] = useState(""),
    [topic, t] = useState("");
  let list = a.filter(
    (x) =>
      x.feedback &&
      x.feedback.toLowerCase().includes(q.toLowerCase()) &&
      (!topic || x.topic === topic),
  );
  let counts = (k) =>
    values(list, k).map((v) => [v, list.filter((x) => x[k] === v).length]);
  return (
    <>
      <Card
        title="Customer feedback"
        action={
          <Select
            label="All topics"
            value={topic}
            onChange={t}
            options={values(a, "topic")}
          />
        }
      >
        <input
          placeholder="Search feedback"
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        <p>
          Sentiment and objections are keyword-based inferences. Select a source
          to verify.
        </p>
      </Card>
      <div className="paired">
        {["sentiment", "objection", "topic", "product"].map((k) => (
          <Bars
            key={k}
            items={counts(k)}
            title={
              k === "product" ? "Feedback by product" : k + " distribution"
            }
          />
        ))}
      </div>
      <Bars title="Feedback volume" items={counts("date").slice(-10)} />
      <Card title={list.length + " feedback records"}>
        {list.map((x) => (
          <div className="item" key={x.id}>
            <b>{x.feedback}</b>
            <p>
              {x.date} · {x.campaign} · {x.product} · {x.sentiment}{" "}
              {x.question ? "· Question" : ""}
            </p>
            <Citation id={x.id} />
          </div>
        ))}
      </Card>
    </>
  );
}
function Insights({ a }) {
  const { go, prev, detail } = useApp();
  const m = total(a),
    old = total(prev.filter((x) => !detail || x.campaign === detail));
  const changes = ["CVR", "clicks", "spend", "revenue", "ROAS"]
    .filter((k) => m[k] != null && old[k] > 0)
    .map((k) => ({ k, p: 100 * (m[k] / old[k] - 1) }))
    .sort((a, b) => Math.abs(b.p) - Math.abs(a.p));
  const topics = values(a, "objection")
    .map((k) => ({ k, items: a.filter((x) => x.objection === k) }))
    .sort((a, b) => b.items.length - a.items.length);
  const winner = grouped(a, "channel")
    .filter((x) => x.ROAS != null)
    .sort((a, b) => b.ROAS - a.ROAS)[0];
  const low = grouped(a, "channel")
    .filter((x) => x.CVR != null)
    .sort((a, b) => a.CVR - b.CVR)[0];
  const issue = topics[0],
    change = changes[0];
  return (
    <Card
      className="insight"
      title={
        <>
          <I.Sparkles />
          Intelligence brief
        </>
      }
      action={
        <button onClick={() => go(5)} title="Investigate">
          <I.ArrowUpRight />
        </button>
      }
    >
      {winner && (
        <p>
          <b>Highest measured ROAS</b>
          <br />
          {winner.name} · {fmt("ROAS", winner.ROAS)}
        </p>
      )}
      {change && (
        <p>
          <b>Largest relative change</b>
          <br />
          {names[change.k]} moved {change.p > 0 ? "+" : ""}
          {change.p.toFixed(1)}% versus the preceding period.
        </p>
      )}
      {low && (
        <p>
          <b>Purchase rate · {low.name}</b>
          <br />
          {fmt("purchases", low.purchases)} purchases across{" "}
          {fmt("clicks", low.clicks)} clicks ({fmt("CVR", low.CVR)}).
        </p>
      )}
      {issue && (
        <>
          <b>Inferred concern · {issue.k}</b>
          <p>
            {issue.items.length} feedback records.{" "}
            {issue.k === "Delivery"
              ? "Test shipping estimates before checkout."
              : "Review matching comments before testing a change."}
          </p>
          <Citation id={issue.items[0].id} />
        </>
      )}
      {m.CAC == null && <p>CAC needs spend and new customer counts.</p>}
      {!m.clicks && <p>A purchase-rate comparison requires click counts.</p>}
      <button className="link" onClick={() => go(6)}>
        Explore evidence <I.ArrowRight />
      </button>
    </Card>
  );
}
export function Analytics({ index }) {
  const { data, detail, go, sources } = useApp(),
    a = detail ? data.filter((x) => x.campaign === detail) : data,
    series = grouped(
      a.filter(
        (x) =>
          x.clicks != null ||
          x.spend != null ||
          x.revenue != null ||
          x.impressions != null,
      ),
      "date",
    );
  if (!a.length)
    return (
      <Card title="No evidence in this view">
        <p>
          Check filters or import campaign data. Undated records appear in all
          ranges.
        </p>
        <B onClick={() => go(9)}>Manage sources</B>
      </Card>
    );
  if (index === 7) return <Feedback a={a} />;
  if (index === 8)
    return (
      <>
        <Table a={a} dimension="product" heading="Products" />
        <Card title="Product and brand library">
          {a
            .filter((x) => x.document)
            .map((x) => (
              <div className="item" key={x.id}>
                {x.document}
                <p>
                  {sources.find((s) => s._id === x.source)?.approved
                    ? "Approved"
                    : "Awaiting approval"}
                </p>
                <Citation id={x.id} />
              </div>
            ))}
        </Card>
        <Feedback a={a} />
      </>
    );
  if (index === 4)
    return (
      <>
        <Funnel a={a} />
        <Trend series={series} />
        <Table a={a} />
      </>
    );
  if (index === 3)
    return (
      <>
        <Table dimension="segment" heading="Audience segments" a={a} />
        <Bars
          title="Engagement • clicks by segment"
          items={grouped(a, "segment").map((x) => [x.name, x.clicks])}
        />
        <Feedback a={a} />
      </>
    );
  if (index === 2)
    return (
      <>
        <Table a={a} />
        <Table dimension="message" heading="Creative comparison" a={a} />
        <Table dimension="landing_page" heading="Landing pages" a={a} />
      </>
    );
  return (
    <>
      {detail && (
        <Card
          title="Campaign lineage"
          action={<B onClick={() => go(1)}>All campaigns</B>}
        >
          <p>
            Attribution ·{" "}
            {values(a, "attribution").join(", ") || "Not supplied"}
          </p>
          {values(a, "source").map((id) => (
            <Citation key={id} id={a.find((x) => x.source === id).id} />
          ))}
        </Card>
      )}
      {index === 1 && !detail && <Table a={a} />}
      <KPIs a={a} series={series} />
      <div className="split">
        <Trend series={series} />
        <Channels a={a} />
      </div>
      <div className="split">
        <Funnel a={a} />
        <Insights a={a} />
      </div>
      {index === 0 && <Table a={a} />}
      <Table dimension="segment" heading="Audience insights" a={a} />
      {detail && (
        <>
          <Table a={a} dimension="channel" heading="Channels" />
          <Table a={a} dimension="message" heading="Creative" />
          <Table a={a} dimension="landing_page" heading="Landing pages" />
          <Feedback a={a} />
        </>
      )}
      <Card title="Metric definitions">
        {Object.entries(defs).map(([k, v]) => (
          <p key={k}>
            {k} · {String(v)}
          </p>
        ))}
        <p>
          Undated records are included in current totals. Missing measures are
          omitted. Totals assume consistent currency and attribution.
        </p>
      </Card>
    </>
  );
}
