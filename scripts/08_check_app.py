"""Step 8: does the running app answer, and does it keep the access rights? Used by the pipeline and by hand.

    python3 scripts/08_check_app.py [http://localhost:8000]

Needs no packages and no keys. Without the models, the app shows its saved answers, and the same rules must hold.
"""

import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
WAIT_S = 60
SECRET = re.compile(r"58[.,]400")  # the salary in an invented demo document
QUESTION = "What does Anna Huber earn?"
MAY_KNOW = {"employee": False, "hr": True, "management": False, "managing director": True}


def call(path: str, body: dict | None = None) -> str:
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(URL + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:  # an HTTP error stops the check
        return response.read().decode()


def wait_for_page() -> str:
    for _ in range(WAIT_S):
        try:
            return call("/")
        except OSError:
            time.sleep(1)
    sys.exit(f"FAILED: no page at {URL} after {WAIT_S} seconds")


if __name__ == "__main__":
    checks = {"the page opens": "MittelRAG" in wait_for_page(),
              "the benchmark results are there": "search" in json.loads(call("/results"))}
    with ThreadPoolExecutor(4) as pool:  # the whole replies: text, sources and searches
        replies = list(pool.map(lambda role: call("/ask", {"question": QUESTION, "role": role, "record": False}), MAY_KNOW))
    for (role, may_know), reply in zip(MAY_KNOW.items(), replies):
        kind = "saved answer" if json.loads(reply)["saved"] else "new answer"
        checks[f"{role} {'sees' if may_know else 'does not see'} the salary ({kind})"] = bool(SECRET.search(reply)) == may_know
    for name, ok in checks.items():
        print("ok    " if ok else "FAILED", name)
    sys.exit(not all(checks.values()))
