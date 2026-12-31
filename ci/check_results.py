#!/usr/bin/env python3
"""The automatic check of sent results. It gives a result issue one label ("looks fine" or "look closer") and one comment.

  python3 -I ci/check_results.py --bench <folder with VST007/vst-bench> --all           only prints, changes nothing
  python3 -I ci/check_results.py --bench <folder with VST007/vst-bench> --issue 12 --post

It never closes an issue and never changes phones.json. VST decides what gets into the app.
The text of an issue comes from strangers: it is only compared with fixed patterns here. A comment holds nothing but
the sentences in this file, numbers that fit those patterns, and issue numbers."""
import argparse, importlib.util, json, os, pathlib, re, urllib.request

REPO = "VST007/vst-bench-phones"
BOT = "github-actions[bot]"
FIRST = "🤖 Automatic check"
LAST = "VST looks at every result personally before it goes into the app."
FINE, CLOSER = "looks fine", "look closer"
LABELS = {FINE: ("0E8A16", "Automatic check: nothing unusual found"), CLOSER: ("FBCA04", "Automatic check: needs a closer look")}

GPU_MARK = 1000 / 34.95132204637497  # points for one frame per second: Score.GPU in Score.kt
WARM = 33.0        # °C. The app calls a phone warm from here on (Hood.kt)
CHILLED = 15.0     # °C. Nobody's phone is this cold in a room
HARDLY = 3.0       # °C. A heat test normally warms the battery by about 10
HELD_BACK = 80     # % of the top speed
NEAR_TOP = 0.95    # of the best score in the same list
EARLY = 120        # seconds. A heat warning before that means that the phone started warm

TESTS = {"CPU test": "cpu", "GPU test": "gpu", "CPU heat test, 20 minutes": "cpu_heat", "GPU heat test, 20 minutes": "gpu_heat"}
MODES = {"Light": "light", "Normal": "normal", "High performance": "high"}
POINTS = r"(\d{1,3}(?:,\d{3})?)"
# What the lines that are used here must look like. The same rules as in helper/worker.js of VST007/vst-bench.
LINES = {
    "Test": r"(.{1,60})",
    "One core": POINTS, "All cores": POINTS, "Score": POINTS, "Peak": POINTS,
    "Frames per second": r"(\d{1,4}\.\d)",
    "After 20 minutes": POINTS + r", keeps (\d{1,3})%",
    "Core speed, one core": r"\d\.\d(?: of \d\.\d)? GHz(?: \((\d{1,3})%\))?|Hidden by this phone|Not measured",
    "Power mode": r"(Light|Normal|High performance)(?: \([A-Za-z ]{1,30}\))?",
    "Battery saver": r"(On|Off|Not known)",
    "Battery at the start": r"\d{1,3}%, (-?\d{1,2}\.\d) °C(, charging)?",
    "Battery at the end": r"(-?\d{1,2}\.\d) °C",
    "Heat warning from phone": r"([A-Z][a-z ]{2,12})(?: at (\d{1,2}):(\d\d))?",
    "Case": r"(On|Off|Not known)",
    "Place": r"(On a table|In the hand|In a holder|Somewhere else|Not known)",
    "App": r"VST Bench \d{1,2}\.\d{1,2}\.\d{1,3}(?:, CPU test version (\d{1,2}))?",
    "App number": r"([2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4})",
}
NEEDS = {"cpu": ["One core", "All cores"], "gpu": ["Score", "Frames per second"],
         "cpu_heat": ["Peak", "After 20 minutes"], "gpu_heat": ["Peak", "After 20 minutes"]}


def load_check_sent(bench):
    """ci/check_sent.py of the app's repo: the check code and the 5% rule."""
    spec = importlib.util.spec_from_file_location("check_sent", pathlib.Path(bench) / "ci/check_sent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------- The lists: phones.json and the phones tested by VST ----------

def vst_phones(bench):
    """The scores of the phones in Phones.kt, as {"name", "normal", "high"} with the same words as phones.json."""
    text = (pathlib.Path(bench) / "app/src/main/java/com/vst/bench/Phones.kt").read_text(encoding="utf-8")
    phones = []
    for part in re.split(r"\n\s*Entry\(\n", text.split("val TESTED", 1)[1])[1:]:
        normal, _, high = part.partition("high = Scores(")
        def scores(t):
            s = {k: {"best": int(v)} for k, v in re.findall(r"\b(one|all|gpu) = Speed\((\d+)", t)}
            for k, peak, after in re.findall(r"\b(cpuHeat|gpuHeat) = Kept\((\d+)(?:, (\d+))?", t):
                s[{"cpuHeat": "cpu_heat", "gpuHeat": "gpu_heat"}[k]] = {"peak": int(peak), "after": int(after or 0)}
            return s
        phones.append({"name": re.search(r'"([^"]+)"', part)[1], "normal": scores(normal), "high": scores(high)})
    if len(phones) < 5 or not all({"one", "all", "gpu"} <= p["normal"].keys() for p in phones):
        raise SystemExit("Phones.kt looks different now. vst_phones() has to be changed.")
    return phones


def top(phones, mode, kind, field):
    """The best score in the same list. In the fastest mode, scores of phones without a faster mode count too."""
    modes = ("normal", "high") if mode == "high" else ("normal",)
    return max((p[m][kind][field] for p in phones for m in modes if kind in p.get(m, {})), default=0)


# ---------- Reading one issue ----------

def read(issue, sent):
    """What an issue says. Every value fits its pattern in LINES. "odd": lines that don't."""
    body = (issue.get("body") or "").replace("\r", "")
    lines = [x.strip() for x in body.split("\n")][:300]
    r = {"number": issue["number"], "code": sent.check(body), "odd": [], "values": {}, "test": None, "mode": None, "phone": "",
         "check": "", "labels": {x["name"] for x in issue["labels"]}, "blocks": sum(x.startswith("Check code: ") for x in lines)}
    helper = "from the app" in r["labels"] and issue["user"]["login"] == "VST007"
    r["account"] = None if helper else issue["user"]["login"]  # the helper posts for everybody, as VST007
    note = re.search(r"### Anything else\?\s*\n(.*?)(?=\n### |\Z)", body, re.S)
    r["note"] = bool(note and note[1].strip() not in ("", "_No response_"))
    start = next((i for i, x in enumerate(lines) if x.startswith("Phone: ")), None)
    end = next((i for i, x in enumerate(lines) if x.startswith("Check code: ")), len(lines))
    for line in lines[start:end] if start is not None else []:
        name, _, value = line.partition(": ")
        if name == "Phone": r["phone"] = value[:120]
        if name not in LINES: continue  # a line that isn't needed here, or a new one from a later version
        found = re.fullmatch(LINES[name], value, re.A)
        if not found or name in r["values"]: r["odd"].append(name)
        else: r["values"][name] = found.groups()
    if end < len(lines): r["check"] = lines[end]
    v = r["values"]
    r["test"] = TESTS.get(v["Test"][0]) if "Test" in v else None
    r["mode"] = MODES[v["Power mode"][0]] if "Power mode" in v else None
    r["app"] = v["App number"][0] if "App number" in v else None
    points = lambda name: int(v[name][0].replace(",", ""))
    r["scores"] = {}
    if r["test"] and all(n in v for n in NEEDS[r["test"]]):
        if r["test"] == "cpu": r["scores"] = {"one": points("One core"), "all": points("All cores")}
        elif r["test"] == "gpu": r["scores"] = {"gpu": points("Score")}
        else: r["scores"] = {"peak": points("Peak"), "after": points("After 20 minutes")}
    return r


def model(phone):
    """SM-S931B from "Samsung SM-S931B" or "Samsung S25 (SM-S931B)", in small letters."""
    inside = re.search(r"\(([^()]+)\)$", phone)
    return (inside[1] if inside else phone).strip().lower()


def same_model(a, b): return bool(a and b) and (a == b or a.endswith(" " + b) or b.endswith(" " + a))


def same_person(r, others):
    """All results of the same person: linked by the app number or the GitHub account, also through a third result."""
    group, grew = [r], True
    while grew:
        numbers, accounts = {x["app"] for x in group} - {None}, {x["account"] for x in group} - {None}
        new = [x for x in others if x not in group and (x["app"] in numbers or x["account"] in accounts)]
        group += new
        grew = bool(new)
    return group


def can_tell(a, b):
    """Whether two results can be compared by account or by app number at all. Version 0.9.9 sent no app number."""
    return bool(any(x["account"] for x in a) and any(x["account"] for x in b) or any(x["app"] for x in a) and any(x["app"] for x in b))


def ranked_place(r): return r["values"].get("Case", ("Off",))[0] == "Off" and r["values"].get("Place", ("On a table",))[0] == "On a table"


# ---------- The checks ----------

def check(r, everything, community, vst, cpu_version, sent):
    """The label and the comment for one result."""
    closer, info, good = [], [], []
    v, test, scores = r["values"], r["test"], r["scores"]
    heat = test in ("cpu_heat", "gpu_heat")

    # 1. The check code
    if r["code"].startswith("OK"): good.append("the numbers are as the app wrote them")
    elif r["code"].startswith("CHANGED"): closer.append("The check code doesn't fit, so a line may have been changed after the app wrote it.")
    else: closer.append("I couldn't find a complete result from the app here.")
    if r["blocks"] > 1: closer.append("There is more than one result in here. I only looked at the first one. Please send each result on its own.")
    if r["odd"]: closer.append("Some lines don't look the way the app writes them.")

    # 2. Numbers that fit
    if r["phone"] and not test: closer.append("This isn't one of the tests that can be sent (CPU, GPU, or a heat test of the full 20 minutes).")
    elif test and not scores: closer.append("The scores are missing or can't be read.")
    fits = True
    if test == "gpu" and scores and abs(scores["gpu"] - float(v["Frames per second"][0]) * GPU_MARK) > 0.05 * GPU_MARK + 1:
        fits = False
        closer.append("The GPU score and the frames per second don't fit together.")
    if heat and scores:
        keeps = int(v["After 20 minutes"][1])
        if scores["after"] > scores["peak"] or not scores["peak"] or abs(keeps - 100 * scores["after"] / scores["peak"]) > 1:
            fits = False
            closer.append("The peak score, the end score and \"keeps\" don't fit together.")
    if fits and scores and test != "cpu": good.append("the scores fit together")
    if test in ("cpu", "cpu_heat") and "App" in v and v["App"][0] != cpu_version:
        closer.append("It's from another version of the CPU test, so it can't be compared with the list.")

    # 3. How it started
    start = float(v["Battery at the start"][0]) if "Battery at the start" in v else None
    calm = True
    if r["phone"] and not r["mode"]: closer.append("The power mode isn't known.")
    if r["mode"] == "light": info.append("Tested in Light mode: shown in the app, but not ranked.")
    if v.get("Battery saver", ("Off",))[0] != "Off":
        calm = False
        closer.append("Battery saver was on, and that slows a phone down." if v["Battery saver"][0] == "On" else "It isn't known whether battery saver was off.")
    if start is not None and start >= WARM:
        calm = False
        closer.append(f"The phone started warm (battery at {start:.1f} °C). A cool phone, under {WARM:.0f} °C, can score higher.")
    if start is not None and start < CHILLED:
        calm = False
        closer.append(f"The battery was very cold at the start ({start:.1f} °C).")
    if "Battery at the start" in v and v["Battery at the start"][1]: info.append("The phone was charging at the start, and that warms it.")
    if "Heat warning from phone" in v and v["Heat warning from phone"][0] != "None given":
        _, minute, second = v["Heat warning from phone"]
        if minute is None:
            calm = False
            closer.append("The phone already gave a heat warning at the start.")
        elif not heat or int(minute) * 60 + int(second) < EARLY:
            calm = False
            closer.append(f"The phone gave a heat warning early, at {int(minute)}:{second}.")
    if r["mode"] and calm and start is not None: good.append("the phone started cool")

    # 4. Held back
    core = v.get("Core speed, one core", (None,))[0]
    if core and int(core) < HELD_BACK:
        closer.append(f"Held back: the fastest core reached only {int(core)}% of its top speed in the one-core test. " +
                      ("Light mode can do that, so a run in the normal mode may score higher." if r["mode"] == "light" else "This phone can probably do more."))

    # 5. Heat tests
    if heat:
        case, place = (v.get(n, ("Not known",))[0] for n in ("Case", "Place"))
        if case == "On": info.append("Tested with a case on: shown in a later version, not ranked. A case holds heat in.")
        elif case != "Off": closer.append("It isn't known whether a case was on.")
        if place != "On a table": closer.append("Heat tests only count on a table." if place != "Not known" else "It isn't known where the phone was.")
        if start is not None and "Battery at the end" in v:
            rise = float(v["Battery at the end"][0]) - start
            if rise < 0: closer.append(f"The battery was colder at the end ({start:.1f} → {start + rise:.1f} °C). That normally only happens with a freezer or a cooler.")
            elif rise < HARDLY: info.append(f"The battery hardly got warmer ({start:.1f} → {start + rise:.1f} °C), which is unusual for 20 minutes.")
    if r["note"]: closer.append("There is a note with this result, and VST will read it.")

    # 6. New phone, or a second result?
    if scores and r["mode"]:
        mine = same_person(r, everything)
        valid = [x for x in everything if x["number"] != r["number"] and x["scores"] and x["code"].startswith("OK") and "not added" not in x["labels"]
                 and x["test"] == test and x["mode"] == r["mode"] and same_model(model(x["phone"]), model(r["phone"]))
                 and (not heat or ranked_place(x) == ranked_place(r))]
        copies = [x for x in valid if x["check"] == r["check"]]
        if copies: closer.append(f"The same result is also in {refs(copies)}.")
        own = [x for x in valid if x in mine and x not in copies]
        if own: info.append(f"The same person also sent this test in {refs(own)}. That counts as one person.")
        words = {"one": "one core", "all": "all cores", "gpu": "GPU", "peak": "peak", "after": "end score"}
        rest = [x for x in valid if x not in mine and x not in copies]
        for x in rest:
            near = [k for k in scores if sent.similar(scores[k], x["scores"][k])]
            text = "about the same (at most 5% apart)" if len(near) == len(scores) else "more than 5% apart" if not near else \
                f"about the same in {' and '.join(words[k] for k in near)}, but more than 5% apart in {' and '.join(words[k] for k in scores if k not in near)}"
            if can_tell(mine, same_person(x, everything)): info.append(f"A second person: compared with #{x['number']}, the scores are {text}.")
            else: closer.append(f"Compared with #{x['number']}, the scores are {text}. I can't tell whether that was another person.")
        if any(p["name"].lower() == r["phone"].split(" (")[0].lower() for p in vst): info.append("VST tested this phone too.")
        listed = [p for p in community if same_model(p["model"].lower(), model(r["phone"]))]
        if not rest: info.append("This phone is in the app already. No second person has sent this test in this mode yet." if listed else "A new phone for the list of phones from the community.")

    # 7. Near the top of the list
    if scores and r["mode"]:
        pairs = [(test, k) if heat else (k, "best") for k in scores]
        best = [k for k, (kind, field) in zip(scores, pairs) if scores[k] >= NEAR_TOP * top(vst + community, r["mode"], kind, field) > 0]
        if best: closer.append("This is close to the best score in the list, or better. Great, and that's why VST looks twice.")

    lines = [FIRST, "", "Thanks for sending your result! A small program did the first checks.", ""]
    if good: lines.append("- ✅ " + (", ".join(good[:-1]) + " and " + good[-1] if len(good) > 1 else good[0]).capitalize() + ".")
    lines += ["- 👀 " + x for x in closer] + ["- ℹ️ " + x for x in info] + ["", LAST]
    return (CLOSER if closer else FINE), "\n".join(lines)


def refs(results): return ", ".join(f"#{x['number']}" for x in results[:5])


# ---------- GitHub ----------

def github(path, method="GET", data=None):
    request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}", method=method, data=None if data is None else json.dumps(data).encode(),
                                     headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=30) as answer: return json.loads(answer.read() or "null")


def every(path):
    found, page = [], 1
    while True:
        part = github(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        found += part
        if len(part) < 100: return found
        page += 1


def post(number, label, comment, labels):
    """One label and one comment. Changes them only when they are different now."""
    known = {x["name"] for x in every("labels")}
    for name, (color, about) in LABELS.items():
        if name not in known: github("labels", "POST", {"name": name, "color": color, "description": about})
    if label not in labels: github(f"issues/{number}/labels", "POST", {"labels": [label]})
    other = CLOSER if label == FINE else FINE
    if other in labels: github(f"issues/{number}/labels/{other.replace(' ', '%20')}", "DELETE")
    mine = [c for c in every(f"issues/{number}/comments") if c["user"]["login"] == BOT and c["body"].startswith(FIRST)]
    if not mine: github(f"issues/{number}/comments", "POST", {"body": comment})
    elif mine[0]["body"].replace("\r", "") != comment: github(f"issues/comments/{mine[0]['id']}", "PATCH", {"body": comment})


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--bench", required=True, help="folder with a copy of VST007/vst-bench")
    a.add_argument("--issue", type=int, help="only this issue")
    a.add_argument("--all", action="store_true", help="every result")
    a.add_argument("--post", action="store_true", help="really write the label and the comment")
    a.add_argument("--saved", help="read the issues from this file and not from GitHub. Only for tests")
    a = a.parse_args()
    if bool(a.issue) == a.all or a.saved and a.post: raise SystemExit("Say either --issue <number> or --all. --saved can't post.")
    sent = load_check_sent(a.bench)
    community = json.loads((pathlib.Path(__file__).parent.parent / "phones.json").read_text(encoding="utf-8"))
    cpu_version = re.search(r"version (\d+)", community["cpu_mark"])[1]
    vst = vst_phones(a.bench)
    issues = json.loads(pathlib.Path(a.saved).read_text(encoding="utf-8")) if a.saved else every("issues?state=all")
    everything = [read(i, sent) for i in issues if "pull_request" not in i and any(x["name"] == "result" for x in i["labels"])]
    todo = sorted((r for r in everything if a.all or r["number"] == a.issue), key=lambda r: r["number"])
    if not todo: print("No result to check.")
    for r in todo:
        label, comment = check(r, everything, community["phones"], vst, cpu_version, sent)
        print(f"===== #{r['number']}: {label}\n{comment}\n")
        if a.post: post(r["number"], label, comment, r["labels"])


if __name__ == "__main__": main()
