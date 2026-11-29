---
title: "Direct Distributional Optimization for Provable Alignment of Diffusion Models"
date: "2026-11-30"
type: "Paper Review"
description: "Uses Dual Averaging and Doob’s h-transform for alignment"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/direct_distributional_optimization_for_provable_alignment_of.jpg"
paperUrl: "https://arxiv.org/abs/2502.02954"
---

![Direct Distributional Optimization for Provable Alignment of Diffusion Models](/images/news/direct_distributional_optimization_for_provable_alignment_of.jpg)
*Figure from the paper “Direct Distributional Optimization for Provable Alignment of Diffusion Models” (p. 2)*

# Direct Distributional Optimization for Provable Alignment of Diffusion Models

## TLDR
*   **What**: Uses Dual Averaging and Doob’s h-transform for alignment.
*   **Who's at risk**: Diffusion models aligned via DPO, RLHF, or KTO.
*   **Key number**: The convergence rate is not explicitly stated as $O(1/K)$ for convex objectives in the abstract/introduction sections provided.

## Distributional Optimization over Probability Spaces
The setup involves minimizing a regularized loss $L(q) := F(q) + \beta DKL(q\|\text{pref})$ over the space of probability density functions $P$. Here, $\text{pref}$ is the density of the pre-trained diffusion model, and $F(q)$ captures the alignment objective (e.g., human preference). The core difficulty arises because both the target distribution $q$ and the reference distribution $\text{pref}$ are only accessible via samples from their corresponding generative models. Traditional methods, like Mean-Field Langevin Dynamics (MFLD), attempt to solve this by adapting sampling procedures to compute functional derivatives. However, MFLD relies on sufficient concentration of the probability mass, which is typically guaranteed by Logarithmic Sobolev Inequality (LSI). Since real-world data, such as images, often yields highly complex and multimodal distributions, the LSI is severely weak, causing MFLD convergence to slow down drastically. This creates a fundamental hurdle: achieving provable alignment convergence without assuming favorable isoperimetric conditions.

## Dual Averaging and Doob’s h-transform
The paper bypasses the LSI requirement by integrating the Dual Averaging (DA) method with diffusion model mechanics. The DA method iteratively constructs a sequence of distributions $\hat{q}(k)$ that converges to the optimal distribution. The key insight is that the DA scheme, when coupled with the high sampling efficiency of the reference diffusion model, allows for isoperimetry-free sampling from the aligned distribution. The aligned diffusion process, which approximates the Gibbs distribution found by DA, is constructed using Doob’s h-transform. This technique allows the creation of a new diffusion model that represents the target distribution $\hat{q}_{\text{opt}}$ by simply adding a correction term to the score function of the original reference model. This dual mechanism solves the two main challenges: it provides a distribution optimization algorithm that does not explicitly require the density $\text{pref}$, and it enables sampling from multimodal distributions.

## The $\hat{q}(k+1) \propto \exp(-\bar{g}(k))\text{pref}$ Update
The training proceeds in two phases. Phase 1 involves the DA update. Starting with an initial potential $f_1$, the distribution $q(k)$ is updated recursively. For Option 1, the ideal update $\hat{q}(k+1)$ is defined by:
$$ \hat{q}(k+1) = \arg \min_{q\in P} \frac{n}{2k(k+1)} \sum_{j=1}^k \left( \mathbb{E}_{q}\left[\frac{\delta F}{\delta q}(q(j))\right] + \beta DKL(q\|\text{pref}) \right) + 2\beta' \frac{k}{k+1} DKL(q\|\text{pref}) $$
The network $f_{k+1}$ is trained to approximate $\bar{g}(k)$, where $\bar{g}(k)(x) = \frac{1}{k}\sum_{j=1}^k w_j \frac{\delta F}{\delta q}(q(j), x)$. The next step is then set as $q(k+1) \propto \exp(-\hat{f}_{k+1})\text{pref}$. Phase 2 utilizes Doob's h-transform to obtain the score function for the target distribution $q_K \propto \exp(-f_K)\text{pref}$. The score function is modified by a correction term $u^*(y, t)$, such that $\nabla \log q_t(y) = \nabla \log p_t(\bar{X}_{t}, T-t) + u^*(y, t)$. The final sampling dynamics use this corrected score:
$$ Y \leftarrow 0 \sim \mathcal{N}(0, \text{Id}), \quad dY_t = \left\{ Y_{t} + 2(s(Y_{lh}, lh) + u(Y_{lh}, lh)) \right\}dt + \sqrt{2}dB_t, \quad t \in [l h, (l+1)h] $$
where $u(x, t)$ is estimated via the reference diffusion model.

## Limitations
The convergence guarantees provided rely on Assumptions 1 and 2 regarding the functional $F$, specifically bounding the gradient $\delta F/\delta q$ and assuming Lipschitz continuity with respect to the Total Variation (TV) distance. These assumptions might not hold universally for complex, high-dimensional, or highly adversarial alignment objectives in production environments. Furthermore, the practical implementation requires approximating the drift estimators with neural networks, introducing approximation errors whose bounds are analyzed but whose real-world impact is not fully characterized.

## What practitioners should do
*   When applying DPO or KTO to diffusion models, use this framework's foundation of DA/h-transform to achieve provable convergence guarantees over standard MCMC approaches.
*   Be aware that the convergence rate of $O(1/K)$ for convex objectives relies on the functional $F$ satisfying the stated gradient bounds and Lipschitz continuity.
*   If the alignment objective $F$ is highly non-convex or lacks smoothness, the convergence analysis shifts to showing $\lim_{k\to\infty} DKL(\hat{q}(k+1)\|\hat{q}(k)) = 0$, which is a weaker guarantee.
*   For implementation, focus on accurately approximating the correction term $u(x, t)$ by running the reference diffusion model during sampling.

## Verdict
Read if you are working on provable alignment of generative models; otherwise, skim, as the technical machinery is dense.

---

## Den's Take

The paper provides a mathematically rigorous path to provable alignment in diffusion models, which is a significant step beyond heuristic tuning methods. However, the reliance on Assumptions 1 and 2—bounding the gradient $\delta F/\delta q$ and assuming Lipschitz continuity—feels like a convenient theoretical escape hatch. In practice, when dealing with human preference data, the objective function $F$ is rarely smooth or well-behaved enough to guarantee these bounds for complex, high-dimensional image generation tasks. The convergence rate of $O(1/K)$ is only relevant if those assumptions hold; otherwise, the transition to the weaker $\lim DKL = 0$ guarantee is practically useless for deployment engineers. Security researchers need to know that these "provable" methods degrade precisely where real-world adversarial inputs introduce non-smoothness.