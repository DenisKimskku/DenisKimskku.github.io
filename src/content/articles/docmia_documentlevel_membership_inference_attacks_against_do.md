---
title: "DocMIA: Document-Level Membership Inference Attacks against DocVQA Models"
date: "2026-11-30"
type: "Paper Review"
description: "DocMIA targets single document membership inference in DocVQA"
tags: ["Privacy", "Vulnerabilities"]
readingTime: 5
headerImage: "/images/news/docmia_documentlevel_membership_inference_attacks_against_do.jpg"
paperUrl: "https://arxiv.org/abs/2502.03692"
---

![DocMIA: Document-Level Membership Inference Attacks against DocVQA Models](/images/news/docmia_documentlevel_membership_inference_attacks_against_do.jpg)
*Figure from the paper “DocMIA: Document-Level Membership Inference Attacks against DocVQA Models” (p. 2)*

# DocMIA: Document-Level Membership Inference Attacks Against DocVQA Models

## TLDR
*   **What**: DocMIA targets single document membership inference in DocVQA.
*   **Who's at risk**: Businesses using cloud-based DocVQA for sensitive document processing.
*   **Key number**: Attacks outperform existing state-of-the-art membership inference attacks.

## The Gap in Multi-Modal Privacy Auditing

Document Visual Question Answering (DocVQA) has become a standard benchmark for multimodal large language models, enabling end-to-end document understanding across sectors like fintech and insurance. This paradigm shift allows for scalable, generic solutions to document processing. However, these systems handle highly sensitive information, creating significant privacy concerns. The vulnerability lies in the possibility of membership inference—determining if a specific document was part of the model’s training data. Prior work on membership inference attacks (MIAs) has largely focused on traditional neural networks or high-level provider-level attacks against DocVQA. Existing MIAs often rely on aligning embedding spaces using powerful pre-trained models, which is impractical for DocVQA where an appropriate alignment model for $(\text{document}, \text{question}) \to \text{answer}$ is unavailable. Furthermore, standard metrics like output logits are difficult to adapt because DocVQA outputs are generated auto-regressively. The core gap DocMIA addresses is the lack of document-level granularity in MIA research for multi-modal models, especially under the realistic constraint that the adversary cannot access auxiliary training datasets to build shadow models.

## Optimization-Based Discriminative Features

The central insight of DocMIA is moving away from standard output-based metrics to features derived directly from the model's internal optimization dynamics. Since DocVQA models are trained on multiple question-answer pairs per document, the model parameters are expected to converge toward minimizing the average distance to the ground-truth answers for member documents. The paper proposes a new method based on model optimisation for individual samples that generates discriminative features for DocMIA. This signal is quantified using the distance feature, $\Delta_i$, computed for each pair. This distance is combined with the number of optimization steps ($s_i$) and the aggregated utility evolution ($u_i$) to form the feature vector $F_x$. This approach differs fundamentally from prior methods by using the *trajectory* and *efficiency* of parameter convergence as the discriminative signal, rather than just the final prediction statistics.

## Attacking with $\text{FL}$, $\text{FLLoRA}$, and $\text{IG}$

The mechanism involves iterating over every question-answer pair $(q_i, a_i)$ associated with a target document $x \in D_{\text{test}}$. Starting from the target model parameters $\theta_t$, the model is fine-tuned using gradient descent to maximize the conditional log-likelihood $p_{\theta}(a_i|x, q_i)$, as defined by Equation (1). The optimization process stops when a threshold $\tau$ is met or after a maximum of $S$ steps. The core process, detailed in Algorithm 1, computes the distance $\Delta_i$ for each pair. To improve efficiency, DocMIA introduces three variants: Optimize One Layer ($\text{FL}$), which only optimizes parameters within a selected layer $L$; Fine-Tuning Layer with LoRA ($\text{FLLoRA}$), which applies the optimization to the LoRA parameters; and Image Gradients ($\text{IG}$). These variants allow the attack to proceed without optimizing the entire model, making the process feasible. The final document descriptor $F_x$ is constructed by aggregating the features $(\Delta_i, s_i, u_i)$ across all $M$ questions using an aggregation function $\Phi$.

## Limitations
The threat model assumes the adversary lacks an auxiliary dataset $D_{\text{aux}}$, which restricts the applicability of shadow model training. Furthermore, the performance relies on the assumption that the adversary has full knowledge of the DocVQA task, including the training objective and document type, which may not hold in all real-world deployments.

## What practitioners should do
*   If deploying DocVQA systems, assume document-level privacy leakage is possible, even without external shadow datasets.
*   For privacy auditing, consider parameter-level perturbation analysis (like $\text{FL}$ or $\text{FLLoRA}$) to assess membership risk.
*   Be aware that the model's convergence behavior (speed and distance metrics) can serve as a side channel for membership inference.
*   If your system is used for highly sensitive data, restrict the ability for external parties to query the model with detailed, document-specific questions.

## Verdict
Read for security researchers and ML engineers focused on privacy in multimodal AI; skip if your concerns are limited to standard text-based LLM jailbreaking.

## Den's Take

This paper correctly identifies that moving the focus from output logits to internal optimization trajectories is a necessary pivot for attacking multi-modal systems like DocVQA. However, the reliance on parameter distance ($\Delta(\theta_0, \theta^*)$) as the primary signal feels overly reliant on the specific training dynamics of the target model.