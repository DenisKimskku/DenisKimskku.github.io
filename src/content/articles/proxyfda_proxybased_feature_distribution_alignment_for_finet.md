---
title: "Proxy-FDA: Proxy-based Feature Distribution Alignment for Fine-tuning Vision Foundation Models without Forgetting"
date: "2026-12-29"
type: "Paper Review"
description: "Proxy-FDA preserves feature neighborhood structures during fine-tuning"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/proxyfda_proxybased_feature_distribution_alignment_for_finet.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/huang25ac/huang25ac.pdf"
---

![Proxy-FDA: Proxy-based Feature Distribution Alignment for Fine-tuning Vision Foundation Models without Forgetting](/images/news/proxyfda_proxybased_feature_distribution_alignment_for_finet.jpg)
*Figure from the paper “Proxy-FDA: Proxy-based Feature Distribution Alignment for Fine-tuning Vision Foundation Models without…” (p. 4)*

# Proxy-FDA: Structure-Aware Feature Alignment for Vision Model Fine-tuning

## TLDR
*   **What**: Proxy-FDA preserves feature neighborhood structures during fine-tuning.
*   **Who's at risk**: Vision foundation models adapted for downstream tasks.
*   **Key number**: Experiments show that Proxy-FDA significantly reduces concept forgetting during fine-tuning.

## The Gap in Point-Wise Feature Matching
Vision foundation models, such as CLIP and DINOv2, encode rich, real-world knowledge from massive pre-training. Adapting these models via fine-tuning is standard practice, but this specialization frequently causes concept forgetting—the model loses ability to recognize concepts on tasks other than the fine-tuned one. Existing robust fine-tuning methods attempt to mitigate this forgetting by constraining the fine-tuned model to remain close to the original model, often by matching features in the feature space. A primary assumption in these prior feature-space regularizations is that the L2 feature-space distance adequately captures the similarity of encoded concepts between the pre-trained and fine-tuned models. However, the paper argues that imposing constraints only on individual feature points is too strong and lacks awareness of the broader structure of the feature neighborhoods. Without explicitly informing the fine-tuning process about the local structure of these neighborhoods, the preserved concepts remain limited, leading to suboptimal reduction in forgetting.

## Proxy-FDA’s Local Structure Preservation
The central idea introduced by Proxy-FDA is to move beyond simple point-wise feature matching and explicitly preserve the structural knowledge embedded in local feature neighborhoods. This is achieved by first modeling the structural relations of the pre-trained features using a nearest neighbor graph. The core innovation, Proxy-FDA, enhances this standard Feature Distribution Alignment (FDA) by introducing dynamically generated, informative proxies. These proxies act as synthetic features, allowing the alignment process to be enriched beyond the confines of the limited downstream task data. By aligning the neighborhood structures—pulling neighbors together and pushing non-neighbors apart—Proxy-FDA transfers high-level knowledge, such as visual attributes like color, which is often richer than the mere class labels present in the downstream dataset. This structure-wise regularization allows the fine-tuned model to maintain generalizability while specializing.

## Proxy Generator and Loss Integration
The mechanism involves transferring the $k$-nearest neighbor indices ($R_i$) and cosine similarities ($\hat{w}_i$) from the pre-trained feature space ($\hat{\mathbf{X}}$) to the fine-tuned feature space ($\mathbf{X}$). The FDA loss, $L_{FDA}$, then penalizes local distribution overlap between positive neighbors ($\mathbf{X}^+_i$) and negative non-neighbors ($\mathbf{X}^-_i$), weighted by the transferred similarities. To address data deficiency, Proxy-FDA introduces a proxy generator that synthesizes instance-wise proxies, $\mathbf{P}^+_i$ and $\mathbf{P}^-_i$, from $\mathbf{X}^+_i$ and $\mathbf{X}^-_i$. The overall loss, $L$, combines the task loss $L_{task}$ and the Proxy-FDA loss, $L_{Proxy-FDA}$:
$$L = \frac{1}{B} \sum_{i=1}^{B} \left(L_{task} + \lambda L_{Proxy-FDA}\right)$$
The $L_{Proxy-FDA}$ incorporates the FDA loss using the generated proxies, alongside a variance loss, $L_{var}(\mathbf{P})$, which maximizes proxy diversity. This training is performed online during fine-tuning, as the proxy generator is lightweight, totaling only 23.6k parameters.

## Limitations
The paper shows the benefits of Proxy-FDA when fine-tuning for tasks beyond classification, like image captioning and VQA.

## What practitioners should do
*   When fine-tuning vision models, prioritize structure-aware regularization over simple L2 feature matching to combat concept forgetting.
*   If fine-tuning datasets are small, consider implementing a proxy-based regularization layer to synthetically enrich feature diversity.
*   The paper suggests that using a structure-aware distributional distance metric, such as OTDD, can serve as a quantitative proxy for measuring forgetting quality.
*   For few-shot settings, Proxy-FDA demonstrated superior performance and data efficiency compared to other fine-tuning baselines.

## Verdict
Read this paper if you are working on model robustness or continual learning for large vision foundation models. If your focus is on low-level training optimization without addressing catastrophic forgetting, you can likely skip it.

---

## Den's Take

The paper makes a solid argument for moving beyond point-wise feature matching by explicitly modeling local neighborhood structure during fine-tuning. However, I find the reliance on the initial nearest neighbor graph to be a significant, unaddressed vulnerability. If the pre-trained feature space itself contains biases or structural artifacts from its massive, diverse training corpus, Proxy-FDA risks simply embedding those structural flaws into the specialized model, rather than mitigating them. The proxy generator is presented as a solution for data deficiency, but its efficacy is entirely tethered to the quality of the initial neighborhood extraction. This feels like optimizing the symptom—forgetting—without vetting the underlying assumptions about the integrity of the pre-trained feature manifolds. This echoes my concern that security efforts must shift from hardening the model itself to rigorously vetting the entire operational chain, as prior work argued in prior work on adversarial attacks on AI systems.