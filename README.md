# Camunda agent governance demo

A small Camunda 8 process in which **an agent proposes, a human approval task has to be completed, and the decision is recorded**. It brings the main idea of my project [Gatekeeper MCP](https://github.com/rubenjohnmendoza-dev/gatekeeper-mcp) into BPMN.

**This is a scripted local demo, not production work.** A script plays the agent, and a script also made the approval decisions in the test run and the screenshots. No real person approved anything. All data is invented, and no money moves.

![A completed approval in Operate](screenshots/2-operate-approved.png)

## What it shows

1. A case arrives: "The vase arrived broken."
2. The agent proposes a fix, such as a 48 dollar refund. **The agent is a script, not a language model.**
3. The process waits at a human approval task. Its form in Tasklist shows the facts and the proposal, and asks for a decision with a reason. In the test run, a script filled it in.
4. Only an approval leads to the fix, which is simulated. A rejection goes around it.
5. Both ways end with a record in an audit log.

Camunda refuses the decision if:

- the one who proposed it tries to approve it
- there is no reason, or no clear decision
- nobody is assigned

If the checker isn't running, nothing is approved. The task waits.

## How it maps to Gatekeeper MCP

| Idea | Gatekeeper MCP | This demo |
|---|---|---|
| A model can't approve by itself | One-time token from a page that it can't open | User task, with a listener that refuses the proposer |
| Only an approval leads to action | Server checks the approval before the change | Gateway. The default way is "don't do it" |
| A record of each decision, refusals included | Hash-chained log in a database | Hash-chained log in a local file, plus the history in Operate |
| A repeated request does no harm | Each change is saved with its event, or not at all | A job that Camunda sends twice is logged once |

**What is weaker here:** there is no one-time token. The check trusts the name in Camunda's "assigned to" field, and Camunda's local default has no password on its API. So anybody who can reach the API on this PC could assign the task to `demo`.

## Run it

You need Windows, Python 3.11 or newer, and Camunda 8 Run 8.10.16. It brings its own Java.

1. Download `camunda8-run-8.10.16-windows-x86_64.zip` from the [official release](https://github.com/camunda/camunda/releases/tag/8.10.16), and unpack it into `runtime`. You should have `runtime\c8run-8.10.16\c8run.exe`.
2. Start Camunda. It listens on this PC only:

   ```powershell
   powershell -ExecutionPolicy Bypass -File start-camunda.ps1
   ```

3. Send the process to Camunda, then keep the worker running:

   ```powershell
   python demo.py deploy
   ```

   ```powershell
   python demo.py worker
   ```

4. In a second window, start a case:

   ```powershell
   python demo.py start case-1
   ```

5. Open http://localhost:8080/tasklist and sign in with `demo` / `demo`, Camunda's local default. Decide, then look at the result in http://localhost:8080/operate
6. Check the audit log, then stop Camunda:

   ```powershell
   python demo.py verify
   ```

   ```powershell
   powershell -ExecutionPolicy Bypass -File stop-camunda.ps1
   ```

`python -m unittest` runs 8 tests without Camunda.

## What was tested on 1 January 2027

The decisions were made with the `demo` user. A script filled in the Tasklist page or called the API. Claude Code built and ran the test, so this isn't a test with real approvers.

| Case | Result |
|---|---|
| Approved as `demo` in Tasklist | Completed, and the simulated fix was carried out |
| Rejected as `demo` in Tasklist | Completed, and the fix was skipped ([screenshot](screenshots/3-operate-rejected.png)) |
| Approved by `agent-1`, who proposed it | Refused by Camunda (409) |
| Approved without a reason | Refused by Camunda (409) |
| Approved while the checker was off | Waited. The fix was carried out only after the checker came back and accepted it |

## Limits

- Local demo only: one PC, one user, two invented cases. Nobody uses it.
- The agent is scripted. Camunda's AI Agent connector isn't used, because it needs a model and a key.
- No real sign-in between people, no roles, no time limit on an approval, and no connection to a real system.
- The audit log can't notice that its newest events were cut off. Gatekeeper handles that, this demo doesn't.
- Time saved: not measured.
- Camunda 8 Run is for development. It shows "Non-production license" and "Non-commercial license".

## What went wrong

- **Camunda didn't start at first.** Java failed with "Unable to establish loopback connection", because it couldn't use its socket file in the Windows temp folder. A tiny Java program proved it, and another folder fixed it.
- **The first log said "approval accepted" for a rejection.** The rule was right, but the word was wrong. It now says "decision accepted".

## 60-second demo

| Time | Show |
|---|---|
| 0-10 s | The diagram: "The agent proposes, and the process waits for a decision" |
| 10-25 s | Try to approve as `agent-1`. Camunda refuses |
| 25-40 s | Approve as `demo` in Tasklist, with a reason |
| 40-50 s | The blue path in Operate |
| 50-60 s | `python demo.py verify`, then the limits |

Built and tested by Claude Code under my direction. I set the goal and the limits.
