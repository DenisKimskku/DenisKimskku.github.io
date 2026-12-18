---
title: "Optimizing Adaptive Attacks against Watermarks for Language Models"
date: "2026-12-19"
type: "Paper Review"
description: "Uses preference optimization to tune paraphrasers against known watermarks"
tags: ["Watermarking"]
readingTime: 5
headerImage: "/images/news/optimizing_adaptive_attacks_against_watermarks_for_language_.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/diaa25a/diaa25a.pdf"
---

![Optimizing Adaptive Attacks against Watermarks for Language Models](/images/news/optimizing_adaptive_attacks_against_watermarks_for_language_.jpg)
*Figure from the paper “Optimizing Adaptive Attacks against Watermarks for Language Models” (p. 7)*

# Adaptive Optimization of Paraphrasers for LLM Watermark Evasion

## TLDR
*   **What**: Uses preference optimization to tune paraphrasers against known watermarks.
*   **Who's at risk**: LLM providers deploying content watermarking for misuse deterrence.
*   **Key number**: Adaptive attacks evade detection against all surveyed watermarks.

## The Gap in Robustness Testing

Content watermarking aims to deter misuse by embedding hidden messages detectable with a secret key. A core security property, robustness, dictates that evading detection must significantly degrade text quality. Current robustness testing, however, is limited to non-adaptive attackers who lack knowledge of the specific watermarking algorithms. This reliance on obscurity renders watermarking vulnerable when algorithmic details leak. Providers deploy watermarking methods like Exp (Aaronson & Kirchner, 2023) or Dist-Shift (Kirchenbauer et al., 2023a) to promote ethical use, but if an attacker knows the *how* (KEYGEN, EMBED, VERIFY), they can move beyond suboptimal, non-adaptive perturbations. This paper addresses this gap by designing an attack that actively learns to evade detection based on the known watermarking procedures.

## Surrogate Keys and Expected Evasion Rate

The central idea pivots on overcoming the attacker's ignorance of the provider's secret key ($\tau$) and LLM parameters ($\theta$). The attacker utilizes an open-weight surrogate model ($\theta_S$) to simulate the watermarking process. By knowing the algorithms (KEYGEN, EMBED, VERIFY), the attacker can generate surrogate watermarking keys ($\tau'$) using $\theta_S$ and random seeds ($\gamma \sim \mathbb{R}$). The objective then shifts from attacking a single, unknown watermark instance to maximizing the *expected* evasion rate over the space of possible random seeds ($\gamma \sim \mathbb{R}$), messages ($m' \sim M$), and queries ($q \sim T$). This expectation is formulated as the objective function:

$$\max_{\theta_P} \mathbb{E}_{\gamma\sim\mathbb{R}, m'\sim M, q\sim T} \left[ \text{VERIFY}(x', \tau', m') + Q(x', x) \right]$$

This formulation allows the attacker to train a paraphraser ($\theta_P$) against the *mechanism* of the watermark, rather than just against a specific deployed watermark instance.

## Preference Dataset Curation

Because the reward function depends on the non-differentiable $\text{VERIFY}$ function, the paper leverages Reinforcement Learning methods like Direct Preference Optimization (DPO). To bootstrap this optimization, the attacker must curate a preference dataset $D$ containing triplets $(r, r'_n, r'_p)$. The process involves sampling from known watermarking methods $W$ and generating a watermarked text $r$ using the surrogate model ($\theta_S$). The paraphraser ($\theta_P$) then generates $N$ versions of $r$. A paraphrase $r'_p$ is labeled *positive* (evasion success) if it does not retain the watermark *and* maintains high text quality ($Q(r, r'_p) \ge \delta$). Conversely, a paraphrase $r'_n$ is *negative* (failure) if it retains the watermark. Algorithm 1 formalizes this, collecting the dataset $D \leftarrow D \cup \{(r, r'_n, r'_p)\}$ based on these quality and detection criteria. Optimization against models with 46× more parameters requires less than seven GPU hours, which challenges security assumptions, as even adversaries with limited resources can reliably evade detection using our attacks.

## Limitations
The analysis centers on no-box, offline attacks using surrogate models, which may not accurately capture the complexity of a black-box, online adversary interacting with the provider's actual LLM. Furthermore, the assumption that the surrogate model's quality is inferior to the provider's model is necessary for the attack motivation, and this assumption might break if the surrogate model is highly capable.

## What practitioners should do
*   Assume that if watermarking algorithms are known, adaptive attacks are feasible against them.
*   Test watermarking robustness not just against non-adaptive baselines, but against optimization-based attackers.
*   Be aware that achieving high evasion rates (e.g., $>90\%$) can be accomplished with relatively low computational cost, such as under seven GPU hours.
*   Consider using preference-based training methods (like DPO) when designing defenses against paraphrasing attacks.

## Verdict
Read this paper if you are building or auditing LLM watermarking systems; otherwise, skim it.

---

## Den's Take

The paper confirms what many of us suspected: if the mechanics of a watermark are exposed, the supposed security guarantee collapses. However, the conclusion that high evasion rates are achieved with low computational cost feels understated. The reliance on DPO to optimize against a non-differentiable $\text{VERIFY}$ function suggests that the *training process itself* is a major vulnerability vector. If an adversary can effectively frame the loss landscape using preference signals derived from a surrogate model—even one weaker than the target—they have successfully mapped the required evasion subspace. This shifts the focus from merely hiding the message to optimizing for a specific, learned property of the watermark's detection function.