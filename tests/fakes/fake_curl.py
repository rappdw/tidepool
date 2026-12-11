"""A fake `curl` for the installer's tests. Not a test module.

Logs its argv as one JSON line to $FAKE_CURL_LOG. With $FAKE_CURL_EXIT set to a
non-zero number it fails like a 404; otherwise it copies $FAKE_CURL_BODY to the
path after `-o`. Without `-o` (the installer's commit lookup) it prints
$FAKE_CURL_SHA when that is set, and otherwise fails like a 404.
"""

import json
import os
import shutil
import sys


def main(argv):
    log = os.environ.get("FAKE_CURL_LOG")
    if log:
        with open(log, "a") as f:
            f.write(json.dumps(argv) + "\n")
    code = int(os.environ.get("FAKE_CURL_EXIT") or "0")
    if code:
        sys.stderr.write("curl: (22) The requested URL returned error: 404\n")
        return code
    if "-o" not in argv:
        sha = os.environ.get("FAKE_CURL_SHA")
        if sha is None:
            sys.stderr.write("curl: (22) The requested URL returned error: 404\n")
            return 22
        sys.stdout.write(sha)
        return 0
    if argv.index("-o") + 1 >= len(argv):
        return 2
    shutil.copyfile(os.environ["FAKE_CURL_BODY"], argv[argv.index("-o") + 1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
