---
title: "Energy-Based Preference Model Offers Better Offline Alignment than the Bradley-Terry Preference Model"
date: "2026-12-26"
type: "Paper Review"
description: "Replaces Bradley-Terry Model with Energy-Based Model for alignment"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/energybased_preference_model_offers_better_offline_alignment.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/hong25i/hong25i.pdf"
---

![Energy-Based Preference Model Offers Better Offline Alignment than the Bradley-Terry Preference Model](/images/news/energybased_preference_model_offers_better_offline_alignment.jpg)
*Figure from the paper “Energy-Based Preference Model Offers Better Offline Alignment than the Bradley-Terry Preference Model” (p. 2)*

# Energy-Based Preference Model for Guaranteed Offline Alignment

## TLDR
* **What**: Replaces Bradley-Terry Model with Energy-Based Model for alignment.
* **Who's at risk**: LLMs aligned offline using DPO-like methods.
* **Key number**: EPA (1:3:2) achieved 21.31% Alpaca Eval 2.0 score.

## The Limitations of Pairwise Preference Models
Current alignment methods, particularly those derived from DPO, rely on the Bradley-Terry Model (BTM) to convert the RLHF loss into an offline supervised task. This conversion assumes a "slope-1 linearity" between the reward function and the policy's log ratio reward. The fundamental issue here is that the BTM does not always guarantee a unique Maximum Likelihood Estimator (MLE) when the candidate space of responses ($y|x$) is infinite. Since real-world LLMs have infinite possible outputs, the minimizer of the RLHF loss might not be attainable because it could be one among many possible minimizers of the DPO loss. This theoretical fragility means that the practical approximation of the loss can introduce unaccounted-for errors, potentially causing the alignment process to fail to reach the true optimal reward structure.

## The Infinite Preference Model (IPM)
The paper introduces the Infinite Preference Model (IPM) as a direct theoretical replacement for BTM. The core insight is that an EBM can inherently account for the infinite nature of the response space, unlike BTM which typically models a one-to-finite-number preference. The IPM posits that the probability of a candidate $y$ being preferred over all others is given by:
$$p(y|x) = \frac{\exp[r_{\text{true}}(x, y)]}{\sum_{y'} \exp[r_{\text{true}}(x, y')]}$$
When this IPM is parameterized using the log ratio reward, $r_\theta$, the paper proves that the unique existence of the IPM’s MLE is guaranteed, and this MLE is equivalent to the minimizer of the RLHF loss, provided the slope-1 linearity holds. This theoretical guarantee is what distinguishes IPM from BTM.

## Energy Preference Alignment (EPA)
Since directly computing the MLE for the IPM is intractable due to the infinite normalization term, the authors propose Energy Preference Alignment (EPA) to approximate this MLE using offline data. Following a framework by Schröder et al. (2023), EPA utilizes a contrastive loss. In the classical pair-wise data setting, the loss for a mini-batch is:
$$L_{\text{EPA}} = \frac{1}{B} \sum_{i=1}^B \left( -\log \frac{\exp[r_\theta(x_i, y_i^w)]}{\exp[r_\theta(x_i, y_i^w)] + \exp[r_\theta(x_i, y_i^l)]} + \exp[r_\theta(x_i, y_i^l)] \right)$$
EPA augments the standard DPO loss (which is EPA without the weak contrast) by introducing weak negatives, $I_{wk}$, which are mismatched responses from other prompts. This weak contrast acts as a regularization term, preventing the policy from moving toward directions that undesirably increase the likelihood of these weak negatives. Empirically, EPA consistently outperforms DPO; for instance, EPA (1:3:2) achieved a 21.31% Alpaca Eval 2.0 score, compared to DPO's 17.43% on the same benchmark.

## Limitations
The theoretical guarantee of IPM relies on mild assumptions (Assumptions B.1 and B.2) regarding the applicability of the EBM. Furthermore, EPA relies on approximating the MLE using a contrastive loss, meaning that the achieved alignment is an approximation, not the guaranteed theoretical optimum. The paper primarily evaluates against pair-wise and generalized settings but does not extensively explore how EPA performs when the negative sampling source $Z$ deviates significantly from the sufficient condition described in Theorem 3.3.

## What practitioners should do
* If you are using DPO for offline alignment, consider migrating to an EPA-like framework to gain theoretical guarantees on achieving the RLHF minimizer.
* When implementing EPA, utilize the generalized definition that incorporates multiple strong and weak negatives, as this structure provides superior empirical performance.
* Do not treat EPA as a simple drop-in replacement for DPO; carefully tune the hyperparameter $|I_{wk}| = N - \text{weak}/2$ to balance approximation error versus regularization.
* When benchmarking, evaluate alignment using metrics like Alpaca Eval 2.0, as the intrinsic metrics show EPA achieves a closer approximation to the slope-1 linearity than DPO.

## Verdict
Read this for researchers or ML engineers building scalable, theoretically grounded alignment pipelines; skim if you are only interested in empirical prompt engineering.

## Den's Take

The paper makes a compelling argument for replacing the Bradley-Terry Model with an Energy-Based Model to address the theoretical fragility of DPO-like methods when response space is infinite. However, the reliance on EPA's contrastive loss to approximate the true IPM MLE is a significant practical weakness. Proving the existence of the MLE is one thing; achieving a representative approximation using weak negatives is another. The authors focus heavily on the theoretical guarantee, but the empirical performance hinges on the quality of that weak negative sampling $Z$. If $Z$ is poorly constructed, the regularization simply biases the policy toward a local minimum that may not even be close to the true RLHF minimizer, regardless of the theoretical framework employed. prior work argued that security efforts must prioritize hardening downstream application environments over solely relying on training data defenses. The same principle applies here: the theoretical elegance of IPM is undermined if the operational approximation (EPA) is brittle.