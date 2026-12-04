---
title: "SEAL: Safety-enhanced Aligned LLM Fine-tuning via Bilevel Data Selection"
date: "2026-12-05"
type: "Paper Review"
description: "SEAL uses bilevel optimization to rank fine-tuning data"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/seal_safetyenhanced_aligned_llm_finetuning_via_bilevel_data_.jpg"
paperUrl: "https://proceedings.iclr.cc/paper_files/paper/2025/file/4d5d91b4525151fc0fee1048332bfb6d-Paper-Conference.pdf"
---

![SEAL: Safety-enhanced Aligned LLM Fine-tuning via Bilevel Data Selection](/images/news/seal_safetyenhanced_aligned_llm_finetuning_via_bilevel_data_.jpg)
*Figure from the paper “SEAL: Safety-enhanced Aligned LLM Fine-tuning via Bilevel Data Selection” (p. 3)*

# SEAL: Safety-Enhanced Alignment via Bilevel Data Selection

## TLDR
*   **What**: SEAL uses bilevel optimization to rank fine-tuning data.
*   **Who's at risk**: LLM fine-tuning services using mixed-quality datasets.
*   **Key number**: Models trained with SEAL demonstrate superior quality over multiple baselines, with 8.5% and 9.7% win rate increase compared to random selection respectively on LLAMA-3-8B-INSTRUCT and MERLINITE-7B models.

## Bridging Alignment and Fine-Tuning Conflicts

The process of fine-tuning Large Language Models (LLMs) on task-specific data is standard practice for improving downstream performance. Yet, this adaptation often compromises the model's pre-existing safety alignment. The conflict arises because optimizing the fitting loss on certain fine-tuning data can directly increase the safety alignment loss, as noted by previous work observing that even benign fine-tuning can damage alignment. Current data selection methods, like Data Selection via Importance Resampling (DSIR), rely on single-level metrics (e.g., gradient similarity) applied to the raw dataset. These methods fail to guarantee that the resulting fine-tuned model will optimally satisfy the safety constraints. The gap this paper addresses is the lack of a principled, optimization-driven way to select training samples such that the resultant model achieves both good task fit *and* strong safety alignment simultaneously.

## Bilevel Optimization for Data Selector Training

SEAL introduces a data selector $\sigma(\omega)$ trained using a bilevel optimization problem. This formulation dictates that the goal is to minimize the upper-level safety loss on the safe dataset $D_{safe}$, subject to the constraint that the resulting model $\theta^*(\omega)$ is the minimizer of the lower-level fine-tuning loss across the weighted fine-tuning dataset $D$. The core insight is that by framing this as a bilevel problem, the selection process is directly optimized toward the target safety behavior, unlike heuristic single-level scoring. The paper tackles the computational cost associated with solving this bilevel problem, which typically requires second-order derivatives, by introducing a penalty relaxation technique. This relaxation allows for a gradient-based solution that only requires first-order derivatives, enabling its application to large LLM parameter spaces.

## The Memory-Efficient Data Selector Update

The mechanism operates through iterative updates involving the data selector parameter $\omega$ and the LLM parameters $\theta$. The penalized problem (3) is solved using stochastic gradient descent. The model parameter $\theta$ is updated via:
$$\theta_{k+1} = \theta_k - \beta_k \left( (1-\gamma_k)\nabla\ell(\theta_k; z_{i}^{safe}) + \gamma_k \sigma_j(\omega_k)\nabla\ell(\theta_k; z_j) \right)$$
The selector $\omega$ is updated using the loss gap between the current model $\theta_k$ and an auxiliary model $\hat{\theta}_k$:
$$\omega_{k+1} = \omega_k - \alpha_k \left( \ell(\theta_k; z_j) - \ell(\hat{\theta}_k; z_j) \right) \nabla\sigma_j(\omega_k)$$
This update effectively weights the ascent direction $\nabla\sigma_j(\omega_k)$ by the loss gap. A large positive gap $\ell(\theta_k; z_j) - \ell(\hat{\theta}_k; z_j)$ implies that sample $z_j$ is fitted worse by the safety-aware model $\theta_k$ than by the pure data-fitting model $\hat{\theta}_k$, suggesting $z_j$ is misaligned with $D_{safe}$, thus causing the selector to decrease its rank. The memory-efficient variant (Algorithm 2) bypasses the auxiliary $\hat{\theta}$ update under the assumption that $\min_{\theta} \sum \sigma_i(\omega) \ell(\theta; z_i) \approx 0$.

## Limitations

The framework assumes the existence of a safety-aligned LLM for initial alignment (S1), which might not be available for all deployment scenarios. Furthermore, the memory-efficient variant relies on the assumption that the minimum fine-tuning loss across the selected data is near zero, a condition that may not hold for all task types. The transferability test suggests the selector can be trained on smaller models, but the paper does not provide comprehensive analysis on the fidelity loss when applying a selector trained on a smaller model to a much larger target model.

## What practitioners should do

*   If fine-tuning on large, user-provided datasets, use SEAL to rank samples, leveraging an existing safety-aligned model for initial training.
*   If computational resources limit the full bilevel optimization, utilize the memory-efficient variant (Algorithm 2) provided the fine-tuning loss is expected to be close to zero.
*   Recognize that the selector trained in SEAL can be reused across different LLMs, potentially saving significant compute costs during subsequent fine-tuning runs.

## Verdict

Read this paper if you are working on production LLM fine-tuning where maintaining safety alignment alongside task specialization is a concern. Skip it if you are only interested in prompt-level jailbreaking or basic fine-tuning procedures.

---

## Den's Take

The paper frames bilevel optimization as the definitive solution to the alignment/fit conflict in fine-tuning. However, this approach seems to overstate its practicality for the general case. The reliance on an initial safety-aligned LLM ($S1$) is a major practical constraint; if you don't have a good safety baseline, the entire bilevel structure collapses into an arbitrary optimization starting point. Moreover, the memory-efficient variant's assumption—that the minimum fine-tuning loss across the selected data is near zero—is a massive, untestable simplification. For complex, highly specialized tasks where the optimal fit loss will naturally be non-zero, this approximation is likely to introduce systemic bias into the data selection process, effectively trading computational tractability for potentially poor final performance.