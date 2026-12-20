"""Save the answers to the demo questions, so that the page still shows them when the models cannot be reached.

    .venv/bin/python scripts/04b_save_answers.py      # after a change of model, prompt or search; about 1 minute

Every question of questions/demo_documents.json, asked by every role. German texts are saved with a translation.
Writes web/saved_answers.json.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from mittelrag import policy, search, service

PARALLEL = 4
search.LIMIT_S = None  # the saved answers come from the full search, however long it takes


def complete(job: tuple[str, str]) -> dict:
    question, role = job
    result = service.ask(service.Question(question=question, role=role, record=False))
    if result.pop("saved"):
        raise RuntimeError("the models are not reachable, nothing was saved")
    del result["id"]  # a new one is given each time the answer is shown
    if result["german"]:
        result["english"] = service.translated(result["text"])
    for number, passage in enumerate(result["passages"], 1):
        if passage["german"] and number in result["cited"]:
            passage["english"] = service.translated(passage["text"])
    return result


def main():
    jobs = [(e["question"], role) for e in service.examples() for role in policy.ROLES]
    with ThreadPoolExecutor(PARALLEL) as pool:
        answers = list(pool.map(complete, jobs))
    service.SAVED.write_text(json.dumps({"date": str(date.today()), "answers": answers}, ensure_ascii=False, indent=1) + "\n")
    for example in service.examples():
        row = [a["answered"] for a in answers if a["question"] == example["question"]]
        should = [policy.may_read(role, example["needs"]) for role in policy.ROLES]
        print(f"{'ok ' if row == should else '!! '} {example['question']:60} answered: {row}")


if __name__ == "__main__":
    main()
