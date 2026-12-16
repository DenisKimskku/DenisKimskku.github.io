---
title: "SAeUron: Interpretable Concept Unlearning in Diffusion Models with Sparse Autoencoders"
date: "2026-12-17"
type: "Paper Review"
description: "Uses Sparse Autoencoders (SAEs) to locate and ablate concept-specific features"
tags: ["Adversarial Attacks", "Machine Unlearning"]
readingTime: 5
headerImage: "/images/news/saeuron_interpretable_concept_unlearning_in_diffusion_models.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/cywinski25a/cywinski25a.pdf"
---

![SAeUron: Interpretable Concept Unlearning in Diffusion Models with Sparse Autoencoders](/images/news/saeuron_interpretable_concept_unlearning_in_diffusion_models.jpg)
*Figure from the paper “SAeUron: Interpretable Concept Unlearning in Diffusion Models with Sparse Autoencoders” (p. 8)*

# SAeUron: Interpretable Concept Unlearning in Diffusion Models with Sparse Autoencoders

## TLDR
* **What**: Uses Sparse Autoencoders (SAEs) to locate and ablate concept-specific features.
* **Who's at risk**: Text-to-image diffusion models generating unwanted or harmful content.
* **Key number**: SAeUron outperforms existing approaches on the UnlearnCanvas benchmark for concepts and style unlearning, and effectively eliminates nudity when evaluated with I2P.

## Learning Concept-Specific Features via SAEs
Diffusion models produce realistic imagery, but they can also generate undesirable content, such as pornography or copyrighted styles. A standard fix is retraining, which is computationally impractical given the size of training datasets. Current machine unlearning methods primarily rely on fine-tuning or restricting parameter updates to specific layers. A weakness in these fine-tuning methods is their limited transparency; they often mask concepts rather than truly removing them, leaving the model vulnerable to adversarial attacks. SAeUron shifts this paradigm by treating the model's internal workings as a summative system. We adapt sparse autoencoders (SAEs) to learn features from the internal activations of the Stable Diffusion text-to-image (T2I) model. By training the SAEs in an unsupervised manner on activations from multiple denoising timesteps of the diffusion model, we demonstrate that SAEs capture sparse and interpretable features corresponding to specific concepts. This capability allows us to move beyond opaque parameter adjustments toward targeted feature ablation.

## Feature Importance Score
The core innovation of SAeUron lies in precisely identifying which learned features map to a target concept $c$. To achieve this, we introduce a score function that quantifies the importance of each $i$-th feature for concept $c$ at every denoising timestep $t$. This score is calculated by comparing the average activation of feature $i$ on data containing the target concept $D_c$ versus data without it $D_{\neg c}$. The function is defined as:
$$\text{score}(i, t, c, D) = \frac{\mu(i, t, D_c)}{\sum_{j=1}^n \mu(j, t, D_c) + \delta} - \frac{\mu(i, t, D_{\neg c})}{\sum_{j=1}^n \mu(j, t, D_{\neg c}) + \delta}$$
This metric ensures that high scores correspond to features strongly activating for concept $c$ while remaining weakly activated for other concepts. We then block only $\tau_c$ features exhibiting the highest scores. This feature selection process is vital because it confirms that the SAE learns a limited number of concept-specific features, which directly enables the interpretable intervention.

## Ablating Concept Influence via Negative Multiplier $\gamma_c$
Once the concept-specific features $F_c$ are identified, unlearning occurs during inference by modifying the activation pathway. We apply the trained SAE between two cross-attention blocks in the U-Net. The SAE encoder decomposes the original activation vector $x$. For features $i \in F_c$, their influence is removed by scaling them with a negative multiplier $\gamma_c < 0$, which is normalized by the average activation on concept samples $\mu(i, t, D_c)$. The modification to the $i$-th latent feature activation is governed by:
$$f_i(x) = \begin{cases} \gamma_c\mu(i, t, D_c)f_i(x), & \text{if } i \in F_c \land f_i(x) > \mu(i, t, D) \\ f_i(x), & \text{otherwise} \end{cases}$$
The condition $f_i(x) > \mu(i, t, D)$ prevents random ablation when scores are low. The modified representations are then decoded back using the SAE decoder and passed to the next diffusion block. The method requires tuning two hyperparameters, $\tau_c$ (the number of features to block) and $\gamma_c$ (the scaling factor).

## Limitations
The current evaluation focuses on established benchmarks and does not test the robustness of the feature selection mechanism against highly adversarial prompting designed to confuse the feature importance score. Furthermore, the method assumes that the concepts to be unlearned are sufficiently disentangled within the SAE's learned latent space, an assumption that may break down in complex, highly entangled generative tasks not covered by UnlearnCanvas.

## What practitioners should do
* Use this technique when fine-tuning diffusion models is prohibitively costly or when transparency about concept removal is mandatory.
* Apply SAEs to activations from key cross-attention blocks, as identified empirically for style or object filtering.
* Validate feature selection by checking if the selected features demonstrate high discriminative power on the validation set.
* Be prepared to tune the hyperparameters $\tau_c$ and $\gamma_c$ based on the specific concept being targeted.

## Verdict
Read for ML engineers and researchers interested in model interpretability and safety; this paper presents a concrete, non-fine-tuning path for concept unlearning in diffusion models.

## Den's Take

The paper presents a compelling, mechanistic approach to concept unlearning in diffusion models by targeting internal features rather than retraining weights. However, I find the reliance on the SAE learning *disentangled* concepts to be an optimistic leap. The authors state the method assumes concepts are sufficiently disentangled, but the reality of high-dimensional generative space suggests significant feature entanglement is the norm, not the exception. If the target concept is deeply interwoven with general visual features—a scenario common in complex, real-world generation—ablating the highest-scoring features might just degrade general model quality rather than cleanly erasing the concept. This method seems best suited for cleanly separable, stylized concepts, not for removing deeply embedded, latent biases.