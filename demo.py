"""The local helper for the demo. Standard library only. It talks to this PC and to nothing else.

python demo.py deploy                    send the process and its form to Camunda
python demo.py start [case-1|case-2]     start one case with invented data
python demo.py worker                    do the automatic steps until you press Ctrl+C
python demo.py verify                    check that nobody changed the audit log
"""

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = "http://127.0.0.1:8080/v2"
AUDIT = ROOT / "audit" / "audit.jsonl"
FILES = [ROOT / "process" / "agent-approval-demo.bpmn", ROOT / "process" / "agent-approval-form.form"]
CASES = {
    "case-1": {"caseId": "CASE-001", "complaint": "The vase arrived broken.", "orderAmount": 48, "photoShowsDamage": True},
    "case-2": {"caseId": "CASE-002", "complaint": "The lamp doesn't work.", "orderAmount": 75, "photoShowsDamage": False},
}


def call(path, body=None, kind="application/json"):
    data = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
    request = urllib.request.Request(API + path, data, {"Content-Type": kind, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=40) as response:
        text = response.read()
        return json.loads(text) if text else None


def deploy():
    edge, parts = uuid.uuid4().hex, b""
    for file in FILES:
        parts += (f'--{edge}\r\nContent-Disposition: form-data; name="resources"; filename="{file.name}"\r\n'
                  "Content-Type: application/octet-stream\r\n\r\n").encode() + file.read_bytes() + b"\r\n"
    return call("/deployments", parts + f"--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}")


def start(case="case-1"):
    return call("/process-instances", {"processDefinitionId": "agent-approval-demo", "variables": {"caseData": CASES[case]}})["processInstanceKey"]


# ---------- rules ----------

def objection(variables, approver):
    """Why an approval can't be accepted, or None. The same rules as in Gatekeeper, in a small form."""
    if variables.get("decision") not in ("approve", "reject"):
        return "Choose approve or reject."
    if len(str(variables.get("reason") or "").strip()) < 5:
        return "Give a reason."
    if not approver:
        return "The task must be assigned to a person first."
    if approver == (variables.get("proposal") or {}).get("proposedBy"):
        return "The one who proposed it can't approve it."
    return None


# ---------- audit log ----------

def digest(entry):
    return hashlib.sha256(json.dumps({k: v for k, v in entry.items() if k != "hash"}, sort_keys=True).encode()).hexdigest()


def entries(path=None):
    path = path or AUDIT
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def record(event, path=None):
    """Adds one event. Each holds the hash of the one before. A job that Camunda sends twice is written once."""
    path = path or AUDIT
    log = entries(path)
    if any(e["job"] == event["job"] for e in log):
        return
    entry = {"n": len(log) + 1, "at": datetime.now(UTC).isoformat(timespec="seconds"), **event, "previous": log[-1]["hash"] if log else "start"}
    entry["hash"] = digest(entry)
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry) + "\n")


def verify(path=None):
    """Returns the number of the first broken event, or None. It can't notice that the newest events were cut off."""
    previous = "start"
    for n, entry in enumerate(entries(path), 1):
        if entry["n"] != n or entry["previous"] != previous or entry["hash"] != digest(entry):
            return n
        previous = entry["hash"]
    return None


# ---------- worker ----------

def handle(job):
    """Does one job and returns the body for its completion."""
    variables, kind = job["variables"], job["type"]
    base = {"job": job["jobKey"], "instance": job["processInstanceKey"], "case": (variables.get("caseData") or {}).get("caseId")}
    if kind == "check-approval":
        approver = (job.get("userTask") or {}).get("assignee")
        problem = objection(variables, approver)
        record(base | {"event": "decision refused" if problem else "decision accepted", "by": approver, "decision": variables.get("decision"), "detail": problem or variables["reason"]})
        return {"result": {"type": "userTask", "denied": bool(problem), **({"deniedReason": problem} if problem else {})}}, problem or "accepted"
    if kind == "carry-out-simulated":
        record(base | {"event": "fix carried out (simulated)", "by": "worker", "detail": variables["proposal"]})
        return {"variables": {"outcome": "simulated, no money moved"}}, "simulated"
    record(base | {"event": "decision recorded", "by": "worker", "decision": variables["decision"], "detail": variables["proposal"]})
    return {"variables": {"auditEvents": len(entries())}}, "recorded"


def work(seconds=None):
    until = time.monotonic() + seconds if seconds else None
    while until is None or time.monotonic() < until:
        for kind in ("check-approval", "carry-out-simulated", "record-decision"):
            found = call("/jobs/activation", {"type": kind, "worker": "demo-worker", "timeout": 30000, "maxJobsToActivate": 5, "requestTimeout": -1})
            for job in found["jobs"]:
                body, note = handle(job)
                call(f"/jobs/{job['jobKey']}/completion", body)
                print(f"{kind}: {note}", flush=True)
        time.sleep(0.5)


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if command == "deploy":
            print("Deployed version", next(d["processDefinition"]["processDefinitionVersion"] for d in deploy()["deployments"] if d.get("processDefinition")))
        elif command == "start":
            print("Started instance", start(*sys.argv[2:3]), "- open http://localhost:8080/tasklist")
        elif command == "worker":
            print("The worker is running. Ctrl+C stops it.", flush=True)
            work()
        elif command == "verify":
            broken = verify()
            print(f"Event {broken} was changed." if broken else f"{len(entries())} events, no changes found.")
            return 1 if broken else 0
        else:
            print(__doc__)
    except KeyboardInterrupt:
        print("Stopped.")
    except urllib.error.HTTPError as error:
        print(f"Camunda refused the request ({error.code}): {error.read().decode()[:400]}")
        return 1
    except urllib.error.URLError:
        print("Camunda isn't running on this PC. Start it first.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
