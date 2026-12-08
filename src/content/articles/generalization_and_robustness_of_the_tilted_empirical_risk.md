---
title: "Generalization and Robustness of the Tilted Empirical Risk"
date: "2026-12-09"
type: "Paper Review"
description: "Generalization and Robustness of the Tilted Empirical Risk"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/generalization_and_robustness_of_the_tilted_empirical_risk.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/aminian25a/aminian25a.pdf"
---

![Generalization and Robustness of the Tilted Empirical Risk](/images/news/generalization_and_robustness_of_the_tilted_empirical_risk.jpg)

# Bounds on Tilted Generalization Error Under Negative Tilt

## TLDR
*   TER provides bounds on generalization error for unbounded losses.
*   Systems using TER for risk estimation are protected from outliers.
*   Convergence rate achieved is $O(n^{-\epsilon/(1+\epsilon)})$.

## Bounding Tilted Generalization Error for Unbounded Losses
When assessing a learning algorithm, we typically look at generalization error, which measures the gap between performance on training data and performance on unseen data. Standard Empirical Risk Minimization (ERM) is sensitive to data imbalance or outliers. To address this, Li et al. (2021) introduced the Tilted Empirical Risk (TER), which uses a non-linear risk metric inspired by exponential tilting. This paper investigates the generalization error of TER specifically under negative tilt ($\gamma < 0$) when the loss function is unbounded. The prior work on linear generalization error often relies on assumptions like bounded second moments. This research moves beyond that by deriving uniform and information-theoretic bounds for unbounded losses, establishing a convergence rate of $O(n^{-\epsilon/(1+\epsilon)})$ under the assumption that the loss function has a bounded $(1 + \epsilon)$-th moment for some $\epsilon \in (0, 1]$.

## Information-Theoretic Bounds on Non-Linear Expected Generalization Error
The core insight of this work is leveraging information-theoretic measures to derive bounds where uniform assumptions fail, particularly when dealing with complex learning algorithms defined by a Markov kernel $P_H|S$. The paper decomposes the tilted generalization error, $\text{gen}_\gamma(H, S)$, into components $I_3+d\text{gen}_\gamma(H, S) + I_4$. Proposition 3.9 shows that if \$2I(H;S)^{2\epsilon|\gamma|^{1+\epsilon}\kappa_t} \le n$, then $d\text{gen}_\gamma(H, S) \le \exp(|\gamma|\kappa_t)|\gamma|\frac{I(H; S)}{n}$. This provides a direct link between the complexity of the learning algorithm, quantified by mutual information $I(H; S)$, and the generalization gap.

## Tilted Generalization Error Under Distribution Shift
The study extends beyond i.i.d. training data by analyzing the robustness of TER when the training distribution $\mu$ shifts to $\tilde{\mu}$ due to noise or outliers. The framework models this shift using the total variation distance, $\text{TV}(\mu, \tilde{\mu})$. The decomposition of the tilted generalization error, $\text{gen}_\gamma(h, \hat{S})$, under shift includes a term bounding the difference between tilted population risks under $\mu$ and $\tilde{\mu}$. Proposition 4.2 bounds this difference by $\text{TV}(\mu, \tilde{\mu}) \gamma^2 \frac{\exp(|\gamma|\kappa_u) - \exp(|\gamma|\kappa_s)}{(\kappa_u - \kappa_s)}$. Theorem 4.3 synthesizes these bounds, yielding an upper bound on the absolute tilted generalization error under distribution shift, where the total variation distance explicitly contributes to the final error bound.

## Limitations
The derived bounds rely on the existence of the $(1 + \epsilon)$-th moment of the loss function, which may not hold for all practical loss functions. Furthermore, the uniform bounds assume a finite hypothesis space, although generalization to continuous spaces is possible via $\epsilon$-net construction. The trade-off between reducing distributional shift cost and increasing other terms in the error bound is an observation made by Li et al. (2021).

## What practitioners should do
*   When using TER, be aware that increasing the tilt parameter $|\gamma|$ reduces distributional shift cost but increases other error terms.
*   For unbounded losses, TER provides a theoretical guarantee on generalization error where standard ERM bounds often fail under distribution shifts.
*   If the hypothesis space is large or continuous, carefully assess the required discretization error introduced by applying finite-sample bounds.
*   Use the data-driven selection method proposed to select the tilt value for regression problems.

## Verdict
Read for ML engineers and researchers focused on statistical learning theory; skip if your work relies strictly on bounded loss functions or standard ERM analysis.

## Den's Take

The paper presents rigorous statistical machinery for handling unbounded losses via Tilted Empirical Risk (TER), which is valuable for theoretical grounding. However, the discussion around the practical trade-off between $|\gamma|$ and error amplification feels under-explored. The authors note that increasing $|\gamma|$ reduces distributional shift cost but increases other terms; this suggests that for real-world deployment, the entire utility of TER hinges on a very precise characterization of the loss function's moments, a detail that often breaks down in practice. If the loss function's moment bounds are not easily verifiable, the theoretical guarantee essentially becomes an academic exercise. This is especially true when considering complex systems like RAG pipelines using dense retrievers, where the loss landscape is often highly irregular and difficult to characterize mathematically.