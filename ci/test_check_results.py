#!/usr/bin/env python3
"""Tries check_results.py on invented results: python3 -I ci/test_check_results.py <folder with VST007/vst-bench>. Needs no internet."""
import importlib.util, pathlib, sys

spec = importlib.util.spec_from_file_location("check_results", pathlib.Path(__file__).parent / "check_results.py")
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
bench = sys.argv[1]
sent, vst = c.load_check_sent(bench), c.vst_phones(bench)

CPU = {"Phone": "Test T1 (TT-1)", "Test": "CPU test", "One core": "500", "All cores": "600", "Core speed, one core": "3.5 of 3.6 GHz (97%)", "Power mode": "Normal",
       "Battery saver": "Off", "Battery at the start": "80%, 25.0 °C", "Battery at the end": "27.0 °C", "Heat warning from phone": "None given",
       "App": "VST Bench 0.9.10, CPU test version 2", "App number": "AAAA-2222"}
GPU = {k: v for k, v in CPU.items() if "core" not in k.lower()} | {"Test": "GPU test", "Score": "728", "Frames per second": "25.4", "App": "VST Bench 0.9.10"}
HEAT = {k: v for k, v in CPU.items() if "core" not in k.lower()} | {"Test": "GPU heat test, 20 minutes", "Peak": "700", "After 20 minutes": "490, keeps 70%", "Battery at the end": "38.0 °C",
        "Heat warning from phone": "Severe at 5:53", "Case": "Off", "Place": "On a table", "App": "VST Bench 0.9.10"}


def issue(number, rows, user="VST007", labels=("result", "from the app"), change=("", ""), extra=""):
    lines = [f"{k}: {v}" for k, v in rows.items() if v]
    text = "\n".join(lines + [f"Check code: {sent.code(lines)}"]).replace(*change) if change[0] else "\n".join(lines + [f"Check code: {sent.code(lines)}"])
    return {"number": number, "body": f"### Result\n\n```text\n{text}\n```\n{extra}", "user": {"login": user}, "labels": [{"name": x} for x in labels]}


def run(*issues, community=()):
    """The label and the comment of the last one."""
    r = [c.read(i, sent) for i in issues]
    return c.check(r[-1], r, list(community), vst, "2", sent)


def expect(label, words, *issues, **more):
    got, comment = run(*issues, **more)
    assert got == label and words in comment, (label, words, got, comment)
    assert comment.startswith(c.FIRST) and comment.endswith(c.LAST)
    return comment


FINE, CLOSER = c.FINE, c.CLOSER
for rows in (CPU, GPU, HEAT): expect(FINE, "New phone", issue(1, rows))
expect(CLOSER, "check code doesn't fit", issue(1, CPU, change=("500", "900")))
expect(CLOSER, "No complete result", {"number": 1, "body": None, "user": {"login": "x"}, "labels": []})
expect(CLOSER, "don't fit together", issue(1, GPU | {"Score": "760"}))
expect(CLOSER, "don't fit together", issue(1, HEAT | {"After 20 minutes": "490, keeps 80%"}))
expect(CLOSER, "Power mode not known", issue(1, CPU | {"Power mode": ""}))
expect(CLOSER, "Battery saver was on", issue(1, CPU | {"Battery saver": "On"}))
expect(CLOSER, "Started warm", issue(1, CPU | {"Battery at the start": "80%, 33.0 °C"}))
for rows in (CPU, GPU):  # a warning without a time can come from before or after the test
    text = expect(FINE, "The phone gave a light heat warning.", issue(1, rows | {"Heat warning from phone": "Light"}))
    assert "at the start" not in text and "cool start" not in text
expect(CLOSER, "The phone gave a light heat warning.", issue(1, CPU | {"Heat warning from phone": "Light", "Core speed, one core": "2.1 of 3.6 GHz (59%)"}))
expect(CLOSER, "The phone gave a severe heat warning.", issue(1, HEAT | {"Heat warning from phone": "Severe"}))
light = lambda percent: issue(1, CPU | {"Power mode": "Light", "Core speed, one core": f"2.1 of 3.6 GHz ({percent}%)"})
for percent in (79, 60): assert "Held back" not in expect(FINE, f"{percent}% of its top speed, which fits Light mode", light(percent))
expect(CLOSER, "Much slower than Light mode explains. Something else held it back too.", light(59))
assert "%" not in expect(FINE, "Light mode: shown", light(80))
expect(CLOSER, "Early heat warning, at 1:10", issue(1, HEAT | {"Heat warning from phone": "Light at 1:10"}))
expect(CLOSER, "only 79%", issue(1, CPU | {"Core speed, one core": "2.8 of 3.6 GHz (79%)"}))
expect(FINE, "New phone", issue(1, CPU | {"Core speed, one core": "2.9 of 3.6 GHz (80%)"}))
expect(FINE, "New phone", issue(1, CPU | {"Core speed, one core": "Hidden by this phone"}))
expect(FINE, "later version, not ranked", issue(1, HEAT | {"Case": "On"}))
expect(CLOSER, "Not on a table", issue(1, HEAT | {"Place": "In the hand"}))
expect(CLOSER, "Not a test that counts", issue(1, HEAT | {"Test": "GPU heat test, 5 minutes"}))
expect(CLOSER, "freezer", issue(1, HEAT | {"Battery at the end": "12.0 °C"}))
expect(FINE, "hardly got warmer", issue(1, HEAT | {"Battery at the end": "26.0 °C"}))
expect(CLOSER, "close to the best", issue(1, CPU | {"One core": "1,100"}))
expect(CLOSER, "a note", issue(1, CPU, extra="\n### Anything else?\n\nIt had a cooler on\n"))
expect(CLOSER, "another version", issue(1, CPU | {"App": "VST Bench 0.9.8, CPU test version 1"}))
expect(FINE, "Also tested by VST", issue(1, CPU | {"Phone": "Samsung S25 Ultra (SM-S938B)"}))

# People
other = CPU | {"App number": "BBBB-3333"}
expect(FINE, "Second person, compared with #1: at most 5% apart", issue(1, CPU), issue(2, other | {"One core": "525"}))
expect(FINE, "but more in one core", issue(1, CPU), issue(2, other | {"One core": "526"}))
expect(FINE, "counts as one", issue(1, CPU), issue(2, CPU | {"One core": "505"}))
expect(FINE, "New phone", issue(1, CPU), issue(2, other | {"Power mode": "Light"}))
expect(CLOSER, "Same result as #1", issue(1, CPU), issue(2, CPU))
old = {k: v for k, v in CPU.items() if k not in ("App number", "Battery saver", "Battery at the end")}
own = {"labels": ("result",)}
expect(FINE, "counts as one", issue(1, old, "ann", **own), issue(2, old | {"One core": "505"}, "ann", **own))
expect(FINE, "Second person", issue(1, old, "ann", **own), issue(2, old | {"One core": "505"}, "bob", **own))
expect(CLOSER, "Can't tell", issue(1, old, "ann", **own), issue(2, other))  # 0.9.9 without an app number, then the Send button
expect(FINE, "counts as one", issue(1, old, "ann", **own), issue(2, GPU, "ann", **own), issue(3, CPU | {"One core": "505"}))  # linked by #2

# Nothing that a stranger writes gets into a comment
bad = "$(id) @VST007 <img> [x](http://evil) `"
for name in CPU: assert not any(x in run(issue(1, CPU | {name: bad}))[1] for x in ("$(", "@", "<", "http", "`")), name
expect(CLOSER, "don't look the way", issue(1, CPU | {"One core": "9" * 9000}))
print("check_results: ok")
