"""Offline tests. Run: python -m unittest -q"""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import demo

B, Z = "{http://www.omg.org/spec/BPMN/20100524/MODEL}", "{http://camunda.org/schema/zeebe/1.0}"
GOOD = {"decision": "approve", "reason": "The photo is clear.", "proposal": {"proposedBy": "agent-1", "action": "refund"}, "caseData": {"caseId": "CASE-001"}}


def job(kind, key="1", assignee="demo", **changes):
    return {"type": kind, "jobKey": key, "processInstanceKey": "9", "variables": GOOD | changes, "userTask": {"assignee": assignee}}


class Rules(unittest.TestCase):
    def test_objections(self):
        self.assertIsNone(demo.objection(GOOD, "demo"))
        self.assertIsNone(demo.objection(GOOD | {"decision": "reject"}, "demo"))
        for changes, approver in (({"decision": None}, "demo"), ({"decision": "maybe"}, "demo"), ({"reason": "  ok "}, "demo"), ({"reason": None}, "demo"), ({}, None), ({}, "agent-1")):
            self.assertTrue(demo.objection(GOOD | changes, approver), (changes, approver))


class Audit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "audit.jsonl"
        patch = mock.patch.object(demo, "AUDIT", self.path)
        patch.start()
        self.addCleanup(patch.stop)

    def test_refused_approval_is_denied_and_logged(self):
        body, _ = demo.handle(job("check-approval", assignee="agent-1"))
        self.assertTrue(body["result"]["denied"])
        self.assertEqual(demo.entries()[0]["event"], "decision refused")
        self.assertFalse(demo.handle(job("check-approval", "2"))[0]["result"]["denied"])

    def test_same_job_is_logged_once(self):
        for _ in range(3):
            demo.handle(job("record-decision"))
        self.assertEqual(len(demo.entries()), 1)

    def test_changes_are_noticed(self):
        for n in range(3):
            demo.handle(job("record-decision", str(n)))
        self.assertIsNone(demo.verify())
        lines = self.path.read_text(encoding="utf-8").splitlines()
        changed = json.loads(lines[1]) | {"decision": "reject"}
        for bad, where in (([lines[0], json.dumps(changed), lines[2]], 2), ([lines[0], lines[2]], 2), ([lines[1], lines[0], lines[2]], 1)):
            self.path.write_text("\n".join(bad), encoding="utf-8")
            self.assertEqual(demo.verify(), where)


class Process(unittest.TestCase):
    def setUp(self):
        self.process = ET.parse(demo.FILES[0]).getroot().find(B + "process")

    def test_the_action_is_reached_only_after_an_approval(self):
        flows = {f.get("id"): f for f in self.process.iter(B + "sequenceFlow")}
        into = [f for f in flows.values() if f.get("targetRef") == "refund"]
        self.assertEqual([(f.get("sourceRef"), f.find(B + "conditionExpression").text) for f in into], [("approved", '=decision = "approve"')])
        self.assertEqual([f.get("sourceRef") for f in flows.values() if f.get("targetRef") == "approved"], ["approval"])
        gateway = self.process.find(f"{B}exclusiveGateway")
        self.assertEqual(flows[gateway.get("default")].get("targetRef"), "record")  # anything unclear means: don't do it

    def test_every_way_ends_with_a_record(self):
        flows = [(f.get("sourceRef"), f.get("targetRef")) for f in self.process.iter(B + "sequenceFlow")]
        self.assertEqual([a for a, b in flows if b == "end"], ["record"])

    def test_approval_has_its_check_and_its_form(self):
        task = self.process.find(f"{B}userTask")
        listener = task.find(f".//{Z}taskListener")
        self.assertEqual((listener.get("eventType"), listener.get("type")), ("completing", "check-approval"))
        self.assertEqual(task.find(f".//{Z}formDefinition").get("formId"), json.loads(demo.FILES[1].read_text(encoding="utf-8"))["id"])

    def test_every_job_type_has_a_worker(self):
        types = {e.get("type") for tag in ("taskDefinition", "taskListener") for e in self.process.iter(Z + tag)}
        self.assertEqual(types, {"check-approval", "carry-out-simulated", "record-decision"})


if __name__ == "__main__":
    unittest.main()
