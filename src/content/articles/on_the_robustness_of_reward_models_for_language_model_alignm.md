---
title: "On the Robustness of Reward Models for Language Model Alignment"
date: "2026-12-26"
type: "Paper Review"
description: "BSR regularizes reward sums to control RM hidden state norm dispersion"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/on_the_robustness_of_reward_models_for_language_model_alignm.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/hong25d/hong25d.pdf"
---

![On the Robustness of Reward Models for Language Model Alignment](/images/news/on_the_robustness_of_reward_models_for_language_model_alignm.jpg)
*Figure from the paper “On the Robustness of Reward Models for Language Model Alignment” (p. 6)*

# Controlling Hidden State Dispersion in Reward Models via Batch Sum-to-Zero Regularization

## TLDR
*   **What**: BSR regularizes reward sums to control RM hidden state norm dispersion.
*   **Who's at risk**: LLM alignment pipelines relying on Bradley-Terry reward models.
*   **Key number**: LBT-BSR surpasses state-of-the-art RMs in the 8B scale by adding more than 5% in complex preference prediction tasks.

## The Hidden State Norm Dispersion
Reward models (RMs) are the core mechanism in Reinforcement Learning with Human Feedback (RLHF), mapping text to a scalar score using the Bradley-Terry (BT) model. The standard training objective, $L_{BT}$, aims to maximize the margin between chosen and rejected responses. However, RMs trained with this objective exhibit over-optimization, meaning they overfit the training data and degrade when faced with unseen input distributions. This paper identifies the specific cause: excessive dispersion in the hidden state norms of the RM. When we decompose the score $r_\theta(x, y)$ as a dot product involving the projection head $W_p$ and the hidden state $h(x, y)$, the BT loss encourages the magnitude of the hidden state difference, $||h(x, y_w) - h(x, y_l)||$, to grow unchecked, especially as the projection head norm $||W_p||$ remains near its initialization value. This growth in norm variance acts similarly to over-confidence in standard classifiers, causing the RM to become brittle outside its training set.

## Batch-wise Sum-to-Zero Regularization (BSR)
The paper introduces Batch-wise Sum-to-Zero regularization ($\text{BSR}$) as the mechanism to directly counteract this norm dispersion. The core idea is to constrain the rewards within any given batch $B$ by enforcing that the sum of rewards for all pairs in that batch equals zero. This is formalized by adding the regularization term $L_{BSR}$ to the standard BT loss:
$$L_{BT-BSR} = L_{BT} + \lambda \cdot L_{BSR}$$
where
$$L_{BSR} = \left(\frac{1}{2|B|} \sum_{i=1}^{|B|} \sum_{j \in \{w,l\}} r(x_i, y_{i,j})\right)^2$$
This penalty directly targets the inflation of reward magnitudes. By penalizing abnormal reward outliers, $\text{BSR}$ prevents the hidden state norms from spreading excessively. The authors demonstrate this effect by comparing the norm dispersion in Figure 3, showing that the RM trained with $\text{LBT-BSR}$ maintains a consistent range of norms across different generalization scenarios compared to the standard $\text{RMBT}$.

## Generalization Scenarios and RLHF Propagation
To rigorously test robustness, the authors categorize generalization scenarios based on whether the prompt set ($X$) or the response model set ($M$) shifts between training and validation. These are In-domain ($\text{DID}$), Prompt-disjoint ($\text{D}\sim\text{Prompt}$), Response-disjoint ($\text{D}\sim\text{Response}$), and Mutual-disjoint ($\text{D}\sim\text{Mutual}$). The paper shows that standard $\text{RMBT}$ methods suffer significant degradation across the unseen generalization scenarios. Beyond RM training, the paper examines the propagation of this robustness into RLHF. When $\text{RMBT-BSR}$ is used in Reinforcement Learning from Offline Optimization ($\text{RLOO}$), the resulting policy exhibits better alignment with the gold preference model $r^*$. Specifically, $\text{RMBT-BSR}$ yields a \$40\%$ decrease in generation length while simultaneously achieving a $7\%$ increase in win rate on $\text{AlpacaEval 2.0}$.

## Limitations
The study primarily focuses on the impact of norm dispersion in the context of synthetic preference data, using ArmoRM as the gold standard. The threat models explored are centered on generalization failure ($\text{D}\sim\text{Prompt}$, etc.) rather than adversarial prompt injection. Production environments may involve dynamic, non-stationary distributions that could challenge the assumptions underlying the $\text{BSR}$ penalty structure.

## What practitioners should do
*   When training RMs, prioritize regularization techniques like $\text{BSR}$ to constrain hidden state norm variance, especially when using BT loss.
*   Assess RM performance not just on in-domain data, but specifically on $\text{D}\sim\text{Prompt}$ and $\text{D}\sim\text{Mutual}$ scenarios to gauge true generalization capability.
*   If using RMs for RLHF, select models trained with robustness measures, as stability in the RM directly translates to better policy alignment (e.g., $7\%$ gain in win rate).
*   Be mindful that techniques like $\text{LBT-DR}$ might artificially boost margin but could exacerbate norm dispersion, leading to poorer overall performance.

## Verdict
Read this paper if you are building or fine-tuning alignment models with RLHF; otherwise, skip it.

---

## Den's Take

The focus on controlling hidden state norm dispersion via $\text{BSR}$ addresses a tangible failure mode in RLHF pipelines. However, the paper frames the problem almost entirely as a generalization failure stemming from the BT loss structure. This misses a more immediate, practical risk: the susceptibility of the RM itself to targeted data poisoning during the preference collection phase. If an adversary can subtly inject pairs designed to push the hidden state norms in a specific, biased direction—even if the overall batch sum remains near zero—the resulting policy may become highly specialized to exploit that subtle norm shift. The paper does not adequately explore how $\text{BSR}$ handles intentional, targeted norm inflation versus natural variance. prior work argued that security efforts must shift from hardening the LLM to rigorously vetting the entire operational chain, especially external tool integrations [AI Security Digest — December 25, 2026: Backdoors & Adversarial Attacks]. This RM stability work needs to be viewed as one layer in that broader chain defense, not the final solution.