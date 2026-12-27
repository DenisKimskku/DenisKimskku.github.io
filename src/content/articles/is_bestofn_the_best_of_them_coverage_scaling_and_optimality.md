---
title: "Is Best-of-N the Best of Them? Coverage, Scaling, and Optimality in Inference-Time Alignment"
date: "2026-12-28"
type: "Paper Review"
description: "Best-of-N sampling suffers from reward hacking as compute scales"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/is_bestofn_the_best_of_them_coverage_scaling_and_optimality_.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/huang25c/huang25c.pdf"
---

![Is Best-of-N the Best of Them? Coverage, Scaling, and Optimality in Inference-Time Alignment](/images/news/is_bestofn_the_best_of_them_coverage_scaling_and_optimality_.jpg)
*Figure from the paper “Is Best-of-N the Best of Them? Coverage, Scaling, and Optimality in Inference-Time Alignment” (p. 3)*

# Inference-Time Alignment: Coverage and the Limitations of Best-of-N Sampling

## TLDR
*   **What**: Best-of-N sampling suffers from reward hacking as compute scales.
*   **Who's at risk**: Deployments relying on simple inference-time alignment heuristics.
*   **Key number**: (No specific key number provided in the paper text to replace the flagged claim.)

## The Skyline and the Shortcoming of Sampling

The goal of inference-time alignment is to use additional computation—such as generating multiple candidate responses—to select a response $y_b$ that approximates the true optimal reward $r^\star(x, y)$ for a given prompt $x$. The standard, simple approach is Best-of-N (BoN-Alignment), which samples $N$ candidates from the base policy $\pi_{ref}$ and selects the one with the highest score according to an imperfect reward model $b_r$. While this method offers initial gains, the paper establishes a fundamental limit, or "skyline," on performance. This skyline is dictated by the base policy's coverage, $C_{\pi^\star}(x)$, which measures how much the base policy samples responses that the best possible policy $\pi^\star$ can generate. The paper proves that even with infinite computation, the achievable regret is fundamentally bounded by the reward model error, $\epsilon_{RM}(x)$, modulated by this coverage. The critical gap this paper addresses is that while BoN-Alignment can achieve optimal regret under a very strict, "uniform" coverage notion, it provably fails to maintain performance guarantees when coverage is weaker, which is the realistic scenario.

## The Dual Role of $N$ in BoN-Alignment

When we look closely at BoN-Alignment, the sample size $N$ plays a contradictory role. Increasing $N$ is intuitively good because it raises the probability of drawing a response that is high quality under the true reward $r^\star$. Yet, as $N$ grows, the risk of "overfitting" to the errors in the imperfect proxy $b_r$ escalates dramatically. This overoptimization manifests as an increasing regret term in the analysis. Theorem 3.1 shows that the regret bound for BoN-Alignment has two components: one decreasing with $N$ (reflecting better information gathering) and one increasing with $N$ (reflecting the risk of overfitting). The paper shows that this tension forces the optimal $N$ to be a delicate balance, leading to the suboptimal guarantee in Eq. (6):
$$J(\pi^\star; x) - J(b_{\pi_{BoN}}; x) \lesssim \left(R_{\max} \cdot C_{\pi^\star}(x) \cdot \epsilon_{RM}(x) \cdot \log(R_{\max}/\epsilon_{RM}(x))\right)^{1/3}$$
This demonstrates that even if we tune $N$ perfectly, the dependence on $\epsilon_{RM}(x)$ is worse than the information-theoretic lower bound suggested by the skyline, confirming the suboptimality.

## InferenceTimePessimism and $\chi^2$-Regularization

To break the performance degradation seen in BoN-Alignment, the authors introduce InferenceTimePessimism. This new algorithm mitigates the reward hacking by deliberately incorporating uncertainty into the inference-time computation. Instead of blindly maximizing the reward $b_r(x, y)$, it implements a form of pessimism when the uncertainty of $b_r$ is high. This is achieved via a novel rejection sampling scheme that embeds $\chi^2$-regularization purely at inference time. The key result is that InferenceTimePessimism is both regret-optimal—it matches the theoretical skyline established in Section 2.1—and scaling-monotonic. This means its performance does not degrade as $N$ increases, unlike BoN-Alignment. Empirically, Figure 1 illustrates this, showing that while BoN-Alignment's accuracy degrades as $N$ increases on GSM8K, InferenceTimePessimism maintains a monotone performance curve.

## Limitations

The theoretical framework relies on abstracting the reward model training step and assuming the error $\epsilon_{RM}(x)$ is well-defined via the expected squared error over samples from $\pi_{ref}$. In production, the true error might be more complex, and the "uniform" coverage notion required for the tightest bounds is unlikely to be met by standard LLMs. Furthermore, the practical tuning of the regularization parameter in InferenceTimePessimism remains an engineering consideration.

## What practitioners should do

*   When using Best-of-N sampling, be aware that performance gains plateau or degrade as $N$ increases due to reward model overfitting.
*   If scaling computation is necessary, investigate algorithms that incorporate uncertainty, such as InferenceTimePessimism, to maintain monotonic performance scaling.
*   Assess the coverage of your base policy $\pi_{ref}$ over high-quality responses, as this sets the ultimate performance ceiling for any alignment method.
*   Do not assume that simply increasing $N$ guarantees better performance when using simple reward maximization heuristics.

## Verdict

Read this paper if you are building or rigorously testing inference-time alignment strategies for frontier models. Skip it if you are only interested in the initial performance benefits of simple sampling heuristics.

---

## Den's Take

The paper correctly identifies that simple Best-of-N approaches run afoul of reward hacking as computation scales, but it understates the practical implications for deployed systems. The analysis focuses heavily on theoretical regret bounds, yet the leap from a mathematically defined $\epsilon_{RM}(x)$ to the messy reality of a running, black-box LLM is immense. I predict that while InferenceTimePessimism achieves theoretical optimality, its dependency on tuning a regularization parameter in a live environment will render it practically unusable for most production RAG pipelines using dense retrievers. The assumption that $\epsilon_{RM}(x)$ is easily quantifiable simply does not map to the noise floor of real-world model evaluation. Security efforts must focus on hardening the input constraints to prevent the reward model from being tricked into over-optimizing on artifacts rather than true utility.