---
title: "NegMerge: Sign-Consensual Weight Merging for Machine Unlearning"
date: "2026-12-31"
type: "Paper Review"
description: "Aggregating task vectors based on sign consistency across candidate models"
tags: ["Privacy", "Machine Unlearning"]
readingTime: 5
headerImage: "/images/news/negmerge_signconsensual_weight_merging_for_machine_unlearnin.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/kim25f/kim25f.pdf"
---

![NegMerge: Sign-Consensual Weight Merging for Machine Unlearning](/images/news/negmerge_signconsensual_weight_merging_for_machine_unlearnin.jpg)
*Figure from the paper “NegMerge: Sign-Consensual Weight Merging for Machine Unlearning” (p. 4)*

# Sign-Consensual Weight Merging for Machine Unlearning

## TLDR
*   **What**: Aggregating task vectors based on sign consistency across candidate models.
*   **Who's at risk**: Systems relying on selective knowledge removal (e.g., privacy compliance).
*   **Key number**: Our approach achieves new state-of-the-art performance while utilizing computational resources that are comparable to or fewer than those of existing methods.

## The Hyperparameter Sensitivity of Forgetting by Negation
The ability to selectively excise learned knowledge from a model, known as machine unlearning, is vital for privacy regulations like the Right to be Forgotten. A common technique, Task Arithmetic, achieves this by calculating a "task vector" ($\tau_t = \theta_{ft} - \theta_{pre}$), which represents the knowledge associated with the data to be forgotten. This vector is then subtracted from the original model weights ($\theta_{new} = \theta_{pre} \pm \lambda \tau$). The fundamental issue with existing applications of this method is that its efficacy is acutely dependent on hyperparameter selection. As demonstrated in Figure 1 (b), the accuracy on the forget set can fluctuate by as much as 15 percentage points based on training configurations. Furthermore, selecting only a single model, as in existing methods, does not guarantee optimal performance. This reliance on a single, hyperparameter-tuned model is the specific bottleneck NegMerge addresses.

## Sign Consensus as a Forget Set Proxy
NegMerge introduces a novel mechanism to move beyond single-model selection. The core insight is the conjecture that elements in the weight space that consistently exhibit the same sign across multiple task vectors—derived from models trained under diverse hyperparameter settings—are attributable to the knowledge of the forget set. Conversely, components whose signs vary across these different training runs are hypothesized to represent noise or artifacts of the specific training configuration, rather than the targeted forget set knowledge. This allows the method to synthesize a robust representation of the target knowledge. While other merging techniques like Uniform Merge average all vectors or TIES-Merging uses voting, NegMerge specifically isolates features based on sign unanimity, effectively filtering out parameters whose influence is configuration-dependent.

## The $\tau_{merged}$ Formulation and Computational Savings
The mechanism executes in three steps. First, a pool of $n$ diverse task vectors ($\tau_k$) is computed by fine-tuning the model under various configurations. Second, the method constructs the improved task vector ($\tau_{merged}$) using the formula:
$$\tau_{merged} = \frac{1}{n} \sum_{k=1}^{n} (\tau_k \odot \mathbf{1}_{\text{sign-consistent}})$$
where $\mathbf{1}_{\text{sign-consistent}}$ is a filter that is 1 only where the signs of the corresponding components across all $\tau_k$ are identical, and 0 otherwise. This operation ensures that only components with sign consensus contribute to the final vector. The subsequent unlearning step applies this refined vector negation to the original model. Computationally, this is efficient: while the merge time is slower than simpler approaches like MagMax, the runtime memory is superior because the zeroing out of elements during merging results in sparsity, with only 5–10% of total weight elements remaining active.

## Limitations
The paper primarily focuses on the mechanics of vector merging for unlearning and does not detail the robustness of the sign-consensus conjecture against adversarial training setups. Furthermore, the assumption that sign consistency directly correlates with forget set attribution may break down if the forget set is extremely small or if the model's representation of the target knowledge is intrinsically ambiguous across different fine-tuning regimes.

## What practitioners should do
*   When applying negation-based unlearning, do not rely on tuning a single model; leverage model pooling to improve vector quality.
*   If utilizing Task Arithmetic, prioritize methods that filter training variance, such as sign-based consensus, over simple averaging.
*   Be aware that while NegMerge reduces inference cost to $O(m)$, the initial merge time involves checking element-wise sign consistency across $n$ models.

## Verdict
Read this if you are working on practical machine unlearning implementations; otherwise, skip if your focus is purely on model architecture design.

---

## Den's Take

The paper frames NegMerge as a solution to the hyperparameter sensitivity of Task Arithmetic, which is a fair assessment of the instability found in single-vector subtraction. However, the conclusion that sign consistency equates reliably to "forget set attribution" feels like a leap of faith, not a proven guarantee. The approach seems to filter out training noise, but it conflates noise with the *specific* knowledge of the forgotten data. If the knowledge of the forget set is inherently distributed across multiple, non-uniformly signed weight subspaces—which is common in complex representations—then NegMerge might simply be discarding the very signals it seeks to isolate. This method appears to trade the uncertainty of a single best-fit vector for the risk of systemic, consensus-based information loss. This is a significant difference from the goal of targeted deletion.