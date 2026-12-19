---
title: "Towards LLM Unlearning Resilient to Relearning Attacks: A Sharpness-Aware Minimization Perspective and Beyond"
date: "2026-12-20"
type: "Paper Review"
description: "Using sharpness-aware minimization (SAM) to stabilize unlearned models"
tags: ["Adversarial Attacks", "Privacy", "Machine Unlearning", "Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/towards_llm_unlearning_resilient_to_relearning_attacks_a_sha.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/fan25e/fan25e.pdf"
---

![Towards LLM Unlearning Resilient to Relearning Attacks: A Sharpness-Aware Minimization Perspective and Beyond](/images/news/towards_llm_unlearning_resilient_to_relearning_attacks_a_sha.jpg)
*Figure from the paper “Towards LLM Unlearning Resilient to Relearning Attacks: A Sharpness-Aware Minimization Perspective and Beyond” (p. 6)*

# Sharpness-Aware Minimization for Defending LLM Unlearning Against Relearning Attacks

## TLDR
*   **What**: Using sharpness-aware minimization (SAM) to stabilize unlearned models.
*   **Who's at risk**: LLM deployments relying on approximate data removal for privacy/safety.
*   **Key number**: Smoothness-enhanced unlearning consistently improves resistance to relearning attacks.

## The Vulnerability of Approximate LLM Unlearning
LLM unlearning serves as a necessary post-pretraining technique to adhere to data regulations and mitigate safety risks by removing the influence of specific, undesirable data. The standard formulation balances forgetting the target data ($D_f$) using a forget loss ($\ell_f$) against preserving general model utility using a retain loss ($\ell_r$):

$$\min_\theta \ell_f(\theta|D_f) + \lambda \ell_r(\theta|D_r)$$

However, this standard setup is fundamentally brittle. Research has shown that these unlearned models are susceptible to "relearning attacks." These attacks allow adversaries to quickly reverse the unlearning process by fine-tuning the model using only a small subset of the original forget data ($D'_f$). This process attempts to recover the knowledge that was supposed to be erased. As shown in Fig. 1-(a), the NPO-unlearned model (termed ‘Unlearn’) achieves a much higher UE compared to the original model prior to unlearning (referred to as ‘Origin’).

## The Min-Max Robust Optimization Framework
The paper frames the defense against relearning as an adversary-defense game, analogous to adversarial training. The core insight is shifting the optimization goal from merely minimizing the forget loss to minimizing the forget loss *against the worst-case weight perturbation* introduced by the relearning adversary. This translates the problem into a min-max robust optimization problem:

$$\min_\theta \max_{\|\delta\|_p \le \rho} \ell_f(\theta + \delta|D_f) := \ell_{\text{SAM}}^f(\theta) + \lambda \ell_r(\theta|D_r)$$

Here, the inner maximization step simulates the relearning attack by finding the perturbation $\delta$ that maximizes the forget loss, constrained by a small norm $\rho$. This maximization step directly counters the adversary's ability to move the weights back towards the forgotten information. We demonstrate that the robust optimization framework for LLM unlearning naturally aligns with sharpness-aware minimization (SAM). SAM was originally developed to enhance model generalization by encouraging a uniformly low loss across the neighborhood of a given model, thereby promoting a smooth loss landscape. We will show that smoothness optimization, such as SAM, is a critical yet underexplored factor for enhancing unlearning robustness against relearning attacks.

## Curvature Regularization and Smoothness Optimization
The mechanism by which SAM enhances robustness stems from its connection to curvature regularization. By solving the inner maximization using a first-order Taylor expansion, the optimal perturbation $\delta^*(\theta)$ is found to be aligned with the gradient of the forget loss:

$$\delta^*(\theta) = \rho \frac{\nabla_\theta \ell_f(\theta)}{\|\nabla_\theta \ell_f(\theta)\|_2}$$

Substituting this back transforms the min-max problem into a minimization problem that implicitly depends on the second-order derivative of $\ell_f(\theta)$—the Hessian ($H$). This dependence shows that minimizing the SAM-based forget loss drives the optimization toward a stationary point where the curvature, quantified by $\|Hv\|^2$, approaches zero. This reduction in curvature means the loss surface is flatter around the model parameters, making it harder for a small weight perturbation ($\delta$) to significantly increase the loss and thus harder for the relearning attack to succeed. Beyond SAM, other smoothness optimization approaches include gradient penalty (GP) and curvature regularization (CR), which impose penalties based on loss gradients or Hessian-gradient products to encourage smoothness. Randomized smoothing (RS) improves smoothness by convolving a non-smooth objective function with a Gaussian distribution. Meanwhile, weight averaging (WA) enhances smoothness by averaging model weights across training iterations, leading to a smoother optimization trajectory. These smoothness optimization approaches will serve as a key foundation for enhancing the robustness of LLM unlearning in this work.

## Limitations
The presented framework primarily focuses on defending against weight-level relearning attacks using smoothness optimization techniques based on gradient norms and curvature. Smoothness-enhanced unlearning also helps defend against (input-level) jailbreaking attacks.

## What practitioners should do
*   When implementing LLM unlearning, consider integrating smoothness regularization techniques like SAM or GP alongside your primary forget loss objective.
*   Prioritize minimizing the loss landscape's curvature during the unlearning phase, rather than just minimizing the loss value at the point of unlearning.
*   Test the unlearned model against targeted relearning attacks using small subsets of the forgotten data to validate the robustness improvements.
*   Evaluate the trade-off between the added computational cost of curvature-aware optimization and the resulting resistance to knowledge recovery.

## Verdict
Read this paper if you are working on the theoretical boundaries of LLM data governance or building robust, trustworthy AI systems. Otherwise, if your focus remains purely on maximizing immediate unlearning effectiveness without adversarial concerns, you might skip it.

## Den's Take

The paper correctly identifies that simple loss minimization during LLM unlearning is inadequate against targeted relearning attacks. However, I find the focus almost entirely on weight-space robustness misses a significant practical vector: input perturbation. While the authors note that smoothness helps against input attacks, they do not provide a concrete mechanism for how a flatter loss surface prevents an attacker from crafting a carefully perturbed input that forces the model to reveal forgotten knowledge, even if the weights are smooth.