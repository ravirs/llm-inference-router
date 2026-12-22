"""Send concurrent requests to a running router and report how much time it adds.

Start the router with ROUTER_SIMULATE=1 first: against real providers this costs money.
"""

import argparse
import asyncio
import time
from collections import Counter

import httpx

PROMPTS = [
    "Who wrote Emma?",
    "Write a Python function that merges two sorted lists.",
    "Prove that the square root of 2 is irrational.",
    "Extract every date from this email: we meet on 3 May and again on 9 June.",
    "Write a short thank-you note to a colleague.",
]


async def main(url: str, count: int, concurrency: int, key: str) -> None:
    added: list[float] = []
    outcomes: Counter[str] = Counter()
    gate = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency)
    headers = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(limits=limits, headers=headers, timeout=60) as client:

        async def one(i: int) -> None:
            message = {"role": "user", "content": f"{PROMPTS[i % len(PROMPTS)]} ({i})"}
            async with gate:
                began = time.perf_counter()
                reply = await client.post(url, json={"model": "auto", "messages": [message]})
                total = (time.perf_counter() - began) * 1000
            if reply.status_code != 200:
                outcomes[f"error {reply.status_code}"] += 1
                return
            attempts = reply.json()["router"]["attempts"]
            outcomes["answered after failover" if len(attempts) > 1 else "answered"] += 1
            added.append(total - sum(a["ms"] for a in attempts))

        began = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(count)))
        seconds = time.perf_counter() - began
    added.sort()
    print(f"{count} requests, {concurrency} at a time, {count / seconds:.0f} per second")
    print(", ".join(f"{n} {what}" for what, n in outcomes.items()))
    if added:
        p50, p95, p99 = (added[int(q * (len(added) - 1))] for q in (0.5, 0.95, 0.99))
        print(f"time added on top of the provider: p50 {p50:.1f}, p95 {p95:.1f}, p99 {p99:.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8080/v1/chat/completions")
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--key", default="none")
    a = parser.parse_args()
    asyncio.run(main(a.url, a.requests, a.concurrency, a.key))
