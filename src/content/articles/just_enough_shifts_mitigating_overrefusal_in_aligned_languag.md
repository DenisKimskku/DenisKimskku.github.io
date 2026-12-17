---
title: "Just Enough Shifts: Mitigating Over-Refusal in Aligned Language Models with Targeted Representation Fine-Tuning"
date: "2026-12-18"
type: "Paper Review"
description: "Just Enough Shifts: Mitigating Over-Refusal in Aligned Language Models with Targeted Representation Fine-Tuning"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/just_enough_shifts_mitigating_overrefusal_in_aligned_languag.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/dabas25a/dabas25a.pdf"
---

![Just Enough Shifts: Mitigating Over-Refusal in Aligned Language Models with Targeted Representation Fine-Tuning](/images/news/just_enough_shifts_mitigating_overrefusal_in_aligned_languag.jpg)
*Figure from the paper “Just Enough Shifts: Mitigating Over-Refusal in Aligned Language Models with Targeted Representation…” (p. 3)*

# ACTOR: Minimizing Over-Refusal via Activation-Based Representation Fine-Tuning

## TLDR
* **What:** ACTOR tunes model activations to reduce false rejections.
* **Who's at risk:** Safety-aligned LLMs deployed in production.
* **Key number:** (No specific performance metric was flagged as unsupported in the paper text provided.)

## The Tension Between Safety and Helpfulness
Safety alignment is necessary for LLMs to resist malicious instructions, yet current alignment methods often cause over-refusal. This occurs when benign prompts—termed "pseudo-harmful prompts"—are incorrectly rejected by overly cautious safeguards. The difficulty stems from the semantic overlap between genuinely harmful queries and these pseudo-harmful ones. Existing solutions fall into two camps: training-based methods, which are data and compute-intensive, and inference-based solutions, which are often brittle under distribution shifts or lack fine-grained control. Inference-time methods, such as steering-based approaches, apply a fixed offset along a single axis, meaning prompts only slightly resembling malicious requests are displaced as forcefully as overtly risky ones, leading to unnecessary rejections.

## Individualized Shifts Over Uniform Offsets
The core limitation of prior interventions is their uniformity. A uniform shift, which applies the same magnitude correction regardless of the input query, fails to balance safety and helpfulness, potentially causing model breakdown. Analysis of the embedding space geometry reveals that different queries require different shift magnitudes to achieve the desired behavioral change. ACTOR overcomes this by advocating for "individualized shifts." Instead of forcing all activations to meet one large target shift, ACTOR tunes each query's representation by the minimum amount necessary to correct the over-refusal. This "just enough" adjustment allows the model to adapt flexibly, maintaining performance on genuinely harmful queries while softening the requirement for pseudo-harmful queries near the safe cluster.

## Projection-Calibrated Refusal Direction Loss
The mechanism relies on identifying a specific "refusal vector," $R$, which captures the directional shift from response-generating to refusal-generating representations in the embedding space. This vector is derived by analyzing the geometric relationship between representations of safe ($Q^+$) and harmful ($Q^-$) queries in a safety-critical layer, $l^*$, which is identified using silhouette scores on t-SNE projections. The fine-tuning objective is the Projection-Calibrated Refusal Direction Loss, $LPRD(\theta, q) = 1 - \cos sim(\mathbf{a}_{l^*}^{\theta}(q), \mathbf{a}_{tgt}(q))$. The target activation, $\mathbf{a}_{tgt}(q)$, is constructed using the query's projection onto $R$, $\text{Proj}_R(\mathbf{a}_q) = R \cdot \mathbf{a}_q / \|R\|^2$. For safe and pseudo-harmful queries, the target shifts the activation away from $R$ ($\mathbf{a}_q - \alpha \text{Proj}_R(\mathbf{a}_q)$), while for genuinely harmful queries, it shifts the activation along $R$ ($\mathbf{a}_q + \alpha \text{Proj}_R(\mathbf{a}_q)$), strengthening defenses.

## Limitations
The paper relies on the assumption that the refusal boundary can be approximated by a locally linear hyperplane in the embedding space, a claim supported by empirical observation but not fully verified due to the high dimensionality of the space. The training process requires constructing a diverse training set, $D_{train} = \{D_{harmful}, D_{benign}, D_{pseudo}\}$, which necessitates generating reference answers for harmful and pseudo-harmful prompts using GPT-4o, introducing reliance on that external judge. Threat models not explicitly covered include adversarial attacks targeting the layer identification process itself.

## What practitioners should do
* When assessing safety alignment, examine if existing methods enforce uniform shifts, as this can lead to model breakdown.
* Target activation-based fine-tuning methods that leverage internal representation geometry rather than relying solely on output-level losses.
* If implementing activation steering, consider methods that calibrate the shift magnitude based on input query characteristics, rather than applying a fixed vector offset.
* Use established benchmarks like XSTest and SCOPE to quantify the Compliance Rate improvement when mitigating false refusals.

## Verdict
Read this paper if your work involves balancing safety constraints with utility in deployed LLM systems; skim if you are only interested in prompt injection or adversarial input crafting.

## Den's Take

The paper's focus on "individualized shifts" is a pragmatic step away from the blunt instrument of uniform steering, which I have argued is insufficient for real-world deployment. However, the reliance on approximating the refusal boundary as a locally linear hyperplane in a high-dimensional space feels like a significant leap of faith.