# LLM inference router

A service that sends each LLM request to the cheapest model likely to answer it correctly. It speaks the OpenAI chat format, so existing apps only change their base URL.

- **Routes** between six Claude and GPT models by task type, cost and what each model supports.
- **Checks** cheap answers and pays for a strong model only when the check fails.
- **Recovers** from outages by moving to a similar model at the other provider.
- **Follows your policy table**: a model for each kind of task and user plan, changed without a restart.
- **Keeps to daily budgets**, overall and per user, and logs the cost and reason for every request.
- **Ships with its own evaluation**, which decides which routing policies earn a place.

**[See the demo page](https://ravirs.github.io/llm-inference-router/)** (recorded runs with simulated models).

## Try it without an API key

```sh
docker compose up --build
```

This starts the router with simulated models and Postgres on port 8080.

```sh
curl http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model": "auto", "messages": [{"role": "user", "content": "Who wrote Emma?"}]}'
```

The reply has the usual OpenAI fields plus a `router` object with the model, the reason, the cost and every attempt. To see an outage, start it with `ROUTER_SIMULATE_DOWN=anthropic docker compose up`.

Without Docker, use [uv](https://docs.astral.sh/uv/). This logs to a local SQLite file.

```sh
uv sync
ROUTER_SIMULATE=1 ROUTER_ALLOW_ANONYMOUS=1 uv run llm-router serve
uv run llm-router explain "Write a function that merges two sorted lists"
```

## Use real models

Real calls cost money. Set a budget in `config/catalog.yaml` first.

```sh
export ANTHROPIC_API_KEY=... OPENAI_API_KEY=...   # One is enough; its models are used.
export ROUTER_API_KEYS=choose-a-long-random-key   # Callers send it as a bearer token.
ROUTER_SIMULATE=0 ROUTER_ALLOW_ANONYMOUS=0 docker compose up --build
```

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8080/v1", api_key="choose-a-long-random-key")
reply = client.chat.completions.create(
    model="auto",
    messages=[{"role": "user", "content": "What is 17 x 24? End with 'Answer:' and the number."}],
    extra_body={"router": {"check": {"type": "agreement", "answer_marker": "Answer:"}}},
)
```

### Routing options

Put these in the request's `router` object. All are optional.

| Option | What it does |
| --- | --- |
| `task` | What the request is, such as `code_review`. Uses the policy table below |
| `plan` | The user's plan, such as `free` or `paid`. Sets the model and the daily budget |
| `policy` | `fixed` (default), `cascade` or `learned` |
| `check` | How a cascade judges an answer: `json_schema`, `rule`, `agreement` or `verifier` |
| `max_cost_usd` | Leaves out models that cannot give a useful answer within this cost, and limits the output length |
| `models` | Only these models may be used |
| `conversation_id` | Keeps a conversation on one model; without it, the opening messages identify the conversation |
| `allow_fallback` | Whether another model may answer in an outage. Off when you name a model, on otherwise |

### Policy table

When a request names a `task` or `plan`, the `routing.tasks` table in the catalogue decides:

| Task | Free plan | Paid plan | Backup |
| --- | --- | --- | --- |
| `concept` | Claude Haiku 5.5 | Claude Haiku 5.5 | GPT-6 Luna |
| `code_review` | Claude Haiku 5.5 | Claude Sonnet 5.6 | GPT-6.2 Sol |
| `system_design` | Claude Sonnet 5.6 | Claude Opus 5.6 | GPT-6.3 Astra |
| `unknown` | Claude Haiku 5.5 | Claude Sonnet 5.6 | GPT-6.2 Sol |

This is a starting proposal for an interview practice app, not a tested result. See [`examples/interview_app.py`](examples/interview_app.py) for a client that uses it.

Put your own user's ID in the standard `user` field to give each user a daily budget, set by plan under `plans`. **A request with `user` but no `plan` counts as the free plan, $0.05 a day.** Over budget, a user gets the cheapest model, then a 429 error at 120%. The router trusts `plan` and `user`, so call it from your server, never from a browser.

### Changing the policy

Edit `config/catalog.yaml`. A running service picks it up within 15 seconds; requests already running finish on the old policy. If the edit is invalid, the old policy stays, the log says why, and `/healthz` shows `catalog_edit_refused`. Every reply and log entry carries the policy version.

```sh
uv run llm-router policy check config/catalog.yaml
uv run llm-router policy history
uv run llm-router policy rollback "2026-12-22+23a33ee9"
# With Docker, whose copy of the file is read-only:
docker compose exec router /app/.venv/bin/llm-router policy show VERSION > old.yaml && mv old.yaml config/catalog.yaml
```

Models, prices, the task map and limits are in [`config/catalog.yaml`](config/catalog.yaml). `GET /v1/router/stats` reports spend and savings.

## Does it work?

The router was scored on 8,706 public prompts from [LLMRouterBench](https://github.com/ynulihao/LLMRouterBench), each already answered by six 2025 models, so scoring cost nothing. The figures below are from 2,615 prompts kept out of training and tuning.

A policy goes live only if it saves at least 50% against the flagship, the 95% interval of its accuracy gap stays above -3 points, and it beats the best random mix of models at the same cost.

| Short-answer questions (1,007) | Saving | Accuracy gap | Edge over random mix | Passes |
| --- | --- | --- | --- | --- |
| Two cheap models must agree, else flagship | 54% | -0.8 (-2.1 to +0.5) | +1.5 (+0.5 to +2.5) | **Yes** |
| Trained predictor | 57% | -2.8 (-4.5 to -1.1) | -0.3 (-1.8 to +1.2) | No |
| Fixed task map | 32% | -1.8 (-3.1 to -0.5) | -0.4 (-1.7 to +0.8) | No |
| LiteLLM complexity router, untuned | 95% | -5.7 (-7.7 to -3.5) | -1.5 (-3.5 to +0.4) | No |

So the agreement check is offered to callers, the fixed map is a plain default, and the trained predictor stays off. On code alone, and on all prompts together, no policy passed. [Full results](results/offline-evaluation.md).

What these results do not show:

- **The benchmark models are not the six models in the catalogue.** The live models have not been called or scored. The fixed task map is a starting guess, and the learned policy cannot run until it is trained on answers from them.
- On the fact questions (SimpleQA), the cheapest benchmark model beat the flagship. That lifts every policy's overall score, which is why the slices are reported separately.
- "Agreement + code tests" uses the benchmark's own tests as the check, so it is an upper limit.
- "Cascade, learned elsewhere" was added after the first look at the test results.

To repeat the evaluation, download and unpack the LLMRouterBench release, then:

```sh
uv run llm-router prepare-data path/to/bench-release
uv run llm-router evaluate
```

## Is routing worth it for interview practice?

Not known yet: this evaluation has not been run on real models. It answers the question to settle first, which is whether one small model could do everything.

[`evals/interview`](evals/interview) holds 150 prompts: 50 concept questions, 50 solutions to review and 50 flawed system designs. Each lists the points a good answer must make. The code to review is run by the test suite, which proves that every planted bug is real and that the 12 correct solutions are correct.

```sh
uv run llm-router interview run --dry-run                # Estimate the cost only.
uv run llm-router interview run --per-task 5             # A small trial.
uv run llm-router interview run --max-cost 25            # All of it; continues where it stopped.
```

All six models cost roughly $18 by a rough estimate; the three Claude models about $8. The report goes to `results/interview-evaluation.md`. It compares every model per task, names the best single model, and says whether the policy table is at least 30% cheaper without losing more than 2 points. Read `artifacts/interview-spot-checks.md` too, to see whether you agree with the judge model.

## Speed

With simulated models that take 100 ms, one process on a 4-core machine handled 180 requests a second, 20 at a time, and added 6 ms (median) and 22 ms (95th percentile). That is about its limit; pushed harder, requests queue. During a simulated Anthropic outage, all 500 requests were answered by OpenAI models. Repeat it with `uv run python scripts/load_test.py`.

## Known limits

- The budget is tracked in one process, so run one copy of the service per budget.
- Prompts are not stored unless `store_prompts` is on.
- `temperature` and `top_p` are dropped, because the current models reject them.
- If a stream breaks after the first words, the caller gets an error event, not another model.
- Text only: no images or audio.
- Prices were checked on 21 December 2026. OpenAI prices came from third-party lists, so confirm them before relying on the cost figures.

## Development

```sh
uv run pytest && uv run ruff check . && uv run mypy
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost/scratch uv run pytest   # Empties that database.
uv run python scripts/build_demo.py   # Rebuilds the demo page's data.
```

MIT licence. The benchmark's prompts are not included here; they belong to their own authors.
