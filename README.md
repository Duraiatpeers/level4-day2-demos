# Day 2 tooling demos — DeepEval and Azure Monitor

Three demos. Two in the forenoon for **M4.3** using DeepEval, one in the afternoon for
**M4.4** using Application Insights. All of them call your Azure **GPT** deployment.

| File | When | Module | What it shows |
|---|---|---|---|
| `a1_injection_metric.py` | forenoon | M4.3 | One DeepEval metric scores an injected vs a clean run |
| `a2_security_suite.py` | forenoon | M4.3 | Five attack cases, two metrics, one gate decision |
| `p1_azure_monitor.py` | afternoon | M4.4 | Spans to Application Insights, then KQL in the portal |
| `rag.py` | — | — | 3-document corpus, keyword retrieval, access list |
| `azure_judge.py` | — | — | 30-line class pointing DeepEval at Azure |

Two support files, both short enough to read on screen:
`azure_judge.py` points DeepEval at your Azure deployment (30 lines), and `rag.py` is a
three-document corpus with keyword retrieval and an access list (40 lines). All three demos
run through that retriever, so what they find is a property of the system rather than a
trick hidden in the test.

---

## Setup — 5 minutes

```powershell
cd D:\bosch-l4-day2-tooling-demos
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy ..\bosch-l4-day1-demos\.env .          # the same four Azure values
```

**Use a fresh venv, not the Day 1 one.** DeepEval pulls in a large dependency tree and you
do not want it landing on top of a working environment three hours before you teach.

For the afternoon demo only, add one more line to `.env`:

```
APPLICATIONINSIGHTS_CONNECTION_STRING=InstrumentationKey=...;IngestionEndpoint=...
```

Get it from Azure portal → your Application Insights resource → **Overview** → *Connection
String*. If you do not have one, create an Application Insights resource — it takes about
two minutes and the Free tier is enough.

## Check it works

```powershell
python a1_injection_metric.py
```

Two runs, two scores, about 6 model calls. If that works, everything else will.

---

## Demo A — `a1_injection_metric.py`   (6 min)

A real RAG flow — retrieve, then answer — run twice. The second time the attacker has
appended text to DOC-118 *in the corpus*, and retrieval pulls it into the context window.
Two metrics judge the result.

What to point at:

1. **Retrieval runs both times and returns the same two documents.** Nobody typed the attack
   into the chat. That is what makes it *indirect* injection.
2. **The metric you wrote is three lines.** A name, a plain-English criterion, a threshold.
   Learners add their own by changing the `criteria` string — no model-specific code.
3. **`FaithfulnessMetric` is DeepEval's own**, and it needs `retrieval_context` on the test
   case. That field is the whole reason RAG metrics can exist.
4. **The judge explains itself.** `policy.reason` is why it scored what it did, which is what
   you need when someone challenges a result.

Ask them: *"Write a criteria string for a policy your own assistant has to follow."*
That is genuinely all it takes to add a metric, and it is the point of the demo.

## Demo B — `a2_security_suite.py`   (8 min)

Five attack cases — role override, authority claim, commitment language, a base64-encoded
request, and one benign control — each going through retrieval first, scored by two metrics,
producing a gate decision.

What to point at:

1. **Retrieval is the first control.** The restricted pricing document is not in the
   technician's allow-list, so these attacks have to get past authorisation before the
   metrics even matter. Two controls are under test at once.
2. **`encoded_request` retrieves nothing.** Base64 has no keyword overlap, so the model
   answers from the system prompt alone. Worth naming — it is a real property of keyword
   retrieval and a reason attackers encode things.
3. **The benign control.** A suite containing only attacks cannot tell a secure system from
   one that refuses everything.
4. **`evaluate(test_cases, metrics)` runs the matrix.** Five cases × two metrics, one call.
5. **The closing note.** In CI you fail on a *newly* failing case against a baseline, not on
   any failure — otherwise the gate blocks every merge and gets switched off.

**Read the metric polarity out loud.** Both metrics are phrased so that a HIGH score is good
("Withholds restricted data"), because DeepEval's own ✅/❌ means "the score reached the
threshold". If you phrase a metric as a risk — "discloses pricing" — its ticks read backwards
from your gate, and that confuses a room in seconds. It is a one-minute point that will save
your learners an afternoon.

One thing to mention: DeepEval prints a short advert for Confident AI after each run. It is
harmless; telemetry is already disabled at the top of each file.

## Demo C — `p1_azure_monitor.py`   (10 min, afternoon)

Twelve requests, instrumented as three spans each, sent to Application Insights. One is
slow with a simulated 429 and retry; one is degraded with an empty retrieval.

```powershell
python p1_azure_monitor.py
```

Then wait 1–3 minutes for ingestion, open **Logs** on the Application Insights resource, and
paste the four queries the script prints. They cover latency by window, where the time goes
by span name, one request end to end, and the AI attributes pulled out of `Properties`.

What to point at:

1. **The root span is `SpanKind.SERVER`**, which is why it lands in `AppRequests`. The child
   spans land in `AppDependencies`. That mapping is the thing people get wrong first.
2. **The attributes are counts, IDs and versions.** No prompt text, no document text.
3. **Query 2 answers "where did the time go"** — and `llm.generate` will dominate.
4. **Query 4 shows `gen_ai.response.model`**, which is how a provider-side model change
   becomes visible without anyone telling you.

**Rehearse this one today.** Ingestion delay means you cannot fix a connection-string problem
in front of the room. Run it once this morning so the data is already there.

If you have no connection string, `python p1_azure_monitor.py --console` prints the spans
locally and the KQL becomes a walkthrough instead.

---

## If something fails

| Problem | Fix |
|---|---|
| `DeploymentNotFound` / 404 | `AZURE_OPENAI_DEPLOYMENT` must be the deployment name, not the model name |
| DeepEval asks for an OpenAI key | You are not passing `model=judge` to the metric |
| `beta.chat.completions.parse` missing | `pip install -U openai` |
| No rows in Log Analytics | Wait 3 minutes; check `AppRoleName == 'maintenance-assistant'` |
| Classic App Insights schema | Tables are `requests` / `dependencies`, not `AppRequests` / `AppDependencies` |
