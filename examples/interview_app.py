"""The interview practice app's three kinds of request, sent with the ordinary OpenAI client.

Start the router first; see "Try it without an API key" in the README.
"""

import os

from openai import OpenAI

client = OpenAI(
    base_url=os.environ.get("ROUTER_URL", "http://127.0.0.1:8080/v1"),
    api_key=os.environ.get("ROUTER_KEY", "none"),
)
TWO_SUM = """def two_sum(nums, target):
    seen = {}
    for i, n in enumerate(nums):
        seen[n] = i
        if target - n in seen:
            return [seen[target - n], i]"""
PROMPTS = {
    "concept": "Explain JavaScript closures.",
    "code_review": f"Review this Two Sum solution:\n\n{TWO_SUM}",
    "system_design": "Critique this URL shortener: one MySQL server, read on every redirect.",
}

for plan in ("free", "paid"):
    for task, prompt in PROMPTS.items():
        reply = client.chat.completions.create(
            model="auto",
            messages=[{"role": "user", "content": prompt}],
            user=f"demo-{plan}",  # Your own user's ID; it picks whose daily budget pays.
            extra_body={"router": {"task": task, "plan": plan}},
        )
        about = reply.model_extra["router"]
        print(f"{plan:<5} {task:<14} {reply.model:<18} ${about['cost_usd']:.5f}  {about['reason']}")
