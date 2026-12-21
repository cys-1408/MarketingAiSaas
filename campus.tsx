import { useEffect, useRef, useState } from "react";
import { useApp, fmt, total, values, Select, Button as B } from "./ui";
import * as I from "lucide-react";
const labels = [
  "Campaign hub",
  "Email",
  "Social media",
  "Search",
  "Display",
  "Storefront",
];
const icons = [
  I.Megaphone,
  I.Mail,
  I.MessagesSquare,
  I.Search,
  I.MonitorPlay,
  I.Store,
];
const steps = ["impressions", "clicks", "sessions", "leads", "purchases"];
const symbols = [
  I.Eye,
  I.MousePointerClick,
  I.Users,
  I.ContactRound,
  I.ShoppingBag,
];
function match(x, i) {
  const c = x.channel || "";
  return [
    true,
    /mail/i.test(c),
    /social|facebook|instagram|linkedin|tiktok/i.test(c),
    /search|organic|cpc|ppc/i.test(c),
    /display|video|banner/i.test(c),
    x.purchases != null || x.revenue != null,
  ][i];
}
export function Campus({ dark, days, range, setDate }) {
  const { data, all, prev, sources, go, open, filters, model } = useApp(),
    [index, select] = useState(0),
    [failed, error] = useState(false),
    [hide, toggle] = useState(innerWidth <= 900);
  const el = useRef<HTMLDivElement>(null),
    anchors = useRef<HTMLButtonElement[]>([]),
    command = useRef<(v: string) => void>(() => {}),
    selected = useRef(index);
  selected.current = index;
  const stats = total(data),
    past = total(prev),
    list = data.filter((x) => match(x, index)),
    m = total(list),
    Icon = icons[index],
    available = all.length > 0;
  const active = labels.map((_, i) => data.some((x) => match(x, i))).join(",");
  const activity = useRef<number[]>([]);
  activity.current = labels.map((_, i) =>
    data.filter((x) => match(x, i)).reduce((n, x) => n + (x.clicks || 0), 0),
  );
  useEffect(() => {
    let dead = false,
      dispose = () => {};
    Promise.all([
      import("three"),
      import("./district"),
      import("three/examples/jsm/controls/OrbitControls.js"),
    ])
      .then(([T, { district, locations }, { OrbitControls }]) => {
        if (dead || !el.current) return;
        const target = el.current,
          renderer = new T.WebGLRenderer({
            antialias: true,
            alpha: true,
            powerPreference: "low-power",
          });
        renderer.shadowMap.enabled = true;
        renderer.shadowMap.type = T.PCFShadowMap;
        renderer.setPixelRatio(Math.min(1.5, devicePixelRatio));
        const canvas = renderer.domElement;
        target.appendChild(canvas);
        const scene = district(dark),
          cam = new T.OrthographicCamera(-15, 15, 12, -12, 0.1, 130);
        const controls = new OrbitControls(cam, canvas);
        controls.minZoom = 0.55;
        controls.maxZoom = 3.5;
        controls.minPolarAngle = 0.38;
        controls.maxPolarAngle = 1.34;
        controls.enableZoom = false;
        const heading = new T.Vector3(19, 23, 31);
        const halo = new T.Mesh(
          new T.RingGeometry(1, 1.044, 80),
          new T.MeshBasicMaterial({ color: 0xe9a72c, side: T.DoubleSide }),
        );
        halo.rotation.x = -Math.PI / 2;
        scene.add(halo);
        const signals = locations.slice(1).map(([x, z]) => {
          const group = new T.Group();
          for (let i = 0; i < 5; i++) {
            const m = new T.Mesh(
              new T.SphereGeometry(0.087, 10, 8),
              new T.MeshBasicMaterial({ color: 0xffb526 }),
            );
            group.add(m);
          }
          scene.add(group);
          return group;
        });
        const hits = locations.map(([x, z], i) => {
          let h = i === 0 ? 5.4 : 3.55;
          const mesh = new T.Mesh(
            new T.BoxGeometry(i ? 3.6 : 5, h, i ? 3 : 5),
            new T.MeshBasicMaterial({ visible: false }),
          );
          mesh.position.set(x, h / 2, z);
          scene.add(mesh);
          return mesh;
        });
        const ray = new T.Raycaster(),
          pointer = new T.Vector2();
        function pick(e) {
          let rect = canvas.getBoundingClientRect();
          pointer.set(
            ((e.clientX - rect.left) / rect.width) * 2 - 1,
            1 - ((2 * (e.clientY - rect.top)) / rect.height) * 2,
          );
          ray.setFromCamera(pointer, cam);
          return hits.indexOf(
            ray.intersectObjects(hits, false)[0]?.object as any,
          );
        }
        let begin = [0, 0],
          w = 0,
          h = 0,
          frame = 0;
        canvas.onpointerdown = (e) => {
          begin = [e.clientX, e.clientY];
        };
        canvas.onpointermove = (e) => {
          if (!e.buttons)
            canvas.style.cursor = pick(e) >= 0 ? "pointer" : "grab";
        };
        canvas.onclick = (e) => {
          if (Math.hypot(e.clientX - begin[0], e.clientY - begin[1]) < 6) {
            let i = pick(e);
            if (i >= 0) {
              select(i);
              toggle(false);
            }
          }
        };
        function render() {
          if (dead || !w) return;
          let idx = selected.current;
          halo.position.set(locations[idx][0], 0.16, locations[idx][1]);
          halo.scale.setScalar(idx ? 2.52 : 3.74);
          const counts = activity.current;
          signals.forEach((group, i) => {
            let [x, z] = locations[i + 1],
              n = counts[i + 1],
              size = Math.hypot(x, z);
            group.children.forEach((dot, j) => {
              dot.visible =
                n > 0 && j < Math.ceil((5 * n) / Math.max(1, counts[0]));
              let t = (performance.now() / 3200 + j * 0.2) % 1;
              if (matchMedia("(prefers-reduced-motion: reduce)").matches)
                t = j * 0.2;
              const dist = 3.13 + (size - 4.8) * (i === 4 ? t : 1 - t);
              dot.position.set((x / size) * dist, 0.32, (z / size) * dist);
            });
          });
          renderer.render(scene, cam);
          locations.forEach(([x, z], i) => {
            const b = anchors.current[i];
            if (!b) return;
            const p = new T.Vector3(
              x,
              i === 3 ? 4.95 : 0.1,
              z + (i === 3 ? 0 : i ? 1.72 : 3.59),
            ).project(cam);
            b.style.left = (p.x + 1) * 50 + "%";
            b.style.top = (1 - p.y) * 50 + "%";
            b.style.visibility = p.z > 1 || p.z < -1 ? "hidden" : "visible";
          });
        }
        const redraw = () => {
          cancelAnimationFrame(frame);
          frame = requestAnimationFrame(render);
        };
        controls.addEventListener("change", redraw);
        function resize() {
          w = target.clientWidth;
          h = target.clientHeight;
          if (!w || !h) return;
          const small = innerWidth <= 900 || w < 860,
            scale = Math.min(
              (w - (small ? 12 : 235)) / 23,
              (h - (small ? 110 : 155)) / 15.7,
            );
          let dx = small ? 0 : 108 / scale,
            dy = (small ? 28 : 12) / scale;
          cam.left = -w / 2 / scale + dx;
          cam.right = w / 2 / scale + dx;
          cam.top = h / 2 / scale + dy;
          cam.bottom = -h / 2 / scale + dy;
          cam.updateProjectionMatrix();
          renderer.setSize(w, h);
          redraw();
        }
        const observer = new ResizeObserver(resize);
        observer.observe(target);
        command.current = (v) => {
          if (v === "home") {
            cam.zoom = 1;
            controls.target.set(0, 1.17, 0);
            cam.position.copy(heading).add(controls.target);
          }
          if (v === "in" || v === "out")
            cam.zoom = T.MathUtils.clamp(
              cam.zoom * (v === "in" ? 1.2 : 1 / 1.2),
              0.55,
              3.5,
            );
          if (v === "rotate")
            cam.position
              .sub(controls.target)
              .applyAxisAngle(new T.Vector3(0, 1, 0), Math.PI / 4)
              .add(controls.target);
          if (v === "focus") {
            let [x, z] = locations[selected.current];
            cam.position.sub(controls.target);
            controls.target.set(x, 1.65, z);
            cam.position.add(controls.target);
            cam.zoom = 1.8;
          }
          cam.updateProjectionMatrix();
          controls.update();
          redraw();
        };
        command.current("home");
        resize();
        let onscreen = true;
        const viewport = new IntersectionObserver((entries) => {
          onscreen = entries[0].isIntersecting;
        });
        viewport.observe(target);
        renderer.shadowMap.autoUpdate = false;
        renderer.shadowMap.needsUpdate = true;
        const timer = setInterval(() => {
          if (
            onscreen &&
            !document.hidden &&
            activity.current[0] &&
            !matchMedia("(prefers-reduced-motion: reduce)").matches
          )
            redraw();
        }, 65);
        dispose = () => {
          clearInterval(timer);
          viewport.disconnect();
          observer.disconnect();
          cancelAnimationFrame(frame);
          controls.dispose();
          scene.traverse((o: any) => {
            o.geometry?.dispose();
            o.material?.dispose();
            o.shadow?.dispose();
          });
          renderer.dispose();
          canvas.remove();
        };
      })
      .catch((e) => {
        console.error(e);
        if (!dead) error(true);
      });
    return () => {
      dead = true;
      dispose();
    };
  }, [dark]);
  useEffect(() => command.current("update"), [index, active, data.length]);
  const scroll = () =>
    document
      .getElementById("analytics")
      ?.scrollIntoView({ behavior: "smooth" });
  const actions = [
    ["in", "Zoom in", I.Plus],
    ["out", "Zoom out", I.Minus],
    ["rotate", "Rotate", I.RotateCw],
    ["focus", "Focus selection", I.Focus],
    ["home", "Reset view", I.House],
  ];
  return (
    <div className="campus">
      <div
        className="world"
        ref={el}
        aria-label="3D campaign map. Drag to orbit, right drag to pan."
      />
      <div className={"maplabels " + (failed ? "flat" : "")}>
        {labels.map((s, i) => (
          <button
            ref={(b) => {
              anchors.current[i] = b;
            }}
            onClick={() => {
              select(i);
              toggle(false);
            }}
            className={index === i ? "chosen" : ""}
            key={s}
          >
            {active.split(",")[i] === "true" && <i />}
            {s}
          </button>
        ))}
      </div>
      <div className="mapstats">
        {[
          ["spend", "Campaign spend", I.Wallet],
          ["clicks", "Total clicks", I.MousePointerClick],
          ["revenue", "Revenue", I.CircleDollarSign],
        ].map(([key, title, Glyph]: any) => {
          let diff =
            past[key] && stats[key] != null
              ? 100 * (stats[key] / past[key] - 1)
              : null;
          return (
            <button key={key} onClick={scroll}>
              <em>
                <Glyph />
              </em>
              <div>
                {title}
                <strong>{fmt(key, stats[key])}</strong>
                <small>
                  {diff == null
                    ? stats[key] != null
                      ? "No comparison"
                      : "Awaiting data"
                    : (diff > 0 ? "+" : "") + diff.toFixed(1) + "% vs prior"}
                </small>
              </div>
            </button>
          );
        })}
      </div>
      <div className="maptools">
        {!failed &&
          actions.map(([value, title, Glyph]: any) => (
            <button
              key={value}
              title={title}
              aria-label={title}
              onClick={() => command.current(value)}
            >
              <Glyph />
            </button>
          ))}
        <button title="Filters" onClick={() => open("Filters")}>
          <I.SlidersHorizontal />
        </button>
      </div>
      {hide ? (
        <button className="showInfo" onClick={() => toggle(false)}>
          <Icon />
          {labels[index]} <I.PanelRightOpen />
        </button>
      ) : (
        <section className="mapinfo">
          <div className="row">
            <em>
              <Icon />
            </em>
            <div className="grow">
              <h3>{labels[index]}</h3>
              <small>
                {list.length
                  ? list.length.toLocaleString() + " filtered records"
                  : available
                    ? "No matching records"
                    : "No data connected"}
              </small>
            </div>
            <button title="Minimize" onClick={() => toggle(true)}>
              <I.X />
            </button>
          </div>
          <div className="mapdate">
            <I.CalendarDays />
            <Select
              value={days}
              onChange={(v) => {
                range(v);
                if (v === "custom") scroll();
              }}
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
            <button onClick={() => open("Filters")} title="Filter records">
              <I.ListFilter />
            </button>
          </div>
          {Object.keys(filters).some(
            (k) => !["start", "end"].includes(k) && filters[k],
          ) && (
            <button className="link" onClick={() => setDate({})}>
              Clear active filters ×
            </button>
          )}
          {["active", "impressions", "CTR", "CVR", "ROAS"].map((k, i) => (
            <div className="mapmetric" key={k}>
              <span>
                {
                  [
                    "Active campaigns",
                    "Impressions",
                    "Click-through rate",
                    "Conversion rate",
                    "Return on ad spend",
                  ][i]
                }
              </span>
              <b>{fmt(k, list.length ? m[k] : null)}</b>
            </div>
          ))}
          <div className="mapbuttons">
            <B onClick={() => go(9)}>
              <I.Upload />
              Upload
            </B>
            <B variant="default" onClick={() => go(available ? 5 : 10)}>
              {available ? (
                <>
                  <I.Sparkles />
                  Ask AI
                </>
              ) : (
                <>
                  <I.Plug />
                  Connect
                </>
              )}
            </B>
          </div>
        </section>
      )}
      <section className="journey">
        <div className="row">
          <h3>Conversion journey</h3>
          <button className="link" onClick={() => go(4)}>
            Funnel analytics <I.ArrowUpRight />
          </button>
        </div>
        <div className="pathway">
          {steps.map((k, i) => {
            let Glyph = symbols[i];
            return (
              <button key={k} onClick={() => go(4)}>
                <em className={m[k] != null ? "has" : ""}>
                  <Glyph />
                </em>
                <small>{k}</small>
                <b>{fmt(k, m[k])}</b>
              </button>
            );
          })}
        </div>
      </section>
      <section className="sourcesPanel">
        <div className="row">
          <h3>Workspace activity</h3>
          <button onClick={() => go(17)} title="Audit logs">
            <I.ArrowUpRight />
          </button>
        </div>
        <button onClick={() => go(9)}>
          <I.Database />
          Data sources
          <b>{sources.filter((a) => a.status === "Ready").length} ready</b>
        </button>
        <button onClick={() => go(15)}>
          <I.Cpu />
          Local model<b>{model.status}</b>
        </button>
        <button onClick={scroll}>
          <I.ChartNoAxesCombined />
          View analytics
          <I.ChevronDown />
        </button>
      </section>
    </div>
  );
}
