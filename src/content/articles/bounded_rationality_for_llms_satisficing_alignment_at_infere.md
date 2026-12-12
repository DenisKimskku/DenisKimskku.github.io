---
title: "Bounded Rationality for LLMs: Satisficing Alignment at Inference-Time"
date: "2026-12-13"
type: "Paper Review"
description: "Uses satisficing principles to guide LLM output generation"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/bounded_rationality_for_llms_satisficing_alignment_at_infere.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/chehade25a/chehade25a.pdf"
---

![Bounded Rationality for LLMs: Satisficing Alignment at Inference-Time](/images/news/bounded_rationality_for_llms_satisficing_alignment_at_infere.jpg)
*Figure from the paper “Bounded Rationality for LLMs: Satisficing Alignment at Inference-Time” (p. 3)*

# SITAlign: Satisficing Alignment via Inference-Time Constrained Decoding

## TLDR
*   **What**: Uses satisficing principles to guide LLM output generation.
*   **Who's at risk**: Systems relying on multi-objective reward optimization for alignment.
*   **Key number**: For instance, on the PKU-SafeRLHF dataset with the primary objective of maximizing helpfulness while ensuring a threshold on harmlessness, SITAlign outperforms the state-of-the-art multi-objective decoding strategy by a margin of 22.3% in terms of GPT-4 win-tie rate for helpfulness reward while adhering to the threshold on harmlessness.

## The Gap Between Optimization and Human Choice

Current LLM alignment methods predominantly treat preference feedback as a multi-objective optimization problem, where the goal is to find the single best trade-off across all criteria (e.g., helpfulness, safety, truthfulness). This framework assumes that humans always seek to maximize every objective simultaneously. However, this overlooks how humans actually make decisions. Research in bounded rationality suggests that people often employ satisficing strategies: they focus on optimizing a primary goal while ensuring secondary goals merely meet acceptable thresholds. Existing inference-time methods, such as those employing multi-objective formulations for decoding, treat all criteria as weighted targets. This means they cannot naturally model the requirement that, for example, "the response *must* be harmless," rather than "the response should be *very* harmless." This inability to separate mandatory constraints from aspirational objectives is the specific gap SITAlign targets.

## Satisficing Alignment

The core idea differentiating SITAlign is shifting the alignment paradigm from simultaneous maximization to constrained optimization. Instead of creating a single scalar objective via weighted combination of rewards, satisficing alignment explicitly designates certain criteria as hard constraints ($\beta_i$) that must be met, while allowing the model to focus its search on maximizing a primary objective ($h$). This translates the alignment problem into a constrained controlled decoding problem:

$$\pi^{\text{dec}}(\cdot|s_t) := \arg \max_{\pi \in \Pi} \mathbb{E}_{a \sim \pi(\cdot|s_t)} \left[ Q^*_1(s_t, z) \right] - \beta_1 \text{DKL}(\pi\|\pi^{\text{sft}}(\cdot|s_t)), \quad \text{subject to } \mathbb{E}_{z \sim \pi(\cdot|s_t)} \left[ Q^*_i(s_t, z) \right] \ge \beta_i, \dots$$

Here, $Q^*_i(s_t, z)$ are the action-value functions associated with the $i$-th reward function, and $[\beta_2, \dots, \beta_N]$ are the pre-defined thresholds. This formulation moves beyond simple weighted sums by explicitly enforcing these minimum requirements, directly operationalizing the satisficing principle.

## Dual Variable Estimation

Solving the constrained optimization problem requires finding the optimal primal policy $\pi^*$ and the optimal dual variable vector $\lambda^*$. While the theoretical relationship between these variables is established, finding them at inference time is computationally prohibitive. The paper addresses this by leveraging duality theory. The optimal primal policy $\pi^*_{\lambda}$ for any given $\lambda \in \mathbb{R}^N_+$ is given by:

$$\pi^*_{\lambda}(z|[x, yt]) \propto \pi^{\text{sft}}(z|[x, yt]) \exp \left( \frac{1}{\beta_1} \sum_{i=1}^N \lambda_i Q^*_{\lambda, i}([x, yt], z) \right)$$

Because calculating $\lambda^*$ requires solving a complex optimization problem, SITAlign employs approximations. For the dual variable $\lambda^*$, a closed-form solution is approximated using a quadratic approximation of the objective function, leading to:

$$\lambda^* = \left( \nabla^2_{\lambda} Z_{\lambda}([x, yt]) \right)^{-1} \times \left( \boldsymbol{\beta} - \left( \nabla_{\lambda} Z_{\lambda}([x, yt]) \right) \right)^+$$

This substitution allows the framework to proceed without iterative gradient descent at inference time, though the accuracy of this estimation is subject to the bounds derived in Theorem 5.2.

## Limitations

The framework relies heavily on the ability to estimate the optimal action-value functions ($Q^*$) using baseline policies ($\rho^{BL}_i$), as shown in Algorithm 1. The complexity of this estimation means the derived suboptimality gap, $Sub\text{-}Gap_2(x)$, is bounded by $\Lambda (\beta_1 L_{\log Z} + \beta_{\text{max}})$, suggesting that high KL-divergence ($\beta_1$) or large thresholds ($\beta_{\text{max}}$) increase the gap. Furthermore, the theoretical analysis assumes the existence of well-behaved Lipschitz constants for the involved functions, which may not hold perfectly in production settings with highly varied prompts.

## What practitioners should do

*   When designing alignment objectives, explicitly separate criteria into primary objectives (to be maximized) and secondary objectives (to be constrained by thresholds).
*   Use GPT-4 win rates to estimate appropriate thresholds ($\beta_i$) for secondary attributes, rather than guessing weights for a single objective function.
*   Be aware that the inference-time approximation of $\lambda^*$ introduces a measurable suboptimality gap.
*   Test the framework across diverse tasks, such as Helpfulness/Harmlessness (PKU-SafeRLHF) or Helpfulness/Humor (Anthropic-HH), to validate the threshold choice for different reward models.

## Verdict

Read this paper if you are working on advanced LLM alignment and are dissatisfied with the limitations of multi-objective optimization formulations. Skip it if your alignment pipeline is currently focused only on simple, single-objective fine-tuning.

## Den's Take

The paper makes a necessary shift from assuming maximal optimization to modeling human satisficing, which is a far more realistic view of how users interact with AI. However, the reliance on approximating the dual variable $\lambda^*$ via a quadratic approximation feels like a significant theoretical compromise being pushed into a practical implementation. If the underlying $Q^*$ estimations are noisy, that approximation will amplify the error, leading to policy drift that the paper only vaguely bounds.