---
title: "Privacy Attacks on Image AutoRegressive Models"
date: "2027-01-02"
type: "Paper Review"
description: "Novel Membership Inference Attack (MIA) on IARs"
tags: ["Privacy"]
readingTime: 5
headerImage: "/images/news/privacy_attacks_on_image_autoregressive_models.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/kowalczuk25a/kowalczuk25a.pdf"
---

![Privacy Attacks on Image AutoRegressive Models](/images/news/privacy_attacks_on_image_autoregressive_models.jpg)
*Figure from the paper “Privacy Attacks on Image AutoRegressive Models” (p. 2)*

# Membership and Data Extraction Risks in Image AutoRegressive Models

## TLDR
*   **What**: Novel Membership Inference Attack (MIA) on IARs.
*   **Who's at risk**: Deployments utilizing Image AutoRegressive Models (IARs).
*   **Key number**: 86.38% True Positive Rate at 1% False Positive Rate on VAR-d30.

## The Information Leakage Gap in IARs
Generative models are now being deployed across various domains, with Image AutoRegressive Models (IARs) matching state-of-the-art Diffusion Models (DMs) in image quality and offering higher generation speed. While privacy risks have been documented for DMs and LLMs, the privacy exposure of IARs has remained an unexplored area. Existing Membership Inference Attacks (MIAs) developed for DMs or LLMs are not directly transferable to IARs because they rely on model-specific signals. For example, some DM attacks exploit the denoising loss, while LLM attacks leverage per-token logit outputs. Because IARs possess unique properties—such as being trained with explicit conditioning inputs, similar to DMs but differing from self-supervised LLMs—naive application of prior MIAs performs poorly across the board, with smaller models showing performance near random guessing ($\sim 1\%$). This gap leaves a substantial, unquantified privacy risk in IAR deployments.

## Classifier-Free Guidance for IAR MIAs
We exploit the property that IARs can be conditional (based on a class or prompt) as in DMs. We compute the difference in outputs between conditional and unconditional inputs as an input to MIAs. This approach allows us to achieve a remarkably strong performance of 86.38% TPR@FPR=1%.

## Token-Based Memorization and Dataset Inference
The privacy assessment extends beyond individual sample membership to dataset inference (DI) and verbatim memorization. The DI framework formalizes the privacy leakage by aggregating membership signals across datasets, aiming to reject the null hypothesis $H_0: \text{mean}(\text{scores of suspected member samples}) \le \text{mean}(\text{scores of non-members})$ using Welch's t-test. For IARs, the optimization derived from the strong MIA signal allowed the DI to require as few as 6 samples to assess dataset membership, which is significantly fewer than at least 200 samples required for DI in DMs. Furthermore, the attack demonstrates significant memorization risk; by conditioning the IAR on a prefix of the tokenized image, the authors were able to extract 698 training samples from VAR-d30.

## Limitations
The analysis focuses on state-of-the-art IARs trained on ImageNet-1k and relies on the assumption that the test and training sets are independently and identically distributed for the t-test to be sound. The paper does not explore the impact of adversarial retraining or differential privacy mechanisms applied during the IAR training process. The effectiveness of the attacks is demonstrated against specific IAR architectures (VAR, RAR, MAR) and may not generalize perfectly to IARs employing fundamentally different tokenization or conditioning mechanisms.

## What practitioners should do
*   Benchmark IAR deployments against the derived MIA framework, specifically testing the conditional vs. unconditional output difference.
*   Implement strict controls on the scale of data extracted; the ability to pull hundreds of training examples from a single IAR is empirically demonstrated.
*   Prioritize architectures like MAR, which incorporate a diffusion module, as they appear to offer different privacy characteristics than pure autoregressive models.

## Verdict
Read for security researchers and ML engineers building or deploying generative vision models; it provides necessary quantitative evidence regarding the privacy cost of IAR adoption.

## Den's Take

The paper establishes a clear, quantifiable threat vector for Image AutoRegressive Models (IARs) by exploiting classifier-free guidance. However, the conclusion that IARs exhibit an "order-of-magnitude higher privacy leakage in membership inference compared to DMs of similar generation capability" feels like an overstatement based on the presented evidence. The strength of the attack hinges entirely on the ability to measure $p(x|c) - p(x|c_{\text{null}})$. If a deployment architecture obfuscates this difference—for instance, by aggressively normalizing or masking the influence of the conditioning input during inference—the reported performance gains might vanish. I suspect that while the attack is novel, its real-world applicability is narrower than the authors imply, as they do not test the robustness of this specific signal extraction against minor input perturbations.