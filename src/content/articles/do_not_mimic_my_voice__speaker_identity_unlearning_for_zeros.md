---
title: "Do Not Mimic My Voice : Speaker Identity Unlearning for Zero-Shot Text-to-Speech"
date: "2026-12-31"
type: "Paper Review"
description: "Proposes Teacher-Guided Unlearning (TGU) to remove specific voice knowledge"
tags: ["Privacy", "Machine Unlearning"]
readingTime: 5
headerImage: "/images/news/do_not_mimic_my_voice__speaker_identity_unlearning_for_zeros.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/kim25l/kim25l.pdf"
---

![Do Not Mimic My Voice : Speaker Identity Unlearning for Zero-Shot Text-to-Speech](/images/news/do_not_mimic_my_voice__speaker_identity_unlearning_for_zeros.jpg)
*Figure from the paper “Do Not Mimic My Voice : Speaker Identity Unlearning for Zero-Shot Text-to-Speech” (p. 2)*

# Speaker Identity Unlearning for Zero-Shot Text-to-Speech via Teacher Guidance

## TLDR
*   **What**: Proposes Teacher-Guided Unlearning (TGU) to remove specific voice knowledge.
*   **Who's at risk**: Service providers deploying ZS-TTS systems handling PII.
*   **Key number**: TGU achieves the highest spk-ZRF out of the evaluated baselines on the forget set.

## The Unlearning Gap in ZS-TTS
Zero-Shot Text-to-Speech (ZS-TTS) models, exemplified by VoiceBox, have reached a point where they can synthesize high-fidelity speech for any speaker using minimal audio cues. This capability raises direct privacy concerns because a person's voice is a biometric identifier. Current mitigation strategies often fail because simply anonymizing speaker representations is insufficient; advanced attacks can still recover identifiable traits. The core issue is that ZS-TTS models learn speaker identity implicitly through their in-context learning mechanism, making it difficult to selectively erase that knowledge. Prior work in other domains has focused on removing concepts or sequences, but there is no established method to effectively unlearn the ability to generate speech in a *specific* speaker’s voice in a zero-shot setting.

## Guided Unlearning as a Voice Randomization Strategy
The central insight this paper introduces is that forgetting a speaker identity must go beyond merely *avoiding* mimicry; the model must be actively trained to generate speech in a *random* voice when prompted with a forget speaker’s audio. This prevents the model from settling into *any* fixed, traceable style. Guided Unlearning formalizes this by aiming for two competing objectives: retaining high-quality speech generation for retained speakers ($R$), while ensuring that when a forget speaker’s audio ($F$) is provided, the output voice is stylistically divergent and unpredictable. The proposed framework leverages the fact that conditioning the pre-trained model $\theta$ solely on text ($y$) causes its output voice to vary based on initialization noise ($x_0$), providing a target distribution of randomized voices.

## Teacher-Guided Unlearning and spk-ZRF
The advanced technique, Teacher-Guided Unlearning (TGU), addresses the limitations of simpler masking approaches like Sample-Guided Unlearning (SGU). Instead of concatenating and masking segments, TGU uses the pre-trained teacher model $\theta$ to generate a target sample $\bar{x} = \theta(y)$ when given only the text $y$. This $\bar{x}$ acts as the target for the unlearned student model $\theta^-$ when the forget speaker's audio $x_f$ is provided. The loss function for forgetting is:
$$\text{LCFM-forget}(\theta^-) = \mathbb{E}_{t, q(x_1), p_t(x_f | x_1)} \left\| m \odot u_t(x|\bar{x}) - v_t(w_f, y, x_f^{\text{ctx}}; \theta^-) \right\|^2_i$$
This is balanced against the retention loss for remain speakers:
$$\text{LCFM-remain}(\theta^-) = \mathbb{E}_{t, q(x_1), p_t(x_r | x_1)} \left\| m \odot u_t(x|x_r^1) - v_t(w_r, y, x_r^{\text{ctx}}; \theta^-) \right\|^2_i$$
The final update uses $\text{L}_{\text{total}} = \lambda \text{LCFM-remain} + (1 - \lambda) \text{LCFM-forget}$, with $\lambda$ set to $0.2$. Furthermore, the paper introduces speaker-Zero Retrain Forgetting ($\text{spk-ZRF}$) to quantify randomness, defined as $1 - \frac{1}{n} \sum_{i=1}^{n} \text{JSD}_i$, where $\text{JSD}_i$ measures the Jensen-Shannon divergence between the speaker embedding distributions of the unlearned model and a random speaker distribution.

## Limitations
The paper primarily evaluates TGU against baselines using a single forget speaker or a small subset, which may not reflect large-scale deployment challenges. The effectiveness of TGU relies on the assumption that the teacher model $\theta$ can consistently generate a sufficiently varied distribution of voices when conditioned only on text, which might degrade in complex production environments. The threat model focuses on voice replication but does not extensively examine adversarial attacks targeting the unlearning process itself.

## What practitioners should do
*   When implementing voice privacy measures, move beyond simple filtering and consider machine unlearning frameworks like TGU.
*   Use metrics that assess output randomness, such as $\text{spk-ZRF}$, rather than just comparing performance gaps between forget and remain sets.
*   If using a ZS-TTS system, ensure that unlearning protocols incorporate randomness in the target generation process for forgotten identities.
*   When testing unlearning effectiveness, prioritize testing with a large forget set size, as demonstrated in the primary experiments.

## Verdict
Read this paper if you are working on privacy-preserving generative AI, especially in the audio domain. Skip it if your focus is strictly on text-to-speech synthesis quality without privacy constraints.

---

## Den's Take

The paper correctly identifies the necessity of moving beyond simple masking when addressing voice identity leakage in ZS-TTS. However, the reliance on the teacher model $\theta$ to generate the target distribution $\bar{x}$ for unlearning feels like a significant point of failure. Assuming the teacher can "consistently generate a sufficiently varied distribution of voices when conditioned only on text" is a massive operational gamble. If that underlying distribution collapses or becomes mode-collapsed in a real-world, high-throughput deployment, the entire unlearning process fails, leaving the model susceptible to the very identity leakage it was meant to prevent. This framework seems optimized for theoretical divergence rather than practical robustness against drift. prior work argued that security efforts must shift from hardening LLMs to rigorously vetting the entire operational chain, including tool integrations, and this concern applies equally to the deployment chain of a ZS-TTS system.