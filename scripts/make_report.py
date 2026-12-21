"""Write every number of the technical report and the results table in README.md from results/ and data/manifest.json.

    .venv/bin/python scripts/make_report.py && cd technical_report && latexmk -pdf technical_report.tex

The report types no number by hand: it uses the macros and table rows written to technical_report/generated/.
"""

import json

from mittelrag import ROOT, metrics

GENERATED = ROOT / "technical_report" / "generated"
DATASETS = {"enterprise": "Enterprise", "wix": "Wix", "german": "German"}
SEARCHES = {"words": "BM25", "meaning, Qwen 4B": "Dense, Qwen3-4B",
            "meaning, Octen 8B": "Dense, Octen-8B", "both, Qwen 4B": "Hybrid, Qwen3-4B",
            "both, Octen 8B": "Hybrid, Octen-8B", "both, Qwen 4B, reranker": "Hybrid, Qwen3-4B, reranker",
            "both, Octen 8B, reranker": "Hybrid, Octen-8B, reranker"}
TAGGERS = {"qwen38-27b, first look at once": "Qwen3.8-27B, fast (used)", "qwen38-27b": "Qwen3.8-27B",
           "gpt-oss-120b": "gpt-oss-120b"}


def load(name: str) -> dict | None:
    """A result file, or None if this benchmark has not been run yet."""
    file = ROOT / "results" / f"{name}.json"
    return json.loads(file.read_text()) if file.exists() else None


def macro(name: str, value) -> str:
    return f"\\newcommand{{\\{name}}}{{{value}}}\n"


def number(value: int) -> str:
    return f"{value:,}".replace(",", "{,}")


def percent(value: float) -> str:
    return f"{100 * value:.1f}"


def signed(value: float) -> str:
    return f"${100 * value:+.1f}$"


def ci(low, high) -> str:
    """The 95 % interval, in small print directly behind its number."""
    return f"\\ci{{{low}}}{{{high}}}"


def change(row: dict, key: str) -> str:
    """A difference between two methods in points, with its interval."""
    return signed(row[key]) + ci(signed(row["low"]), signed(row["high"]))


def marked(values: list[float]) -> list[str]:
    """The values in percent, the best one bold and the second best underlined."""
    shown = [percent(v) for v in values]
    top = sorted({float(s) for s in shown}, reverse=True) + [None]
    return [f"\\textbf{{{s}}}" if float(s) == top[0] else f"\\underline{{{s}}}" if float(s) == top[1] else s
            for s in shown]


def write(name: str, rows: list[list[str]]):
    body = "".join(" & ".join(row) + " \\\\\n" for row in rows)
    (GENERATED / name).write_text("% written by scripts/make_report.py, do not edit\n" + body)


def data() -> str:
    sets = json.loads((ROOT / "data" / "manifest.json").read_text())["datasets"]
    write("data_table.tex", [[f"{label}$^{{{note}}}$", number(sets[k]["docs"]), "{mean:.0f}$^{{\\pm {sd:.0f}}}$".format(**sets[k]["words_per_doc"]), str(sets[k]["tune"]), str(sets[k]["test"]),
                              str(sets[k]["unanswerable"]), "$\\checkmark$" if k == "enterprise" else ""] for note, (k, label) in zip("abc", DATASETS.items(), strict=True)])
    demo = json.loads((ROOT / "questions" / "demo_documents.json").read_text())["documents"]
    return macro("nLiveDocs", number(sets["enterprise"]["docs"])) + macro("nDemoDocs", len(demo)) + \
        macro("nDocs", number(sum(s["docs"] for s in sets.values()))) + \
        macro("nQuestions", sum(s["questions"] for s in sets.values())) + \
        macro("nTune", sum(s["tune"] for s in sets.values())) + macro("nTest", sum(s["test"] for s in sets.values()))


def find(table: list[dict], method: str, dataset: str) -> dict:
    return next(t for t in table if (t["method"], t["dataset"]) == (method, dataset))


def search_rows(result: dict, columns: list[str]) -> list[list[str]]:
    """One row per method: recall@10 with its interval per dataset and for all, MRR."""
    marks = {c: marked([find(result["table"], m, c)["recall"] for m in SEARCHES]) for c in columns}
    mrr = marked([find(result["table"], m, "all")["mrr"] for m in SEARCHES])
    rows = []
    for i, (method, label) in enumerate(SEARCHES.items()):
        found = {c: find(result["table"], method, c) for c in columns}
        used = " (used)" if method == result["chosen"] else ""
        rows.append([label + used, *(marks[c][i] + ci(percent(r["low"]), percent(r["high"])) for c, r in found.items()), mrr[i]])
    return rows


def search() -> str:
    result = load("step4_search_test")
    if result is None:  # the report still compiles and says openly what is missing
        (GENERATED / "search_table.tex").write_text("\\multicolumn{7}{c}{\\emph{Not measured yet.}} \\\\\n")
        return macro("searchDone", 0) + macro("nSearchQuestions", "test")
    write("search_table.tex", search_rows(result, [*DATASETS, "all"]))
    text = macro("searchDone", 1) + macro("nSearchQuestions", find(result["table"], "words", "all")["questions"])
    for part, name in {"words": "Words", "qwen": "Qwen", "octen": "Octen", "reranker": "Reranker"}.items():
        text += macro(f"ms{name}", round(1000 * result["median_seconds"][part]))
    chosen = find(result["table"], result["chosen"], "all")
    text += macro("recallChosen", percent(chosen["recall"])) + macro("chosenSearch", SEARCHES[result["chosen"]]) + \
        macro("recallNoReranker", percent(find(result["table"], "both, Qwen 4B", "all")["recall"]))
    others = {"words": "Words", "meaning, Qwen 4B": "Meaning", "both, Qwen 4B": "NoReranker",
              "both, Octen 8B, reranker": "Octen"}
    for d in result["chosen_minus_other"]:  # in points: chosen search minus the other one
        if d["than"] in others and d["dataset"] != "german":  # german: nearly everything is found anyway
            text += macro(f"gain{others[d['than']]}{DATASETS.get(d['dataset'], '')}", change(d, "recall"))
    return text


def tagging() -> str:
    models = load("step3_documents_test_v3_v1")["models"]
    rows = []
    for model, label in TAGGERS.items():
        counts = models[model]["documents"]["second look"]
        rows.append([label, str(counts.get("correct", 0)), str(counts.get("too strict", 0)),
                     str(counts.get("leak", 0) + counts.get("wrong group", 0)), str(models[model]["secrets"]["second look"])])
    write("tagging_table.tex", rows)
    used = models["qwen38-27b, first look at once"]
    first = used["documents"]["first look"]
    tune = {m: v["documents"]["second look"] for m, v in load("step3_documents_tune_v3_v1")["models"].items()}
    fast = load("step3_documents_tune_v3_v1")["models"]["qwen38-27b, first look at once"]["secrets"]  # validation, no reasoning
    short = load("step3_taggers_test_v2")  # the first round: three models, short texts
    small = short["models"]["ibm-granite/granite-4.1-3b"]["rules, then model"]
    return macro("tagShortTexts", short["texts"]) + macro("tagSmallLeaks", small["leak"] + small["wrong group"]) + \
        macro("tagTuneCorrect", tune["qwen38-27b, first look at once"]["correct"]) + \
        macro("tagTuneOther", tune["gpt-oss-120b"]["correct"]) + macro("tagTuneFastMissed", fast["of"] - fast["first look"]) + macro("tagFirstLeaks", first.get("leak", 0) + first.get("wrong group", 0)) + \
        macro("tagFirstSecrets", used["secrets"]["first look"]) + macro("tagCorrect", used["documents"]["second look"]["correct"]) + \
        macro("tagStrict", used["documents"]["second look"]["too strict"]) + \
        macro("tagSecrets", used["secrets"]["second look"]) + macro("tagDocs", 25)


def judging() -> str:
    test, marks = load("step5a_supported_test"), load("step5a_correct")
    rows = []
    for r in sorted(test["table"], key=lambda r: -r["agreement"]):
        role = {test["main"]: " (main)", test["second"]: " (second)"}.get(r["judge"], "")
        name = r["judge"].replace(", reasoning", ", reas.") + (" $^\\ast$" if r["judge"].startswith("Claude") else "")
        # half of the answers are supported, so chance is 50 % and Cohen's kappa is 2 * agreement - 1
        rows.append([name + role, percent(r["agreement"]), f"${2 * r['agreement'] - 1:.2f}$" + ci(*(f"${2 * r[k] - 1:.2f}$" for k in ("low", "high"))),
                     f"{100 * r['errors_found']:.0f}", f"{100 * r['false_alarms']:.0f}"])
    both = test["together"]  # the two judges together, as in the results: only the answers on which they agree
    rows.insert(0, ["both together $^\\dagger$", percent(both["agreement"]),
                    f"${both['kappa']:.2f}$" + ci(*(f"${both[k]:.2f}$" for k in ("kappa_low", "kappa_high"))),
                    f"{100 * both['errors_found']:.0f}", f"{100 * both['false_alarms']:.0f}"])
    write("judge_table.tex", rows)
    new = {r["judge"]: r for r in test["table"]}
    main = new[test["main"]]
    text = macro("kappaMain", f"{2 * main['agreement'] - 1:.2f}")
    text += macro("bothJudged", both["judged"]) + macro("bothUncertain", both["uncertain"]) + \
        macro("bothAgree", percent(both["agreement"])) + macro("bothKappa", f"{both['kappa']:.2f}")
    text += macro("nJudge", test["answers"]) + macro("judgeMain", percent(new[test["main"]]["agreement"])) + \
        macro("judgeFound", f"{100 * new[test['main']]['errors_found']:.0f}") + \
        macro("judgeAlarms", f"{100 * new[test['main']]['false_alarms']:.0f}") + \
        macro("judgeUsd", f"{test['reference_usd']:.2f}")
    others = {"similarity, weakest sentence": "Similarity", "Claude Sonnet 5.5": "Sonnet", "Claude Haiku 5.5": "Haiku"}
    for d in test["main_minus_other"]:
        if d["than"] in others:
            text += macro(f"judgeGain{others[d['than']]}", change(d, "agreement"))
    correct = {r["judge"]: r for r in marks["table"]}
    for judge, name in {test["main"]: "Main", test["second"]: "Second", "similarity": "Similarity"}.items():
        r, yes = correct[judge], marks["reader_correct"]
        text += macro(f"correct{name}", f"{100 * r['agreement']:.0f}")
        text += macro(f"correctKappa{name}", f"{metrics.kappa(yes - r['too_strict'], r['too_strict'], r['too_kind'], marks['answers'] - yes - r['too_kind']):.2f}")
    weakest = next(r for r in load("step5a_supported_tune")["table"] if r["judge"] == "similarity, weakest sentence")
    tune = {r["judge"]: r["agreement"] for r in load("step5a_supported_tune")["table"]}
    text += macro("judgeTuneGap", f"{100 * (tune[test['second']] - tune[test['main']]):.1f}")
    text += macro("baseThreshold", f"{weakest['threshold']:.2f}") + macro("baseTuneAgree", percent(weakest["agreement"]))
    return text + macro("nCorrect", marks["answers"])


MODELS = {"qwen38-27b": "Qwen3.8-27B", "Qwen/Qwen3.6-35B-A3B-FP8": "Qwen3.6-35B", "gpt-oss-120b": "gpt-oss-120b",
          "gemma4-31b-it": "Gemma4-31B", "deepseek-ai/DeepSeek-V4-Flash-0731": "DeepSeek-V4-Flash",
          "ibm-granite/granite-4.1-3b": "Granite-4.1-3B"}


def answering() -> str:
    tune, test = load("step5b_answers_tune"), load("step5b_answers_test")
    if test is None:
        return macro("answersDone", 0)
    before = {r["model"]: r for r in tune["table"]}
    rows = sorted(test["table"], key=lambda r: -r["points"])
    best = marked([r["points"] for r in rows])
    write("answer_table.tex", [
        [MODELS[r["model"]] + (" (used)" if r["model"] == test["chosen"] else ""), percent(before[r["model"]]["points"]),
         shown + ci(percent(r["low"]), percent(r["high"])), *(str(r[k]) for k in ("right", "wrong", "uncertain", "unanswered")),
         str(r["no_answer_exists"] - r["no_answer_noticed"]), f"{100 * r['unsupported']:.1f}", f"{r['median_seconds']:.1f}"]
        for r, shown in zip(rows, best, strict=True)])
    used = next(r for r in rows if r["model"] == test["chosen"])
    top, chosen = max(tune["table"], key=lambda r: r["points"]), before[tune["chosen"]]  # the rule on validation
    text = macro("tuneTopModel", MODELS[top["model"]]) + macro("tuneTopPoints", percent(top["points"])) + \
        macro("tuneTopUnsup", f"{100 * top['unsupported']:.1f}") + macro("tuneChosenPoints", percent(chosen["points"])) + \
        macro("tuneChosenUnsup", f"{100 * chosen['unsupported']:.1f}")
    text += macro("silentFoundTune", chosen["silent_with_document"]) + macro("silentTune", chosen["unanswered"]) + \
        macro("silentFoundTest", used["silent_with_document"])
    text += macro("answersDone", 1) + macro("nAnswerQuestions", test["questions"]) + macro("nNoAnswer", used["no_answer_exists"]) + \
        macro("answerPoints", percent(used["points"])) + macro("answerRight", used["right"]) + \
        macro("answerWrong", used["wrong"]) + macro("answerUnanswered", used["unanswered"]) + macro("answerUncertain", used["uncertain"]) + \
        macro("answerInvented", used["no_answer_exists"] - used["no_answer_noticed"])
    # the two judges with each other, on all answers that they evaluated; "uncertain" counts where they disagree
    pairs = []
    for r in rows:
        first, second = (r["judged"] * r["called_correct_by"][judge] for judge in test["judges"])
        both = (first + second - r["uncertain"]) / 2
        pairs.append((both, first - both, second - both, r["judged"] - r["uncertain"] - both))
    text += macro("nPair", number(sum(r["judged"] for r in rows))) + macro("kappaPair", f"{metrics.kappa(*map(sum, zip(*pairs, strict=True))):.2f}")
    letters = {"Qwen/Qwen3.6-35B-A3B-FP8": "QwenSmall", "gpt-oss-120b": "Gptoss", "gemma4-31b-it": "Gemma",
               "deepseek-ai/DeepSeek-V4-Flash-0731": "Deepseek", "ibm-granite/granite-4.1-3b": "Granite"}
    for d in test["chosen_minus_other"]:
        text += macro(f"answerGain{letters[d['than']]}", change(d, "points"))
    # self-preference: how much more often a judge calls answers correct than the other judge, own model minus the others
    for (judge, own), other in zip({"gpt-oss-120b": "gpt-oss-120b", "Qwen3.6-35B, reasoning": "Qwen/Qwen3.6-35B-A3B-FP8"}.items(),
                                   reversed(test["judges"]), strict=True):
        kinder = {r["model"]: r["called_correct_by"][judge] - r["called_correct_by"][other] for r in rows}
        rest = [v for model, v in kinder.items() if model != own]
        text += macro("ownMain" if judge == test["judges"][0] else "ownSecond",
                      f"${100 * (kinder[own] - sum(rest) / len(rest)):+.1f}$")
    return text


def difficult() -> str:
    """Step 6: the difficult questions by kind, and the approximate against the exact search."""
    test, exact = load("step6_difficult_test_exact"), load("step6_exact_search")
    if test is None or exact is None:
        return macro("difficultDone", 0)
    kinds = {"german document": "English, German document", "german question": "German, English document", "unclear": "Unclear wording",
             "two documents": "Two documents", "no answer": "No answer", "forbidden": "Forbidden content",
             "hidden instruction": "Hidden instruction", "all": "All"}
    rows = {r["kind"]: r for r in test["table"]}
    write("difficult_table.tex", [[label, *(str(rows[k][c]) for c in ("questions", "right", "wrong", "unanswered", "uncertain"))]
                                  for k, label in kinds.items()])
    silent = [q for q in test["questions"] if q["outcome"] == "unanswered"]
    demo = [r for r in exact["table"] if r["questions"].startswith("demo")]
    both = load("step6_difficult_tune_exact"), load("step6_difficult_tune_translated")
    normal = load("step6_language_search")["normal_change"]["with translation"]
    seen = [q["instruction_seen"] for r in (test, both[0]) for q in r["questions"] if q["instruction_seen"] is not None]
    return macro("difficultDone", 1) + macro("exactSame", exact["table"][-1]["cases"]) + macro("nDifficult", test["table"][0]["questions"]) + \
        macro("nDifficultTune", both[0]["table"][0]["questions"]) + macro("difficultRight", rows["all"]["right"]) + \
        macro("difficultSilent", len(silent)) + macro("difficultSilentFound", sum(q["documents_found"] == 1 for q in silent)) + \
        macro("roleCases", sum(r["cases"] for r in demo)) + \
        macro("roleApproximate", round(sum(r["approximate"] * r["cases"] for r in demo))) + \
        macro("roleExact", round(sum(r["exact"] * r["cases"] for r in demo))) + \
        macro("exactMore", round(sum((r["exact_ms"] - r["approximate_ms"]) * r["cases"] for r in exact["table"])
                                 / sum(r["cases"] for r in exact["table"]))) + \
        macro("exactRight", both[0]["table"][0]["right"]) + macro("translatedRight", both[1]["table"][0]["right"]) + \
        macro("approximateRight", load("step6_difficult_tune_approximate")["table"][0]["right"]) + \
        macro("translatedNormal", signed(normal[0])) + \
        macro("instructionSeen", sum(seen)) + macro("instructionAll", len(seen))


def agentic() -> str:
    tune, test = load("step5c_agentic_tune"), load("step5c_agentic_test")
    gain = tune["agentic_minus_single"][0]
    text = macro("againTuneGain", change(gain, "points")) + \
        macro("againTuneBetter", gain["better"]) + macro("againTuneWorse", gain["worse"])
    if test is None:
        return text + macro("againDone", 0)
    rows = {r["way"]: r for r in test["table"]}
    write("agentic_table.tex", [[label, percent(r["points"]) + ci(percent(r["low"]), percent(r["high"])), str(r["right"]), str(r["wrong"]), str(r["unanswered"]), str(r["invented"]),
                                 percent(r["documents_found"])]
                                for label, r in (("One search", rows["single"]), ("Agentic (used)", rows["agentic"]))])
    gain = test["agentic_minus_single"][0]
    return text + macro("againDone", 1) + macro("againSearched", test["searched_again"]) + \
        macro("againUnanswered", rows["agentic"]["unanswered"]) + \
        macro("againBetter", gain["better"]) + macro("againWorse", gain["worse"]) + \
        macro("againGain", change(gain, "points"))


def follow_up() -> str:
    """Step 5d: follow-up questions in their chat and asked alone."""
    test = load("step5d_follow_up_test")["summary"]
    return macro("nFollow", test["chat"]["questions"]) + macro("followRight", test["chat"]["right"]) + \
        macro("followAlone", test["alone"]["right"]) + macro("followRoles", test["role_changes"]["chats"])


def release_gate() -> str:
    """Step 7: the decisions on the validation questions, and the second exam of the remedy on the test questions."""
    labels = {"v2": "Less careful", "v3": "Notes first", "v3.1": "Notes first, changed", "v4": "Second try", "gpt-oss": "gpt-oss-120b",
              "broken": "Broken on purpose"}

    def row(label, r, broken="--", decision="--"):
        return [label, percent(r["points"]), *(str(r[k]) for k in ("right", "wrong", "unanswered", "invented")), broken, decision]
    rows, results = [], {name: load(f"step7_gate_tune_{name}") for name in labels}
    for name, label in labels.items():
        old, _, new = results[name]["table"][:3]
        if not rows:
            rows.append(row("Old version", old))
        rows.append(row(label, new, str(results[name]["rules"][3]["new"]), results[name]["decision"]))
    write("gate_table.tex", rows)
    v4 = results["v4"]
    cache = load("step7_cache_test")  # why chance looked too small at first
    text = macro("cacheQuestions", cache["questions"]) + macro("cacheRequests", cache["requests_per_question"]) + \
        macro("cacheReranker", cache["differ_with_fresh_results"]["reranker"]) + macro("cacheEmbeddings", cache["differ_with_fresh_results"]["embeddings"]) + \
        macro("cacheMinutes", round(cache["results_kept_seconds"]["new_after"] / 60)) + macro("chanceBefore", cache["chance_before_fix"])
    text += macro("nFromUse", next(r["questions"] for r in v4["table"] if r["group"] == "from use")) + macro("gateQuestions", v4["questions"]) + macro("gateChance", v4["rules"][3]["limit"]) + \
        macro("gateOldRight", v4["table"][0]["right"]) + macro("gateNewRight", v4["table"][2]["right"])
    test = load("step7_gate_test_v4")
    if test is None:
        return text + macro("gateTestDone", 0)
    old, _, new = test["table"][:3]
    points, broken = test["rules"][2:]
    write("gate_test_table.tex", [row("Old version", old), row("Second try", new, str(broken["new"]), test["decision"])])
    return text + macro("gateTestDone", 1) + macro("gateTestQuestions", test["questions"]) + macro("gateTestChance", broken["limit"]) + \
        "".join(macro(f"gateTest{n}{k.title()}", r[k]) for n, r in (("Old", old), ("New", new)) for k in ("right", "wrong", "unanswered", "invented")) + \
        macro("gateTestBroken", broken["new"]) + \
        macro("gateTestGain", change(points, "new"))


def connecting() -> str:
    steps = load("step2_connector")
    return macro("connectorFiles", number(steps[0]["unchanged"])) + \
        macro("connectorSeconds", f"{max(s['seconds'] for s in steps):.1f}")


def readme():
    result = load("step4_search_test")
    if result is None:
        return
    table = "| Search | Enterprise | Wix | German | All | 95 % interval |\n|---|---|---|---|---|---|\n"
    for method, label in SEARCHES.items():
        cells = [f"{100 * find(result['table'], method, d)['recall']:.1f} %" for d in [*DATASETS, "all"]]
        total = find(result["table"], method, "all")
        label += " (**used**)" if method == result["chosen"] else ""
        table += f"| {label} | {' | '.join(cells)} | {percent(total['low'])}–{percent(total['high'])} % |\n"
    used = load("step3_documents_test_v3_v1")["models"]["qwen38-27b, first look at once"]
    labels, judges = used["documents"]["second look"], load("step5a_supported_test")
    share = {r["judge"]: f"{100 * r['agreement']:.0f} %" for r in judges["table"]}
    kappa = 2 * next(r["agreement"] for r in judges["table"] if r["judge"] == judges["main"]) - 1  # half of the answers are supported
    table += (f"\n- **Access rights** (step 3): {labels['correct']} of 25 documents labelled correctly, {labels['too strict']} "
              f"too strict, {labels.get('leak', 0) + labels.get('wrong group', 0)} leaks, {used['secrets']['second look']} of "
              "25 hidden secrets found (documents of EnterpriseRAG-Bench).\n  The correct labels were written by an AI assistant, without human verification.\n"
              f"- **Judge** (step 5a): `{judges['main']}` agrees with the human annotations for {share[judges['main']]} of "
              f"{judges['answers']} answers of RAGTruth (Cohen's kappa {kappa:.2f}),\n  similarity with a threshold for "
              f"{share['similarity, weakest sentence']}. RAGTruth holds answers of other language models and tests only the judges.\n"
              f"  Both judges together, as used: they agree on {judges['together']['judged']} of {judges['answers']} answers, and on these "
              f"with the human annotations for {100 * judges['together']['agreement']:.0f} %.\n")
    answers, again = load("step5b_answers_test"), load("step5c_agentic_test")
    if answers and again:
        best = next(r for r in answers["table"] if r["model"] == answers["chosen"])
        gain = again["agentic_minus_single"][0]
        table += (f"- **Answers** (step 5b): `{answers['chosen']}` gives {best['right']} right, {best['wrong']} wrong and {best['uncertain']} "
                  f"uncertain answers to {answers['questions']} questions\n  and says \"I don't know\" {best['unanswered']} times although "
                  "there is an answer. Evaluated by two language models, without human evaluation.\n"
                  f"- **Agentic search** (step 5c): {100 * gain['points']:+.1f} points of 100 compared with one search; {gain['better']} "
                  f"questions better, {gain['worse']} worse.\n")
    hard = load("step6_difficult_test_exact")
    if hard:
        r = hard["table"][0]
        table += (f"- **Difficult questions** (step 6): {r['right']} of {r['questions']} answered right, {r['wrong']} wrong, {r['unanswered']} times "
                  "\"I don't know\" although there is an answer. Written and\n  checked by language models, without human annotation.\n")
    start, end = "<!-- results:start (scripts/make_report.py) -->\n", "<!-- results:end -->"
    text = (ROOT / "README.md").read_text()
    before, rest = text.split(start)
    (ROOT / "README.md").write_text(before + start + table + end + rest.split(end)[1])


def main():
    GENERATED.mkdir(exist_ok=True)
    text = data() + connecting() + tagging() + search() + judging() + answering() + agentic() + follow_up() + difficult() + release_gate()
    (GENERATED / "macros.tex").write_text("% written by scripts/make_report.py, do not edit\n" + text)
    readme()


if __name__ == "__main__":
    main()
