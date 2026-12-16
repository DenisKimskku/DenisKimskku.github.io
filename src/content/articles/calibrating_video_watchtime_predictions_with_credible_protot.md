---
title: "Calibrating Video Watch-time Predictions with Credible Prototype Alignment"
date: "2026-12-17"
type: "Paper Review"
description: "Uses HVQ-VAE to derive discrete prototypes from continuous watch-ratio distributions"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/calibrating_video_watchtime_predictions_with_credible_protot.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/cui25c/cui25c.pdf"
---

![Calibrating Video Watch-time Predictions with Credible Prototype Alignment](/images/news/calibrating_video_watchtime_predictions_with_credible_protot.jpg)
*Figure from the paper “Calibrating Video Watch-time Predictions with Credible Prototype Alignment” (p. 5)*

# Calibrating Watch-time Predictions via Credible Prototype Alignment

## TLDR
* **What**: Uses HVQ-VAE to derive discrete prototypes from continuous watch-ratio distributions.
* **Who's at risk**: Video recommendation systems relying on watch-time as a core engagement metric.
* **Key number**: The experimental results consistently demonstrate the superiority of the approach.

## Multimodal Watch-ratio Distribution

Video engagement hinges on accurate watch-time prediction, a task central to platforms like TikTok and YouTube. Current Watch-time Prediction (WTP) methods, such as Weighted Logistic Regression (WLR) or Duration-Deconfounded Quantile-based (D2Q), typically rely on transforming or weighting continuous watch-time labels. These methods fail to adequately address two intertwined issues observed in real-world data. First, the watch-ratio (watch-time divided by video duration) within specific video duration buckets exhibits a pronounced multimodal distribution, a property that existing techniques overlook. Second, models trained using standard watch-time supervision suffer from instance representation confusion, making it difficult to distinguish between varying user behavior patterns. This confusion limits the predictive capacity of the deep recommendation model. Existing literature on prototype learning often relies on clustering hidden representations from pre-trained models, which introduces noise and errors. ProWTP targets this gap by generating calibrated references directly from the target label distribution, rather than relying on potentially flawed instance embeddings.

## Credible Prototypes Generation with HVQ-VAE

The core innovation of ProWTP is transforming the one-dimensional, multimodal continuous watch-ratio distribution into a high-dimensional discrete distribution, which serves as the set of credible prototypes $P$. Because the distributions are one-dimensional and multimodal, the authors first sample $L$ one-dimensional distributions $w$ from each multimodal distribution $D$ bucket. This sampling strategy transforms the original distributions into $D \times L$ one-dimensional near-Gaussian distributions suitable for neural training. The Hierarchical Vector Quantised Variational AutoEncoder (HVQ-VAE) then operates on these samples. It uses an Encoder $E(\cdot; \Theta_E)$ to map $w$ to a latent representation $E(w)$. This representation is then mapped to a discrete vector $z$ by first selecting a cluster $c$ based on minimum distance to cluster centers $\tilde{p}_i$, and then selecting the nearest prototype vector $p_{c,k}$ within that cluster, formalized as:
$$z = p_{c,k}, \quad \text{where } k = \arg \min_j ||p_{c,j} - E(w)||^2$$
The training incorporates the Straight-Through Estimator (STE) to allow gradient flow through the discrete quantization step, optimizing the loss function:
$$\mathcal{L}_{\text{HVQ-VAE}} = ||w - D(E(w) + \text{sg}[z - E(w)])||^2 + ||\text{sg}[E(w)] - z||^2 + \beta||E(w) - \text{sg}[z]||^2$$

## Semi-relaxed Unbalanced Optimal Transport (SUOT)

Once the credible prototypes $P$ are established, ProWTP addresses instance representation confusion by aligning the instance representation distribution $\alpha$ with the prototype distribution $\beta$ using Semi-relaxed Unbalanced Optimal Transport (SUOT). The instance representations $H = \{h_1, h_2, \ldots, h_{n_b}\}$ are derived from the L2 normalized output of the recommendation model $f(x)$. The cost matrix $C$ is constructed using the cosine distance: $C_{i,k} = 1 - h_i^T p_k$. Traditional Optimal Transport requires strict mass conservation, which is impractical in mini-batch settings where not every prototype corresponds to an instance. SUOT alleviates this by relaxing the marginal constraint on the prototype side, formulating the problem as:
$$T^* = \text{SUOT}_{\lambda}(\alpha, \beta) = \min_{T \ge 0, T_{l \times C_K} = \alpha} \langle T, C \rangle + \lambda ||T T^{l n_b} - \beta||_2^2$$
This formulation is then converted into a weighted Lasso regression problem. To enforce tight clustering around assigned prototypes, a calibration loss, $\mathcal{L}_{\text{assign}}$, is minimized, which encourages samples to cluster around their corresponding prototypes via a cross-entropy formulation:
$$\mathcal{L}_{\text{assign}} = -\frac{1}{n_b} \sum_{i=1}^{n_b} \sum_{k=1}^{C_K} t_{i,k} \log \frac{\exp (h_i^T p_k/\tau)}{\sum_{j=1}^{C_K} \exp (h_i^T p_j/\tau)}$$

## Limitations

The paper's focus is on calibration via label distribution alignment; thus, threat models involving direct data poisoning or model extraction are not covered. The reliance on the $\text{sg}[\cdot]$ operation in the HVQ-VAE assumes that the Straight-Through Estimator provides a sufficiently smooth gradient path, which may break down under adversarial perturbation. Furthermore, the practical sensitivity to the SUOT hyperparameter $\lambda$ suggests that the claimed "consistent superiority" might vanish quickly when deployed in a non-ideal, noisy production environment.

## What practitioners should do

* If your WTP system shows prediction variance across different model architectures, consider explicitly modeling the underlying label distribution's multimodal structure.
* Investigate using VQ-VAE structures to generate discrete prototypes directly from target label distributions, rather than clustering model embeddings.
* When integrating transport-based calibration, test the stability of the optimization path derived from the SUOT reformulation against variations in the penalty hyperparameter $\lambda$.
* Use the assignment loss ($\mathcal{L}_{\text{assign}}$) to explicitly encourage instance representations to tightly cluster around the derived credible prototypes.

## Verdict

Read this paper if you are working on advanced recommender systems where watch-time prediction accuracy is bottlenecked by instance representation confusion. Skip it if you are focused on simpler classification or regression tasks.

---

## Den's Take

This research successfully tackles the problem of multimodal label distributions in watch-time prediction, moving beyond the limitations of continuous supervision. However, the paper’s proposed solution relies heavily on the functional integrity of the Straight-Through Estimator within the HVQ-VAE. Given my history of noting how reliance on latent space smoothness can break down under adversarial stress, I predict that these "credible prototypes" will be highly susceptible to subtle, targeted perturbations designed to shift the underlying discrete cluster assignments.