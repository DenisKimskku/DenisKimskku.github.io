---
title: "CLIPure: Purification in Latent Space via CLIP for Adversarially Robust Zero-Shot Classification"
date: "2026-12-07"
type: "Paper Review"
description: "Uses latent space purification to defend against unseen adversarial attacks"
tags: ["Adversarial Attacks"]
readingTime: 5
headerImage: "/images/news/clipure_purification_in_latent_space_via_clip_for_adversaria.jpg"
paperUrl: "https://arxiv.org/abs/2502.18176"
---

![CLIPure: Purification in Latent Space via CLIP for Adversarially Robust Zero-Shot Classification](/images/news/clipure_purification_in_latent_space_via_clip_for_adversaria.jpg)
*Figure from the paper “CLIPure: Purification in Latent Space via CLIP for Adversarially Robust Zero-Shot Classification” (p. 2)*

# CLIPure: Purification in Latent Space for Adversarially Robust Zero-Shot Classification

## TLDR
*   **What**: Uses latent space purification to defend against unseen adversarial attacks.
*   **Who's at risk**: Zero-shot classifiers built on Vision-Language Models like CLIP.
*   **Key number**: From 59.6% to 72.6% on ImageNet.

## The Pitfalls of Pixel-Space Purification
When zero-shot classification relies on models like CLIP, which use text prompts like “a photo of a <class-name>.” to match image embeddings, they remain susceptible to adversarial attacks, even though they are inherently more flexible than supervised classifiers. Existing defenses bifurcate into adversarial training, which is brittle against unseen attacks, and adversarial purification. Traditional purification methods operate in pixel space, aiming to remove perturbations by moving samples toward the benign data distribution. This process, formalized using Stochastic Differential Equations (SDEs), measures purification risk via the KL divergence between the attack and purification distributions. However, researchers found that pixel space is high-dimensional and sparse. This sparsity, combined with the potential for peaked gradient distributions, contributes to a higher purification risk, as shown when comparing pixel space likelihood estimation against latent space methods.

## Multi-modal Latent Space as a Denser Medium
The core insight of CLIPure centers on moving this purification process from the sparse, high-dimensional pixel space into the dense, smoother multi-modal latent space provided by CLIP. The theoretical grounding suggests that multi-modal latent representations offer superior quality compared to uni-modal ones. By leveraging CLIP's inherent vision-language alignment, the paper proposes two ways to estimate the log-likelihood of an image embedding $\mathbf{z}_i$: one generative and one discriminative. The generative path, CLIPure-Diff, uses the DiffusionPrior module in DaLLE-2 (modeling the generation process of CLIP’s latent vectors). The discriminative path, CLIPure-Cos, models the likelihood with the cosine similarity between the embeddings of an image and “a photo of a.”. This shift in operational space allows the method to achieve a lower purification risk.

## CLIPure-Cos and Unit Vector Normalization
The CLIPure-Cos variant provides a highly efficient mechanism for latent space purification. It models the likelihood with the cosine similarity between the embeddings of an image and “a photo of a.”. This approach yields a substantial defense efficiency boost because it avoids the computational overhead of generative models. To ensure this method functions correctly within CLIP's latent space—where alignment is based on cosine similarity and vector length is irrelevant—the paper enforces a critical step: normalizing the image vectors to unit vectors at every purification iteration.

## Limitations
The theoretical framework relies on the SDE formulation, which simplifies the risk calculation to a lower bound. The effectiveness of CLIPure is shown against AutoAttack, but the paper does not detail robustness against other specific, non-AutoAttack adversarial attack types. Furthermore, the assumption that purification in the latent space inherently reduces purification risk may break down if the underlying CLIP embeddings themselves are compromised or if the training data used to define the "benign" distribution is systematically biased.

## What practitioners should do
*   When deploying CLIP-based zero-shot classifiers, consider integrating latent space purification to counter unseen adversarial attacks.
*   If computational resources allow, evaluate both CLIPure-Diff and CLIPure-Cos, noting that CLIPure-Cos offers superior inference efficiency.
*   When implementing latent purification, strictly enforce the normalization of latent vectors to unit vectors at each step.
*   Benchmark against established SOTA methods like FARE to quantify the margin of robustness improvement.

## Verdict
Read this paper if you are working on adversarial robustness for Vision-Language Models; otherwise, it is likely overkill.

## Den's Take

The move from pixel-space to latent-space purification, as presented, is logically sound given the high dimensionality of raw inputs. However, the paper seems to understate the fragility of the *alignment* itself. Simply purifying an embedding within CLIP's space does not guarantee semantic integrity if the underlying cross-modal mapping has already been poisoned or subtly shifted by a targeted data injection attack. The authors focus heavily on defending against adversarial *perturbations* on a clean distribution, but they skirt the issue of a compromised "benign" distribution. If the text embeddings ($\bar{\mathbf{z}}_t$) are subtly biased, the resulting "purified" classification will simply be robustly wrong. prior work argued that security efforts must shift focus from patching LLMs to hardening the downstream systems that interpret their output [painting_with_words_elevating_detailed_image_captioning_with]. This principle applies here: the downstream system—the text-image alignment—is the most brittle component.