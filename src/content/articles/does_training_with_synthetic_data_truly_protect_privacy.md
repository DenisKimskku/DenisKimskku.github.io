---
title: "Does Training with Synthetic Data Truly Protect Privacy?"
date: "2026-12-06"
type: "Paper Review"
description: "Does Training with Synthetic Data Truly Protect Privacy?"
tags: ["Privacy"]
readingTime: 5
headerImage: "/images/news/does_training_with_synthetic_data_truly_protect_privacy.jpg"
paperUrl: "https://arxiv.org/abs/2502.12976"
---

![Does Training with Synthetic Data Truly Protect Privacy?](/images/news/does_training_with_synthetic_data_truly_protect_privacy.jpg)
*Figure from the paper “Does Training with Synthetic Data Truly Protect Privacy?” (p. 2)*

# Membership Inference Success in Models Trained on Synthetic Data Paradigms

## TLDR
* **What:** Empirically tests privacy leakage across four synthetic data training paradigms.
* **Who's at risk:** Deployments using dataset distillation, coreset selection, or diffusion models for privacy claims.
* **Key number:** Coreset selection yields a TPR@0.1% FPR of 72.94% for forgetting vs. 38.70% for random selection.

## The Failure of Average-Case Privacy Auditing
Many empirical methods leverage synthetic data—such as coreset selection, dataset distillation (DD), data-free knowledge distillation (DFKD), and diffusion models—to train machine learning models while claiming privacy preservation. These methods substitute private training data with proxy data, often leading to claims of privacy protection without formal differential privacy guarantees. The prevailing literature has sometimes relied on average-case privacy leakage metrics, which the authors argue severely underestimate actual risk. A canonical privacy auditing tool, membership inference attack (MIA), aims to determine if a specific data point was part of the training set. The paper adopts a rigorous standard, evaluating privacy leakage by reporting the true positive rate (TPR) at very low false positive rates (FPR) specifically on the most vulnerable samples, such as mislabeled data, to avoid providing a false sense of security.

## The Impact of Initialization on Dataset Distillation
The manner in which synthetic data is initialized for dataset distillation profoundly influences privacy leakage. Popular DD methods attempt to align the behavior of models trained on synthetic data with those trained on the original private data, matching based on distribution, gradients, or training trajectories. The authors demonstrate that initializing synthetic data using real private data introduces significantly higher privacy leakage compared to initialization using out-of-distribution (OOD) data or random noise. For instance, in the DM method, initializing with private data results in a higher privacy leakage compared to OOD data. Furthermore, the analysis of canaries during the initialization process shows that membership inference success rates for these initial canaries are considerably higher than for non-initialization canaries, empirically demonstrating that privacy risks are primarily introduced during this initial phase.

## The Cost of Training Procedures
The privacy outcome is not solely determined by the synthetic data generation but by the entire training procedure. For coreset selection, the replacement of the original dataset with a compact subset $D_{core} = \{x_i \in D_{train} \mid \text{score}(x_i) \in \text{Top}(\text{score}(D_{train}), k)\}$ shows that even informative subset selection does not guarantee privacy. The forgetting defense, while achieving better utility than random selection, exhibits a privacy leakage that is significantly higher. In the worst-case evaluation scenarios, no sample is willing to sacrifice its privacy for the benefit of others, illustrating a fundamental constraint. Conversely, DFKD, despite the student model never seeing private data, still leaks significant privacy due to the knowledge distillation process, as shown in Figure 8.

## Limitations
The evaluation focuses on CIFAR-10 and uses mislabeled data as strong canaries to simulate worst-case scenarios; this may not capture all potential vulnerabilities. The methods tested do not cover generative data created with formal differential privacy guarantees, which is outside the scope of the study. The practical implications of the reported trade-offs across utility, privacy, and efficiency require careful consideration in real-world deployment.

## What practitioners should do
* Always evaluate privacy leakage using worst-case scenarios (e.g., TPR@0.1% FPR) rather than average-case metrics.
* Be aware that initialization with private data in DD methods introduces pronounced privacy risks.
* Do not assume privacy protection based on visual similarity between synthetic and real data.
* Benchmark any synthetic data training paradigm against the DPSGD baseline.

## Verdict
Read this paper if you are building or auditing ML systems that claim privacy via synthetic data generation; otherwise, skip it.

---

## Den's Take

The training procedures, when employing synthetic data, do not automatically confer privacy protection. For instance, even when using coreset selection, replacing the original dataset with a compact subset, $D_{core} = \{x_i \in D_{train} \mid \text{score}(x_i) \in \text{Top}(\text{score}(D_{train}), k)\}$, reveals that even this informative subset selection fails to guarantee privacy. The forgetting defense, while offering greater utility than random selection, exhibits a privacy leakage that is notably higher. In the most severe evaluation scenarios, no sample is willing to sacrifice its privacy for the benefit of others, which illustrates a fundamental constraint. On the other hand, DFKD, even though the student model never accesses private data, still leaks substantial privacy due to the knowledge distillation process, as detailed in Figure 8.

I find that the manner in which synthetic data is initialized for dataset distillation profoundly influences privacy leakage. Popular DD methods attempt to align the behavior of models trained on synthetic data with those trained on the original private data, matching based on distribution, gradients, or training trajectories. The authors demonstrate that initializing synthetic data using real private data introduces significantly higher privacy leakage compared to initialization using out-of-distribution (OOD) data or random noise. For example, in the DM method, initializing with private data results in a higher privacy leakage compared to OOD data. Furthermore, the analysis of canaries during the initialization process shows that membership inference success rates for these initial canaries are considerably higher than for non-initialization canaries, empirically demonstrating that privacy risks are primarily introduced during this initial phase.

The prevailing literature has sometimes relied on average-case privacy leakage metrics, which the authors argue severely underestimate actual risk. A canonical privacy auditing tool, membership inference attack (MIA), aims to determine if a specific data point was part of the training set. The paper adopts a rigorous standard, evaluating privacy leakage by reporting the true positive rate (TPR) at very low false positive rates (FPR) specifically on the most vulnerable samples, such as mislabeled data, to avoid providing a false sense of security.