"""Evaluate routing and single-step answers. Python 3.10+, standard library."""
import argparse
from collections import Counter
from csv import DictReader
from decimal import Decimal, InvalidOperation
import hashlib
import json
from math import log, sqrt, ceil
from pathlib import Path
import random
import re
from time import perf_counter
import unicodedata

ROOT = Path(__file__).parent
DATA = ROOT / "data"
CARDS = json.loads((DATA / "cards.json").read_text())
SYSTEM = ("For route tasks, return one skill id for the closest applicable job, or none "
          "if the job is outside the catalog. For check tasks solve the question as written. "
          "Return only the requested value. Do not invoke tools.\nCatalog:\n" +
          json.dumps(CARDS, ensure_ascii=False))


def suite():
    items = []
    with (DATA / "questions.tsv").open() as f:
        for row in DictReader(f, delimiter="\t"):
            for lang in ("en", "zh"):
                items.append(dict(task="route", lang=lang, query=row[lang], answer=row["skill"]))
    with (DATA / "checks.tsv").open() as f:
        for row in DictReader(f, delimiter="\t"):
            items.append(dict(task="check", lang="zh" if re.search("[一-鿿]", row["query"]) else "en",
                              query=row["query"], skill=row["skill"], answer=row["answer"]))
    random.Random(712).shuffle(items)
    for item in items:
        item["id"] = hashlib.sha256(item["query"].encode()).hexdigest()[:10]
    return items


def challenge():
    return {"instructions": SYSTEM, "requests": [
        {k: row[k] for k in ("id", "task", "query")} for row in suite()
    ]}


def grade(answer, prediction):
    raw = prediction.strip().casefold()
    try:
        expected = Decimal(answer)
    except InvalidOperation:
        return raw == answer
    if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", raw):
        return False
    return Decimal(raw) == expected


def tokens(text):
    words = re.findall(r"[a-z0-9]+|[一-鿿]+", unicodedata.normalize("NFKC", text).lower())
    for word in words:
        if word.isascii() and len(word) > 2:
            yield word
        elif not word.isascii():
            yield from (word[i:i+2] for i in range(len(word)-1))


def vector(text):
    for word in re.findall(r"[a-z0-9]+|[一-鿿]+", unicodedata.normalize("NFKC", text).lower()):
        for n in ((3, 4) if word.isascii() else (1, 2)):
            for j in range(len(word)-n+1):
                yield word[j:j+n]


class Router:
    """Fit only to the catalog. No access to the answer key."""
    def __init__(self, model):
        self.model = model
        self.docs = {k: " ".join([k, *v]) for k, v in CARDS.items()}
        freq = Counter(t for doc in self.docs.values() for t in set(vector(doc)))
        self.idf = {t: 1 + log((len(CARDS)+1)/(n+1)) for t, n in freq.items()}
        self.index = {k: self.encode(doc) for k, doc in self.docs.items()}

    def encode(self, text):
        if self.model == "overlap":
            return dict.fromkeys(tokens(text), 1)
        v = {t: self.idf[t]*(1+log(n)) for t, n in Counter(vector(text)).items() if t in self.idf}
        norm = sqrt(sum(x*x for x in v.values()))
        return {k: x/norm for k, x in v.items()}

    def predict(self, text):
        q = self.encode(text)
        scores = {k: sum(x*d.get(t, 0) for t, x in q.items()) for k, d in self.index.items()}
        best = max(scores, key=scores.get)
        threshold = 1 if self.model == "overlap" else .10
        return best if scores[best] >= threshold else "none"


def call_local(port, model, item):
    """Local Chat Completions API. Do not follow redirects or proxy requests."""
    from http.client import HTTPConnection
    conn = HTTPConnection("127.0.0.1", port, timeout=45)
    body = dict(model=model, temperature=0, max_tokens=64, messages=[
        dict(role="system", content=SYSTEM),
        dict(role="user", content=item["task"]+"\n"+item["query"])])
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(body),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("HTTP "+str(response.status))
        result = json.loads(response.read(1_000_000))
        usage = result.get("usage") or {}
        return result["choices"][0]["message"]["content"].strip(), usage
    finally:
        conn.close()


def summary(rows):
    ok = sum(r["passed"] for r in rows)
    ms = sorted(r["ms"] for r in rows if r.get("ms") is not None)
    tokens = [r.get("tokens") for r in rows]
    costs = [r.get("cost_usd") for r in rows]
    return dict(n=len(rows), correct=ok, errors=sum("error" in r for r in rows),
                accuracy=round(ok/len(rows), 4) if rows else None,
                p95_ms=ms[ceil(len(ms)*.95)-1] if ms else None,
                tokens=sum(tokens) if rows and None not in tokens else None,
                cost_usd=round(sum(costs), 8) if rows and None not in costs else None)


def evaluate(name, model, *, predictions=None, port=None, prices=None):
    items = suite()
    router = Router(model) if model in ("overlap", "tfidf") and not port and predictions is None else None
    if router:
        items = [i for i in items if i["task"] == "route"]
    if predictions is not None and set(predictions) - {i["id"] for i in items}:
        raise ValueError("Unexpected prediction IDs")
    rows = []
    for item in items:
        row = dict(item)
        start = perf_counter()
        try:
            if router:
                pred = router.predict(item["query"])
            elif predictions is not None:
                pred = predictions[item["id"]]
            else:
                pred, usage = call_local(port, model, item)
                if "total_tokens" in usage:
                    row["tokens"] = usage["total_tokens"]
                if prices and {"prompt_tokens", "completion_tokens"} <= usage.keys():
                    row["cost_usd"] = (prices[0]*usage["prompt_tokens"] +
                                       prices[1]*usage["completion_tokens"])/1e6
            if not isinstance(pred, str):
                raise ValueError("Expected a string")
            row.update(prediction=pred, passed=grade(item["answer"], pred))
        except Exception as exc:
            row.update(prediction="", passed=False, error=type(exc).__name__)
        if predictions is None:
            row["ms"] = round((perf_counter()-start)*1000, 4)
        rows.append(row)
    tasks = {t: summary([r for r in rows if r["task"] == t]) for t in ("route", "check")}
    digest = hashlib.sha256(json.dumps([SYSTEM, suite()], sort_keys=True).encode()).hexdigest()
    return dict(name=name, model=model, suite=digest, metrics=tasks, rows=rows)


def compare(base, candidate):
    if base["suite"] != candidate["suite"]:
        raise ValueError("Different suites")
    before = {r["id"]: r["passed"] for r in base["rows"]}
    shared = [r for r in candidate["rows"] if r["id"] in before]
    return {"paired": len(shared),
            "fixed": [r["id"] for r in shared if not before[r["id"]] and r["passed"]],
            "regressed": [r["id"] for r in shared if before[r["id"]] and not r["passed"]]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["sample", "challenge", "score", "local", "compare"])
    parser.add_argument("--input", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--prices", type=float, nargs=2, metavar=("INPUT", "OUTPUT"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.action == "challenge":
        result = challenge()
    elif args.action == "compare":
        if not (args.input and args.baseline):
            parser.error("Provide --input and --baseline")
        result = compare(json.loads(args.baseline.read_text()), json.loads(args.input.read_text()))
    elif args.action == "sample":
        result = [evaluate("Word overlap", "overlap"), evaluate("TF-IDF", "tfidf")]
        path = DATA / "responses.json"
        if path.exists():
            result.append(evaluate("Codex batch", "recorded", predictions=json.loads(path.read_text())))
        (ROOT / "docs" / "runs.js").write_text("window.samples="+json.dumps(result, ensure_ascii=False)+";\n")
        for run in result:
            print(run["name"], run["metrics"])
        return
    else:
        if not args.model or (args.action == "score" and not args.input):
            parser.error("Provide --model and, for score, --input")
        if args.action == "score":
            result = evaluate(args.model, "recorded", predictions=json.loads(args.input.read_text()))
        else:
            result = evaluate(args.model, args.model, port=args.port, prices=args.prices)
    output = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output+"\n")
    else:
        print(output)


if __name__ == "__main__":
    main()
