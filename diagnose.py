#!/usr/bin/env python3
"""Diagnose a 404 / 401 from Azure OpenAI.

    python diagnose.py

Prints the exact URL the SDK builds, checks the endpoint form, and asks your
resource which deployments it actually has. No guessing.
"""
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

EP = (os.getenv("AZURE_OPENAI_ENDPOINT") or "").strip()
KEY = (os.getenv("AZURE_OPENAI_API_KEY") or "").strip()
DEP = (os.getenv("AZURE_OPENAI_DEPLOYMENT") or "").strip()
VER = (os.getenv("AZURE_OPENAI_API_VERSION") or "2024-10-21").strip()

print("\nAzure OpenAI diagnostic\n" + "=" * 62)
print(f"  endpoint    {EP!r}")
print(f"  key         {'set, ' + str(len(KEY)) + ' chars, ends ' + KEY[-4:] if KEY else 'MISSING'}")
print(f"  deployment  {DEP!r}")
print(f"  api version {VER!r}")
print("=" * 62)

problems = []
if not EP:
    problems.append("AZURE_OPENAI_ENDPOINT is empty.")
else:
    if not EP.startswith("https://"):
        problems.append("Endpoint must start with https://")
    if EP.rstrip("/").endswith("/openai") or "/openai/" in EP:
        problems.append("Endpoint must NOT include /openai — the SDK appends it. "
                        "Use just https://<resource>.openai.azure.com/")
    if "?" in EP:
        problems.append("Endpoint must not contain a query string (?api-version=...).")
    if "services.ai.azure.com" in EP:
        problems.append("This is an Azure AI Services (Foundry) endpoint. For the AzureOpenAI "
                        "client use the resource's Azure OpenAI endpoint instead: "
                        "https://<resource>.openai.azure.com/  (Foundry: Overview → "
                        "'Azure OpenAI' endpoint, or the Azure portal → Keys and Endpoint).")
    if "/deployments/" in EP:
        problems.append("Endpoint must not contain /deployments/<name>.")
if not DEP:
    problems.append("AZURE_OPENAI_DEPLOYMENT is empty.")

base = EP.rstrip("/")
print("\n  URL the SDK will call:")
print(f"    {base}/openai/deployments/{DEP}/chat/completions?api-version={VER}")

if problems:
    print("\n  LIKELY PROBLEMS")
    for p in problems:
        print(f"    - {p}")


def get(url):
    req = urllib.request.Request(url, headers={"api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        return e.code, body
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


if EP and KEY:
    print("\n" + "=" * 62)
    print("  Asking the resource which deployments exist ...")
    found = False
    for ver in ("2023-03-15-preview", "2024-10-21", VER):
        status, body = get(f"{base}/openai/deployments?api-version={ver}")
        if status == 200 and isinstance(body, dict):
            names = [d.get("id") or d.get("name") for d in body.get("data", [])]
            models = {(d.get("id") or d.get("name")): d.get("model") for d in body.get("data", [])}
            print(f"\n  Deployments on this resource (api-version {ver}):")
            if not names:
                print("    (none - you have no deployments on this resource)")
            for n in names:
                mark = "  <-- your .env" if n == DEP else ""
                print(f"    {n:<34} model: {models.get(n)}{mark}")
            if DEP not in names:
                print(f"\n    >>> {DEP!r} is NOT in this list. That is your 404.")
                print("    >>> Set AZURE_OPENAI_DEPLOYMENT to one of the names above.")
            found = True
            break
        else:
            detail = str(body)[:120] if status is None else ""
            print(f"    api-version {ver}: HTTP {status} {detail}")
    if not found:
        print("\n  Could not list deployments. What the status code means:")
        print("    401 / 403  -> the key does not belong to this endpoint")
        print("    404        -> the endpoint hostname is wrong for Azure OpenAI")
        print("    None       -> network or TLS problem (proxy? VPN?)")

    print("\n" + "=" * 62)
    print("  Trying the chat call directly ...")
    url = f"{base}/openai/deployments/{DEP}/chat/completions?api-version={VER}"
    payload = json.dumps({"messages": [{"role": "user", "content": "ping"}],
                          "max_tokens": 5}).encode()
    req = urllib.request.Request(url, data=payload,
                                 headers={"api-key": KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode())
            print(f"    HTTP {r.status}  OK")
            print(f"    resolved model: {d.get('model')}")
            print("\n  The deployment works. Re-run: python setup_check.py")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:400]
        print(f"    HTTP {e.code}")
        print(f"    {body}")
        if e.code == 404:
            print("\n    404 here means the deployment name or the endpoint host is wrong.")
            print("    Use a name from the deployments list above.")
        if e.code == 401:
            print("\n    401 means the key does not match this endpoint.")
    except Exception as e:
        print(f"    {type(e).__name__}: {e}")
print()
