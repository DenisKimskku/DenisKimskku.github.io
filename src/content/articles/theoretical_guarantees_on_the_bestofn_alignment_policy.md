---
title: "Theoretical guarantees on the best-of-n alignment policy"
date: "2026-12-10"
type: "Paper Review"
description: "Proposes a new estimator for KL divergence in best-of-n sampling"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/theoretical_guarantees_on_the_bestofn_alignment_policy.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/beirami25a/beirami25a.pdf"
---

![Theoretical guarantees on the best-of-n alignment policy](/images/news/theoretical_guarantees_on_the_bestofn_alignment_policy.jpg)
*Figure from the paper “Theoretical guarantees on the best-of-n alignment policy” (p. 2)*

# Tightening the KL Divergence Bounds for Best-of-n Alignment

## TLDR
*   **What**: Proposes a new estimator for KL divergence in best-of-n sampling.
*   **Who's at risk**: Researchers using best-of-n for alignment in generative models.
*   **Key number**: Very good tradeoffs are achievable with $n < 1000$.

## The Inaccuracy of $f_{\text{KL}n}$
Current literature commonly uses the analytical expression $f_{\text{KL}n} := \log(n) - (n-1)/n$ to characterize the KL divergence between the best-of-n policy $\pi(n)$ and the reference policy $\pi_{\text{ref}}$. This formula suggests a specific, often monotonic, upper bound on the divergence. However, this paper demonstrates that $f_{\text{KL}n}$ is merely an upper bound, and this bound can be significantly loose. Examining a toy example where $\pi_{\text{ref}}(0) = \pi_{\text{ref}}(1) = 1/2$ and $r(0)=0, r(1)=1$, the exact KL divergence is $\log(2) - h(1/2^n)$, which is upper bounded by $\log(2)$ for all $n$, whereas $f_{\text{KL}n}$ grows unboundedly as $n \to \infty$. This discrepancy shows that the widely cited analytical expression fails to capture the true behavior of the KL divergence, especially as $n$ increases relative to the outcome space size.

## The $\epsilon_n$ Random Variable
The paper derives the probability mass function (PMF) of the best-of-n policy, $\pi(n)(y|x) = F^{\pi_{\text{ref}}}(y|x)^n - F^{-\pi_{\text{ref}}}(y|x)^n$, where $F^{\pi}(y|x)$ is the probability that a sample from $\pi$ has a reward less than or equal to the reward of $y$. The key insight lies in defining $\epsilon_n := \pi_{\text{ref}}(y|x)$, where $y \sim \pi(n)(\cdot|x)$. This $\epsilon_n$ is a random function of the prompt $x$, representing the probability of observing the most desirable outcome under the aligned policy $\pi(n)$. This variable $\epsilon_n$ effectively captures the success rate of the best-of-n procedure for a given prompt. The paper shows that the gap, $G_{\text{KL}}(x) := f_{\text{KL}n} - D_{\mu\text{KL}}(\pi(n) \| \pi_{\text{ref}})$, is bounded by $\epsilon_n$ in specific regimes.

## The $\text{dDKL}(\epsilon_n)$ Estimator
To address the inaccuracy of $f_{\text{KL}n}$, the authors propose a new estimator, $\text{dDKL}(\epsilon_n) := d_n(\epsilon_n)$, which relies directly on the observed $\epsilon_n$. This estimator is derived by leveraging Corollary 4.2, which provides an upper bound on the true KL divergence using the deterministic quantity $\epsilon_\infty = \pi_{\text{ref}}(y_{\max}(x)|x)$. Since $\epsilon_\infty$ is often unobservable during inference, the proposal substitutes it with the realized $\epsilon_n$. This estimator is a random variable whose expected value is conjectured to provide an upper bound on the true KL divergence. Numerically, $\text{dDKL}(\epsilon_n)$ closely follows the exact KL divergence across various examples, unlike $f_{\text{KL}n}$, which is loose even for small $n$ when $\epsilon_\infty$ is large. Furthermore, Lemma 4.5 guarantees that for any realization of $\epsilon_n$, $0 \le \text{dDKL}(\epsilon_n) \le f_{\text{KL}n}$.

## Limitations
The theoretical derivations often rely on simplifying assumptions, such as assuming the reward $r(x, y)$ is unique for all $(x, y)$ (Assumption 2.1) and that the set of possible outcomes $Y^*$ is finite (Assumption 2.2). These assumptions may not hold in complex, high-dimensional generative tasks. Additionally, while the estimator $\text{dDKL}(\epsilon_n)$ is conjectured to be a good upper bound in expectation, its variance can be high when $\epsilon_n$ varies widely across samples.

## What practitioners should do
*   Do not rely solely on $f_{\text{KL}n}$ when measuring KL divergence for best-of-n alignment; use this paper's insights to assess the potential gap.
*   If possible, use the proposed $\text{dDKL}(\epsilon_n)$ estimator for a tighter, data-driven upper bound on the KL divergence.
*   Be aware that when the highest reward outcome $\epsilon_\infty$ has a large probability under $\pi_{\text{ref}}$, the analytical $f_{\text{KL}n}$ bound becomes very loose quickly.
*   The paper suggests that achieving good reward-KL tradeoffs is feasible with $n < 1000$.

## Verdict
Read for ML engineers and researchers focused on alignment theory; it corrects a common analytical overestimation in the literature.

---

## Den's Take

The paper provides a necessary correction to the overly optimistic assumptions baked into the $f_{\text{KL}n}$ metric. However, its reliance on assumptions like a unique reward $r(x, y)$ feels like a theoretical convenience that glosses over the practical messiness of real-world generation. When I look at the problems I've seen with adversarial prompting, the rewards are rarely singular; they are gradient-based and fuzzy. The proposed $\text{dDKL}(\epsilon_n)$ estimator, while mathematically tighter, introduces high variance when $\epsilon_n$ fluctuates wildly. In production systems, high variance in a core alignment metric is a stability problem waiting to happen, regardless of its expected value. We must treat these theoretical bounds as starting points, not deployment specifications.