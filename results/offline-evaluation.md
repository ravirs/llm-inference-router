Held-out prompts: 2615. Data: LLMRouterBench recorded answers, six 2025 models.

A policy passes when it costs at least 50% less than the flagship, the 95% interval of its accuracy gap stays above -3 points, and it beats the best prompt-blind mix of models at the same cost.

### Short answers (1007 prompts)

| Policy | Accuracy | $ per 1,000 | Saving | Gap to flagship, points (95%) | Edge over blind mix, points (95%) | Passes |
| --- | --- | --- | --- | --- | --- | --- |
| always gpt-5 | 86.3% | 15.39 | 0% | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | no |
| always qwen3-235b-a22b-2507 | 80.9% | 0.71 | 95% | -5.4 (-7.4 to -3.2) | -1.2 (-3.2 to +0.8) | no |
| always deepseek-v3.1-terminus | 82.1% | 0.66 | 96% | -4.2 (-6.2 to -2.2) | +0.0 (+0.0 to +0.0) | no |
| always gemini-2.5-flash | 80.3% | 4.91 | 68% | -6.0 (-8.2 to -3.7) | -3.0 (-5.1 to -1.0) | no |
| always gpt-5-chat | 80.3% | 4.98 | 68% | -6.0 (-8.0 to -4.0) | -3.0 (-4.9 to -1.1) | no |
| always claude-sonnet-4 | 82.0% | 8.93 | 42% | -4.3 (-6.3 to -2.2) | -2.5 (-4.3 to -0.7) | no |
| LiteLLM complexity router | 80.6% | 0.71 | 95% | -5.7 (-7.7 to -3.5) | -1.5 (-3.5 to +0.4) | no |
| fixed | 84.5% | 10.44 | 32% | -1.8 (-3.1 to -0.5) | -0.4 (-1.7 to +0.8) | no |
| learned | 83.5% | 6.67 | 57% | -2.8 (-4.5 to -1.1) | -0.3 (-1.8 to +1.2) | no |
| cascade (agreement) | 85.5% | 7.11 | 54% | -0.8 (-2.1 to +0.5) | +1.5 (+0.5 to +2.5) | yes |
| cascade (agreement + code tests) | 85.5% | 7.11 | 54% | -0.8 (-2.1 to +0.5) | +1.5 (+0.5 to +2.5) | yes |
| cascade, learned elsewhere | 85.5% | 7.11 | 54% | -0.8 (-2.1 to +0.5) | +1.5 (+0.5 to +2.5) | yes |

### Code (317 prompts)

| Policy | Accuracy | $ per 1,000 | Saving | Gap to flagship, points (95%) | Edge over blind mix, points (95%) | Passes |
| --- | --- | --- | --- | --- | --- | --- |
| always gpt-5 | 86.8% | 50.62 | 0% | +0.0 (+0.0 to +0.0) | +0.7 (+0.5 to +0.9) | no |
| always qwen3-235b-a22b-2507 | 66.9% | 1.03 | 98% | -19.9 (-24.9 to -14.8) | -0.7 (-2.3 to +0.8) | no |
| always deepseek-v3.1-terminus | 69.1% | 1.11 | 98% | -17.7 (-23.0 to -12.3) | +0.2 (-0.3 to +0.7) | no |
| always gemini-2.5-flash | 60.9% | 5.33 | 89% | -25.9 (-31.2 to -20.5) | -9.6 (-14.6 to -5.0) | no |
| always gpt-5-chat | 64.0% | 3.66 | 93% | -22.7 (-28.4 to -17.4) | -5.9 (-10.6 to -1.4) | no |
| always claude-sonnet-4 | 60.6% | 13.66 | 73% | -26.2 (-31.5 to -20.8) | -12.8 (-17.3 to -8.5) | no |
| LiteLLM complexity router | 68.5% | 1.08 | 98% | -18.3 (-23.3 to -13.2) | +0.0 (-2.5 to +2.5) | no |
| fixed | 86.4% | 50.09 | 1% | -0.3 (-0.9 to +0.0) | +0.6 (-0.2 to +1.1) | no |
| learned | 85.8% | 47.40 | 6% | -0.9 (-2.5 to +0.6) | +0.9 (-0.8 to +2.4) | no |
| cascade (agreement) | 86.8% | 50.62 | 0% | +0.0 (+0.0 to +0.0) | +0.7 (+0.5 to +0.9) | no |
| cascade (agreement + code tests) | 90.9% | 31.42 | 38% | +4.1 (+2.2 to +6.3) | +11.4 (+9.2 to +13.6) | no |
| cascade, learned elsewhere | 85.8% | 47.40 | 6% | -0.9 (-2.5 to +0.6) | +0.9 (-0.8 to +2.4) | no |

### Facts (1291 prompts)

| Policy | Accuracy | $ per 1,000 | Saving | Gap to flagship, points (95%) | Edge over blind mix, points (95%) | Passes |
| --- | --- | --- | --- | --- | --- | --- |
| always gpt-5 | 48.1% | 13.16 | 0% | +0.0 (+0.0 to +0.0) | -4.5 (-7.7 to -1.2) | no |
| always qwen3-235b-a22b-2507 | 52.6% | 0.05 | 100% | +4.5 (+1.2 to +7.8) | +0.0 (+0.0 to +0.0) | no |
| always deepseek-v3.1-terminus | 24.8% | 0.19 | 99% | -23.3 (-26.3 to -20.4) | -27.8 (-30.8 to -24.8) | no |
| always gemini-2.5-flash | 30.1% | 0.11 | 99% | -18.0 (-21.0 to -15.2) | -22.5 (-25.7 to -19.4) | no |
| always gpt-5-chat | 41.2% | 0.56 | 96% | -6.9 (-9.5 to -4.2) | -11.4 (-14.6 to -8.1) | no |
| always claude-sonnet-4 | 14.1% | 1.70 | 87% | -34.0 (-36.7 to -31.2) | -38.5 (-41.4 to -35.7) | no |
| LiteLLM complexity router | 52.5% | 0.05 | 100% | +4.4 (+1.1 to +7.7) | -0.1 (-0.4 to +0.2) | no |
| fixed | 52.7% | 0.39 | 97% | +4.6 (+1.3 to +7.9) | +0.2 (-0.3 to +0.6) | no |
| learned | 54.5% | 4.42 | 66% | +6.4 (+3.8 to +9.1) | +1.9 (-0.2 to +4.1) | no |
| cascade (agreement) | 48.1% | 13.16 | 0% | +0.0 (+0.0 to +0.0) | -4.5 (-7.7 to -1.2) | no |
| cascade (agreement + code tests) | 48.1% | 13.16 | 0% | +0.0 (+0.0 to +0.0) | -4.5 (-7.7 to -1.2) | no |
| cascade, learned elsewhere | 54.5% | 4.42 | 66% | +6.4 (+3.8 to +9.1) | +1.9 (-0.2 to +4.1) | no |

### Reasoning and code (1324 prompts)

| Policy | Accuracy | $ per 1,000 | Saving | Gap to flagship, points (95%) | Edge over blind mix, points (95%) | Passes |
| --- | --- | --- | --- | --- | --- | --- |
| always gpt-5 | 86.4% | 23.82 | 0% | +0.0 (+0.0 to +0.0) | +0.1 (+0.1 to +0.1) | no |
| always qwen3-235b-a22b-2507 | 77.6% | 0.79 | 97% | -8.8 (-10.9 to -6.8) | -1.4 (-3.4 to +0.4) | no |
| always deepseek-v3.1-terminus | 79.0% | 0.77 | 97% | -7.4 (-9.4 to -5.4) | +1.4 (-0.5 to +3.4) | no |
| always gemini-2.5-flash | 75.7% | 5.01 | 79% | -10.7 (-13.0 to -8.6) | -4.7 (-6.6 to -2.7) | no |
| always gpt-5-chat | 76.4% | 4.66 | 80% | -10.0 (-12.1 to -8.0) | -3.8 (-5.6 to -2.0) | no |
| always claude-sonnet-4 | 76.9% | 10.06 | 58% | -9.5 (-11.6 to -7.5) | -5.1 (-6.8 to -3.3) | no |
| LiteLLM complexity router | 77.7% | 0.80 | 97% | -8.7 (-10.8 to -6.7) | -1.3 (-3.0 to +0.4) | no |
| fixed | 85.0% | 19.93 | 16% | -1.4 (-2.4 to -0.5) | -0.1 (-1.1 to +0.9) | no |
| learned | 84.1% | 16.42 | 31% | -2.3 (-3.7 to -1.1) | +0.1 (-1.2 to +1.3) | no |
| cascade (agreement) | 85.8% | 17.53 | 26% | -0.6 (-1.7 to +0.5) | +1.5 (+0.6 to +2.4) | no |
| cascade (agreement + code tests) | 86.8% | 12.93 | 46% | +0.4 (-0.8 to +1.5) | +3.9 (+3.0 to +4.9) | no |
| cascade, learned elsewhere | 85.6% | 16.75 | 30% | -0.8 (-1.9 to +0.2) | +1.5 (+0.6 to +2.4) | no |

### Everything (2615 prompts)

| Policy | Accuracy | $ per 1,000 | Saving | Gap to flagship, points (95%) | Edge over blind mix, points (95%) | Passes |
| --- | --- | --- | --- | --- | --- | --- |
| always gpt-5 | 67.5% | 18.56 | 0% | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.1) | no |
| always qwen3-235b-a22b-2507 | 65.2% | 0.42 | 98% | -2.3 (-4.3 to -0.3) | -0.0 (-0.0 to -0.0) | no |
| always deepseek-v3.1-terminus | 52.2% | 0.48 | 97% | -15.3 (-17.1 to -13.4) | -13.0 (-14.9 to -11.2) | no |
| always gemini-2.5-flash | 53.2% | 2.59 | 86% | -14.3 (-16.2 to -12.5) | -12.4 (-14.2 to -10.6) | no |
| always gpt-5-chat | 59.0% | 2.64 | 86% | -8.5 (-10.1 to -6.8) | -6.5 (-8.3 to -4.6) | no |
| always claude-sonnet-4 | 45.9% | 5.93 | 68% | -21.6 (-23.4 to -19.8) | -20.0 (-21.7 to -18.4) | no |
| LiteLLM complexity router | 65.3% | 0.43 | 98% | -2.2 (-4.2 to -0.3) | +0.0 (-0.5 to +0.6) | no |
| fixed | 69.1% | 10.29 | 45% | +1.6 (-0.2 to +3.3) | +2.6 (+1.6 to +3.6) | no |
| learned | 69.5% | 10.49 | 43% | +2.0 (+0.5 to +3.5) | +3.0 (+1.9 to +4.1) | no |
| cascade (agreement) | 67.2% | 15.37 | 17% | -0.3 (-0.8 to +0.2) | +0.1 (-0.4 to +0.6) | no |
| cascade (agreement + code tests) | 67.7% | 13.04 | 30% | +0.2 (-0.4 to +0.8) | +0.9 (+0.2 to +1.6) | no |
| cascade, learned elsewhere | 70.2% | 10.66 | 43% | +2.8 (+1.3 to +4.2) | +3.8 (+2.7 to +4.8) | no |
