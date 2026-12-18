---
title: "Scalable Non-Equivariant 3D Molecule Generation via Rotational Alignment"
date: "2026-12-19"
type: "Paper Review"
description: "Uses an autoencoder to align 3D molecule representations rotationally"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/scalable_nonequivariant_3d_molecule_generation_via_rotationa.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/ding25a/ding25a.pdf"
---

![Scalable Non-Equivariant 3D Molecule Generation via Rotational Alignment](/images/news/scalable_nonequivariant_3d_molecule_generation_via_rotationa.jpg)

# RADM: Scalable Non-Equivariant 3D Molecule Generation via Rotational Alignment

## TLDR
*   **What**: Uses an autoencoder to align 3D molecule representations rotationally.
*   **Who's at risk**: Users of computationally expensive equivariant diffusion models.
*   **Key number**: The paper text does not provide a specific molecule stability percentage for RADMDiT-B on QM9.

## The Necessity of Rotational Alignment
Generating 3D molecules presents challenges because the chemical properties of a molecule are invariant to its arbitrary translation or rotation in $\mathbb{R}^3$. Existing state-of-the-art models, such as EDM, address this by enforcing $\text{SO}(3)$-equivariance on the denoising network, often using EGNNs. While these equivariant models perform well, they introduce architectural complexity, less standardized implementations, and suffer from poor scalability and efficiency compared to their non-equivariant counterparts. A core question arises: is strict equivariance mandatory for effective generation? This paper argues it is not. The gap this work fills is the lack of high-quality, scalable non-equivariant models for this domain, which previously suffered due to the inherent rotational variance in 3D coordinates.

## Sample-Dependent $\text{SO}(3)$ Transformation
The central innovation is constructing aligned representations using a sample-dependent $\text{SO}(3)$ transformation, which allows a non-equivariant diffusion model to operate effectively. Unlike prior methods that required the model to be invariant, RADM learns a specific rotation for each molecule to orient it into a canonical, aligned latent space. This alignment is achieved unsupervisedly via an autoencoder framework. The process involves training a rotation network, $R_\theta$, which outputs a rotation matrix $R_\theta(x, h)$ for a given molecule $(x, h)$. This rotation is derived from an arbitrary matrix $M \in \mathbb{R}^{3\times 3}$ projected onto $\text{SO}(3)$ using Singular Value Decomposition (SVD):

*   $R = \text{SVD}^+(M) = U\text{diag}(\sigma_1, 1, \det(UV^\top))V^\top$

This representation is chosen because $\text{SVD}^+(M)$ is smooth where $\det(M) \neq 0$, making it suitable for gradient-based optimization. The resulting molecule, $(R_\theta x, h)$, is then passed into the autoencoder.

## Autoencoder Training for Representation Learning
The rotation network $R_\theta$ and the autoencoder components (encoder $E_\eta$ and decoder $D_\psi$) are trained jointly to minimize the reconstruction error, effectively learning the alignment. The objective is derived from the evidence lower bound (ELBO) structure, tailored for the aligned space. The training objective $L(\theta, \eta, \psi)$ is defined as minimizing the negative expectation of the log probability of the reconstruction:

$$L = -\mathbb{E}_{q_{\theta,\eta}(z_x, z_h|x,h)} [\log p_\psi(R_\theta x, h|z_x, z_h)]$$

In this setup, the encoder $E_\eta$ maps the rotated molecule $(R_\theta x, h)$ to latent representations $(z_x, z_h)$, and the decoder $D_\psi$ attempts to reconstruct $(R_\theta x, h)$ from these latents. The non-equivariance of the decoder $D_\psi$ is necessary to ensure the autoencoder is sensitive to the rotational transformations, enabling the rotation network to receive a useful supervision signal. The model achieves sample quality comparable to state-of-the-art equivariant models.

## Limitations
The paper focuses on molecule generation and does not explore threat models concerning adversarial attacks against the generated structures. Furthermore, the reliance on the autoencoder's unsupervised learning means that the learned alignment might fail if the underlying data distribution contains significant, unmodeled rotational biases not covered by the training set. The assumption that a single sample-dependent rotation is sufficient to normalize all input variations may break down with highly diverse molecular structures.

## What practitioners should do
*   If computational budget prevents using fully equivariant diffusion models, investigate RADM's autoencoder pre-training step to establish a canonical latent space.
*   When implementing non-equivariant diffusion models for 3D data, consider using a rotation parameterization based on SVD for gradient stability.
*   Test the performance ceiling of non-equivariant models against the high-performing equivariant baselines (e.g., EDM) on your specific chemical space.
*   If using a transformer architecture in the latent diffusion phase, adapt it by removing patch embedding and covariance prediction heads, as done for the DiT adaptation.

## Verdict
Read this paper if you are working on generative 3D molecular modeling and are constrained by the computational overhead of strictly equivariant neural network architectures. Skip it if your primary focus is on the theoretical guarantees provided by $\text{SO}(3)$-equivariant network design.

---

## Den's Take

The authors rightly point out the scalability issues inherent in strictly equivariant models for 3D generation, and the use of sample-dependent rotation via SVD is a pragmatic solution for efficiency. However, they understate the fragility introduced by relying on a single, learned canonical orientation. If the training set has even subtle biases regarding preferred molecular orientations—perhaps due to how initial structures were sampled or stored—the autoencoder's learned alignment will bake that bias into the latent space. The resulting "non-equivariant" model isn't truly rotationally agnostic; it's simply biased toward the most frequently observed canonical pose. This suggests that while RADM improves computational tractability, it merely trades theoretical equivariance for practical, but potentially brittle, data-driven normalization.