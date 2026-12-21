#!/usr/bin/env python3
"""Did a cell's harness fail, or recover from an error? Used by run_cohort.sh after each run.

    python3 harnesses/harness_check.py HARNESS TRANSCRIPT

Prints one line per finding, nothing when the run is clean:

  FAIL <why>   the run ended on a harness error: xshell's result outcome "failed" (its provider
               retries ran out, say), or Claude Code's last result an error. The fault is the
               harness's, the network's or the provider's, not the agent's.
  FLAG <why>   a Claude Code error result that a later turn went on from (an API request with no
               response ends the turn with exit 0, and a background command's notification can
               start the next one); or an xshell turn that ended on a response the output limit
               cut off before any tool call, which xshell before #205 reports as completed.

A turn, model-round, budget or wall-clock limit is a limit on the agent, not a failure: xshell's
outcome budget_exhausted and Claude Code's error_max_* subtypes are not reported.
"""
import json
import sys


def events(path):
    for line in open(path):
        try:
            yield json.loads(line)
        except ValueError:
            continue


def check(harness, transcript):
    found = []
    if harness == "xshell":
        evs = list(events(transcript))
        results = [e for e in evs if e.get("event") == "result"]
        if results and results[-1].get("outcome") == "failed":
            found.append(("FAIL", "xshell outcome failed: " + (results[-1].get("message") or "no message")))
        # A response the output limit cut off before any tool call, after which the turn ended:
        # xshell before #205 reports this as completed, though the agent had not finished.
        for i, e in enumerate(evs[:-1]):
            if (e.get("event") == "assistant_message" and e.get("finish_reason") == "length"
                    and not e.get("tool_calls") and evs[i + 1].get("event") == "turn_completed"):
                out = (e.get("usage") or {}).get("output")
                found.append(("FLAG", f"the turn ended on a response the output limit cut off ({out} output "
                                      "tokens, no tool call): xshell reported it as completed"))
    elif harness == "claude-code":
        results = [e for e in events(transcript) if e.get("type") == "result"]
        for i, e in enumerate(results):
            if not e.get("is_error") or str(e.get("subtype", "")).startswith("error_max"):
                continue
            text = " ".join(str(e.get("result") or "").split())[:200]
            found.append(("FAIL" if i == len(results) - 1 else "FLAG",
                          f"result {i + 1} of {len(results)} is an error ({e.get('subtype')}): {text}"))
    else:
        sys.exit(f"unknown harness {harness}")
    return found


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__.split("\n\n")[1])
    for kind, why in check(argv[1], argv[2]):
        print(kind, why)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
