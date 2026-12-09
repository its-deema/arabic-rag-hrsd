"""send a prompt to an LLM and get text back.

Every model hides behind one function, generate(prompt). The rest of the
pipeline only calls generate(), so switching models means changing MODEL,
nothing else. Same idea as search(query, k) for the search methods.

Run:  python -m arabic_rag.generate "ما هي مدة الإجازة السنوية؟"
"""
import os
import sys

from dotenv import load_dotenv

load_dotenv()  # copies the lines of .env (e.g. ANTHROPIC_API_KEY=...) into os.environ

# Haiku while we build and debug. Switch to claude-sonnet-5-5
# or claude-opus-5-5 for the final scores, e.g.  LLM_MODEL=claude-sonnet-5-5 python -m ...
MODEL = os.getenv("LLM_MODEL", "claude-haiku-5-5")

# Running total of tokens, so we can see what a run costs.
TOKENS = {"input": 0, "output": 0}
# Why the last call stopped ("end_turn" is normal). "max_tokens" means thinking
# used up the budget before any answer text; "refusal" means the model declined.
LAST = {"stop_reason": None}

_client = None


def generate(prompt, system=None, max_tokens=4000, model=None, **extra):
    """Send one prompt, return the model's text answer. model=None means MODEL."""
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY by itself

    kwargs = {"system": system} if system else {}
    response = _client.messages.create(
        model=model or MODEL,
        max_tokens=max_tokens,  # upper limit for thinking + answer together
        messages=[{"role": "user", "content": prompt}],
        **kwargs,
        **extra,  # any other API option, e.g. thinking={"type": "disabled"}
    )
    TOKENS["input"] += response.usage.input_tokens
    TOKENS["output"] += response.usage.output_tokens

    LAST["stop_reason"] = response.stop_reason
    if response.stop_reason == "refusal":  # the model declined to answer
        return ""
    # The reply is a list of blocks (thinking, text, ...). Keep only the text.
    return "".join(b.text for b in response.content if b.type == "text")


if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "قل مرحبا في جملة واحدة"
    print(f"Model: {MODEL}\n")
    print(generate(question))
    print(f"\nTokens: {TOKENS}")
