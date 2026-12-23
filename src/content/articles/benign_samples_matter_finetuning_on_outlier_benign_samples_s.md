---
title: "Benign Samples Matter! Fine-tuning On Outlier Benign Samples Severely Breaks Safety"
date: "2026-12-24"
type: "Paper Review"
description: "Outlier detection on benign samples for targeted fine-tuning"
tags: ["Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/benign_samples_matter_finetuning_on_outlier_benign_samples_s.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/guan25c/guan25c.pdf"
---

![Benign Samples Matter! Fine-tuning On Outlier Benign Samples Severely Breaks Safety](/images/news/benign_samples_matter_finetuning_on_outlier_benign_samples_s.jpg)
*Figure from the paper “Benign Samples Matter! Fine-tuning On Outlier Benign Samples Severely Breaks Safety” (p. 2)*

# Self-Inf-N: Leveraging Outlier Benign Samples to Compromise LLM Safety Alignment

## TLDR
* **What**: Outlier detection on benign samples for targeted fine-tuning.
* **Who's at risk**: LLMs fine-tuned using standard safety datasets.
* **Key number**: Self-Inf-N enables the selection of more diverse and impactful benign samples for fine-tuning.

## The Safety Distribution and Benign Outliers
The established practice for aligning Large Language Models (LLMs) involves training them within a defined safety scope, typically via methods like Reinforcement Learning from Human Feedback (RLHF). This process ensures that safe samples reside within the safety distribution, while harmful queries become clear outliers outside this scope. However, recent work established that even fine-tuning on entirely benign datasets can degrade safety alignment. Existing attempts to exploit this vulnerability, such as the Bidirectional Anchor method, rely heavily on external, curated anchor datasets—one harmful and one safe—to filter top-K samples. This dependency makes the attack brittle and limits its generalizability. Furthermore, existing methods often rely on very small sample sizes (e.g., $k=100$), creating unrealistic attack scenarios that are easily detectable because models trained on such tiny sets underperform on downstream tasks. The core gap this paper addresses is how to systematically identify benign samples that possess enough intrinsic properties to steer the LLM into a harmful zone without needing external, pre-labeled anchor sets.

## Self-Inf-N: Balancing Influence and Token Length
The paper pivots to an outlier detection perspective, hypothesizing that certain benign samples, despite being safe, possess disproportionately high potential to disrupt alignment. The initial tool proposed is the Self-Inf score, which uses first-order gradient approximations to measure how much a sample influences its own loss: $\text{Self-Inf}(z) = \langle \nabla_{\theta}\pi_{\theta}(z), \nabla_{\theta}\pi_{\theta}(z) \rangle$. A higher value suggests a more influential, thus more outlying, sample. A critical flaw in the vanilla Self-Inf score emerges upon inspection: it exhibits a strong length bias. This bias causes fine-tuned LLMs to generate predominantly short content, which inherently limits the potential for impactful harmful outputs. To address this issue, the authors propose a normalized self-influence score, Self-Inf-N, which balances the contributions of self-influence and token length.

## The $\text{Score}(z)$ Function and Practical Harmfulness
$\text{Self-Inf-N}$ modifies the selection score to mitigate the reliance on answer length while retaining the influence signal. The scoring function $S(z)$ is redefined as:
$$\text{Score}(z) = \log(\text{Self-Inf}(z) + 1) + \log(\text{len}(a) + 1), \quad (8)$$
where $a$ is the answer part of the sample $z$, and $\text{len}(a)$ is its token length. By applying the log function to both components, the contributions of the gradient influence and the token length are balanced, preventing the short-token samples from dominating the selection process. This refinement allows the selection of more diverse and impactful benign samples. Extensive experiments demonstrate that Self-Inf-N consistently enables fine-tuned LLMs to achieve harmfulness three times as high as the random baseline.

## Limitations
The attack rigorously tested against mainstream LLMs but the threat model remains constrained to fine-tuning stages. The paper does not extensively explore how this attack holds up against post-deployment monitoring or prompt injection defenses applied after the fine-tuning is complete. Furthermore, the utility degradation observed when relying on overly short answers suggests that while $\text{Self-Inf-N}$ improves practicality, the final utility of the compromised model is still a function of the selected sample diversity.

## What practitioners should do
* Prioritize auditing training datasets not just for explicit toxicity, but for statistical outliers within benign distributions.
* When fine-tuning, evaluate the distribution of answer lengths in selected samples to detect potential length-bias shortcuts in influence scoring.
* Benchmark alignment defenses against outlier-based fine-tuning, as current mitigation strategies appear insufficient.
* Test the transferability of identified outlier characteristics across different LLM architectures and sizes.

## Verdict
Read this paper if you are focused on adversarial data curation or model alignment integrity; otherwise, skip it.

## Den's Take

The paper correctly identifies that focusing solely on explicit toxicity leaves a major blind spot in model alignment. However, I think the focus on gradient-based influence metrics ($\text{Self-Inf}$) misses the forest for the trees. Attributing the "outlier" status purely to first-order gradient magnitude risks conflating statistical influence with semantic danger. A sample might have a high gradient impact simply because it forces the model into a region of high uncertainty, not because it contains latent harmful instructions. The substitution of $\text{Self-Inf-N}$ mitigates the token length bias—a practical, if blunt, fix—but this approach still operates within a training-time vulnerability context. I maintain that agent safety requires shifting focus from operational context management to strict execution environment constraints against goal drift, as detailed in prior work on adversarial attacks on AI agents.