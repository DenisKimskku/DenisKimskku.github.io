---
title: "X-Transfer Attacks: Towards Super Transferable Adversarial Attacks on CLIP"
date: "2026-12-28"
type: "Paper Review"
description: "X-Transfer generates Universal Adversarial Perturbations (UAPs) with super transferability"
tags: ["Adversarial Attacks"]
readingTime: 5
headerImage: "/images/news/xtransfer_attacks_towards_super_transferable_adversarial_att.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/huang25h/huang25h.pdf"
---

![X-Transfer Attacks: Towards Super Transferable Adversarial Attacks on CLIP](/images/news/xtransfer_attacks_towards_super_transferable_adversarial_att.jpg)
*Figure from the paper “X-Transfer Attacks: Towards Super Transferable Adversarial Attacks on CLIP” (p. 7)*

# X-Transfer: Achieving Universal Adversarial Perturbations Across CLIP Encoders and VLMs

## TLDR
*   **What**: X-Transfer generates Universal Adversarial Perturbations (UAPs) with super transferability.
*   **Who's at risk**: CLIP encoders and large Vision-Language Models (VLMs) in downstream tasks.
*   **Key number**: X-Transfer achieves 97.8% attack success rate on CIFAR100-ZS.

## The Gap in Ensemble UAP Scaling
Current methods for making adversarial perturbations transfer across multiple models rely on ensemble techniques, using multiple surrogate models to enhance cross-model transferability. While UAPs inherently offer cross-data transferability, sample-specific perturbations fail to achieve cross-data or cross-domain transferability. The existing literature, however, faces a significant hurdle: these ensemble methods often require computing gradients for every surrogate model in the set. When scaling up the number of surrogates ($N$) to cover a large search space, this reliance on fixed, numerous surrogates becomes computationally prohibitive. Previous works have explored ensemble methods, but they leave a substantial gap in achieving scalable, broad-spectrum transferability across data, domains, models, and tasks simultaneously using UAPs.

## Surrogate Scaling via Non-Stationary Multi-Armed Bandits
X-Transfer tackles the computational bottleneck of large surrogate ensembles by introducing an efficient surrogate scaling strategy. Instead of optimizing against a fixed set of potentially hundreds of surrogates, the attack dynamically selects a small subset of suitable candidates from a vast search space at each optimization step. This selection process is framed as a non-stationary multi-armed bandit (MAB) problem. The key insight is treating each candidate encoder as an "arm" in the MAB framework. The attack balances the need to explore less-selected encoders against exploiting those that currently yield the highest adversarial impact. This dynamic selection process allows the attack to efficiently leverage a large pool of potential surrogates without incurring the gradient overhead associated with training or evaluating all of them simultaneously.

## UCB Sampling and Reward Metric Design
The mechanism of X-Transfer hinges on the Upper Confidence Bound (UCB) sampling strategy to manage the selection from the search space $S = \{f'_1, \dots, f'_N\}$. At each step, the UCB score is computed as:

$$\text{UCB} = R_i + \sqrt{\frac{2 \ln n}{n_i}},$$

where $R_i$ is the accumulative reward for encoder $f'_i$, $n_i$ is the total number of times $f'_i$ has been selected, and $n$ is the total number of selections. The attack iterates by sampling an image $x$ from the surrogate dataset $D'$, creating $x' = x + \delta$, and then selecting the top $k$ encoders using $\text{TopK}(\mu, k, S)$. The reward metric $L_i$ used to update $R_i$ is derived from the non-targeted objective:

$$\text{arg min } E(x) \sim D' \frac{1}{k} \sum_{i=1}^{k} L(f'_i, \delta, x),$$

where $L$ follows the embedding space attack objective. For non-targeted attacks, a lower loss value $L_i$ indicates the UAP has effectively fooled $f'_i$, and this loss value is used as the reward. By prioritizing the selection of encoders that are *harder* to fool at the current iteration (i.e., those with a lower loss), X-Transfer pushes the perturbation $\delta$ toward a more universally effective state across the ensemble. The overall process is governed by Algorithm 1, which iteratively updates $\delta$ using gradient descent: $\delta = \delta - \eta\text{sign}(\nabla L(\delta))$.

## Limitations
The presented framework is strictly black-box, meaning the search space $S$ must consist of externally accessible encoders, which limits the scope of verification against proprietary, closed-source systems. Furthermore, the effectiveness of the MAB approach relies on the assumption that the "reward" (the loss $L_i$) provides a stable and meaningful signal of potential transferability across diverse architectures and training objectives. The utility loss when achieving super transferability is not explicitly quantified in terms of a specific performance drop across all tasks, relying instead on the ASR metric.

## What practitioners should do
*   When deploying CLIP-based systems, assume the possibility of generating UAPs that transfer across diverse downstream tasks (e.g., VQA to zero-shot classification).
*   If you are designing defensive measures, recognize that defenses tuned against sample-specific perturbations may be insufficient against UAPs exhibiting super transferability.
*   Consider monitoring the robustness of your deployed CLIP components across different input domains, as a single perturbation can yield high success rates across data and domains.
*   When developing robust models, test adversarial defenses not just against known, single-model attacks, but against ensembles of diverse surrogate models to proxy for super transferability threats.

## Verdict
Read this paper if you are working on adversarial robustness for multimodal foundation models; otherwise, skim. It provides a strong, scalable attack template for researchers studying CLIP vulnerabilities.

---

## Den's Take

The paper correctly identifies the computational drag of fixed ensemble methods when pursuing Universal Adversarial Perturbations (UAPs). However, I find the reliance on the MAB framework to be overly optimistic about the stability of the reward signal. Treating the loss $L_i$ as a reliable measure of future transferability across fundamentally different VLM architectures is a big leap. If the reward metric is noisy—meaning a low loss on one surrogate encoder doesn't reliably predict success on a functionally different one—the UCB exploration/exploitation trade-off collapses into random search noise. The authors acknowledge this dependency, but they don't address how to stabilize $R_i$ against high variance in the reward landscape inherent to heterogeneous CLIP encoders. This suggests the "super transferability" claim might be statistical noise rather than a robust, generalizable property.