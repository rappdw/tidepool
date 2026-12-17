"""A URL-keyed fake `curl`. Not a test module.

Each call appends its argv (without the program) as one JSON line to
$FAKE_CURL_LOG. $FAKE_CURL_MAP names a JSON file {URL: ANSWER}; the URL is the last
argument. ANSWER is {"file": PATH}, {"text": STR} or {"exit": N, "stderr": STR}.
A URL not in the map fails like a 404. Output goes to the path after `-o`, else
to stdout.
"""

import json
import os
import sys


def main(argv):
    log = os.environ.get("FAKE_CURL_LOG")
    if log:
        with open(log, "a") as f:
            f.write(json.dumps(argv) + "\n")
    with open(os.environ["FAKE_CURL_MAP"]) as f:
        answers = json.load(f)
    answer = answers.get(argv[-1]) if argv else None
    if answer is None:
        sys.stderr.write("curl: (22) The requested URL returned error: 404\n")
        return 22
    if "exit" in answer:
        sys.stderr.write(answer.get("stderr", "") + "\n")
        return int(answer["exit"])
    if "file" in answer:
        with open(answer["file"], "rb") as f:
            data = f.read()
    else:
        data = answer["text"].encode("utf-8")
    if "-o" in argv:
        with open(argv[argv.index("-o") + 1], "wb") as f:
            f.write(data)
    else:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
