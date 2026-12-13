---
title: "PASS: Private Attributes Protection with Stochastic Data Substitution"
date: "2026-12-14"
type: "Paper Review"
description: "Replaces adversarial training with stochastic sample substitution"
tags: ["Adversarial Attacks", "Privacy"]
readingTime: 5
headerImage: "/images/news/pass_private_attributes_protection_with_stochastic_data_subs.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/chen25h/chen25h.pdf"
---

![PASS: Private Attributes Protection with Stochastic Data Substitution](/images/news/pass_private_attributes_protection_with_stochastic_data_subs.jpg)
*Figure from the paper “PASS: Private Attributes Protection with Stochastic Data Substitution” (p. 2)*

# PASS: Stochastic Substitution for Private Attribute Protection

## TLDR
*   **What**: Replaces adversarial training with stochastic sample substitution.
*   **Who's at risk**: ML services utilizing data obfuscation modules.
*   **Key number**: The paper demonstrates existing methods are vulnerable to a simple Probing Attack.

## The Failure of Adversarial Defenders
Modern ML services rely on collecting vast datasets, which often contain sensitive user information irrelevant to the task. To mitigate privacy leakage, many state-of-the-art methods employ obfuscation modules trained adversarially. These systems aim to prevent an adversarial classifier from correctly inferring private attributes from the obfuscated data. However, a common weakness exists across these adversarial training strategies. While the trained defender can resist the specific adversary it was jointly trained against, it remains susceptible to stronger or unseen attackers. The paper demonstrates that in the context of private attributes protection, a relatively simple and realistic attack, termed the Probing Attack, can effectively break these existing methods. The Probing Attack involves an adversary collecting tuples of (original sample, private attribute, useful attribute, obfuscated sample) and using this dataset to train a new, separate adversarial classifier. Empirical testing on the Motion Sense dataset showed that for private attributes, while the protector's classifier yielded a low Normalized Accuracy Gain (NAG), the attacker's classifier trained via Probing Attack showed a significantly higher NAG.

## Stochastic Data Substitution
The core idea of PASS is to pivot away from adversarial training altogether. Instead, PASS introduces a mechanism for stochastic data substitution. For every original input sample $x$, PASS does not transform $x$ into an obfuscated sample; rather, it strategically replaces $x$ with a different sample $x'$ drawn from a pre-selected substitution dataset $D_{\text{substitute}}$. The probability of this substitution, $P_{\theta}(X' = x'|X = x)$, is parameterized by a neural network. This network learns to decide which substitute sample $x'$ is most appropriate to replace $x$. The design goal is to ensure that the private attributes of the original sample $x$ cannot be accurately inferred from the substituted sample $x'$, while simultaneously maintaining the inferability of useful attributes and general features from $x'$. This stochastic replacement allows the system to balance privacy and utility by controlling the probability distribution over possible substitutes.

## Loss Function Derivation
Training the substitution probability $P_{\theta}(X'|X)$ requires a novel, fully differentiable loss function, $\hat{L}$, derived from the information-theoretic objective $L$. This objective seeks to minimize the mutual information $I(X'; S_i)$ (privacy loss), maximize $I(X'; U_j)$ (utility preservation), and maximize $I(X'; X)$ (general feature preservation). Since $L$ is difficult to estimate in mini-batches, $\hat{L}$ decomposes into three terms: $\hat{L} = \sum_i \hat{L}_{S_i} - \lambda \sum_j \hat{L}_{U_j} - \mu \hat{L}_{X}$. To enforce privacy, $\hat{L}_{S_i}$ is minimized, derived as $\hat{L}_{S_i} = -\mathbb{E}_{P_{\text{data}}(S_i)} [H(X'|S_i)]$. To preserve useful attributes, $\hat{L}_{U_j}$ is minimized, encouraging substitute useful attributes $U'_j$ to match original useful attributes $U_j$ via $\hat{L}_{U_j} = \log |U_j| \mathbb{E}_{P_{\text{data}}(X, U_j)} [-\log P(U'_j = U_j|X)]$. The substitution probability $P_{\theta}(X' = x'|X = x)$ itself is calculated based on the cosine similarity between embeddings $f(x)$ (from the original sample) and learnable embeddings $g(x')$ (from the substitute samples): $P_{\theta}(X' = x'|X = x) = \text{ecos}(f(x),g(x'))/\tau$.

## Limitations
The paper focuses on attribute protection within a data sharing pipeline, and the threat model assumes an attacker can obtain $(x, s, u, x')$ tuples through a Probing Attack. The theoretical soundness relies on assumptions about finite categorical distributions for attributes. The practical application of the derived loss function $\hat{L}$ is presented as theoretically valid for mini-batched training, but its performance against adaptive or computationally stronger adversaries not covered by the Probing Attack remains untested.

## What practitioners should do
*   If deploying data obfuscation, evaluate existing adversarial defense mechanisms against a Probing Attack setup.
*   Consider switching from adversarial training to a stochastic substitution mechanism like PASS to mitigate vulnerability to unseen attackers.
*   When designing a substitution strategy, ensure the loss function balances the privacy term $\hat{L}_{S_i}$ against the utility terms $\hat{L}_{U_j}$ and $\hat{L}_{X}$ using appropriate hyperparameters $\lambda$ and $\mu$.
*   If using a substitution model, utilize cosine similarity between embeddings for calculating the substitution probability $P_{\theta}(X' = x'|X = x)$.

## Verdict
Read for security researchers and ML engineers working on data privacy; this paper presents a concrete alternative to the common adversarial training paradigm in attribute obfuscation.

---

## Den's Take

The reliance on a specific, bounded threat model—the Probing Attack—is a major oversimplification in this work. While demonstrating the fragility of systems trained adversarially against *known* attacks is valuable, the paper does not adequately address the risk of a sophisticated adversary who doesn't need the full $(x, s, u, x')$ tuple set. If the substitution network $P_{\theta}(X'|X)$ is too deterministic in its choice of $x'$ based on $f(x)$, the substitution itself becomes a predictable feature that a strong attacker could exploit, regardless of whether they can execute a formal Probing Attack. Furthermore, the performance claim related to the NAG drop is marginal; a successful defense mechanism needs to show not just *a* reduction in inference accuracy, but a robust, quantifiable guarantee against a wide spectrum of adversaries, not just the one defined in the threat model.