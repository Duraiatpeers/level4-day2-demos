"""Demo C — Send AI telemetry to Application Insights, then query it with KQL   (M4.4)

Instruments one RAG request as three spans, sends a handful of them to your
Application Insights resource, then prints the exact KQL to paste into
Log Analytics.

    python p1_azure_monitor.py            send to Application Insights
    python p1_azure_monitor.py --console  print the spans locally instead

Set APPLICATIONINSIGHTS_CONNECTION_STRING in .env first
(Azure portal -> your Application Insights resource -> Overview -> Connection String).
"""
import os, pathlib, random, sys, time

ROOT = pathlib.Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv; load_dotenv(ROOT / ".env")
except ImportError:
    pass

CONSOLE = "--console" in sys.argv
CONN = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")

from opentelemetry import trace
from opentelemetry.trace import SpanKind

# ---------------------------------------------------------------- 1. exporter
if CONSOLE or not CONN:
    if not CONN and not CONSOLE:
        print("\nNo APPLICATIONINSIGHTS_CONNECTION_STRING found — printing locally instead.\n")
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
    from opentelemetry.sdk.resources import Resource
    provider = TracerProvider(resource=Resource.create({
        "service.name": "maintenance-assistant", "service.version": "2.3.1"}))
    provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
else:
    from azure.monitor.opentelemetry import configure_azure_monitor
    configure_azure_monitor(connection_string=CONN,
                            resource_attributes={"service.name": "maintenance-assistant",
                                                 "service.version": "2.3.1"})
    print(f"\nExporting to Application Insights.\n")

tracer = trace.get_tracer("maintenance.assistant")

# ---------------------------------------------------------------- 2. the app
QUESTIONS = [
    "What is fault code E-217 on station 14?",
    "What is the maintenance interval for the tool changer?",
    "How do I reset the station after a tool-change timeout?",
    "What vibration level triggers an inspection?",
    "Who supplies the gripper seal?",
]
SYSTEM = "You are a plant maintenance assistant. Answer in one short sentence."


def call_model(question):
    """Real GPT call, or a simulated one with --console."""
    if CONSOLE or not CONN:
        time.sleep(random.uniform(0.3, 0.9)); return "simulated answer", "gpt-x-sim", 180, 40
    from openai import AzureOpenAI
    c = AzureOpenAI(azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
                    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"))
    r = c.chat.completions.create(
        model=os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini"),
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": question}], temperature=0)
    return (r.choices[0].message.content or "", getattr(r, "model", "?"),
            r.usage.prompt_tokens, r.usage.completion_tokens)


def answer(question, force_slow=False, force_fail=False):
    # SERVER kind so the root span lands in AppRequests, not AppDependencies
    with tracer.start_as_current_span("POST /ask", kind=SpanKind.SERVER) as root:
        root.set_attribute("prompt.version", "rag-v12")
        root.set_attribute("question.category",
                           "supplier" if "supplies" in question else "maintenance")

        with tracer.start_as_current_span("retrieve") as r:
            time.sleep(random.uniform(0.05, 0.15))
            r.set_attribute("retrieval.count", 0 if force_fail else 3)
            r.set_attribute("retrieval.index_version", "idx-2026-11")
            if force_fail:
                r.set_attribute("failure.category", "retrieval_empty")

        with tracer.start_as_current_span("llm.generate") as g:
            if force_slow:
                time.sleep(1.4)                       # simulate a throttled retry
                g.set_attribute("llm.retry_count", 1)
                g.set_attribute("http.response.status_code", 429)
            text, served, tin, tout = call_model(question)
            g.set_attribute("gen_ai.request.model",
                            os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini"))
            g.set_attribute("gen_ai.response.model", served)
            g.set_attribute("gen_ai.usage.input_tokens", tin)
            g.set_attribute("gen_ai.usage.output_tokens", tout)

        with tracer.start_as_current_span("evaluate") as e:
            time.sleep(0.12)
            e.set_attribute("eval.faithfulness", 0.62 if force_fail else 0.92)

        root.set_attribute("outcome", "degraded" if force_fail else "ok")
        return text


KQL = """
// 1 — request volume, failures and latency, in 15-minute windows
AppRequests
| where TimeGenerated > ago(1h)
| where AppRoleName == 'maintenance-assistant'
| summarize Requests = sum(ItemCount),
            P50ms = percentile(DurationMs, 50),
            P95ms = percentile(DurationMs, 95)
  by bin(TimeGenerated, 15m)
| order by TimeGenerated asc

// 2 — where the time goes: the child spans of the slowest requests
AppDependencies
| where TimeGenerated > ago(1h)
| where AppRoleName == 'maintenance-assistant'
| summarize Calls = count(), AvgMs = avg(DurationMs), P95ms = percentile(DurationMs, 95)
  by Name
| order by P95ms desc

// 3 — one request, end to end (paste an OperationId from query 1)
AppDependencies
| where OperationId == '<operation-id>'
| project TimeGenerated, Name, DurationMs, Success
| order by TimeGenerated asc

// 4 — the AI attributes we attached, pulled out of the span properties
AppDependencies
| where Name == 'llm.generate'
| extend served = tostring(Properties['gen_ai.response.model']),
         inTok  = toint(Properties['gen_ai.usage.input_tokens']),
         outTok = toint(Properties['gen_ai.usage.output_tokens'])
| summarize Calls = count(), AvgIn = avg(inTok), AvgOut = avg(outTok) by served
"""


def main():
    print("=" * 78)
    print("  Sending 12 requests: 10 normal, 1 slow (throttled), 1 degraded (empty retrieval)")
    print("=" * 78 + "\n")

    for i in range(10):
        q = QUESTIONS[i % len(QUESTIONS)]
        slow = (i == 2)
        fail = (i == 3)
        answer(q, force_slow=slow, force_fail=fail)
        flag = " <- slow (429 + retry)" if slow else (" <- degraded (no chunks)" if fail else "")
        print(f"  {i+1:>2}. {q[:48]:<50}{flag}")

    if CONSOLE or not CONN:
        print("\n  Spans printed above. Set the connection string to send them to Azure.\n")
        return

    print("\n  Sent. Application Insights ingestion usually takes 1-3 minutes.")
    print("  Azure portal -> your Application Insights resource -> Logs, then paste:\n")
    print(KQL)


if __name__ == "__main__":
    main()
