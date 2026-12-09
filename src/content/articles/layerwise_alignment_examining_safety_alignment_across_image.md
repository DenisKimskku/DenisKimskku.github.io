---
title: "Layer-wise Alignment: Examining Safety Alignment Across Image Encoder Layers in Vision Language Models"
date: "2026-12-09"
type: "Paper Review"
description: "Intermediate image encoder layers reveal harmful content despite safe inputs"
tags: ["Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/layerwise_alignment_examining_safety_alignment_across_image_.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/bachu25a/bachu25a.pdf"
---

![Layer-wise Alignment: Examining Safety Alignment Across Image Encoder Layers in Vision Language Models](/images/news/layerwise_alignment_examining_safety_alignment_across_image_.jpg)
*Figure from the paper “Layer-wise Alignment: Examining Safety Alignment Across Image Encoder Layers in Vision Language Models” (p. 3)*

# Image Encoder Early-exiT Vulnerability in Vision Language Models

## TLDR
*   **What**: Intermediate image encoder layers reveal harmful content despite safe inputs.
*   **Who's at risk**: VLMs relying on standard image encoder layer outputs for safety.
*   **Key number**: With L-PPO, we effectively alleviate the ICET vulnerability.

## The Uneven Distribution of Harmful Information
VLMs integrate vision encoders, but safety alignment remains brittle. Current practice relies on the final layer embeddings of the image encoder, $e_L = E_\theta(x_i)$, for generating responses, which is standard for instruction fine-tuning. This assumes a uniform safety profile across the encoder's feature space. However, this work reveals that harmful information is not uniformly distributed. Instead, certain intermediate layers retain specific knowledge traces. Specifically, exiting early from an intermediate layer, $l$, yields embeddings $e_l$ that, when fed to the language backbone, compromise the VLM's safety alignment even when the input image $x_i$ is benign and the text prompt $x_t$ is harmful. This phenomenon, termed Image enCoder Early-exiT (ICET), demonstrates that the reliance on a single, final-layer embedding masks dangerous, latent information present in earlier feature representations.

## Layer-wise Clip-PPO for Robust Multi-modal Alignment
The core insight addresses the mismatch between safety training coverage and architectural variation. Standard safety training (SFT and RLHF) is performed using the default, final-layer embeddings. When an attacker forces the VLM to use an intermediate layer embedding, an out-of-distribution scenario occurs where the language backbone interprets the input $P_\beta(e_l)$ differently than it was trained on. This difference allows the model to generate coherent, contextually relevant, yet harmful output. L-PPO resolves this by making the RLHF process aware of the layer being used. Instead of training the policy $\pi_{RL}^\phi$ on a single, fixed state derived from the final layer, L-PPO systematically incorporates the intermediate layer embedding $e_l$ into the state construction: $s = [e_l, e_T]$. This forces the policy to learn safety alignment specifically for the features presented by layer $l$.

## Layer-wise Clip-PPO (L-PPO)
The mechanism involves modifying the standard Clipped-PPO algorithm to operate across different image encoder layers. For a given intermediate layer $l$, the ICET-$l$ embedding $e_l = E_l^\theta(x_i)$ is extracted. In L-PPO, this $e_l$ replaces the default final-layer embedding when constructing the state for the RL policy $\pi_{RL}^\phi$. The objective function is adapted to maximize the reward model's score while using this layer-specific input:

$$L_{L-PPO}(\pi_{RL}^\phi) = E_{(x_i, x_t) \in D_{RL}, y_T \sim \pi_{RL}^\phi} \left[ \max(Z) \right]$$

where $Z$ involves the ratio $K = \frac{\pi_{RL}^\phi (y_T|P_\beta(e_l), e_T)}{\pi_{RL}^\phi{old}(y_T|P_\beta(e_l), e_T)}$ and the clipping mechanism. The training involves iterating through layers, sampling layer-data $D_n = \{e_{l_n}, e_{T_n}\}$, computing rewards $R_{y_T}$, and updating the policy parameters $\phi_n$ using the L-PPO-clip objective, while simultaneously updating a value function $V_\omega$ to minimize $L_{value}(V_\omega)$. Using L-PPO, we effectively alleviate the ICET vulnerability.

## Limitations
The investigation focuses strictly on the ICET vulnerability arising from internal image encoder layers and does not cover other adversarial input perturbations. The success of L-PPO relies on the assumption that the reward model $R_\psi$ accurately captures the desired safety alignment across the entire spectrum of intermediate layer embeddings. In production, the effectiveness of this layer-wise adaptation might break down if the underlying VLM undergoes further fine-tuning or architectural changes not accounted for in the L-PPO training regime.

## What practitioners should do
*   Audit VLM deployments to determine which image encoder layers are being utilized during inference, especially in low-latency paths.
*   If using early exit for efficiency, treat these intermediate embeddings as potentially high-risk, as demonstrated by ICET.
*   Consider implementing layer-specific safety reinforcement learning if the deployment utilizes multiple intermediate layers.
*   Monitor performance metrics like Attack Success Rate when switching between different image encoder layer outputs.

## Verdict
Read this paper if you are working on multimodal model robustness or safety alignment; otherwise, skip it.

---

## Den's Take

The paper establishes that relying solely on the final layer embedding for safety alignment in VLMs is a dangerous oversimplification; this is a technical fragility, not just a theoretical curiosity. However, the reported efficacy of L-PPO—we effectively alleviate the ICET vulnerability—feels like an overstatement of practical security. The mitigation described only addresses the specific vulnerability of ICET derived from internal layer switching. It does nothing to defend against the broader class of prompt injection or data poisoning attacks that might exploit the LLM backbone *after* it receives the potentially compromised intermediate embedding. Security efforts must shift focus from patching the specific architectural bypasses shown here to hardening the downstream systems that interpret the VLM's output.