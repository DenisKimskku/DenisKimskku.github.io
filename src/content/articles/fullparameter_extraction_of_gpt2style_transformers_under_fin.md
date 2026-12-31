---
title: "Full-Parameter Extraction of GPT-2-Style Transformers under Finite-Precision Discrete-Token Queries"
date: "2027-01-01"
type: "Paper Review"
description: "Hybrid offline attack recovers full weights of Pre-LN GPT-2 models"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/fullparameter_extraction_of_gpt2style_transformers_under_fin.jpg"
paperUrl: "http://arxiv.org/abs/2612.48674v1"
---

![Full-Parameter Extraction of GPT-2-Style Transformers under Finite-Precision Discrete-Token Queries](/images/news/fullparameter_extraction_of_gpt2style_transformers_under_fin.jpg)

# Full-Parameter Extraction of GPT-2-Style Transformers under Finite-Precision Discrete-Token Queries

## TLDR
*   **What**: Hybrid offline attack recovers full weights of Pre-LN GPT-2 models.
*   **Who's at risk**: Black-box LLMs served via low-precision APIs (FP32, TF32, FP16).
*   **Key number**: 2.35 $\times 10^{-5}$ median block error on a 6-layer benchmark.

## Bridging the Gap Between Continuous and Discrete Inputs

The standard paradigm for cryptanalytic weight recovery involves probing a black-box model with continuous, high-precision inputs, typically FP64. This allows attackers to use classical differential methods or gradient fitting to map out the internal structure of architectures like Transformers. However, deployed LLMs are restricted to discrete token-ID queries, and the online arithmetic is performed in native, low-precision formats like FP32, TF32, FP16, or BF16. This dual restriction creates a severe gap: discrete inputs preclude the infinitesimal perturbations needed for differential peeling, while the low-precision arithmetic introduces structured rounding bias and noise that causes standard gradient fitting to stall in high-error local minima. The paper formalizes this native finite-precision discrete-token threat model, reduce Pre-LN GPT-2-style symmetries to an exact (d −1)-dimensional canonical space, and prove that LayerNorm’s εLN denominator induces an approximate global residual-scale symmetry whose estimation uncertainty sits near the FP32 rounding floor. The difficulty arises because the combination of smooth GELU and discrete inputs prevents classical differential layer peeling, and the finite-precision bias causes readout gauge drift.

## Sphere Geometry and Noisy Ellipsoid Readout Recovery

The attack's initial phase targets the final readout layer, leveraging the geometry enforced by the final LayerNorm. The paper observes that the final hidden vector, $u_f = \text{LN}(\tilde{h}(L))$, is constrained to lie near a sphere of known radius, $\sqrt{d}$. Since the readout map $z = W_U^\top u_f + b_U$ is a linear transformation of this spherical constraint, the logits returned by the oracle trace out a $d-1$ dimensional ellipsoid within the output space $V$. This geometric constraint allows the attack to move beyond merely recovering the column space of $W_U$. By fitting a Frobenius-invariant quadric to the queried logits, the attack can algebraically recover the readout weights $(W_U, b_U)$ and all hidden states $u_f(x)$ up to a single orthogonal rotation $R \in O(d-1)$. Freezing these recovered parameters effectively compresses the supervision target, eliminating the $O(d-1)$ gauge drift that plagues subsequent internal-layer training.

## Overparameterized Training with Unbiased Pruning

Once the readout layer and hidden states are algebraically fixed, the focus shifts to resolving internal model traps endemic to smooth Transformers. Specifically, smooth GELU units prevent the sharp boundaries necessary for standard optimization to enter a rich feature-learning regime, trapping the student model near initialization in the lazy NTK regime. To force the student model to align one-to-one with the target units, the framework employs a multi-stage optimization process. This includes overparameterized training combined with unbiased pruning and cross-layer head transport. Furthermore, the paper introduces a lossless closed-form sign-flip escape mechanism to navigate the exact $\text{GELU}(-z) = \text{GELU}(z) - z$ basins. This structural optimization, followed by gauge-locked FP64 polishing, allows the attack to recover canonical parameter blocks across multiple layers. Under native FP32 oracles, our attack recovers all canonical parameter blocks of a compact 6-layer GPT-2-style benchmark (2.35 $\times 10^{-5}$ median and 4.14$\times 10^{-4}$ worst-block error, 100% head, neuron, and layer matching, < \$10^{-5}$ unseen logits P95).

## Limitations

The analysis focuses specifically on Pre-LN GPT-2-style architectures. The threat model assumes the adversary can perform extensive offline computation in FP64 to guide the attack stages. The paper notes that the approximate global residual-stream scale symmetry, while manageable, has an estimation uncertainty near the FP32 rounding floor, suggesting that extremely small, targeted perturbations might still be masked by inherent hardware noise. The complexity of separating remediable solver failures from fundamental numerical boundaries is high, and the results are presented on compact benchmarks.

## What practitioners should do

*   If deploying LLMs under low-precision serving, assume that full-parameter extraction is possible if the model uses a Pre-LN architecture with smooth activations.
*   Monitor for structural inconsistencies in model behavior that might suggest the extraction process has successfully locked down the readout layer.
*   Be aware that while the attack is powerful, the paper establishes sub-FP32 module boundaries, meaning that very low-precision deployment (e.g., FP8) may introduce irreducible quantization-cell loss.
*   If using Transformer variants, the specific geometric properties of LayerNorm provide a predictable starting point for algebraic recovery before iterative training begins.

## Verdict

Read this paper if you are actively working on the intersection of model extraction and hardware-aware cryptanalysis. Otherwise, skip it; the technical depth required to follow the canonical reduction is substantial.

## Den's Take

What this work demonstrates regarding Pre-LN architectures is alarming, but the paper understates the implication for models employing attention mechanisms that deviate from the standard self-attention block. The dependence on the geometric constraints of LayerNorm, while powerful for this specific topology, breaks down when non-standard normalization or attention pooling is introduced. I predict that any shift toward more complex, non-linear attention variants will necessitate a complete re-evaluation of the initial readout layer recovery phase, potentially forcing attackers back toward more traditional, high-precision gradient estimation methods, albeit with a much higher computational overhead.