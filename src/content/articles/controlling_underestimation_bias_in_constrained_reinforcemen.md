---
title: "Controlling Underestimation Bias in Constrained Reinforcement Learning for Safe Exploration"
date: "2026-12-22"
type: "Paper Review"
description: "MICE mitigates cost underestimation using memory-derived intrinsic costs"
tags: ["AI Agents"]
readingTime: 5
headerImage: "/images/news/controlling_underestimation_bias_in_constrained_reinforcemen.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/gao25b/gao25b.pdf"
---

![Controlling Underestimation Bias in Constrained Reinforcement Learning for Safe Exploration](/images/news/controlling_underestimation_bias_in_constrained_reinforcemen.jpg)
*Figure from the paper “Controlling Underestimation Bias in Constrained Reinforcement Learning for Safe Exploration” (p. 4)*

# Memory-driven Intrinsic Cost Estimation for Constrained RL

## TLDR
*   **What**: MICE mitigates cost underestimation using memory-derived intrinsic costs.
*   **Who's at risk**: Safety-critical applications like robotics and autonomous driving.
*   **Key number**: Extensive experiments demonstrate that MICE significantly reduces constraint violations while ensuring robust policy performance.

## The Underestimation of Cost Value
Existing Constrained Reinforcement Learning (CRL) methods struggle with persistent constraint violations during policy training, limiting their use in safety-critical fields. A primary driver of this failure is the underestimation of the cost value function. In CRL, minimizing the expected cumulative cost $J_C(\pi)$ requires accurate cost estimation. However, when using function approximation, particularly in actor-critic frameworks, the inherent noise disrupts the zero-mean assumption required for stable minimization. This leads to a consistent underestimation bias, where the approximate cost value $\hat{Q}_C(s, a)$ is generally smaller than the true cost $Q^*_C(s, a)$. This underestimation causes high-cost, unsafe regions to appear deceptively safe, leading the agent to explore them and ultimately violate the constraint $J_C(\pi) \le d$.

## Flashbulb Memory and Intrinsic Cost
The paper introduces a mechanism inspired by human memory to address this risk blindness. This is the Flashbulb Memory ($M$), which acts as a repository for high-cost regions by storing unsafe states $s_m$ that possess positive extrinsic costs. To manage the state space, each state $s$ is embedded into a lower-dimensional latent space $f(s)$ using a random projection layer. The intrinsic cost $c_I$ is then derived from this memory. Specifically, $c_I^t$ is formulated as a pseudo-count of the current state $s_t$ visiting these risk regions in memory. This is calculated by comparing the current state embedding $f(s_t)$ against the stored memory embeddings $\{f(s_m^i)\}$. The intrinsic cost is quantified using a kernel function $K(x, y) = \xi^{\|x-y\|_2} + \xi$, where the sum of similarities is approximated by the $k$-nearest neighbors ($N_k$) of $f(s_t)$ in $M$.

## Extrinsic-Intrinsic Cost Value Update
To counteract the underestimation, MICE proposes an extrinsic-intrinsic cost value function, $Q^{EI}_C(s, a)$, which augments the standard cost estimate with the intrinsic cost. The update rule is:
$$Q^{EI}_C(s, a) = (1 - \alpha)Q^{EI}_C(s, a) + \alpha(c_E + \beta c_I + \gamma \mathbb{E}_{s'}[Q^{EI}_C(s', a')]) \quad (6)$$
Here, $\beta$ is the intrinsic factor. By incorporating $c_I$, the target cost value increases, effectively mitigating the underestimation bias in high-cost zones. To prevent this augmentation from becoming overly conservative, the authors introduce an adaptive bias correction mechanism. The modified target $Q'^{T}_{n+1}$ adjusts the target based on the previous update's estimation bias $\epsilon_n = Q_n - Q^*$, leading to an iteratively refined intrinsic factor $\beta'$ governed by:
$$\beta' = \max\{\gamma_n(\beta_n - \alpha\epsilon_n c_I), 0\} \quad (8)$$
This ensures the intrinsic cost dynamically controls the estimation bias rather than just adding a fixed penalty.

## Limitations
The paper focuses primarily on mitigating underestimation bias in the cost value function.

## What practitioners should do
*   When training CRL agents, monitor cost value function estimates for consistent underestimation, as this is a documented failure mode.
*   Consider augmenting standard cost critics with a state-history mechanism (like a memory module) to provide anticipatory risk signals.
*   If implementing bias correction, use iterative refinement of the intrinsic factor based on observed estimation error, rather than using a static penalty multiplier.
*   Ensure the trust region constraint $D(\pi\|\pi_k) \le \phi$ is tuned appropriately to keep the high-cost regions stored in memory relevant to the policy updates.

## Verdict
Skim for practitioners implementing safety-critical RL; read for researchers interested in the theoretical bounds of cost estimation bias in CMDPs.

## Den's Take

The paper correctly identifies that cost underestimation in Constrained RL is a severe practical hazard, especially when dealing with function approximation. However, I find the reliance on a memory module ($M$) to capture past "risk regions" too brittle. The authors assume this memory effectively encodes the necessary high-cost information, but they neglect the risk that an attacker could deliberately poison $M$ to create false negatives—making unsafe states appear benign via the kernel similarity metric. This shifts the attack surface from the policy gradient to the memory retrieval mechanism itself. Furthermore, while the adaptive bias correction attempts to address estimation error ($\epsilon_n$), the method still fundamentally relies on the premise that trajectory sampling can provide a stable estimate of $Q^*$, which is rarely true in truly complex, high-dimensional safety-critical systems. This approach feels like patching a symptom rather than solving the underlying stability issue of approximating unbounded cost functions.