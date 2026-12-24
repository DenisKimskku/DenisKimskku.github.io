---
title: "Adaptive Median Smoothing: Adversarial Defense for Unlearned Text-to-Image Diffusion Models at Inference Time"
date: "2026-12-25"
type: "Paper Review"
description: "Introduces token-wise Adaptive Median Smoothing to resist adversarial prompts"
tags: ["Adversarial Attacks", "Machine Unlearning", "Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/adaptive_median_smoothing_adversarial_defense_for_unlearned_.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/han25k/han25k.pdf"
---

![Adaptive Median Smoothing: Adversarial Defense for Unlearned Text-to-Image Diffusion Models at Inference Time](/images/news/adaptive_median_smoothing_adversarial_defense_for_unlearned_.jpg)
*Figure from the paper “Adaptive Median Smoothing: Adversarial Defense for Unlearned Text-to-Image Diffusion Models at Inference Time” (p. 4)*

# Adaptive Median Smoothing for Adversarial Defense in Unlearned T2I Diffusion Models

## TLDR
*   **What**: Introduces token-wise Adaptive Median Smoothing to resist adversarial prompts.
*   **Who's at risk**: Unlearned text-to-image diffusion models vulnerable to concept restoration.
*   **Key number**: N/A

## The Regression Perspective on Unlearned Model Vulnerability
T2I diffusion models, while powerful for image generation, can learn and reproduce unsafe content from training data. When we use machine unlearning techniques to erase specific concepts, the resulting unlearned models often appear safe against benign inputs. However, research shows these models remain susceptible to adversarial inputs that can trick them into regenerating the erased content. The core problem here is that the model's output distribution, which should be stable across inputs, becomes highly sensitive to small perturbations ($\delta$). The authors reframe this vulnerability as a robust regression problem: controlling the discrepancy between the output distribution conditioned on a benign input $y$ and one conditioned on an adversarial input $y + \delta$. Prior work, like Kumari et al. (2023), showed this discrepancy is mathematically equivalent to minimizing the mean squared error between the predicted noise for both inputs: $\text{Ext}_{t} \left\| \epsilon^*(y) - \epsilon^*(y + \delta) \right\|^2$. The gap this paper addresses is that while we can formulate this as a robust regression problem, existing defenses either compromise model utility by applying uniform noise or suffer from prohibitive computational costs when trying to approximate the necessary smoothing.

## Anisotropic Noise for Utility Preservation
Naive median smoothing, which uses isotropic Gaussian noise $G \sim \mathcal{N}(0, \sigma^2 I)$ for regression robustness, fails because increasing $\sigma$ to combat adversaries simultaneously corrupts benign text embeddings, degrading generation quality. This leads to the first research question: how to boost robustness without sacrificing utility. The paper tackles this by generalizing the noise distribution from isotropic to anisotropic Gaussian noise $G' \sim \mathcal{N}(0, \Sigma)$, where $\Sigma$ is a diagonal matrix. Theorem 3.2 confirms that this anisotropic smoothing bounds the mean squared error under the $\ell_\Sigma^2$ norm, meaning the guaranteed robust region takes the shape of an ellipsoid rather than a simple ball. This shift allows the defense mechanism to achieve targeted suppression—applying more noise where needed—while keeping noise levels low in dimensions critical for benign generation, thereby addressing the utility trade-off.

## Token-wise Concept Relevance Scores
The key innovation is moving from a uniform anisotropic noise application to a token-wise Adaptive Median Smoothing strategy. To achieve this, the method computes a Relevance Score ($S$) for every token in the input prompt $y$. This score quantifies how much each token contributes to the target concept being erased. The process starts by defining the target concept direction $\Delta_{\text{tgt}}$ as the mean difference between token embeddings of positive and negative prompts. For an input token, the relevance is determined by calculating the cosine similarity between the token's differential embedding (the change in text encoding when that token is removed) and $\Delta_{\text{tgt}}$. The authors present two ways to calculate this similarity: a global context calculation, $\text{sim}_i^{\text{glb}}$, or a local word-level calculation, $\text{sim}_i^{\text{loc}}$. When needed, the score is taken as $\text{sim}_i = \max(\text{sim}_i^{\text{loc}}, \text{sim}_i^{\text{glb}} + \text{sim}_i^{\text{glb}})/2$. This relevance score then dictates the noise magnitude for that specific token embedding via the formula $\sigma_0 \cdot \exp(k \cdot \text{sim}_i)$, which determines the diagonal entries of the noise covariance matrix $\Sigma$. Furthermore, to address the computational overhead of Monte Carlo sampling, the method shifts the median calculation to the text-encoding stage, calculating $h_{0.5} = \text{median}([h^{(i)}, \dots, h^{(n)}])$ across $n$ parallel repetitions of the text encoder.

## Limitations
The paper focuses on defending against adversarial prompts targeting specific concepts (like "nudity" or "violence") in unlearned models. The threat model does not appear to cover attacks that target the diffusion process itself or those that exploit model biases outside the defined target concepts. Furthermore, the effectiveness relies on the quality of the relevance scoring—specifically, the ability of the differential embedding to accurately capture semantic relevance—which may break down in highly complex or ambiguous contextual prompts not present in the ViSU dataset.

## What practitioners should do
*   When defending unlearned T2I models, consider inference-time defenses like Adaptive Median Smoothing rather than relying solely on computationally expensive adversarial erasing during unlearning.
*   If implementing token-level defenses, accurately calculating the relevance score ($\text{sim}_i$) based on differential embeddings is essential for tuning the noise covariance matrix $\Sigma$.
*   For performance gains, investigate shifting the median calculation to the text-encoding stage to leverage parallel computation across noise samples $n$.
*   Be aware that the defense's efficacy is tied to the chosen base noise magnitude $\sigma_0$ and scaling factor $k$; these must be tuned against the specific unlearned model.

## Verdict
Read this if you are working on model robustness for deployed, privacy-sensitive generative AI systems. For general ML practitioners, skim, as the mechanism is highly specialized to T2I diffusion model conditioning.

---

## Den's Take

The paper presents a sophisticated mechanism for managing the utility-robustness trade-off in unlearned T2I models. However, the reliance on differential embeddings to calculate the token relevance score ($S$) feels like a fragile assumption. If the semantic shift caused by removing a token—the basis of the score—is itself highly unstable across minor variations in the prompt structure, the resulting noise application will be arbitrary, not targeted. This method seems to treat the prompt embedding space as a smooth, locally linear regression problem, which is a significant oversimplification for language models. I suspect that when faced with highly ambiguous or highly complex contextual prompts, the relevance score will devolve into near-uniform noise application, effectively collapsing the defense back into the naive, isotropic smoothing approach it sought to improve upon.