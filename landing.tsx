import { useEffect, useRef, useState } from "react";
import * as I from "lucide-react";
import { Field } from "./ui";

function Brand() {
  return (
    <div className="mcBrand">
      <I.Orbit size={32} strokeWidth={2.3} />
      Marketing Copilot
    </div>
  );
}

function Miniature({ step = 0, night = false }) {
  const host = useRef<HTMLDivElement>(null);
  const [failed, fail] = useState(false);
  const target = useRef(0);
  target.current = step;
  useEffect(() => {
    let dead = false,
      dispose = () => {};
    Promise.all([import("three"), import("./district")])
      .then(([T, { district }]) => {
        if (dead) return;
        const el = host.current,
          renderer = new T.WebGLRenderer({
            alpha: true,
            antialias: true,
            powerPreference: "low-power",
          });
        renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6));
        renderer.shadowMap.enabled = true;
        renderer.shadowMap.autoUpdate = false;
        renderer.shadowMap.needsUpdate = true;
        renderer.shadowMap.type = T.PCFShadowMap;
        const scene = district(night, true);
        const camera = new T.OrthographicCamera(-14, 14, 11, -11, 0.1, 120);
        const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
        let frame = 0,
          angle = 0.64,
          last = -10,
          visible = false,
          previous = 0;
        function draw(time: number) {
          if (!visible || dead) return;
          frame = requestAnimationFrame(draw);
          if (time - previous < 33) return;
          previous = time;
          const next = night
            ? [0.64, 1.8, 3.6, 5.8][target.current]
            : 0.64 + (reduced ? 0 : Math.min(1, scrollY / innerHeight) * 0.85);
          angle = reduced ? next : angle + (next - angle) * 0.12;
          if (Math.abs(last - angle) < 0.0005) return;
          last = angle;
          camera.position.set(32 * Math.sin(angle), 26, 32 * Math.cos(angle));
          camera.lookAt(0, 0.65, 0);
          renderer.render(scene, camera);
        }
        const size = new ResizeObserver(() => {
          const w = el.clientWidth,
            h = el.clientHeight;
          if (!w || !h) return;
          renderer.setSize(w, h);
          camera.top = (14 * h) / w;
          camera.bottom = -camera.top;
          camera.updateProjectionMatrix();
          last = -10;
        });
        size.observe(el);
        const watch = new IntersectionObserver(([entry]) => {
          visible = entry.isIntersecting;
          cancelAnimationFrame(frame);
          if (visible) frame = requestAnimationFrame(draw);
        });
        watch.observe(el);
        el.append(renderer.domElement);
        dispose = () => {
          cancelAnimationFrame(frame);
          watch.disconnect();
          size.disconnect();
          renderer.domElement.remove();
          scene.traverse((obj: any) => {
            obj.geometry?.dispose();
            obj.material?.dispose();
            obj.shadow?.dispose();
          });
          renderer.dispose();
        };
      })
      .catch(() => {
        if (!dead) fail(true);
      });
    return () => {
      dead = true;
      dispose();
    };
  }, [night]);
  return (
    <div
      className="miniature"
      ref={host}
      role="img"
      aria-label="A miniature campaign campus with a central megaphone, email, search, social, video and store buildings"
    >
      {failed && (
        <div className="mcFallback">
          <I.Megaphone size={112} />
          {[I.Mail, I.Search, I.Store, I.MessageCircle].map((Icon, i) => (
            <span key={i}>
              <Icon size={32} />
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

const workflow = [
  [
    "Bring in your data",
    "Upload a campaign export, a product brief or customer feedback. You can also connect a marketing account.",
    I.FolderUp,
  ],
  [
    "Check the numbers",
    "Review column mappings and compare spend, purchases and revenue across channels in the 3D dashboard.",
    I.ChartColumn,
  ],
  [
    "Ask your copilot",
    "Investigate a change in performance. Follow the citations back to the files and records behind the answer.",
    I.Sparkles,
  ],
  [
    "Plan your next test",
    "Turn approved product facts and brand guidelines into two draft variants. Choose a success metric before you launch.",
    I.FlaskConical,
  ],
] as const;
export function Landing({ enter }) {
  const [step, choose] = useState(0);
  const how = useRef<HTMLDivElement>(null),
    integrations = useRef<HTMLDivElement>(null);
  function jump(ref) {
    ref.current.scrollIntoView({
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
  }
  const create = () => enter("register");
  return (
    <div className="mcHome">
      <div className="mcLight">
        <div className="mcTop mcWidth">
          <Brand />
          <div className="mcLinks">
            <button onClick={() => jump(how)}>How it works</button>
            <button onClick={() => jump(integrations)}>Integrations</button>
          </div>
          <button onClick={() => enter("login")}>Sign in</button>
          <button className="mcAction" onClick={create}>
            Get started <I.ArrowUpRight size={17} />
          </button>
        </div>
        <div className="mcHero mcWidth">
          <div className="mcIntro">
            <div className="mcTag">
              <I.Sparkles size={16} /> Marketing intelligence
            </div>
            <h1>
              See the story
              <br />
              behind every
              <br />
              <em>
                campaign.
                <svg
                  viewBox="0 0 400 24"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  <path d="M4 19 Q172 -7 395 12 Q183 6 4 23Z" fill="#f3bf4c" />
                </svg>
              </em>
            </h1>
            <p>
              Bring your channels into one 3D workspace. See what drives sales
              and ask your local AI copilot where to focus next.
            </p>
            <div className="mcRow">
              <button className="mcAction" onClick={create}>
                Create workspace <I.ArrowRight size={19} />
              </button>
              <button onClick={() => jump(how)}>
                How it works <I.ArrowDown size={17} />
              </button>
            </div>
          </div>
          <div className="mcArt">
            <Miniature />
            <div className="mcChip mcEmail">
              <I.Mail />
              Email
            </div>
            <div className="mcChip mcSearch">
              <I.Search />
              Search
            </div>
            <div className="mcChip mcSocial">
              <I.MessagesSquare />
              Social
            </div>
          </div>
        </div>
        <div className="mcBand mcWidth" ref={integrations}>
          <span>Connect your tools</span>
          {[
            [I.ChartNoAxesColumnIncreasing, "Google Analytics"],
            [I.Triangle, "Google Ads"],
            [I.Infinity, "Meta Ads"],
            [I.Network, "HubSpot"],
            [I.Mail, "Mailchimp"],
          ].map(([Icon, name]: any) => (
            <b key={name}>
              <Icon />
              {name}
            </b>
          ))}
        </div>
      </div>
      <div className="mcStory mcWidth" ref={how}>
        <div>
          <div className="mcTag">How it works</div>
          <h2>
            From raw data
            <br />
            to a <em>clear next step.</em>
          </h2>
          {workflow.map(([title, detail, Icon], i) => (
            <button
              key={title}
              className="mcStep"
              aria-expanded={i === step}
              onClick={() => choose(i)}
            >
              <span>0{i + 1}</span>
              <div>
                <strong>{title}</strong>
                {i === step && <p>{detail}</p>}
              </div>
              <Icon size={22} />
            </button>
          ))}
        </div>
        <div className="mcNight">
          <Miniature night step={step} />
          <span>Campaign campus &nbsp; / &nbsp; 0{step + 1} of 04</span>
        </div>
      </div>
      <div className="mcEnd">
        <h2>Start with one campaign.</h2>
        <button className="mcAction" onClick={create}>
          Create workspace <I.ArrowRight size={18} />
        </button>
      </div>
    </div>
  );
}

export function Welcome({ ws, config, finish }) {
  const [next, setNext] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const form = useRef<HTMLFormElement>(null);
  async function save(destination) {
    setBusy(true);
    setError("");
    try {
      await finish(Object.fromEntries(new FormData(form.current)), destination);
    } catch (e) {
      setError(e.message);
      setNext(false);
      setBusy(false);
    }
  }
  return (
    <div className="mcSetup">
      <Brand />
      <form
        ref={form}
        onSubmit={(e) => {
          e.preventDefault();
          if (!next) {
            setNext(true);
            setError("");
          }
        }}
      >
        <div className="mcTag">
          Workspace setup &nbsp; / &nbsp; {next ? "02" : "01"} of 02
        </div>
        <div hidden={next}>
          <h1>Tell us about your business</h1>
          <p>
            Only your workspace name is required. You can edit these details in
            Settings.
          </p>
          <Field
            label="Workspace name"
            name="name"
            required
            maxLength={80}
            defaultValue={ws.name}
          />
          <Field
            label="Website domain"
            name="domain"
            placeholder="company.com"
            maxLength={253}
            defaultValue={config.domain}
          />
          <Field
            label="Industry"
            name="industry"
            placeholder="Retail, software, travel…"
            maxLength={80}
            defaultValue={config.industry}
          />
          <Field
            label="Main marketing goal"
            name="goal"
            placeholder="Grow online sales"
            maxLength={120}
            defaultValue={config.goal}
          />
          {error && <p role="alert">{error}</p>}
          <button className="mcAction" type="submit">
            Continue <I.ArrowRight size={18} />
          </button>
        </div>
        {next && (
          <div>
            <h1>Add your first file</h1>
            <p>
              Start with a campaign export, customer feedback or a product
              brief. You can upload more files any time in Data Sources.
            </p>
            <button
              disabled={busy}
              type="button"
              className="mcUpload"
              onClick={() => save(9)}
            >
              <I.FolderUp size={42} />
              <strong>Upload files now</strong>
              <span>Open Data Sources to browse or drop files</span>
              <small>CSV, XLSX, PDF, DOCX and more · 10 MB per file</small>
            </button>
            <button
              type="button"
              className="mcAction"
              disabled={busy}
              onClick={() => save(0)}
            >
              Upload later <I.ArrowRight size={18} />
            </button>
            <button
              type="button"
              disabled={busy}
              className="mcBack"
              onClick={() => setNext(false)}
            >
              Back to workspace details
            </button>
          </div>
        )}
      </form>
    </div>
  );
}
