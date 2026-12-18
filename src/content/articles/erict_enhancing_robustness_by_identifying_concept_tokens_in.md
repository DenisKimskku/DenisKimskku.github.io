---
title: "ERICT: Enhancing Robustness by Identifying Concept Tokens in Zero-Shot Vision Language Models"
date: "2026-12-19"
type: "Paper Review"
description: "ERICT identifies invariant vision tokens via auxiliary prompts"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/erict_enhancing_robustness_by_identifying_concept_tokens_in_.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/dong25o/dong25o.pdf"
---

![ERICT: Enhancing Robustness by Identifying Concept Tokens in Zero-Shot Vision Language Models](/images/news/erict_enhancing_robustness_by_identifying_concept_tokens_in_.jpg)
*Figure from the paper “ERICT: Enhancing Robustness by Identifying Concept Tokens in Zero-Shot Vision Language Models” (p. 3)*

# ERICT: Concept Token Masking for Zero-Shot VLM Robustness

## TLDR
*   **What**: ERICT identifies invariant vision tokens via auxiliary prompts.
*   **Who's at risk**: Zero-shot Vision Language Models (VLMs) susceptible to spurious correlations.
*   **Key number**: ERICT significantly improves the overall performance, including that of the worst group, and achieves new state-of-the-art results.

## The Spurious Correlation Problem in VLM Inference
Pre-trained vision-language models (VLMs) excel at zero-shot generalization by mapping images and text into a unified representation space. However, their reliance on spurious correlations means they can fail when predictions depend on accidental features, like background context. Current mitigation strategies often suffer from limitations. Methods relying on fine-tuning require group-labeled data, which demands expert human knowledge and incurs high computational overhead. Conversely, inference-time methods, such as those using Large Language Models (LLMs) to generate debiasing attributes, either neglect the vision modality or rely on LLM-generated attributes that are inherently unreliable, potentially distorting visual embeddings via linear projection. The core gap is the lack of a method that synergistically leverages both vision and text modalities during inference to isolate truly invariant features without retraining.

## Token-Level Mask Generation
ERICT addresses this by treating the vision encoder’s patch tokens as potential semantic carriers. The central insight is that the representations of individual image tokens retain semantic information relevant to specific image regions, even if these tokens are discarded during standard inference. ERICT exploits this by using an auxiliary prompt, $x^a_t$, to score every patch token representation, $X_{patch}$. The score matrix $S$ is computed as $S = d(X_{patch}, f_t(x^a_t))$, measuring similarity between tokens and the auxiliary prompt embedding $z^a_t$. Instead of a fixed threshold, the paper generates an image-specific token-level mask $M$ using a method similar to SparseMax. This process identifies which tokens focus on invariant features versus those related to spurious information, yielding a binary mask $M$ for every input image.

## Attention Modification via Masking
The second phase applies the mask $M$ directly to the vision encoder's attention mechanism during inference. This step enforces the model to concentrate attention on tokens deemed invariant in Step 1. Specifically, the mask $M$ is applied to the attention weight calculation involving the CLS token: $A(x_{cls}, :) = \text{softmax}(M \cdot Q_{cls}K^T/\sqrt{d_k})$. This unilateral reduction of attention weights on certain tokens effectively blocks the CLS token's perception of spurious information-carrying regions. The subsequent image representation $X$ is updated using this masked attention, allowing the final classification $\hat{y}$ to be based on a vision embedding $f_v(x_v, M)$ that is debiased against spurious attributes.

## Limitations
The robustness of ERICT relies on the effectiveness of the auxiliary prompt $x^a_t$. For complex datasets, the proposed ERICT-C strategy, which aggregates class prompt embeddings, may still fail to capture fine-grained invariant concepts if the superclass chosen is too broad. Furthermore, the theoretical guarantee provided by Theorem 5.2 assumes a simplified linear encoder architecture.

## What practitioners should do
*   If using zero-shot VLMs, investigate token-level feature alignment using auxiliary prompts to identify invariant regions.
*   When deploying models on datasets prone to spurious correlations, consider implementing a masking layer targeting the CLS token's attention weights.
*   If category labels are ambiguous, utilize the ERICT-C aggregation strategy to derive a more robust auxiliary embedding $z^a_t$.

## Verdict
Read for researchers implementing robustness checks on zero-shot VLMs, especially those seeking inference-time solutions that avoid retraining or reliance on external LLM assistance.

---

## Den's Take

This paper focuses on isolating invariant vision tokens to boost VLM robustness against spurious correlations. While the methodology of using an auxiliary prompt to generate an image-specific mask $M$ is clever for inference-time intervention, the paper seems to understate the fragility of the auxiliary prompt itself. The entire mechanism hinges on $x^a_t$ successfully isolating "truly invariant features." If that prompt is insufficiently discriminative—which is likely when dealing with complex, real-world visual data—the resulting mask $M$ could simply filter out necessary, fine-grained semantic information alongside the spurious noise. The reported performance gains, while positive, look like marginal improvements on top of existing, albeit flawed, inference-time heuristics. prior work argued that relying on model alignment for security is inherently dangerous; this work, while attempting to *improve* alignment robustness, still grounds its entire defense in a learned, prompt-based heuristic rather than architectural guarantees.