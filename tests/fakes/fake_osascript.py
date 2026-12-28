"""The fake program behind `osascript` in tests. Standard library; 3.9 syntax."""

import json
import os
import sys
import time


def main():
    with open(os.path.join(os.environ["FAKE_HOSTS"], "_osascript.json")) as f:
        scn = json.load(f)
    record = {"role": "osascript", "argv": sys.argv[1:], "t0": time.time()}
    with open(os.environ["FAKE_LOG"], "a") as f:
        f.write(json.dumps(record) + "\n")
    time.sleep(float(scn.get("sleep", 0)))
    sys.stdout.write(scn.get("stdout", ""))
    return int(scn.get("exit", 0))


if __name__ == "__main__":
    sys.exit(main())
