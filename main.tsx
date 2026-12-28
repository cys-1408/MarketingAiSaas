import {Growth} from "./growth";
import { createRoot } from "react-dom/client";
import { useState, useEffect, useRef } from "react";
import { HashRouter, useLocation, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { useForm } from "react-hook-form";
import { z } from "zod";
import * as I from "lucide-react";
import { Button as B, Context, Field, Select, values, date } from "./ui";
import { Analytics } from "./analytics";
import { Tools } from "./tools";
import "@fontsource-variable/inter";
import "@xyflow/react/dist/style.css";
import "./style.css";
import { Campus } from "./campus";
import "./campus.css";
import { Landing, Welcome } from "./landing";
import "./landing.css";
const titles = [
  "Overview",
  "Campaign Intelligence",
  "Campaign Explorer",
  "Audience Insights",
  "Funnel Analytics",
  "AI Copilot",
  "Evidence Graph",
  "Customer Feedback",
  "Product Intelligence",
  "Data Sources",
  "Integrations",
  "Data Mapping & Review",
  "Experiments",
  "Content Studio",
  "Reports",
  "AI Model Settings",
  "Evaluation Center",
  "Activity & Audit Logs",
  "Team Management",
  "Settings",
  "Merchant Growth",
];
const icons = [
  I.LayoutDashboard,
  I.ChartNoAxesCombined,
  I.Compass,
  I.Users,
  I.Funnel,
  I.Sparkles,
  I.Network,
  I.MessagesSquare,
  I.Package,
  I.Database,
  I.Unplug,
  I.GitPullRequest,
  I.FlaskConical,
  I.PenTool,
  I.FileChartColumn,
  I.Cpu,
  I.ListChecks,
  I.History,
  I.UsersRound,
  I.Settings,
  I.TrendingUp,
];
const paths = titles.map(
  (t) => "/" + t.toLowerCase().replaceAll(" ", "-").replace("&", "and"),
);
const groups = {
  0: "Workspace",
  5: "Intelligence",
  9: "Workflows",
  15: "System",
};
const api = "/api/v1/";
async function request(path, p?, signal?, onChunk?) {
  let r = await fetch(api + path, {
    method: p === undefined ? "GET" : "POST",
    headers: { "X-Copilot": "1", "Content-Type": "application/json" },
    body: JSON.stringify(p),
    signal,
  });
  if (!r.ok) {
    let a = await r.json().catch(() => ({}));
    throw Error(
      typeof a.detail === "string"
        ? a.detail
        : a.detail?.[0]?.msg || "Request failed (" + r.status + ")",
    );
  }
  if (onChunk) {
    let reader = r.body.getReader(),
      decoder = new TextDecoder(),
      out = "";
    while (true) {
      let { done, value } = await reader.read();
      if (done) break;
      out += decoder.decode(value, { stream: true });
      onChunk(out);
    }
    return out;
  }
  return r.json();
}
function Logo() {
  return (
    <div className="logo">
      <I.Orbit size={29} color="#F3BF4C" strokeWidth={2.3} />
      <strong>Marketing Copilot</strong>
    </div>
  );
}
function Login({ done, initial, back, privateSignup }) {
  const code = new URLSearchParams(location.search).get("reset");
  const [mode, set] = useState(code ? "reset" : initial),
    [show, see] = useState(false),
    [busy, wait] = useState(false),
    [msg, say] = useState(""),
    { register, handleSubmit } = useForm();
  async function login(m, d: any = {}) {
    wait(true);
    say("");
    try {
      z.email().parse(d.email);
      let r = await request("auth/" + m, {
        ...d,
        code: m === "register" ? d.code || "" : code || "",
      });
      if (r.message) say(r.message);
      else {
        history.replaceState(null, "", location.pathname);
        done(r.workspace);
      }
    } catch (e) {
      say(e instanceof z.ZodError ? "Enter a valid email" : e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="login">
      <aside
        onPointerMove={(e) => {
          e.currentTarget.style.setProperty(
            "--look",
            (e.clientX / window.innerWidth) * 25 - 7 + "px",
          );
        }}
      >
        <Logo />
        <div className="orb">
          <motion.div
            animate={{ y: [0, -16, 0] }}
            transition={{ duration: 5, repeat: Infinity }}
            className="bot"
          >
            <div className="face">
              <i />
              <i />
            </div>
            <I.Sparkles size={50} />
          </motion.div>
        </div>
        <h1>
          See the story behind
          <br />
          every campaign.
        </h1>
        <p>Explore performance, trace evidence and plan your next test.</p>
      </aside>
      <form onSubmit={handleSubmit((d) => login(mode, d))}>
        <button type="button" className="link" onClick={back}>
          <I.ArrowLeft size={16} /> Back to home
        </button>
        <h1>
          {
            {
              login: "Welcome back",
              register: "Create your account",
              forgot: "Recover access",
              reset: "Set a new password",
            }[mode]
          }
        </h1>
        <p>Marketing Intelligence & Campaign Copilot</p>
        {mode === "register" && (
          <>
            <Field label="Full name" required {...register("name")} />
            <Field
              label="Workspace name"
              maxLength={80}
              required
              {...register("workspace")}
            />
          </>
        )}
        <Field
          label="Email address"
          type="email"
          required
          {...register("email")}
        />
        {mode === "register" && privateSignup && (
          <Field
            required
            label="Registration code"
            type="password"
            autoComplete="off"
            {...register("code")}
          />
        )}
        {mode !== "forgot" && (
          <div className="relative">
            <Field
              label="Password"
              placeholder="At least 10 characters"
              type={show ? "text" : "password"}
              required
              minLength={10}
              {...register("password")}
            />
            <button
              aria-label="Show password"
              type="button"
              className="eye"
              onClick={() => see(!show)}
            >
              {show ? <I.EyeOff /> : <I.Eye />}
            </button>
          </div>
        )}
        {mode === "login" && (
          <button type="button" className="link" onClick={() => set("forgot")}>
            Forgot password?
          </button>
        )}
        {msg && <p role="alert">{msg}</p>}
        <B disabled={busy} variant="default">
          {busy
            ? "Preparing workspace…"
            : {
                login: "Sign in",
                register: "Create workspace",
                forgot: "Send reset link",
                reset: "Reset password",
              }[mode]}{" "}
          <I.ArrowRight />
        </B>
        <button
          type="button"
          onClick={() => {
            say("");
            set(mode === "login" ? "register" : "login");
          }}
        >
          {mode === "login" ? "Create an account" : "Back to sign in"}
        </button>
      </form>
    </div>
  );
}
const iso = (x) => new Date(x).toISOString().slice(0, 10);
function App() {
  const [me, user] = useState<any>(),
    [w, space] = useState(localStorage.workspace),
    [state, update] = useState<any>(),
    [all, records] = useState<any[]>([]),
    [toast, notify] = useState(""),
    [panel, open] = useState(""),
    [slim, collapse] = useState(true),
    [dark, theme] = useState(localStorage.dark === "true"),
    [q, search] = useState(""),
    [days, range] = useState("30"),
    [f, filter] = useState<any>({}),
    [selected, inspect] = useState<any>(),
    [mobile, menu] = useState(false);
  const nav = useNavigate(),
    path = useLocation().pathname,
    index = Math.max(0, paths.indexOf("/" + path.split("/")[1])),
    detail = decodeURIComponent(path.split("/")[2] || ""),
    title = titles[index];
  const go = (i, d = "") => {
    nav(paths[i] + (d ? "/" + encodeURIComponent(d) : ""));
    open("");
    menu(false);
    window.scrollTo(0, 0);
  };
  const ref = useRef("");
  ref.current = w;
  function switchTo(id) {
    localStorage.workspace = id;
    ref.current = id;
    records([]);
    update(null);
    space(id);
    filter({});
    inspect(null);
    go(0);
  }
  async function init(id?) {
    try {
      let a = await request("me");
      user(a);
      let target =
        a.spaces.find((x) => x.id === (id || w))?.id || a.spaces[0].id;
      if (id || target !== w) switchTo(target);
    } catch {
      user(null);
    }
  }
  const call = (p, b?, signal?, stream?) =>
    request(w + "/" + p, b, signal, stream);
  async function refresh(force = false) {
    if (!w) return;
    try {
      let s = await call("state");
      if (w !== ref.current) return;
      if (
        force ||
        JSON.stringify(s.sources) !== JSON.stringify(state?.sources)
      ) {
        let data = [],
          batch;
        do {
          batch = await call("records?offset=" + data.length);
          data.push(...batch);
        } while (batch.length === 2000);
        if (w !== ref.current) return;
        records(data);
      }
      update(s);
    } catch (e) {
      notify(e.message);
      if (e.message.includes("session")) user(null);
    }
  }
  useEffect(() => {
    init();
  }, []);
  useEffect(() => {
    if (me && w) refresh(true);
  }, [w, me]);
  useEffect(() => {
    if (!state) return;
    let i = setInterval(
      () => refresh(),
      state.sources.some((s) => ["Processing", "Queued"].includes(s.status))
        ? 1300
        : 12000,
    );
    return () => clearInterval(i);
  }, [state, w]);
  useEffect(() => {
    let i = setTimeout(() => notify(""), 6000);
    return () => clearTimeout(i);
  }, [toast]);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.dark = dark;
  }, [dark]);
  useEffect(() => {
    function key(e) {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        open("Search");
      }
      if (e.key === "Escape") {
        open("");
        inspect(null);
        menu(false);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const [privateSignup, setPrivate] = useState(false);
  useEffect(() => {
    if (me === null)
      request("signup-policy")
        .then((x) => setPrivate(x.private))
        .catch(() => {});
  }, [me]);
  if (
    me === null &&
    !["/login", "/register"].includes(path) &&
    !new URLSearchParams(location.search).get("reset")
  )
    return (
      <Landing
        enter={(mode) => {
          nav("/" + mode);
          window.scrollTo(0, 0);
        }}
      />
    );
  if (me === null)
    return (
      <Login
        initial={path === "/register" ? "register" : "login"}
        privateSignup={privateSignup}
        back={() => {
          location.href = "/";
        }}
        done={(id) => {
          localStorage.removeItem("workspace");
          init(id || "first");
        }}
      />
    );
  if (!state || !me)
    return (
      <div className="empty">
        {toast || "Loading your workspace…"}{" "}
        <button onClick={() => location.reload()}>Reload</button>
      </div>
    );
  const ws = me.spaces.find((a) => a.id === w);
  if (!ws) return null;
  if (ws.role === "Owner" && !state.config.onboarded && !state.sources.length)
    return (
      <Welcome
        key={w}
        ws={ws}
        config={state.config}
        finish={async (data, destination) => {
          await call("actions/onboard", data);
          await init();
          go(destination);
          await refresh(true);
        }}
      />
    );

  async function act(path, p = {}, msg = "Saved") {
    try {
      let a = await call(path, p);
      await refresh();
      notify(a?.error || msg);
      return a;
    } catch (e) {
      notify(e.message);
    }
  }
  const end = days === "custom" ? f.end || iso(Date.now()) : iso(Date.now()),
    start =
      days === "custom"
        ? f.start || ""
        : days === "all"
          ? ""
          : iso(Date.now() - (+days - 1) * 86400000);
  const filters = { ...f, start, end },
    dims = ["campaign", "channel", "product", "segment", "source"];
  const base = all.filter((a) => dims.every((k) => !f[k] || a[k] === f[k])),
    data = base.filter((x) => !x.date || (x.date >= start && x.date <= end)),
    prev = base.filter(
      (x) =>
        x.date &&
        start &&
        x.date < start &&
        x.date >= iso(2 * Date.parse(start) - Date.parse(end) - 86400000),
    );
  const avatar = <b className="avatar">{me.name.slice(0, 2).toUpperCase()}</b>,
    issues = state.sources.filter((s) => s.status !== "Ready");
  const toggle = (x) => open(panel === x ? "" : x);
  return (
    <Context.Provider
      value={{
        ...state,
        w,
        me,
        ws,
        all,
        data,
        prev,
        filters,
        filter,
        go,
        call,
        act,
        notify,
        refresh,
        init,
        switchTo,
        inspect,
        detail,
        open,
      }}
    >
      <div
        className={
          "shell " +
          (index === 0 ? "overview " : "") +
          (slim ? "slim " : "") +
          (mobile ? "mobile" : "")
        }
      >
        {mobile && <div className="veil" onClick={() => menu(false)} />}
        <aside className="sidebar">
          <Logo />
          <button
            className="workspace"
            title={ws.name}
            onClick={() => toggle("Workspaces")}
          >
            <span className="square">{ws.name.slice(0, 1)}</span>
            <strong>{ws.name}</strong>
            <I.ChevronsUpDown />
          </button>
          <nav>
            {titles.map((t, i) => {
              let Icon = icons[i];
              return (
                <div key={t}>
                  {groups[i] && <h5>{groups[i]}</h5>}
                  <button
                    title={t}
                    onClick={() => go(i)}
                    className={i === index ? "active" : ""}
                  >
                    <Icon />
                    <span>{t}</span>
                    {i === 11 && issues.length > 0 && (
                      <small>{issues.length}</small>
                    )}
                  </button>
                </div>
              );
            })}
          </nav>
          <button className="profile" onClick={() => toggle("Profile")}>
            {avatar}
            <strong>
              {me.name}
              <small>{ws.role}</small>
            </strong>
            <I.MoreHorizontal />
          </button>
        </aside>
        <main>
          <header>
            <button
              title="Toggle navigation"
              onClick={() => (innerWidth <= 900 ? menu(true) : collapse(!slim))}
            >
              <I.PanelLeft />
            </button>
            {!index ? (
              <button
                className="campbrand"
                onClick={() => toggle("Workspaces")}
              >
                <I.Orbit />
                Marketing Copilot <span>{ws.name}</span>
                <I.ChevronDown />
              </button>
            ) : (
              <span className="crumb">
                Workspace <I.ChevronRight /> <b>{title}</b>
              </span>
            )}
            <div className="grow" />
            <button className="search" onClick={() => toggle("Search")}>
              <I.Search />
              <span>Search anything…</span>
              <kbd>⌘ K</kbd>
            </button>
            <button title="Sync status" onClick={() => toggle("Notifications")}>
              <I.RefreshCw className={issues.length ? "warn" : "good"} />
            </button>
            <button
              title={"Inference · " + state.model.status}
              onClick={() => go(15)}
            >
              <I.Cpu
                className={state.model.status === "Online" ? "good" : ""}
              />
            </button>
            <button title="Theme" onClick={() => theme(!dark)}>
              {dark ? <I.Sun /> : <I.Moon />}
            </button>
            <button
              className="relative"
              title="Notifications"
              onClick={() => toggle("Notifications")}
            >
              <I.Bell />
              {issues.length > 0 && <i className="dot" />}
            </button>
            <button onClick={() => toggle("Profile")}>{avatar}</button>
          </header>
          <div className="body" key={w + index}>
            {!index && (
              <Campus dark={dark} days={days} range={range} setDate={filter} />
            )}
            <div id="analytics" className="row intro">
              <div>
                <div className="flex items-center gap-3 flex-wrap">
                  <h1>
                    {index === 12 && detail
                      ? state.experiments.find((a) => a._id === detail)?.name ||
                        title
                      : index === 0
                        ? "Marketing Intelligence"
                        : detail || title}
                  </h1>
                </div>
                {!index && (
                  <p>
                    Understand campaign performance, discover customer intent,
                    and make evidence-backed decisions.
                  </p>
                )}
              </div>
              <div className="actions">
                {index !== 9 && (
                  <B onClick={() => go(9)}>
                    <I.Upload />
                    Upload Data
                  </B>
                )}
                <B
                  variant="default"
                  onClick={() => (index === 5 ? go(6) : go(5))}
                >
                  <I.Sparkles />
                  {index === 5 ? "Evidence Graph" : "Ask AI Copilot"}
                </B>
              </div>
            </div>
            {[0, 1, 2, 3, 4, 5, 6, 7, 8, 14].includes(index) && (
              <div className="row toolbar">
                <div className="actions">
                  <div className="range">
                    <I.CalendarDays />
                    <Select
                      value={days}
                      onChange={range}
                      options={["7", "30", "90", "all", "custom"].map((id) => ({
                        id,
                        name:
                          id === "all"
                            ? "All time"
                            : id === "custom"
                              ? "Custom range"
                              : "Last " + id + " days",
                      }))}
                    />
                  </div>
                  {days === "custom" &&
                    ["start", "end"].map((k) => (
                      <input
                        type="date"
                        key={k}
                        value={filters[k]}
                        onChange={(e) => filter({ ...f, [k]: e.target.value })}
                      />
                    ))}
                  <B onClick={() => toggle("Filters")}>
                    <I.SlidersHorizontal />
                    Filters {dims.filter((k) => f[k]).length || ""}
                  </B>
                  {dims.some((k) => f[k]) && (
                    <button onClick={() => filter({})}>Clear filters ×</button>
                  )}
                </div>
                <div className="actions">
                  {index === 0 && (
                    <>
                      <button onClick={() => go(10)}>
                        <I.Plug />
                        Connect Platform
                      </button>
                      <B onClick={() => go(14)}>
                        <I.FileDown />
                        Generate Report
                      </B>
                    </>
                  )}
                </div>
              </div>
            )}
            {index === 20 ? <Growth /> : index < 5 || index === 7 || index === 8 ? (
              <Analytics index={index} />
            ) : (
              <Tools index={index} />
            )}
          </div>
        </main>
        {(panel || selected) && (
          <div
            className="overlay"
            onMouseDown={(e) => {
              if (e.target === e.currentTarget) {
                open("");
                inspect(null);
              }
            }}
          >
            <section className="modal">
              <div className="row heading">
                <h3>{selected ? "Evidence record" : panel}</h3>
                <button
                  onClick={() => {
                    open("");
                    inspect(null);
                  }}
                >
                  <I.X />
                </button>
              </div>
              {selected ? (
                <>
                  <b>
                    {state.sources.find((s) => s._id === selected.source)?.name}{" "}
                    · version {selected.version} · record {selected.line}
                  </b>
                  {Object.entries(selected).map(([k, v]) => (
                    <p key={k}>
                      <strong>{k}</strong> {String(v)}
                    </p>
                  ))}
                </>
              ) : (
                <>
                  {panel === "Filters" && (
                    <>
                      {dims.map((k) => (
                        <label key={k}>
                          {k}
                          <Select
                            label={"All " + k + "s"}
                            value={f[k] || ""}
                            options={
                              k === "source"
                                ? state.sources.map((s) => ({
                                    id: s._id,
                                    name: s.name,
                                  }))
                                : values(all, k)
                            }
                            onChange={(v) => filter({ ...f, [k]: v })}
                          />
                        </label>
                      ))}
                      <B variant="default" onClick={() => open("")}>
                        Show {data.length} records
                      </B>
                    </>
                  )}
                  {panel === "Search" && (
                    <>
                      <input
                        autoFocus
                        placeholder="Pages, campaigns and evidence"
                        value={q}
                        onChange={(e) => search(e.target.value)}
                      />
                      {titles.map(
                        (t, i) =>
                          t.toLowerCase().includes(q.toLowerCase()) && (
                            <button key={t} onClick={() => go(i)}>
                              {t}
                            </button>
                          ),
                      )}
                      {q &&
                        all
                          .filter((a) =>
                            JSON.stringify(a)
                              .toLowerCase()
                              .includes(q.toLowerCase()),
                          )
                          .slice(0, 15)
                          .map((a) => (
                            <button key={a.id} onClick={() => inspect(a)}>
                              {a.campaign || a.document?.slice(0, 40)} · #
                              {a.line}
                            </button>
                          ))}
                    </>
                  )}
                  {panel === "Workspaces" && (
                    <>
                      {me.spaces.map((a) => (
                        <B
                          key={a.id}
                          onClick={() =>
                            a.id === w ? open("") : switchTo(a.id)
                          }
                        >
                          {a.name} · {a.role}
                        </B>
                      ))}
                      <button onClick={() => go(19)}>
                        Create or join workspace
                      </button>
                    </>
                  )}
                  {panel === "Notifications" && (
                    <>
                      <p>
                        {state.sources.length - issues.length} sources ready ·{" "}
                        {issues.length} pending or require attention
                      </p>
                      {issues.map((s) => (
                        <button
                          key={s._id}
                          onClick={() => go(s.status === "Review" ? 11 : 9)}
                        >
                          {s.name} · {s.status}
                        </button>
                      ))}
                      <button onClick={() => go(15)}>
                        Local inference · {state.model.status}
                      </button>
                    </>
                  )}
                  {panel === "Profile" && (
                    <>
                      <p>{me.email}</p>
                      <B onClick={() => go(19)}>Settings</B>
                      <B
                        onClick={async () => {
                          await request("auth/logout", {});
                          location.href = "/";
                        }}
                      >
                        Sign out
                      </B>
                    </>
                  )}
                </>
              )}
            </section>
          </div>
        )}
        {toast && (
          <button className="toast" onClick={() => notify("")}>
            {toast}
          </button>
        )}
      </div>
    </Context.Provider>
  );
}
createRoot(document.getElementById("root")!).render(
  <HashRouter>
    <App />
  </HashRouter>,
);
