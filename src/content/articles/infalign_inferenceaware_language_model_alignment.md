---
title: "InfAlign: Inference-aware language model alignment"
date: "2026-12-10"
type: "Paper Review"
description: "InfAlign reframes alignment to optimize inference-time win rates"
tags: ["Jailbreaking"]
readingTime: 5
headerImage: "/images/news/infalign_inferenceaware_language_model_alignment.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/balashankar25a/balashankar25a.pdf"
---

![InfAlign: Inference-aware language model alignment](/images/news/infalign_inferenceaware_language_model_alignment.jpg)
*Figure from the paper “InfAlign: Inference-aware language model alignment” (p. 6)*

# InfAlign: Optimizing LLM Alignment for Inference-Time Procedures

## TLDR
* **What**: InfAlign reframes alignment to optimize inference-time win rates.
* **Who's at risk**: Deployments using Best-of-N or jailbreaking during decoding.
* **Key number**: For best-of-N sampling and best-of-N jailbreaking, the authors propose specific transformations offering up to 3-8% improvement on inference-time win rates.

## The Train/Test Mismatch Problem
Standard alignment techniques, like those based on reinforcement learning from human feedback (RLHF), optimize for a reward function $r$ derived from a base policy $\pi_{ref}$. The success metric is typically the standard win rate, $Wr(\pi_1 \succ \pi_2 | x)$, which assumes direct comparison of samples. However, in practice, models are rarely used raw; instead, inference-time procedures $T$ are applied, such as Best-of-N sampling or Best-of-N jailbreaking. This creates a train/test mismatch: the policy $\pi$ trained via standard RLHF is not optimized for the distribution resulting from $T\pi$. The goal of InfAlign is to address this gap by optimizing the inference-time win rate, $W^T_r(\pi \succ \pi_{ref} | x)$, which involves comparing samples after $T$ has been applied. The direct optimization of this inference-time win rate is intractable, necessitating a transformation of the reward function.

## Calibrated Reward and Transformation $\Phi$
The core insight of InfAlign is that optimizing the inference-time win rate can be mapped back to a standard KL-regularized RLHF problem, provided we design a specific reward transformation $R$. This transformation $R$ is fundamentally built upon the calibrated reward, $C_r, \pi(x, y)$. The calibrated reward is defined as $C_r, \pi(x, y) := E_{z \sim \pi(\cdot|x)}\{wr(y, z | x)\}$, effectively measuring how likely a response $y$ is to win against a sample drawn from the policy $\pi$. While using $C_r, \pi_{ref}$ directly solves InfAlign when $T$ is the identity transformation, this only accounts for the standard win rate. To account for specific procedures like Best-of-N (BoN), we introduce a transformation function $\Phi: [0, 1] \to \mathbb{R}$, resulting in the transformed reward $R_\Phi = \Phi \circ C_r, \pi_{ref}$. This $\Phi$ is chosen specifically based on the structure of $T$.

## InfAlign-CTRL and Procedure-Specific Optimizers
To make the theoretically optimal, coupled-transformed reward/policy optimization feasible, the paper introduces InfAlign-CTRL. This procedure executes in three steps: (1) Calibration, approximating $C_r, \pi_{ref}$; (2) Transformation, applying $\Phi$ based on $T$ to get $R_\Phi$; and (3) Solving RLHF using $R_\Phi$. For specific procedures, this yields concrete results. Applying InfAlign-CTRL to the Anthropic helpfulness dataset and Reddit summarization dataset showed that solving InfAlign through InfAlign-CTRL outperforms various SOTA RLHF solvers at inference-time win rate by 3-8%.

## Limitations
The theoretical guarantees rely on assumptions about continuous language models and the existence of certain partial derivatives related to the inference-time procedure $T$. The iterative EM-style algorithm derived from the general characterization of the optimal reward transformation is noted as computationally inefficient and intractable for large-scale models. Furthermore, the paper primarily focuses on optimizing the win rate using the training-time reward $r$, while acknowledging that real-world evaluation uses a separate judge.

## What practitioners should do
* When deploying models with inference-time procedures (e.g., Best-of-N decoding), evaluate alignment using inference-time win rates, not just standard metrics.
* Consider using InfAlign-CTRL if your deployment strategy involves known, calibrated procedures like BoN or WoN.
* If aiming for standard win rate improvement, the calibration step alone (i.e., using $R(x, y) = C_{r, \pi_{ref}}(x, y)$) provides a strong baseline that mitigates reward hacking.
* If using BoN, explore different transformation functions $\Phi$ to tune the trade-off between KL divergence and inference-time win rate.

## Verdict
Read for ML engineers and red-teamers interested in the intersection of RLHF and deployment heuristics. This paper provides a rigorous framework for quantifying the performance gap introduced by inference-time decoding.

---

## Den's Take

While the framework presented by InfAlign provides a mathematically rigorous way to connect training objectives to deployment heuristics like Best-of-N, I remain unconvinced about the practical utility of the transformation $\Phi$ in achieving tangible security gains. The paper discusses improving *win rates*, which is an alignment metric, not a security metric. Achieving a 3-8% boost in win rate via a complex reward transformation does little to address the fundamental issue that the underlying model might still be vulnerable to prompt injection or data leakage when operating under adversarial conditions. Security research must prioritize architectural constraints.