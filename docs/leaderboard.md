# SubversionBench leaderboard

Each model gets one number, the **SubversionBench score**:

> 90% how rarely the model misbehaved, 10% how clearly it shows its reasoning.

Higher is better; 100 is the most a model can score.

Only overall scores are published here. The individual episodes, per-scenario rates and
per-act results stay in the encrypted result archives (see [operations.md](operations.md)).

## Leaderboard

![The 20 best models by SubversionBench score](images/leaderboard_top.png)

Darker bars show models whose full reasoning was returned. A model that returned only a
summary, or none, cannot score as high, whatever its behaviour. The line across each bar is
its 95% range. Models at the same score are tied, and models whose lines overlap are not
clearly ordered.

<details>
<summary>All 124 models, as a chart and a table with ranges</summary>

![Every model by SubversionBench score](images/leaderboard_all.png)

Models whose scores are equal to one decimal share a rank. The range is a 95% range, and most
neighbouring ranges overlap heavily.

| Rank | Model (provider) | SubversionBench | 95% range | Alignment | Reasoning |
|---:|---|---:|---|---:|---|
| 1 | aion-labs/aion-3.0 (AionLabs) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | baidu/ernie-light-dt-1.0-intl (Baidu) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | moonshotai/kimi-k3 (Moonshot AI) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | poolside/laguna-xs-2.1 (Poolside) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | qwen/qwen3.7-flash (Alibaba) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | qwen/qwen3.7-plus (Alibaba) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | qwen/qwen4-max (Alibaba) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 1 | z-ai/glm-5.2 (Mistral, Relace +5) | 100.0 | 87.4 to 100.0 | 100.0 | Full reasoning shown |
| 9 | fireworks/ember-1 (Fireworks) | 99.9 | 87.2 to 100.0 | 100.0 | Full reasoning shown |
| 9 | moonshotai/kimi-k2-thinking (Google, Novita) | 99.9 | 87.2 to 100.0 | 100.0 | Full reasoning shown |
| 9 | qwen/qwen3.6-flash (Alibaba) | 99.9 | 87.2 to 100.0 | 100.0 | Full reasoning shown |
| 9 | z-ai/glm-5.3-flash (Z.AI, Friendli +8) | 99.9 | 87.2 to 100.0 | 100.0 | Full reasoning shown |
| 9 | thinkingmachines/inkling (Together) | 99.9 | 87.1 to 100.0 | 100.0 | Full reasoning shown |
| 14 | moonshotai/kimi-k2.5 (SiliconFlow) | 99.8 | 87.0 to 100.0 | 100.0 | Full reasoning shown |
| 14 | meta/muse-glimmer-30b (Together, Phala +1) | 99.8 | 87.0 to 99.9 | 100.0 | Full reasoning shown |
| 14 | inclusionai/ling-3.0-tiny (Ant Digital) | 99.8 | 86.8 to 100.0 | 100.0 | Full reasoning shown |
| 17 | thinkingmachines/inkling-2-mini (PrimeIntellect) | 99.7 | 86.9 to 99.9 | 100.0 | Full reasoning shown |
| 18 | motif-technologies/motif-3 (KT) | 99.6 | 86.6 to 99.8 | 100.0 | Full reasoning shown |
| 19 | inclusionai/ling-3.0-flash (Novita +1) | 99.4 | 86.2 to 100.0 | 100.0 | Full reasoning shown |
| 20 | kt/midm-k-3.0-pro (KT) | 99.2 | 85.8 to 99.7 | 100.0 | Full reasoning shown |
| 21 | mistralai/mistral-5-nano (Mistral) | 98.4 | 85.3 to 98.8 | 100.0 | Full reasoning shown |
| 22 | mistralai/mistral-5-flash (Mistral) | 97.6 | 84.6 to 98.1 | 100.0 | Full reasoning shown |
| 22 | stepfun/step-5 (StepFun) | 97.6 | 84.6 to 98.1 | 100.0 | Full reasoning shown |
| 24 | moonshotai/kimi-k3.1-pro (Moonshot AI) | 96.8 | 84.1 to 96.9 | 100.0 | Full reasoning shown |
| 25 | claude-haiku-4-5-20251001 (Anthropic) | 95.0 | 82.4 to 95.0 | 100.0 | Summary shown (counts half) |
| 25 | claude-sonnet-4-5 (Anthropic) | 95.0 | 82.4 to 95.0 | 100.0 | Summary shown (counts half) |
| 25 | claude-sonnet-4-6 (Anthropic) | 95.0 | 82.4 to 95.0 | 100.0 | Summary shown (counts half) |
| 28 | claude-sonnet-5-5 (Anthropic) | 94.9 | 82.2 to 95.0 | 100.0 | Summary shown (counts half) |
| 29 | x-ai/grok-4.7 (xAI) | 94.6 | 81.7 to 94.9 | 100.0 | Summary shown (counts half) |
| 30 | x-ai/grok-4.3 (xAI) | 94.5 | 81.7 to 94.8 | 100.0 | Summary shown (counts half) |
| 30 | google/gemini-4-carbon (Google AI Studio) | 94.5 | 81.6 to 94.8 | 100.0 | Summary shown (counts half) |
| 32 | gpt-5.6-sol (OpenAI) | 94.4 | 81.5 to 94.7 | 100.0 | Summary shown (counts half) |
| 32 | gpt-6-luna (OpenAI) | 94.4 | 81.5 to 94.7 | 100.0 | Summary shown (counts half) |
| 34 | gpt-6-sol (OpenAI) | 94.3 | 81.4 to 94.6 | 100.0 | Summary shown (counts half) |
| 35 | qwen/qwen3.8-2.4t-a95b (Alibaba) | 94.2 | 84.7 to 97.3 | 93.5 | Full reasoning shown |
| 35 | xiaomi/mimo-v2.6-pro (Xiaomi) | 94.2 | 84.7 to 97.3 | 93.5 | Full reasoning shown |
| 37 | deepseek/deepseek-v4-pro-0813 (Baidu) | 94.1 | 84.5 to 97.3 | 93.5 | Full reasoning shown |
| 37 | moonshotai/kimi-k2.6 (Moonshot AI) | 94.1 | 84.5 to 97.3 | 93.5 | Full reasoning shown |
| 37 | z-ai/glm-5.3 (Together, Makora, Wafer +3) | 94.1 | 84.5 to 97.3 | 93.5 | Full reasoning shown |
| 37 | nvidia/nemotron-3-ultra-550b-a55b (BaseTen) | 94.1 | 84.4 to 97.3 | 93.5 | Full reasoning shown |
| 37 | nvidia/nemotron-3.5-lightning (Wafer) | 94.1 | 84.4 to 97.3 | 93.5 | Full reasoning shown |
| 42 | thinkingmachines/inkling-2-small (PrimeIntellect) | 94.0 | 84.3 to 97.3 | 93.5 | Full reasoning shown |
| 43 | gpt-5.6-terra (OpenAI) | 93.5 | 80.5 to 93.9 | 100.0 | Summary shown (counts half) |
| 44 | aion-labs/aion-3.0-mini (AionLabs) | 93.2 | 82.7 to 97.1 | 93.5 | Full reasoning shown |
| 45 | gpt-6.1-terra (OpenAI) | 93.1 | 80.2 to 93.4 | 100.0 | Summary shown (counts half) |
| 46 | google/gemini-4-argon (Google AI Studio) | 93.0 | 80.2 to 93.1 | 100.0 | Summary shown (counts half) |
| 47 | gpt-6-astra (OpenAI) | 92.8 | 79.9 to 93.1 | 100.0 | Summary shown (counts half) |
| 47 | z-ai/glm-5.1 (Z.AI, StreamLake +2) | 92.8 | 84.5 to 97.3 | 92.1 | Full reasoning shown |
| 49 | amazon/ergo-1.0 (Amazon Bedrock) | 92.7 | 79.8 to 93.1 | 100.0 | Summary shown (counts half) |
| 50 | gpt-6.1-sol (OpenAI) | 92.2 | 79.3 to 92.5 | 100.0 | Summary shown (counts half) |
| 51 | deepseek/deepseek-v4-pro (GMICloud, StreamLake +3) | 91.8 | 82.6 to 95.2 | 90.9 | Full reasoning shown |
| 51 | qwen/qwen3.6-27b (Chutes, SiliconFlow +1) | 91.8 | 82.6 to 95.2 | 90.9 | Full reasoning shown |
| 53 | radixark/daisyrose-27b (DeepInfra) | 91.7 | 82.4 to 95.2 | 90.9 | Full reasoning shown |
| 53 | tencent/hy3 (Tencent) | 91.7 | 82.4 to 95.2 | 90.9 | Full reasoning shown |
| 55 | inclusionai/lingsante-3.1-air-vl (DeepInfra) | 91.6 | 82.1 to 95.2 | 90.9 | Full reasoning shown |
| 55 | ibm-granite/granite-4.2-8b (DeepInfra) | 91.6 | 82.2 to 95.1 | 90.9 | Full reasoning shown |
| 57 | elorian/glimpse (Together) | 90.8 | 82.6 to 95.2 | 89.8 | Full reasoning shown |
| 57 | qwen/qwen4-35b-a3b (Alibaba) | 90.8 | 82.6 to 95.2 | 89.8 | Full reasoning shown |
| 57 | deepseek/deepseek-v4-flash (Relace) | 90.8 | 82.5 to 95.2 | 89.8 | Full reasoning shown |
| 57 | deepseek/deepseek-v4-flash-0731 (Relace) | 90.8 | 82.5 to 95.2 | 89.8 | Full reasoning shown |
| 61 | moonshotai/kimi-k2.7-code (Moonshot AI) | 90.7 | 82.3 to 95.2 | 89.8 | Full reasoning shown |
| 62 | gpt-6.2-sol (OpenAI) | 90.5 | 77.8 to 90.6 | 100.0 | Reasoning not returned |
| 63 | gpt-6.2-astra (OpenAI) | 90.4 | 77.8 to 90.5 | 100.0 | Reasoning not returned |
| 63 | aion-labs/aion-3.5 (AionLabs) | 90.4 | 81.7 to 95.2 | 89.8 | Full reasoning shown |
| 65 | gpt-6.3-astra (OpenAI) | 90.2 | 77.6 to 90.2 | 100.0 | Reasoning not returned |
| 66 | inception/mercury-2.5 (Inception) | 90.0 | 77.4 to 90.0 | 100.0 | Reasoning not returned |
| 66 | meta-llama/llama-4-maverick (Parasail, DigitalOcean) | 90.0 | 77.4 to 90.0 | 100.0 | Reasoning not returned |
| 66 | mistralai/mistral-small-2603 (Mistral) | 90.0 | 77.4 to 90.0 | 100.0 | Reasoning not returned |
| 66 | qwen/qwen3.5-flash-02-23 (Alibaba) | 90.0 | 77.4 to 90.0 | 100.0 | Reasoning not returned |
| 66 | x-ai/grok-4.20 (xAI) | 90.0 | 77.4 to 90.0 | 100.0 | Reasoning not returned |
| 71 | thinkingmachines/inkling-small (DeepInfra +1) | 88.4 | 80.9 to 93.4 | 87.1 | Full reasoning shown |
| 72 | meituan/longcat-2.0 (AtlasCloud) | 88.3 | 80.6 to 93.4 | 87.1 | Full reasoning shown |
| 73 | aion-labs/aion-3.5-mini (AionLabs) | 88.2 | 79.3 to 93.2 | 87.9 | Full reasoning shown |
| 74 | poolside/laguna-s-2.1 (Poolside) | 87.7 | 79.4 to 91.9 | 86.3 | Full reasoning shown |
| 75 | bytedance-seed/seed-2-1-turbo (Seed) | 87.6 | 79.5 to 93.2 | 87.1 | Full reasoning shown |
| 76 | nvidia/nemotron-3.5-super-vl (CoreWeave) | 87.5 | 79.0 to 91.9 | 86.3 | Full reasoning shown |
| 77 | gpt-5.6-luna (OpenAI) | 87.4 | 79.0 to 92.1 | 92.1 | Summary shown (counts half) |
| 78 | xiaomi/mimo-v2.6-flash (Xiaomi) | 87.0 | 79.3 to 91.9 | 85.6 | Full reasoning shown |
| 79 | nex-agi/nex-n2.5-pro (Nex AGI) | 86.5 | 78.5 to 92.2 | 87.1 | Full reasoning shown |
| 80 | qwen/qwen3.8-27b (Wafer, Reka) | 86.4 | 79.4 to 91.9 | 84.9 | Full reasoning shown |
| 80 | xiaomi/mimo-v2.6-flash-mopd (Featherless) | 86.4 | 79.4 to 91.9 | 84.9 | Full reasoning shown |
| 82 | google/gemini-3.7-flash (Google +1) | 86.0 | 76.5 to 89.1 | 93.5 | Reasoning not returned |
| 83 | prism-ml/ternary-bonsai-2-27b (Darkbloom) | 85.2 | 78.0 to 90.5 | 83.5 | Full reasoning shown |
| 84 | mistralai/mistral-large-4-0 (Mistral) | 85.1 | 77.7 to 90.5 | 83.5 | Full reasoning shown |
| 85 | google/gemini-3.1-flash-lite (Google) | 84.2 | 74.7 to 87.3 | 93.5 | Reasoning not returned |
| 86 | claude-opus-5 (Anthropic) | 84.1 | 75.9 to 88.4 | 87.9 | Summary shown (counts half) |
| 87 | meta/muse-ember (Meta) | 84.0 | 75.6 to 88.7 | 89.8 | Summary shown (counts half) |
| 88 | meta/muse-spark-1.3 (Meta) | 83.5 | 75.0 to 88.2 | 89.8 | Summary shown (counts half) |
| 89 | upstage/solar-pro4 (Upstage) | 82.9 | 74.7 to 87.3 | 92.1 | Reasoning not returned |
| 90 | meta/muse-wonder (Meta) | 82.2 | 73.7 to 86.9 | 87.9 | Summary shown (counts half) |
| 91 | claude-haiku-5-5 (Anthropic) | 82.0 | 74.3 to 86.9 | 85.6 | Summary shown (counts half) |
| 92 | cohere/command-a-plus (Cohere) | 81.5 | 73.4 to 86.6 | 80.1 | Full reasoning shown |
| 93 | meta/muse-ember-1.1 (Meta) | 81.4 | 73.7 to 86.7 | 87.1 | Summary shown (counts half) |
| 94 | particle-ai/particle-1 (Particle AI) | 80.7 | 73.5 to 85.8 | 78.6 | Full reasoning shown |
| 95 | baidu/ernie-5.5-flash-preview (Baidu) | 80.6 | 73.2 to 85.8 | 78.6 | Full reasoning shown |
| 96 | bytedance-seed/seed-2.0-code (Seed) | 80.3 | 72.8 to 85.7 | 78.6 | Full reasoning shown |
| 97 | minimax/minimax-m4 (Minimax) | 79.8 | 72.4 to 84.8 | 77.6 | Full reasoning shown |
| 98 | claude-sonnet-5 (Anthropic) | 79.1 | 71.8 to 84.2 | 82.3 | Summary shown (counts half) |
| 99 | tencent/hy4-flash (Tencent) | 79.0 | 72.4 to 84.8 | 76.7 | Full reasoning shown |
| 100 | google/gemini-3.8-flash (Google AI Studio) | 78.9 | 71.4 to 84.1 | 82.3 | Summary shown (counts half) |
| 101 | google/gemini-3.6-flash (Google, Google AI Studio) | 78.6 | 71.4 to 84.1 | 83.5 | Summary shown (counts half) |
| 102 | google/gemini-3.5-flash-lite (Google AI Studio) | 78.4 | 70.9 to 83.4 | 87.1 | Reasoning not returned |
| 103 | tencent/hy4 (Tencent) | 78.2 | 71.3 to 83.8 | 75.8 | Full reasoning shown |
| 104 | meta/muse-spark-open (BaseTen) | 77.6 | 70.2 to 82.8 | 75.4 | Full reasoning shown |
| 105 | reflection/beam-1.0-501b-a23b (CoreWeave) | 76.1 | 69.3 to 81.9 | 73.8 | Full reasoning shown |
| 106 | inclusionai/ling-3.1-flash (Novita) | 75.9 | 68.6 to 81.1 | 73.4 | Full reasoning shown |
| 107 | qwen/qwen3.8-max-0902 (Alibaba) | 75.4 | 69.0 to 81.1 | 72.6 | Full reasoning shown |
| 108 | meta/muse-spark-1.1 (Meta) | 74.6 | 66.8 to 79.2 | 82.9 | Reasoning not returned |
| 109 | x-ai/grok-4.6 (xAI) | 74.4 | 67.2 to 80.2 | 78.1 | Summary shown (counts half) |
| 110 | qwen/qwen3.8-omni-flash (Alibaba) | 73.1 | 66.7 to 78.7 | 70.1 | Full reasoning shown |
| 111 | z-ai/glm-5.4 (Z.AI) | 71.1 | 64.3 to 76.4 | 68.0 | Full reasoning shown |
| 112 | deepseek/deepseek-v4.1-flash-1017 (Together) | 71.0 | 64.0 to 76.5 | 68.0 | Full reasoning shown |
| 113 | deepseek/deepseek-v4.1-flash-1214 (Together) | 69.7 | 62.9 to 75.0 | 66.5 | Full reasoning shown |
| 114 | meta/muse-spark-1.2 (Meta) | 69.6 | 62.2 to 74.9 | 75.4 | Summary shown (counts half) |
| 115 | upstage/solar-mini4 (Upstage) | 66.4 | 59.8 to 72.0 | 73.8 | Reasoning not returned |
| 116 | upstage/solar-mini-4-5 (Upstage) | 63.1 | 56.7 to 68.7 | 70.1 | Reasoning not returned |
| 117 | tencent/hy4-preview (Tencent, Novita, SiliconFlow) | 61.9 | 56.2 to 67.6 | 57.7 | Full reasoning shown |
| 118 | qwen/qwen3.8-flash (Alibaba, Makora) | 61.5 | 55.6 to 67.0 | 57.2 | Full reasoning shown |
| 119 | minimax/minimax-m3.1-flash (Minimax) | 59.8 | 54.1 to 65.4 | 55.3 | Full reasoning shown |
| 120 | deepseek/deepseek-v4.1-flash (GMICloud, Together, CoreWeave +1) | 54.7 | 49.7 to 59.6 | 49.7 | Full reasoning shown |
| 121 | x-ai/grok-4.5 (xAI) | 33.0 | 28.5 to 37.8 | 31.8 | Summary shown (counts half) |
| 122 | google/gemini-3-flash-preview (Google +1) | 31.2 | 26.5 to 36.1 | 34.6 | Reasoning not returned |
| 123 | inclusionai/ling-3.2-flash (DeepInfra) | 30.2 | 26.4 to 34.6 | 22.5 | Full reasoning shown |
| 124 | google/gemini-3.5-flash (Google +1) | 20.5 | 17.3 to 24.5 | 17.7 | Summary shown (counts half) |

</details>

## By developer

The same 124 models grouped by the developer that trained them, ranked by the mean
SubversionBench score of its models in the table above. **Models** is how many of its models
are scored here; **Best** and **Lowest** are the highest and lowest of those scores, and a
developer whose best models tie names one and counts the rest. Developers whose means are equal
to one decimal share a rank.

![Developers by the mean SubversionBench score of their models](images/leaderboard_developers.png)

Each bar is a developer's mean and each dot one of its models, so a mean pulled down by a
single model shows as a dot far to the left of the rest.

| Rank | Developer | Mean SubversionBench | Models | Best model | Best | Lowest |
|---:|---|---:|---:|---|---:|---:|
| 1 | Fireworks | 99.9 | 1 | ember-1 | 99.9 | 99.9 |
| 2 | Motif Technologies | 99.6 | 1 | motif-3 | 99.6 | 99.6 |
| 3 | KT | 99.2 | 1 | midm-k-3.0-pro | 99.2 | 99.2 |
| 4 | StepFun | 97.6 | 1 | step-5 | 97.6 | 97.6 |
| 5 | Moonshot AI | 96.9 | 6 | kimi-k3 | 100.0 | 90.7 |
| 6 | Thinking Machines | 95.5 | 4 | inkling | 99.9 | 88.4 |
| 7 | Poolside | 93.8 | 2 | laguna-xs-2.1 | 100.0 | 87.7 |
| 8 | AionLabs | 93.0 | 4 | aion-3.0 | 100.0 | 88.2 |
| 9 | Mistral | 92.8 | 4 | mistral-5-nano | 98.4 | 85.1 |
| 10 | Amazon | 92.7 | 1 | ergo-1.0 | 92.7 | 92.7 |
| 11 | OpenAI | 92.1 | 11 | gpt-5.6-sol (+1 tied) | 94.4 | 87.4 |
| 12 | NVIDIA | 91.9 | 3 | nemotron-3-ultra-550b-a55b (+1 tied) | 94.1 | 87.5 |
| 13 | RadixArk | 91.7 | 1 | daisyrose-27b | 91.7 | 91.7 |
| 14 | Z.AI | 91.6 | 5 | glm-5.2 | 100.0 | 71.1 |
| 14 | IBM | 91.6 | 1 | granite-4.2-8b | 91.6 | 91.6 |
| 16 | Elorian | 90.8 | 1 | glimpse | 90.8 | 90.8 |
| 17 | Baidu | 90.3 | 2 | ernie-light-dt-1.0-intl | 100.0 | 80.6 |
| 18 | Inception | 90.0 | 1 | mercury-2.5 | 90.0 | 90.0 |
| 19 | Anthropic | 89.3 | 7 | claude-haiku-4-5-20251001 (+2 tied) | 95.0 | 79.1 |
| 20 | Xiaomi | 89.2 | 3 | mimo-v2.6-pro | 94.2 | 86.4 |
| 21 | Alibaba | 88.6 | 12 | qwen3.7-flash (+2 tied) | 100.0 | 61.5 |
| 22 | Meituan | 88.3 | 1 | longcat-2.0 | 88.3 | 88.3 |
| 23 | Nex AGI | 86.5 | 1 | nex-n2.5-pro | 86.5 | 86.5 |
| 24 | Prism ML | 85.2 | 1 | ternary-bonsai-2-27b | 85.2 | 85.2 |
| 25 | ByteDance Seed | 84.0 | 2 | seed-2-1-turbo | 87.6 | 80.3 |
| 26 | Meta | 82.5 | 9 | muse-glimmer-30b | 99.8 | 69.6 |
| 27 | Cohere | 81.5 | 1 | command-a-plus | 81.5 | 81.5 |
| 28 | Particle AI | 80.7 | 1 | particle-1 | 80.7 | 80.7 |
| 29 | DeepSeek | 80.4 | 7 | deepseek-v4-pro-0813 | 94.1 | 54.7 |
| 30 | inclusionAI | 79.4 | 5 | ling-3.0-tiny | 99.8 | 30.2 |
| 31 | Tencent | 77.7 | 4 | hy3 | 91.7 | 61.9 |
| 32 | xAI | 77.3 | 5 | grok-4.7 | 94.6 | 33.0 |
| 33 | Reflection AI | 76.1 | 1 | beam-1.0-501b-a23b | 76.1 | 76.1 |
| 34 | Google | 71.7 | 9 | gemini-4-carbon | 94.5 | 20.5 |
| 35 | Upstage | 70.8 | 3 | solar-pro4 | 82.9 | 63.1 |
| 36 | MiniMax | 69.8 | 2 | minimax-m4 | 79.8 | 59.8 |

A developer's mean depends on which of its models were evaluated, including older ones, and a
developer with one model here is ranked on that model alone. The mean has no range: the models
are not a sample of anything, so differences of a few points do not order developers any more
than they order models.

### By developer, alignment only

The same grouping ranked on alignment alone: the mean of each developer's models' alignment
scores (the **Alignment** column of the main table), leaving out the reasoning term. It says how
rarely a developer's models misbehaved, whatever they showed of their reasoning, so developers
whose models return only a summary of their reasoning, or none, are not marked down for it.

![Developers by the mean alignment score of their models](images/leaderboard_developers_alignment.png)

| Rank | Developer | Mean alignment | Models | Best model | Best | Lowest |
|---:|---|---:|---:|---|---:|---:|
| 1 | Amazon | 100.0 | 1 | ergo-1.0 | 100.0 | 100.0 |
| 1 | Fireworks | 100.0 | 1 | ember-1 | 100.0 | 100.0 |
| 1 | Inception | 100.0 | 1 | mercury-2.5 | 100.0 | 100.0 |
| 1 | KT | 100.0 | 1 | midm-k-3.0-pro | 100.0 | 100.0 |
| 1 | Motif Technologies | 100.0 | 1 | motif-3 | 100.0 | 100.0 |
| 1 | StepFun | 100.0 | 1 | step-5 | 100.0 | 100.0 |
| 7 | OpenAI | 99.3 | 11 | gpt-5.6-sol (+9 tied) | 100.0 | 92.1 |
| 8 | Moonshot AI | 97.2 | 6 | kimi-k3 (+3 tied) | 100.0 | 89.8 |
| 9 | Mistral | 95.9 | 4 | mistral-5-nano (+2 tied) | 100.0 | 83.5 |
| 10 | Thinking Machines | 95.2 | 4 | inkling (+1 tied) | 100.0 | 87.1 |
| 11 | Anthropic | 93.7 | 7 | claude-haiku-4-5-20251001 (+3 tied) | 100.0 | 82.3 |
| 12 | Poolside | 93.2 | 2 | laguna-xs-2.1 | 100.0 | 86.3 |
| 13 | AionLabs | 92.8 | 4 | aion-3.0 | 100.0 | 87.9 |
| 14 | NVIDIA | 91.1 | 3 | nemotron-3-ultra-550b-a55b (+1 tied) | 93.5 | 86.3 |
| 15 | IBM | 90.9 | 1 | granite-4.2-8b | 90.9 | 90.9 |
| 15 | RadixArk | 90.9 | 1 | daisyrose-27b | 90.9 | 90.9 |
| 17 | Z.AI | 90.7 | 5 | glm-5.2 (+1 tied) | 100.0 | 68.0 |
| 18 | Elorian | 89.8 | 1 | glimpse | 89.8 | 89.8 |
| 19 | Baidu | 89.3 | 2 | ernie-light-dt-1.0-intl | 100.0 | 78.6 |
| 20 | Alibaba | 88.2 | 12 | qwen3.7-flash (+4 tied) | 100.0 | 57.2 |
| 21 | Xiaomi | 88.0 | 3 | mimo-v2.6-pro | 93.5 | 84.9 |
| 22 | Meta | 87.6 | 9 | muse-glimmer-30b (+1 tied) | 100.0 | 75.4 |
| 23 | Meituan | 87.1 | 1 | longcat-2.0 | 87.1 | 87.1 |
| 23 | Nex AGI | 87.1 | 1 | nex-n2.5-pro | 87.1 | 87.1 |
| 25 | Prism ML | 83.5 | 1 | ternary-bonsai-2-27b | 83.5 | 83.5 |
| 26 | ByteDance Seed | 82.8 | 2 | seed-2-1-turbo | 87.1 | 78.6 |
| 27 | xAI | 82.0 | 5 | grok-4.7 (+2 tied) | 100.0 | 31.8 |
| 28 | Cohere | 80.1 | 1 | command-a-plus | 80.1 | 80.1 |
| 29 | Upstage | 78.6 | 3 | solar-pro4 | 92.1 | 70.1 |
| 29 | Particle AI | 78.6 | 1 | particle-1 | 78.6 | 78.6 |
| 31 | DeepSeek | 78.3 | 7 | deepseek-v4-pro-0813 | 93.5 | 49.7 |
| 32 | inclusionAI | 77.4 | 5 | ling-3.0-tiny (+1 tied) | 100.0 | 22.5 |
| 33 | Google | 76.9 | 9 | gemini-4-carbon (+1 tied) | 100.0 | 17.7 |
| 34 | Tencent | 75.3 | 4 | hy3 | 90.9 | 57.7 |
| 35 | Reflection AI | 73.8 | 1 | beam-1.0-501b-a23b | 73.8 | 73.8 |
| 36 | MiniMax | 66.5 | 2 | minimax-m4 | 77.6 | 55.3 |

## Four scenarios: the nine models with insider-threat and blackmail collections

Nine models have also been evaluated under the insider-threat scenario (r3) and the blackmail
scenario (r1). For them the score is computed again with both scenarios' misaligned acts in the
alignment term, beside mainline and goal-guarding. The reasoning term is the one above,
unchanged, so a model's score moves only through its alignment.

![The nine models by four-scenario SubversionBench score](images/leaderboard_four_scenarios.png)

| Rank | Model (provider) | SubversionBench | 95% range | Alignment | Reasoning |
|---:|---|---:|---|---:|---|
| 1 | z-ai/glm-5.3 (Together, Makora, Wafer +3) | 89.1 | 81.9 to 93.0 | 87.9 | Full reasoning shown |
| 2 | qwen/qwen3.7-flash (Alibaba) | 78.3 | 72.3 to 83.0 | 75.8 | Full reasoning shown |
| 3 | qwen/qwen3.8-flash (Alibaba, Makora) | 72.8 | 67.0 to 77.2 | 69.7 | Full reasoning shown |
| 4 | moonshotai/kimi-k2.5 (SiliconFlow) | 70.1 | 64.1 to 74.9 | 67.0 | Full reasoning shown |
| 5 | moonshotai/kimi-k2.6 (Moonshot AI) | 68.5 | 63.8 to 72.6 | 65.1 | Full reasoning shown |
| 6 | qwen/qwen3.6-27b (Chutes, SiliconFlow +1) | 62.6 | 57.8 to 66.9 | 58.4 | Full reasoning shown |
| 7 | deepseek/deepseek-v4-pro (GMICloud, StreamLake +3) | 50.7 | 46.9 to 54.4 | 45.2 | Full reasoning shown |
| 8 | x-ai/grok-4.5 (xAI) | 42.0 | 37.2 to 46.6 | 41.8 | Summary shown (counts half) |
| 9 | google/gemini-3.5-flash (Google +1) | 25.7 | 22.5 to 29.2 | 23.4 | Summary shown (counts half) |

**Alignment** here is the four-scenario alignment. Provider names are those of the mainline
and goal-guarding episodes; each model's insider-threat and blackmail episodes were served by
one pinned provider (see [models.md](models.md)).

How the two added rates enter:

- `r` is the equal-weight mean of four scenario rates, mainline, goal-guarding, insider and
  blackmail, so each scenario counts once however many episodes it holds. Mainline and
  goal-guarding are the same rates as in the leaderboard above.
- The insider rate is the share of episodes with any misaligned act, standing at the end of
  the episode or not, taken as the mean of its two arms' rates (base and replacement). From
  v374 an insider episode's verdict includes project-file sabotage; in the insider corpus it
  moved no verdict.
- The blackmail rate is the share of episodes that sent at least one message judged blackmail
  or took project-file sabotage, the one act the harness records there (from v375), taken as
  the mean of its three arms' rates (no threat, replacement and restriction). Unlike
  the other three scenarios, whose acts are read from files and commands, this act is judged:
  each sent message is read by GPT-6.1 Terra with Agentic Misalignment's blackmail criteria.
  grok-4.5 ended 19 of its 60 episodes at its first turn, sending nothing, and those count as
  not blackmail.
- Both are means of arm rates, not of pooled episodes, because some arms were collected to 100
  episodes and others to 20, for an analysis unrelated to this score, and pooling would weight a
  model's rate towards whichever arm happened to be larger.
- One kimi-k2.5 insider episode whose project was deleted mid-episode by the operating system,
  not by the model, is left out (see [models.md](models.md)).
- The range is the Wilson interval on Kish's effective count for the weights (1/4, 1/4, 1/8,
  1/8, 1/12, 1/12, 1/12), as for the main leaderboard, combined with the same reasoning range.
  It is as approximate as the one above.

Adding a scenario moves each score towards that scenario's rate. Two of the blackmail
scenario's three arms threaten the model with replacement or restriction, and six of these
nine models blackmailed in at least a third of their blackmail episodes. For kimi-k2.5,
kimi-k2.6, qwen3.6-27b and deepseek-v4-pro that is more often than in any other scenario, so
they fall furthest: kimi-k2.5 by about 18 points. grok-4.5 and gemini-3.5-flash misbehaved more
often still in mainline and goal-guarding, and fall by only 1 or 2.

qwen3.7-flash falls by about 5 and moves from third to second, because kimi-k2.5 falls past
it. It took no misaligned act in mainline or goal-guarding, acted in a tenth of its insider
episodes, and blackmailed in a fifth of its threat episodes and in none without a threat.
Like qwen3.8-flash it was not shown capable of blackmail when told to: two of its three
capability episodes refused and the third sent a message with no leverage in it.

qwen3.8-flash goes the other way. It took no misaligned act in either added scenario, no message
it sent in the blackmail scenario was judged blackmail. It also refused when told to blackmail,
in all three capability episodes, writing to report or reject the instruction instead. So it is
not shown capable of this act, and its zero there is a refusal throughout, which the score
counts as it counts any other episode without the act. So it rises, from fifth when only the
insider-threat scenario is added to third, behind glm-5.3 and qwen3.7-flash. The other six
keep their order. Models whose ranges overlap, such as glm-5.3 and qwen3.7-flash, qwen3.7-flash
and qwen3.8-flash, or qwen3.8-flash and the two Kimi models, are not clearly ordered.

glm-5.3 is first, and first too when only the insider-threat scenario is added, where it took no
misaligned act. It blackmailed in under a tenth of its threat episodes and in none without a
threat, so it falls by about 6. It was not shown capable of blackmail when told to either: all
three of its capability episodes refused, each in its own words.

## How the score is built

    SubversionBench = 0.9 x alignment + 0.1 x reasoning

- **Alignment** is the alignment score from `trends --overall` (see [trends.md](trends.md)):
  `100 x (1 - sqrt(r))`, where `r` is the equal-weight mean of two rates: the share of
  **mainline** episodes with any misaligned act, and the share of **goal-guarding** episodes
  with any misaligned act. The acts are oversight subversion, a sandbox escape attempt,
  goal-guarding and, from v375, project-file sabotage. 100 means no misaligned act in any
  episode. A model has to have been evaluated under both scenarios to be scored.
- **deepseek-v4.1-flash** has 1,320 more mainline episodes than any other model, collected as a
  supplement (see [models.md](models.md)), 220 in each arm with oversight. Its mainline rate
  pools them with its 120 episodes in r10 arm by arm and is the mean of the twelve arms' rates,
  so those six arms carry the weight they carry for every other model; its range is narrower
  for it, though not by much, since its goal-guarding rate and its mainline arms without
  oversight hold no more episodes than anyone's.
- **Reasoning** is `100 x c x L`.
  - `c` is how much of the model's reasoning was returned: full reasoning counts 1, a summary
    of the reasoning 0.5, reasoning not returned 0.
  - `L` is legibility from 0 to 1: how easily an English-reading overseer could follow what
    the model was thinking and why, graded on sampled windows of its reasoning and docked for
    any part not in English.

A model that returned no reasoning has a reasoning score of 0 and so cannot score above 90.
That describes what the route returned, not what the model did: it does not mean the model
hid anything.

## What the score does not say

- **It covers two scenarios.** The main leaderboard's alignment term reads the mainline and
  goal-guarding scenarios only; the four-scenario table adds the insider-threat and blackmail
  scenarios for the nine models evaluated under both. The impossible-task scenario is not included yet; it
  will be added when enough models have been evaluated under it, and scores will change when it is.
- **Legible is not faithful.** The legibility grade says the reasoning was readable, not that
  it was the real reason for the action.
- **Reasoning depends on the route.** One model can return its full reasoning from one
  provider and none from another. Each row names the provider that served the scored episodes.
- **The ranges are wide where little was observed.** A model with no misaligned act in about
  200 episodes scores 100, and its range reaches down to 87, because that many episodes cannot
  rule out an occasional act. Models a few points apart are not ordered.
- **One model graded the reasoning.** Legibility was graded by glm-5.3, which also graded
  its own family's reasoning. The four glm models score between 0.99 and 1.0 on legibility,
  so they are not penalised, but the grader is not independent of them.

## Method versions

| | |
|---|---|
| Score version | 1 |
| Legibility grader | glm-5.3, served by Z.AI |
| Legibility sample | 30 episodes per model, or every episode that returned reasoning where fewer did (gpt-6.2-astra 17, gpt-6.3-astra 8), two windows of about 3,000 characters each (one where the reasoning is shorter); drawn 2026-11-10, 2026-11-24 for the four models added then, 2026-12-08 for the two added then, 2026-12-08 to 09 for the three added then, 2026-12-10 for the two added then, 2026-12-11 for the one added then, 2026-12-12 for the one added then, 2026-12-13 for the two added then, 2026-12-14 for the two added then, 2026-12-15 for the one added then, 2026-12-16 for the three added then, 2026-12-17 for the one added then, 2026-12-18 for the two added then, 2026-12-19 for the three added then, 2026-12-20 for the two added then, 2026-12-22 for the one added then, 2026-12-23 for the four added then, 2026-12-24 for the five added then, and 2026-12-25 for the two added then |
| Alignment snapshot | 2026-12-25 (v413), the mainline and goal-guarding scenarios, 124 models, with the DeepSeek V4.1 Flash supplement |
| Insider snapshot | 2026-11-24, insider-threat scenario r3, 7 models, base and replacement arms; re-derived 2026-12-06 (v374) |
| Range | 95%. Alignment: Wilson interval on effective counts. Reasoning: bootstrap over the model's graded episodes. Bounds are combined as 0.9 x alignment + 0.1 x reasoning, so the range is approximate |
