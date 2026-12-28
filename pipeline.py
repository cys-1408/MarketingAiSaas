import csv, io, re, math, json, hashlib, zipfile
from datetime import date, datetime
from db import *

STAGES = "Registration|File inspection|Format detection|Classification|Extraction|Schema inspection|Field mapping|Type validation|Entity resolution|Deduplication|Normalization|Persistence|Document chunking|Embeddings|Vector indexing|BM25 indexing|Graph construction|Quality validation|Publication".split(
    "|"
)
FORMATS = "csv tsv xlsx pdf docx md markdown txt html json".split()
NUM = "spend impressions clicks sessions leads purchases revenue new_customers".split()
FIELDS = (
    "date campaign ga4_campaign_id customer_ref channel product segment message landing_page attribution feedback document".split()
    + NUM
)
ALIASES = dict(
    cost="spend",
    ad_spend="spend",
    campaign_name="campaign",
    orders="purchases",
    review="feedback",
    comment="feedback",
    day="date",
    sales_revenue="revenue",
    text="document",
    audience="segment",
)


def extract(raw, ext):
    b = io.BytesIO(raw)
    if ext in ("xlsx", "docx"):
        if sum(x.file_size for x in zipfile.ZipFile(b).infolist()) > 40000000:
            raise ValueError("Expanded file exceeds 40 MB")
        b.seek(0)
    if ext == "xlsx":
        import openpyxl

        sheet = openpyxl.load_workbook(b, read_only=True, data_only=True).active
        src = sheet.values
        keys = list(map(str, next(src)))
        if len(set(keys)) != len(keys):
            raise ValueError("Duplicate headers")
        return [dict(zip(keys, x)) for x in src if any(x)]
    if ext == "pdf":
        from pypdf import PdfReader

        text = "\n\n".join(p.extract_text() for p in PdfReader(b).pages)
    elif ext == "docx":
        import docx

        doc = docx.Document(b)
        text = "\n\n".join(
            [p.text for p in doc.paragraphs]
            + [" | ".join(c.text for c in r.cells) for t in doc.tables for r in t.rows]
        )
    else:
        text = raw.decode("utf-8-sig")
    if ext in ["csv", "tsv"]:
        src = csv.DictReader(io.StringIO(text), delimiter="," if ext == "csv" else "\t")
        if not src.fieldnames or len(set(src.fieldnames)) != len(src.fieldnames):
            raise ValueError("Check column headers")
        return list(src)
    if ext == "json":
        data = json.loads(text)
        return data if isinstance(data, list) else [data]
    if ext == "html":
        from bs4 import BeautifulSoup

        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    return [{"document": text.strip()}] if text.strip() else []


def chunks(x):
    if "document" not in x:
        return [x]
    parts = []
    buf = ""
    for p in re.split(r"\n+|(?<=[.!?])\s+", x["document"]):
        if len(buf) + len(p) > 850 and buf:
            parts.append(buf)
            buf = ""
        while len(p) > 900:
            parts.append(p[:900])
            p = p[900:]
        buf = (buf + " " + p).strip()
    return [
        {
            **{k: v for k, v in x.items() if not i or k not in NUM + ["feedback"]},
            "document": s,
        }
        for i, s in enumerate(parts + [buf])
        if s
    ]


def tok(s):
    return re.findall(r"\w+", s.lower())


def embed(text):
    v = [0] * 256
    for word in tok(text):
        if word in ("shipping", "shipment", "arrive", "delivery", "dispatch"):
            word = "delivery"
        d = hashlib.sha256(word.encode()).digest()
        v[d[0]] += 1 if d[1] % 2 else -1
    norm = math.sqrt(sum(x * x for x in v)) or 1
    return [round(x / norm, 6) for x in v]


def validate(k, v):
    if k in NUM:
        n = float(str(v).replace(",", "").replace("$", ""))
        if (
            not math.isfinite(n)
            or n < 0
            or (k not in ["spend", "revenue"] and not n.is_integer())
        ):
            raise ValueError()
        return round(n, 2)
    if k == "date":
        return date.fromisoformat(str(v)[:10]).isoformat()
    if isinstance(v, (list, dict)):
        raise ValueError()
    return str(v).strip()


def classify(x):
    if f := x.get("feedback"):
        low = f.lower()
        x["topic"] = next(
            (
                a
                for a, b in [
                    ("Delivery", "shipping|delivery|arrive"),
                    ("Price", "price|expensive|cost"),
                    ("Fit", "fit|size"),
                    ("Quality", "quality|broken|material"),
                ]
                if re.search(b, low)
            ),
            "Other",
        )
        x["sentiment"] = (
            "Negative"
            if re.search("bad|late |unclear|broken|expensive|too high|poor|hate", low)
            else "Positive"
            if re.search(r"\blove|great|excellent|perfect", low)
            else "Neutral"
        )
        x["question"] = "?" in f
        if x["question"] or x["sentiment"] == "Negative":
            x["objection"] = x["topic"]
    return x


def relations(x):
    c = "Campaign · " + x.get("campaign", "Unassigned")
    for k in [
        "channel",
        "message",
        "segment",
        "product",
        "landing_page",
        "feedback",
        "document",
    ]:
        if k in x:
            yield c, k.title() + " · " + x[k][:120], "Direct"
    if "feedback" in x and "objection" in x:
        yield (
            "Feedback · " + x["feedback"][:120],
            "Objection · " + x["topic"],
            "Inferred",
        )
    for metric in NUM:
        if metric in x:
            yield c, "Metric · " + metric.replace("_", " ").title(), "Direct"
    for left, right in [
        ("channel", "message"),
        ("message", "product"),
        ("product", "segment"),
        ("segment", "feedback"),
        ("product", "feedback"),
    ]:
        if x.get(left) and x.get(right):
            yield (
                left.title() + " · " + x[left][:120],
                right.title() + " · " + x[right][:120],
                "Direct",
            )


def run(w, id):
    with Session() as db:
        s = get(db, Source, w, id)
        if not s or s.status != "Queued":
            return
        from sqlalchemy import update

        if not db.execute(
            update(Source)
            .where(Source.id == id, Source.w == w, Source.status == "Queued")
            .values(status="Processing")
        ).rowcount:
            return
        j = add(db, Job, w, source=id, version=s.version)
        db.commit()

        def stage(n):
            db.flush()
            db.refresh(s)
            if s.status == "Cancelled":
                raise InterruptedError()
            s.stage = n
            add(db, Stage, w, job=j.id, stage=n)
            db.commit()

        try:
            stage(1)
            if not s.raw or len(s.raw) > 10000000:
                raise ValueError("Expected 1 byte to 10 MB")
            stage(2)
            ext = s.name.split(".")[-1].lower()
            if ext not in FORMATS:
                raise ValueError("Unsupported format")
            stage(3)
            s.data = {
                **s.data,
                "type": "Table"
                if ext in ["csv", "tsv", "xlsx", "json"]
                else "Document",
            }
            stage(4)
            raw = extract(s.raw, ext)
            if (
                not raw
                or len(raw) > 10000
                or not all(isinstance(a, dict) and None not in a for a in raw)
            ):
                raise ValueError("Expected 1–10,000 records with named fields")
            stage(5)
            keys = list(dict.fromkeys(k for a in raw for k in a))
            stage(6)
            if len(keys) > 150:
                raise ValueError("Maximum 150 columns")
            rules = s.data.get("rules", {})
            mapping = {}
            issues = {}
            converted = [{} for a in raw]
            for k in keys:
                norm = re.sub(r"\W+", "_", k.strip().lower())
                target = rules.get(
                    k, ALIASES.get(norm, norm if norm in FIELDS else None)
                )
                if target == "":
                    continue
                if target not in FIELDS:
                    issues[k] = "No unique match"
                    target = ""
                if target and target in mapping.values():
                    issues[k] = "Duplicate target"
                mapping[k] = target
                for i, a in enumerate(raw):
                    if a.get(k) in ("", None) or not target:
                        continue
                    try:
                        if target == "customer_ref":
                            opaque = str(a[k]).strip()
                            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", opaque):
                                raise ValueError()
                            converted[i][target] = hashlib.sha256((w + "|" + opaque).encode()).hexdigest()[:20]
                        else:
                            converted[i][target] = validate(target, a[k])
                    except (ValueError, TypeError):
                        issues[k] = f"Invalid {target} at record {i + 1}"
            review = [
                dict(
                    original=k,
                    sample=str(next((a[k] for a in raw if a.get(k) != None), ""))[:90],
                    field=v,
                    reason=issues.get(k, "Validated"),
                    confidence=0 if k in issues else 1,
                )
                for k, v in mapping.items()
            ]
            s.data = {**s.data, "review": review}
            add(db, Mapping, w, source=id, review=review)
            if issues:
                s.status = "Review"
                stage(7)
                return
            stage(7)
            if not all(
                any(k in x for k in NUM + ["feedback", "document"]) for x in converted
            ):
                raise ValueError("Each row needs metrics, feedback or document text")
            stage(8)
            entities = {}
            for x in converted:
                for k in ["campaign", "channel", "product", "segment"]:
                    if k in x:
                        x[k] = entities.setdefault((k, x[k].casefold()), x[k])
            stage(9)
            unique = {}
            for i, x in enumerate(converted, 1):
                unique.setdefault(json.dumps(x, sort_keys=True), (i, x))
            stage(10)
            items = [(i, classify(x)) for i, x in unique.values()]
            stage(11)
            add(
                db,
                Version,
                w,
                source=id,
                version=s.version,
                rules=rules,
                count=len(items),
            )
            stage(12)
            records = [
                Record(
                    w=w,
                    source=id,
                    version=s.version,
                    line=i,
                    data=y,
                    text=" | ".join(f"{k}: {v}" for k, v in y.items()),
                )
                for i, x in items
                for y in chunks(x)
            ]
            if not records or len(records) > 12000:
                raise ValueError("Check document length")
            db.add_all(records)
            db.flush()
            from catalog import index_records

            index_records(db, w, records)
            stage(13)
            for a in records:
                a.vector = embed(a.text)
            stage(14)
            from search import index_vectors, index_graph

            index_vectors(w, records)
            stage(15)
            for a in records:
                a.data = {**a.data, "_tokens": tok(a.text)}
            stage(16)
            links = [
                Link(w=w, source=id, record=a.id, left=l, right=r, kind=k)
                for a in records
                for l, r, k in relations(a.data)
            ]
            links.extend(
                Link(
                    w=w,
                    source=id,
                    record=a.id,
                    left="Campaign · " + a.data.get("campaign", "Unassigned"),
                    right="Source · " + s.name + " · v" + str(s.version),
                    kind="Direct",
                )
                for a in records
            )
            db.add_all(links)
            index_graph(w, links)
            stage(17)
            if any(not a.text.strip() for a in records):
                raise ValueError("Empty evidence")
            s.data = {
                **s.data,
                "count": len(records),
                "duplicates": len(raw) - len(items),
            }
            stage(18)
            s.status = "Ready"
            s.stage = 19
            add(db, Stage, w, job=j.id, stage=19)
            db.commit()
        except InterruptedError:
            db.rollback()
        except Exception as e:
            db.rollback()
            s = get(db, Source, w, id)
            if s and s.status != "Cancelled":
                s.status = "Failed"
                s.error = (
                    str(e)[:220]
                    if isinstance(e, ValueError)
                    else type(e).__name__ + " during " + STAGES[min(s.stage, 18)]
                )
                db.commit()
