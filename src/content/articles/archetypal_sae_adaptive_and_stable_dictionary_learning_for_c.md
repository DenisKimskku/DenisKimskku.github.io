---
title: "Archetypal SAE: Adaptive and Stable Dictionary Learning for Concept Extraction in Large Vision Models"
date: "2026-12-21"
type: "Paper Review"
description: "Constrains dictionary atoms to the data's convex hull for stability"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/archetypal_sae_adaptive_and_stable_dictionary_learning_for_c.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/fel25a/fel25a.pdf"
---

![Archetypal SAE: Adaptive and Stable Dictionary Learning for Concept Extraction in Large Vision Models](/images/news/archetypal_sae_adaptive_and_stable_dictionary_learning_for_c.jpg)
*Figure from the paper “Archetypal SAE: Adaptive and Stable Dictionary Learning for Concept Extraction in Large Vision Models” (p. 4)*

# Archetypal SAE: Convex Hull Anchoring for Stable Concept Extraction in Vision Models

## TLDR
*   **What**: Constrains dictionary atoms to the data's convex hull for stability.
*   **Who's at risk**: Large vision models relying on Sparse Autoencoders (SAEs) for interpretability.
*   **Key number**: Archetypal-SAEs maintain stability while matching reconstruction fidelity of state-of-the-art SAEs.

## The Instability of SAEs
Sparse Autoencoders (SAEs) have become a powerful framework for decomposing large vision model representations into abstract concepts. These methods frame concept extraction as a dictionary learning problem, aiming to reconstruct activations as sparse linear combinations of learned dictionary atoms. While SAEs scale well to large datasets, a critical weakness emerges during training: instability. Training two identical SAEs on the same data can yield drastically different concept dictionaries. This inconsistency undermines the reliability of SAEs as a consistent interpretability protocol.

## Archetypal Anchoring to Overcome Instability
The central idea introduced here is to geometrically anchor the dictionary atoms to the training data manifold. Drawing from Archetypal Analysis, the Archetypal SAE (A-SAE) constrains each dictionary atom to reside within the convex hull of the data representations, denoted $\text{conv}(A)$. In standard SAEs, the dictionary $D$ is unconstrained, allowing atoms to point in arbitrary directions, which enables high expressivity but introduces the instability problem. By forcing $D \in \text{conv}(A)$, A-SAE ensures that every dictionary atom is a convex combination of the actual data points. This geometric restriction prevents the emergence of pathological or out-of-sample directions, thereby achieving substantial stability gains across training runs while maintaining the representational power of the data.

## RA-SAEs and Scalability via Centroid Subsets
To address the practical limitation that optimizing the full matrix $W$ (which maps data to concepts) is infeasible when the number of tokens $n$ is very large, the paper proposes a relaxed variant, RA-SAE. This relaxation involves restricting the dictionary formation to a reduced subset of points $C$, where $n' \ll n$. These points $C$ are chosen as centroids of $A$ using K-Means. The mechanism then involves fixing $C$ and training only the weight matrix $W$, while ensuring $W \in \Omega_{k,n}$ by applying a ReLU activation and normalizing each row of $W$ at each step. The paper shows that RA-SAEs can match the reconstruction abilities of standard SAEs while retaining the stability benefits of the archetypal constraint.

## Limitations
The assumption that K-Means reliably distills the necessary extreme points $C$ from the full dataset $A$ might break down in highly complex or non-stationary production environments. Furthermore, the paper does not detail the overhead of enforcing the row-stochastic constraint during large-scale backpropagation.

## What practitioners should do
*   When using SAEs for vision model interpretation, treat dictionary outputs with caution due to inherent training instability.
*   If stability is paramount, investigate A-SAE variants to geometrically anchor your learned concepts to the observed data.
*   For massive datasets where full convex hull optimization is impossible, explore using K-Means derived centroids to form the archetypal subset $C$.
*   When comparing interpretability methods, evaluate stability (e.g., cosine similarity across runs) alongside reconstruction fidelity.

## Verdict
Read this paper if you are working on concept extraction or interpretability for large vision models and need to move beyond the instability inherent in current Sparse Autoencoder implementations. Skip it if your primary concern is simply achieving the highest possible reconstruction fidelity regardless of concept consistency.

## Den's Take

The paper makes a solid technical argument for using convex hull constraints to stabilize SAEs, which is a necessary step given the observed variance in concept dictionaries. However, the focus on random seed variation as the primary threat model feels too narrow. The real danger for deployed systems is not just that the dictionary changes slightly between runs, but that the learned concepts, even if stable in the convex hull, might become subtly brittle when exposed to adversarial inputs that push activations *outside* the training manifold. The constraints described only anchor the dictionary atoms *to* the data; they don't inherently prevent the model from misinterpreting novel, out-of-distribution signals as belonging to a known, yet misleading, atomic concept. I predict that while A-SAE improves reproducibility, it does little to mitigate semantic misalignment against targeted, small-magnitude perturbations.