#!/usr/bin/env python3
"""Build data/publications.json for the CEPA faculty.

Sources:
  1. OpenAlex (free, no key): every work by each faculty member's OpenAlex author ID.
  2. EdWorkingPapers: the Study Planner data feed, matched by author name.
     A paper found in both gets an "EdWorkingPaper" link. If that feed is
     down, the same papers come from the site's public JSON:API instead.

Who is included comes from content/people/*.md: any person with
`openalex:` IDs or `ewp_names:` in their front matter. Add a faculty member
in Pages CMS and the next build picks up their papers.

Run:  python3 scripts/fetch-publications.py
Uses only the Python standard library.
"""

import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "publications.json"
EWP_FEED = "https://edworkingpapers.com/study-planner/data.json"
EWP_FEED_FALLBACK = "https://dev-edworkingpapers3.pantheonsite.io/study-planner/data.json"
EWP_BASE = "https://edworkingpapers.com"
EWP_API = EWP_BASE + "/jsonapi/node/edworkingpaper"
UA = "cepa-site-publications/1.0 (+https://cepa.stanford.edu)"

# OpenAlex work types worth listing. Others (paratext, erratum, peer-review,
# dataset, other, ...) are dropped.
KEEP_TYPES = {
    "article": "Journal article",
    "book": "Book",
    "book-chapter": "Book chapter",
    "report": "Report",
    "preprint": "Working paper",
    "dissertation": "Dissertation",
    "review": "Journal article",
    "letter": "Journal article",
    "editorial": "Commentary",
}

# Right dates for papers OpenAlex has wrong, by OpenAlex work ID.
DATE_FIXES = {
    "W3174009823": "2012-12-10",  # REAP working paper 252 (listed as 1900; date from its PDF)
}


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            # A 4xx (other than "too many requests") won't change on retry.
            gone = isinstance(e, urllib.error.HTTPError) and 400 <= e.code < 500 and e.code != 429
            if attempt == 3 or gone:
                raise
            print(f"  retry {url[:80]}... ({e})", file=sys.stderr)
            time.sleep(2 * (attempt + 1))


def front_matter(path):
    """Tiny YAML front-matter reader: scalars and simple lists only."""
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    data, key = {}, None
    for line in m.group(1).splitlines():
        if re.match(r"^\s+-\s+", line) and key:
            v = re.sub(r"^\s+-\s+", "", line).strip().strip("'\"")
            if not isinstance(data.get(key), list):
                data[key] = []
            data[key].append(v)
        elif re.match(r"^[A-Za-z_]+:", line):
            key, _, v = line.partition(":")
            key, v = key.strip(), v.strip()
            data[key] = v.strip("'\"") if v else []
    return data


def people():
    out = []
    for p in sorted((ROOT / "content" / "people").glob("*.md")):
        if p.name.startswith("_"):
            continue
        fm = front_matter(p)
        if str(fm.get("draft", "")).lower() == "true":
            continue  # hidden in Pages CMS: leave their papers out too
        oa = fm.get("openalex") or []
        names = fm.get("ewp_names") or []
        if isinstance(oa, str):
            oa = [oa]
        if isinstance(names, str):
            names = [names]
        if oa or names:
            out.append({"key": p.stem, "name": fm.get("title", p.stem), "openalex": oa, "ewp_names": names})
    return out


WP_SUFFIX = re.compile(r"[.:,]\s*\(?(?:[\w-]+\s+){0,3}(?:Working|Discussion)\s+Paper(?:\s+(?:Series|No\.?|#))*\s*[\w-]*\.?\)?\s*$", re.I)


NOT_PERSON = re.compile(r"\b(University|School|Department|Institute|College|Center|Centre|Council|Association|Foundation|Board|Committee|Bureau|Laboratory)\b", re.I)


def norm_title(t):
    t = WP_SUFFIX.sub("", re.sub(r"<[^>]+>", "", t or "")).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def clean(t):
    t = re.sub(r"<[^>]+>", "", t or "")
    return re.sub(r"\s+", " ", t).strip()


def abstract(inv):
    """OpenAlex stores abstracts as {word: [positions]}; rebuild the text."""
    if not inv:
        return ""
    pos = {}
    for word, idx in inv.items():
        for i in idx:
            pos[i] = word
    text = " ".join(pos[i] for i in sorted(pos))
    text = re.sub(r"^(abstract|summary)[:.\s]+", "", clean(text), flags=re.I)
    return text if len(text) > 80 else ""


def openalex_works(author_ids):
    fields = "id,doi,title,publication_year,publication_date,type,primary_location,authorships,cited_by_count,open_access,is_retracted,abstract_inverted_index"
    flt = "author.id:" + "|".join(author_ids)
    page, works = 1, []
    while True:
        # Page numbers, not cursors: cursor paging now needs an OpenAlex key.
        url = ("https://api.openalex.org/works?" + urllib.parse.urlencode(
            {"filter": flt, "select": fields, "per-page": 200, "page": page}))
        d = get_json(url)
        res = d.get("results", [])
        works += res
        if len(res) < 200 or len(works) >= d.get("meta", {}).get("count", 0):
            break
        page += 1
        time.sleep(0.2)
    return works


def ewp_api_papers(names):
    """Papers by these authors from the EdWorkingPapers JSON:API, in the
    same shape as the Study Planner feed. Used when that feed is down."""
    papers = {}
    for name in names:
        for field in ("field_wp_authors", "field_wp_other_authors"):
            url = EWP_API + "?" + urllib.parse.urlencode({
                f"filter[{field}.name]": name,
                "filter[status]": 1,
                "include": "field_wp_authors,field_wp_other_authors",
                "page[limit]": 50,
            })
            while url:
                try:
                    d = get_json(url)
                except urllib.error.HTTPError as e:
                    if e.code in (400, 401, 403) and field == "field_wp_other_authors":
                        break  # not readable without a login
                    raise
                terms = {i["id"]: i["attributes"].get("name", "") for i in d.get("included", [])}
                for n in d.get("data", []):
                    a, rel = n["attributes"], n["relationships"]
                    alias = (a.get("path") or {}).get("alias") or f"/node/{a['drupal_internal__nid']}"
                    num = re.search(r"/ai(\d{2}-\d+)$", alias)
                    dt = (a.get("field_wp_date") or "")[:10]
                    authors = [terms[r["id"]].strip()
                               for f in ("field_wp_authors", "field_wp_other_authors")
                               for r in ((rel.get(f) or {}).get("data") or []) if terms.get(r["id"])]
                    papers[n["id"]] = {
                        "t": a["title"], "u": alias, "n": num.group(1) if num else "",
                        "y": int(dt[:4]) if dt else None, "dt": dt, "a": authors,
                        "ab": clean(html.unescape((a.get("body") or {}).get("value") or "")),
                    }
                url = ((d.get("links") or {}).get("next") or {}).get("href")
    return list(papers.values())


def main():
    ppl = people()
    if not ppl:
        print("No people with openalex/ewp_names in content/people.")
        return
    pubs = {}  # norm title -> record

    def add(key, rec, who):
        cur = pubs.get(key)
        if cur is None:
            rec["faculty"] = [who]
            pubs[key] = rec
            return
        if who not in cur["faculty"]:
            cur["faculty"].append(who)
        for f in ("doi", "venue", "oa_url", "ewp", "date", "abstract", "question", "setting", "openalex"):
            if not cur.get(f) and rec.get(f):
                cur[f] = rec[f]
        # Prefer a published version's type over a preprint's.
        if cur.get("type") == "Working paper" and rec.get("type") not in (None, "Working paper"):
            cur["type"] = rec["type"]
            cur["venue"] = rec.get("venue") or cur.get("venue")
        cur["cited_by"] = max(cur.get("cited_by", 0), rec.get("cited_by", 0))

    for person in ppl:
        if not person["openalex"]:
            continue
        print(f"OpenAlex: {person['name']}", file=sys.stderr)
        for w in openalex_works(person["openalex"]):
            if w.get("is_retracted") or w.get("type") not in KEEP_TYPES:
                continue
            if w["type"] == "dissertation":
                # OpenAlex lists advisors as co-authors of a student's
                # dissertation; keep only the faculty member's own.
                first = (((w.get("authorships") or [{}])[0].get("author") or {}).get("id") or "").split("/")[-1]
                if first not in person["openalex"]:
                    continue
            raw = clean(w.get("title"))
            title = WP_SUFFIX.sub("", raw).strip()
            if len(title) < 8:
                continue
            src = ((w.get("primary_location") or {}).get("source") or {})
            venue = src.get("display_name") or ""
            typ = KEEP_TYPES[w["type"]]
            if title != raw or re.search(r"edworkingpaper|nber|working paper|ssrn|annenberg", venue, re.I):
                typ = "Working paper"
            # OpenAlex sometimes lists an institution as an author; drop those.
            names = [n for n in (clean((a.get("author") or {}).get("display_name")) for a in (w.get("authorships") or []))
                     if n and not NOT_PERSON.search(n)]
            rec = {
                "title": title,
                "year": w.get("publication_year"),
                "date": w.get("publication_date") or "",
                "authors": names[:12],
                "more_authors": max(0, len(names) - 12),
                "venue": venue,
                "type": typ,
                "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                "oa_url": (w.get("open_access") or {}).get("oa_url") or "",
                "cited_by": w.get("cited_by_count") or 0,
                "openalex": w["id"].split("/")[-1],
                "abstract": abstract(w.get("abstract_inverted_index")),
            }
            if rec["openalex"] in DATE_FIXES:
                rec["date"] = DATE_FIXES[rec["openalex"]]
                rec["year"] = int(rec["date"][:4])
            add(norm_title(title), rec, person["key"])

    # EdWorkingPapers.
    feed = None
    for url in (EWP_FEED, EWP_FEED_FALLBACK):
        try:
            feed = get_json(url)
            print(f"EdWorkingPapers feed: {url}", file=sys.stderr)
            break
        except Exception as e:  # noqa: BLE001
            print(f"  EWP feed unavailable at {url}: {e}", file=sys.stderr)
    if not feed:
        try:
            feed = {"papers": ewp_api_papers([n for p in ppl for n in p["ewp_names"]])}
            print(f"EdWorkingPapers JSON:API: {len(feed['papers'])} papers", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"  EWP JSON:API unavailable: {e}", file=sys.stderr)
    if feed:
        for person in ppl:
            names = {n.lower() for n in person["ewp_names"]}
            for p in feed.get("papers", []):
                if not names & {a.lower() for a in p.get("a", [])}:
                    continue
                rec = {
                    "title": clean(p["t"]),
                    "year": p.get("y"),
                    "date": p.get("dt", ""),
                    "authors": p.get("a", []),
                    "more_authors": 0,
                    "venue": "EdWorkingPapers" + (f" No. {p['n']}" if p.get("n") else ""),
                    "type": "Working paper",
                    "doi": "",
                    "oa_url": "",
                    "cited_by": 0,
                    "ewp": EWP_BASE + p["u"],
                    "question": p.get("q", ""),
                    "setting": p.get("s", ""),
                    "abstract": p.get("ab", ""),
                }
                add(norm_title(p["t"]), rec, person["key"])

    rows = sorted(pubs.values(), key=lambda r: (r.get("date") or str(r.get("year") or ""), r["title"]), reverse=True)
    # A stable page address for each paper: /publications/<year>-<first words of title>/
    used = set()
    for r in rows:
        words = re.sub(r"[^a-z0-9]+", " ", r["title"].lower()).split()[:8]
        base = f"{r.get('year') or 'n-d'}-" + "-".join(words)
        slug, n = base, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        r["slug"] = slug
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"updated": time.strftime("%Y-%m-%d"), "people": {p["key"]: p["name"] for p in ppl}, "items": rows},
                              ensure_ascii=False, indent=0), encoding="utf-8")
    by = {p["key"]: sum(1 for r in rows if p["key"] in r["faculty"]) for p in ppl}
    print(f"Wrote {len(rows)} publications to {OUT.relative_to(ROOT)}: {by}")


if __name__ == "__main__":
    main()
