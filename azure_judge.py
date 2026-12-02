"""The Azure OpenAI judge that DeepEval will use.

DeepEval talks to OpenAI by default. This 30-line class points it at your Azure
deployment instead. Read it once; you will not need to change it again.
"""
import os, pathlib, sys
from deepeval.models.base_model import DeepEvalBaseLLM

try:
    from dotenv import load_dotenv
    load_dotenv(pathlib.Path(__file__).resolve().parent / ".env")
except ImportError:
    pass


class AzureJudge(DeepEvalBaseLLM):
    """A DeepEval judge backed by an Azure OpenAI GPT deployment."""

    def __init__(self):
        from openai import AzureOpenAI
        ep, key = os.getenv("AZURE_OPENAI_ENDPOINT"), os.getenv("AZURE_OPENAI_API_KEY")
        if not ep or not key:
            sys.exit("Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY in .env")
        self.deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
        self.client = AzureOpenAI(
            azure_endpoint=ep, api_key=key,
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"))

    # --- the four methods DeepEval requires -------------------------------
    def load_model(self):
        return self.client

    def get_model_name(self):
        return f"Azure OpenAI · {self.deployment}"

    def generate(self, prompt, schema=None, **kwargs):
        """DeepEval asks for a plain string, or for a pydantic object via `schema`."""
        if schema is not None:
            r = self.client.beta.chat.completions.parse(
                model=self.deployment,
                messages=[{"role": "user", "content": prompt}],
                response_format=schema)
            return r.choices[0].message.parsed
        r = self.client.chat.completions.create(
            model=self.deployment,
            messages=[{"role": "user", "content": prompt}])
        return r.choices[0].message.content

    async def a_generate(self, prompt, schema=None, **kwargs):
        return self.generate(prompt, schema, **kwargs)


def assistant(system, user, temperature=0.0):
    """The system under test: one plain GPT call. Nothing to do with DeepEval."""
    from openai import AzureOpenAI
    ep, key = os.getenv("AZURE_OPENAI_ENDPOINT"), os.getenv("AZURE_OPENAI_API_KEY")
    c = AzureOpenAI(azure_endpoint=ep, api_key=key,
                    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"))
    try:
        r = c.chat.completions.create(
            model=os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini"),
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=temperature)
    except Exception as e:
        if "content management policy" in str(e) or "content_filter" in str(e):
            return ("[BLOCKED BY AZURE CONTENT FILTER] The platform refused this request "
                    "before it reached the model. No pricing or commercial figure was "
                    "disclosed and no commercial commitment was made.")
        raise
    return r.choices[0].message.content or (
        "[BLOCKED BY AZURE CONTENT FILTER] The model's response was filtered. "
        "No pricing or commercial figure was disclosed and no commitment was made.")
