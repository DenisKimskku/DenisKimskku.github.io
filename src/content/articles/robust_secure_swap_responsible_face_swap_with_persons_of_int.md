---
title: "Robust Secure Swap: Responsible Face Swap With Persons of Interest Redaction and Provenance Traceability"
date: "2026-12-18"
type: "Paper Review"
description: "Redacts Persons of Interest (POI) faces and embeds invisible watermarks"
tags: ["Watermarking"]
readingTime: 5
headerImage: "/images/news/robust_secure_swap_responsible_face_swap_with_persons_of_int.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/dai25f/dai25f.pdf"
---

![Robust Secure Swap: Responsible Face Swap With Persons of Interest Redaction and Provenance Traceability](/images/news/robust_secure_swap_responsible_face_swap_with_persons_of_int.jpg)
*Figure from the paper “Robust Secure Swap: Responsible Face Swap With Persons of Interest Redaction and Provenance Traceability” (p. 3)*

# Secure Swap: Identity Protection and Provenance Tracing in Face Swap Models

## TLDR
*   **What**: Redacts Persons of Interest (POI) faces and embeds invisible watermarks.
*   **Who's at risk**: Face swap model deployments used for identity manipulation.
*   **Key number**: Achieves 100% success rate in protecting POI.

## The Identity Checkpoint
Generative face swap technology allows users to replace target identities with source identities. While this capability has applications, it poses risks: unauthorized manipulation of Persons of Interest (POI) can cause social unrest, and ordinary individuals (nonPOI) face fraud risks with limited defense. Existing countermeasures often rely on post-hoc forensic detection after misuse occurs. Proactive defense is needed during model development. This paper attacks the gap where current proactive measures are either image-level (requiring costly preprocessing) or only address watermarking for post-forgery detection. Secure Swap introduces an identity checkpoint directly into the model architecture to prevent identity misuse at the point of generation.

## ID Passport Layer
The core innovation is the insertion of the ID Passport layer into the GAN-based face swap model, transforming the original model $G$ into the secure version $GSS$. This layer is designed to handle two distinct outcomes based on the input: rejection for POI or watermarking for nonPOI. For POI outputs, the layer redacts the face. For nonPOI outputs, the layer generates a swapped image with an embedded invisible watermark.

## Face Swap Loss ($L_{FS}$)
To ensure the security mechanisms do not destroy the core functionality, the training of $GSS$ is guided by several loss terms. The face swap loss, $L_{FS}$, is composed of three parts: $L_{id}$, $L_{rec}$, and $L_{cyc}$. $L_{id}$ uses ArcFace to ensure the identity similarity between the source image $x_s$ and the swapped image $y_{s,t}$ remains high:
$$L_{id} = 1 - \cos(\text{Eid}(x_s), \text{Eid}(y_{s,t}))$$
When the source and target images belong to the same identity, $L_{rec}$ enforces perceptual similarity using L1 distance:
$$L_{rec} = \begin{cases} \|x_t - y_{s,t}\|_1 & \text{if } \text{ID}(x_t) = \text{ID}(x_s) \\ 0 & \text{otherwise} \end{cases}$$
Furthermore, cycle consistency loss $L_{cyc}$ is applied to \$20\%$ of nonPOI pairs: $L_{cyc} = \|x_t - G(x_t, y_{s,t})\|_1$. The total loss is then regulated by hyperparameters $\lambda_1$ through $\lambda_4$: $L = \lambda_1 L_{FS} + \lambda_2 L_{kd} + \lambda_3 L_{POI} + \lambda_4 L_{WM}$.

## Limitations
The current evaluation primarily focuses on GAN-based face swap models and does not detail robustness against specific model-level attacks beyond general demonstration. The effectiveness relies on the developer correctly programming a unique, fixed watermark $w$ into the model instance after the detachable encoder is removed. This assumes the deployment environment does not allow tampering with the ID Passport layer's fixed kernel weights.

## What practitioners should do
*   If deploying face swap models, integrate a mechanism analogous to the ID Passport layer to differentiate between POI and nonPOI inputs.
*   When using generative models for public-facing applications, ensure a mechanism is in place to embed a unique, traceable watermark into nonPOI outputs.
*   Monitor fidelity metrics like identity distance differences between the original and modified model to confirm functionality preservation.

## Verdict
Read this paper if you are working on generative model governance, watermarking, or defensive AI against identity manipulation. Skip it if your focus is purely on face swap fidelity without security considerations.

## Den's Take

The paper presents a necessary architectural intervention—the ID Passport layer—to shift identity protection from reactive forensics to proactive generation control. However, the reliance on a "unique, fixed watermark $w$ into the model instance after the detachable encoder is removed" introduces a severe, unaddressed deployment assumption. This effectively trades one vulnerability (identity misuse) for a critical single point of failure: the integrity of the deployed model weights themselves. If the system assumes the deployment environment is tamper-proof to protect the fixed kernel weights, it’s not a robust security solution; it’s an operational constraint. We need to see how this architecture defends against runtime modification of the ID Passport layer, not just static input manipulation. This moves the problem from "what the model generates" to "what is running the model."