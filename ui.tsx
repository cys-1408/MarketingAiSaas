import { Slot } from "radix-ui";
import { cva } from "class-variance-authority";
import { twMerge } from "tailwind-merge";
import { createContext, useContext, useState } from "react";
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:opacity-50",
  {
    variants: {
      variant: { default: "primary", outline: "secondary", ghost: "ghost" },
    },
  },
);
export function Button({
  asChild = false,
  variant = "outline",
  className = "",
  ...props
}: any) {
  const Comp = asChild ? Slot.Root : "button";
  return (
    <Comp
      className={twMerge(buttonVariants({ variant }), className)}
      {...props}
    />
  );
}
export const Context = createContext<any>({});
export const useApp = () => useContext(Context);
export const names: any = {
  spend: "Campaign spend",
  impressions: "Impressions",
  clicks: "Clicks",
  CVR: "Conversion rate",
  revenue: "Revenue",
  ROAS: "Return on ad spend",
  CAC: "Acquisition cost",
  active: "Active campaigns",
  CTR: "CTR",
  CPC: "CPC",
  purchases: "Purchases",
  sessions: "Sessions",
  leads: "Leads",
  new_customers: "New customers",
};
export const defs: any = {
  CVR: "Purchases ÷ clicks",
  CTR: "Clicks ÷ impressions",
  ROAS: "Revenue ÷ spend",
  CAC: "Spend ÷ new customers",
  CPC: "Spend ÷ clicks",
  active: "Distinct campaigns with activity",
};
export const money = ["revenue", "spend", "CAC", "CPC"];
export function fmt(k, x) {
  return x == null
    ? "—"
    : (money.includes(k) ? "$" : "") +
        Number(x).toLocaleString("en-US", { maximumFractionDigits: 2 }) +
        (["CTR", "CVR"].includes(k) ? "%" : k === "ROAS" ? "×" : "");
}
export function total(a) {
  let d: any = {};
  let campaigns = new Set();
  for (let x of a) {
    for (let k of [
      "impressions",
      "clicks",
      "sessions",
      "leads",
      "purchases",
      "revenue",
      "spend",
      "new_customers",
    ])
      if (x[k] != null) d[k] = (d[k] || 0) + x[k];
    if (
      x.campaign &&
      (x.impressions || x.clicks || x.spend || x.sessions || x.purchases)
    )
      campaigns.add(x.campaign);
  }
  d.active = campaigns.size;
  for (let [k, n, b] of [
    ["CVR", "purchases", "clicks"],
    ["CTR", "clicks", "impressions"],
    ["ROAS", "revenue", "spend"],
    ["CAC", "spend", "new_customers"],
    ["CPC", "spend", "clicks"],
  ])
    if (d[b] && d[n] != null)
      d[k] = (d[n] / d[b]) * (["CTR", "CVR"].includes(k) ? 100 : 1);
  return d;
}
export const values = (a, k): string[] =>
  Array.from(new Set<string>(a.map((x) => x[k]).filter(Boolean))).sort();
export const grouped = (a, k) =>
  values(a, k).map((name) => ({
    name,
    ...total(a.filter((x) => x[k] === name)),
  }));
export const date = (t) => new Date(t * 1000).toLocaleString();
export function download(name, s) {
  let a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([s]));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function Card({ title, action, children, className = "" }: any) {
  return (
    <section className={className}>
      {title && (
        <div className="row heading">
          <h3>{title}</h3>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function Field({ label, ...p }: any) {
  return (
    <label>
      {label}
      <input {...p} />
    </label>
  );
}
export function Select({ options, value, onChange, label, ...p }: any) {
  return (
    <select
      aria-label={label || "Select"}
      {...p}
      value={value}
      onChange={(e) => onChange?.(e.target.value)}
    >
      {label && <option value="">{label}</option>}
      {options.map((o) => (
        <option key={o.id || o} value={o.id || o}>
          {o.name || o}
        </option>
      ))}
    </select>
  );
}
export function Form({ fields, send, submit = "Save", defaults = {} }: any) {
  const [busy, set] = useState(false);
  return (
    <form
      className="fields"
      onSubmit={async (e) => {
        e.preventDefault();
        set(true);
        try {
          await send(Object.fromEntries(new FormData(e.currentTarget)));
        } finally {
          set(false);
        }
      }}
    >
      {fields.map((f) => {
        let [name, type] = f.split(":");
        return (
          <Field
            key={f}
            name={name}
            label={name.replaceAll("_", " ")}
            required
            type={type || "text"}
            defaultValue={defaults[name]}
          />
        );
      })}
      <Button disabled={busy} variant="default">
        {busy ? "Working…" : submit}
      </Button>
    </form>
  );
}
export function Citation({ id }: any) {
  const { all, sources, inspect } = useApp();
  let a = all.find((x) => x.id === id);
  return a ? (
    <button className="link" onClick={() => inspect(a)}>
      {sources.find((s) => s._id === a.source)?.name} · v{a.version} · #{a.line}
    </button>
  ) : (
    <small>Evidence unavailable</small>
  );
}
export function Empty() {
  return <p className="empty">No records match this view.</p>;
}
