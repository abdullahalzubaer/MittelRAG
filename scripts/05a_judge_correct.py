"""Step 5a, part 2: do the two judges agree with a third reader on whether an answer is correct?

    .venv/bin/python scripts/05a_judge_correct.py --page      # 40 answers as a page: runs/05a_judge/mark.html
    .venv/bin/python scripts/05a_judge_correct.py --score     # compares the marks in questions/judge_marks.json

The annotations come from Claude Opus 5.5, not from a human annotator (see the note in the file). The page is kept so that a person can
annotate the same answers later: put {key: {"correct": true, "doubtful": false}} into the same file.

The answers come from the validation questions of step 5b (05b_answers.py). The main judge evaluates them first; the page
shows 20 that it calls correct and 20 that it calls not correct, mixed, without saying so. Otherwise nearly all of them
could be correct, and we would not see whether the judge notices mistakes. German texts get an English translation.
"""

import argparse
import html
import json
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from mittelrag import ROOT, judge, llm, metrics
from mittelrag.data import read_jsonl

MARKS = ROOT / "questions" / "judge_marks.json"
RUNS, ANSWERS = ROOT / "runs" / "05a_judge", ROOT / "runs" / "05b_answers"
PER_DATASET = {"enterprise": 10, "wix": 5, "german": 5}  # of each mark
TRANSLATOR = "gemma4-31b-it"
SEED = 42

PAGE = """<!doctype html><meta charset="utf-8"><title>Is the answer correct?</title>
<style>body{font:16px/1.5 system-ui;max-width:820px;margin:2em auto;padding:0 1em}section{border:1px solid #bbb;
border-radius:8px;padding:1em;margin:1em 0}section.done{background:#f0f6f0}h4{margin:.8em 0 .2em}p{margin:0;
white-space:pre-wrap}.en{color:#555;border-left:3px solid #bbb;padding-left:.6em;margin-top:.4em}
button{font:inherit;padding:.4em 1em;margin:1em .5em 0 0}button.on{background:#235;color:#fff}
#bar{position:sticky;top:0;background:#fff;padding:.5em 0;border-bottom:1px solid #bbb}</style>
<h1>Is the answer correct?</h1>
<p><b>Correct:</b> it says the same as the known answer in everything that the question asks for. Other words and
additional details are fine.
<b>Not correct:</b> it contradicts the known answer or leaves out something that the question asks for.
Judge only by the known answer. Your marks are kept in this browser.</p>
<div id="bar"><span id="count"></span> <button onclick="save()">Save my marks as a file</button></div>
<div id="list"></div>
<script>
const items = ITEMS, marks = JSON.parse(localStorage.getItem("marks") || "{}");
const part = (title, text, english) => `<h4>${title}</h4><p>${text}</p>` +
  (english ? `<p class="en">English: ${english}</p>` : "");
function show() {
  document.getElementById("count").textContent =
    `${items.filter(i => i.key in marks).length} of ${items.length} marked`;
  document.getElementById("list").innerHTML = items.map((i, n) => `<section class="${i.key in marks ? "done" : ""}">
    <b>${n + 1}</b>${part("Question", i.question, i.question_en)}${part("Known correct answer", i.known, i.known_en)}
    ${part("Answer to mark", i.answer, i.answer_en)}
    <button class="${marks[i.key] === true ? "on" : ""}" onclick="mark('${i.key}', true)">Correct</button>
    <button class="${marks[i.key] === false ? "on" : ""}" onclick="mark('${i.key}', false)">Not correct</button>
    </section>`).join("");
}
function mark(key, value) { marks[key] = value; localStorage.setItem("marks", JSON.stringify(marks)); show(); }
function save() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(marks)], {type: "application/json"}));
  a.download = "marks.json"; a.click();
}
show();
</script>"""


def candidates() -> list[dict]:
    """One answer per validation question that has a known answer, from a random model; "I don't know" needs no judge."""
    questions = {q["id"]: q for q in read_jsonl(ANSWERS / "passages_tune.jsonl") if q["answerable"]}
    rows = [r for r in read_jsonl(ANSWERS / "tune.jsonl") if r["answered"] and r["id"] in questions]
    random.Random(SEED).shuffle(rows)
    first = {r["id"]: r for r in reversed(rows)}
    return [{"key": i, "dataset": r["dataset"], "model": r["model"], "question": questions[i]["question"],
             "known": questions[i]["answer"], "answer": r["text"]} for i, r in sorted(first.items())]


def marked(name: str, rows: list[dict]) -> list[bool | None]:
    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(lambda r: judge.correct(name, r["question"], r["known"], r["answer"])["mark"], rows))


def english(text: str) -> str:
    content = f"Translate into English. Keep mistakes in the content as they are. Reply only with the translation.\n\n{text}"
    return llm.chat(TRANSLATOR, [{"role": "user", "content": content}], max_tokens=2000)["text"].strip()


def make_page():
    rows = candidates()
    for r, m in zip(rows, marked(judge.MAIN, rows), strict=True):
        r["main"] = m
    rng, chosen = random.Random(SEED), []
    for name, count in PER_DATASET.items():
        for value in (True, False):
            group = [r for r in rows if r["dataset"] == name and r["main"] is value]
            print(f"{name}, {judge.MAIN} says {'correct' if value else 'not correct'}: {len(group)}, take {count}")
            chosen += rng.sample(group, min(count, len(group)))
    if len(chosen) < 2 * sum(PER_DATASET.values()):  # too few of one kind: fill up with the rest
        rest = [r for r in rows if r not in chosen and r["main"] is not None]
        chosen += rng.sample(rest, 2 * sum(PER_DATASET.values()) - len(chosen))
    rng.shuffle(chosen)
    for r, m in zip(chosen, marked(judge.SECOND, chosen), strict=True):
        r["second"] = m
    for r in chosen:
        r["similarity"] = float(judge.similarity([r["answer"]], [r["known"]])[0, 0])
    german = [(r, k) for r in chosen if r["dataset"] == "german" for k in ("question", "known", "answer")]
    with ThreadPoolExecutor(4) as pool:
        for (r, k), text in zip(german, pool.map(lambda x: english(x[0][x[1]]), german), strict=True):
            r[f"{k}_en"] = text
    (RUNS / "mark_items.json").write_text(json.dumps(chosen, indent=1, ensure_ascii=False))
    shown = [{k: html.escape(v) for k, v in r.items() if k in ("key", "question", "known", "answer", "question_en",
                                                               "known_en", "answer_en")} for r in chosen]
    (RUNS / "mark.html").write_text(PAGE.replace("ITEMS", json.dumps(shown, ensure_ascii=False).replace("</", "<\\/")))
    print(f"{len(chosen)} answers in {RUNS / 'mark.html'}")


def score():
    source = json.loads(MARKS.read_text())
    marks = source["marks"]
    rows = [r for r in json.loads((RUNS / "mark_items.json").read_text()) if r["key"] in marks]
    reader = [marks[r["key"]]["correct"] for r in rows]
    # the threshold that fits these very answers best: this flatters the baseline
    best = max((r["similarity"] for r in rows), key=lambda t: sum((r["similarity"] >= t) == o
                                                                   for r, o in zip(rows, reader, strict=True)))
    methods = {judge.MAIN: [r["main"] for r in rows], judge.SECOND: [r["second"] for r in rows],
               "similarity": [r["similarity"] >= best for r in rows]}
    table = []
    for name, values in methods.items():
        agree = [float(v == o) for v, o in zip(values, reader, strict=True)]
        low, high = metrics.interval(agree)
        table.append({"judge": name, "agreement": round(metrics.mean(agree), 4), "low": round(low, 4),
                      "high": round(high, 4),
                      "too_kind": sum(v is True and not o for v, o in zip(values, reader, strict=True)),
                      "too_strict": sum(v is not True and o for v, o in zip(values, reader, strict=True))})
        clear = [a for a, r in zip(agree, rows, strict=True) if not marks[r["key"]]["doubtful"]]
        table[-1]["clear_cases"] = [int(sum(clear)), len(clear)]
        print(table[-1])
    result = {"date": str(date.today()), "prompt": judge.CORRECT_PROMPT, "answers": len(rows),
              "marked_by": source["marked_by"], "reader_correct": sum(reader),
              "measure": "agreement with the marks of the reader, not a person", "table": table}
    (ROOT / "results" / "step5a_correct.json").write_text(json.dumps(result, indent=1) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if args.page:
        make_page()
    if args.score:
        score()


if __name__ == "__main__":
    main()
