---
title: "Scaling Trends in Language Model Robustness"
date: "2026-12-26"
type: "Paper Review"
description: "Scaling Trends in Language Model Robustness"
tags: ["Adversarial Attacks"]
readingTime: 5
headerImage: "/images/news/scaling_trends_in_language_model_robustness.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/howe25a/howe25a.pdf"
---

![Scaling Trends in Language Model Robustness](/images/news/scaling_trends_in_language_model_robustness.jpg)
*Figure from the paper “Scaling Trends in Language Model Robustness” (p. 6)*

# Scaling Trends in Language Model Robustness

## TLDR
*   Larger models lack guaranteed robustness without safety training.
*   Deployments using frontier models face increasing attack power.
*   Attack compute needed increases smoothly against all model sizes.

## The Gap Between Size and Security
The capability growth in language models, driven by increasing model size, has led to wider deployment across complex, real-world systems. However, even these frontier models remain susceptible to adversarial prompts. Prior work has explored robustness, showing mixed results; for instance, some studies suggested larger models were harder to red-team, while others noted that in-context learning attacks succeeded more often on larger models with larger context windows. The current gap is the lack of a systematic framework to predict how robustness changes when *both* the attacker and the defender gain access to more compute. Existing experiments often fix compute levels, preventing a clear projection of the offense-defense dynamic as resources scale.

## Attack Compute Against Undefended Models
Observing the attacker's perspective reveals a consistent trend: attack success rate improves smoothly as attack compute is increased, regardless of the model size or the specific attack used. This holds across both models that have not received explicit safety training and those that have. For the Pythia family, larger models consistently require more attack iterations to reach a fixed attack success rate compared to smaller counterparts. When measuring attack compute directly in FLOPs, larger models are always more computationally demanding for the attacker to compromise. The attack success rate generally scales smoothly against undefended models across the studied families.

## Offense-Defense Balance
The core contribution here involves studying the offense-defense balance by combining attack and defense scaling rates. The analysis shows that, for the model sizes studied, increasing attack compute outpaces increasing defense compute on a log-log scale. This means that if both the attacker and defender double their compute, the attack success rate remains the same or improves for the attacker. Figure 1 illustrates this: on the Spam task, as the defender doubles their compute on adversarial training (x-axis), the attacker can double their compute (y-axis) at a slower rate (slope < 1) and still maintain the same attack success rate.

## Adversarial Training Compute
When looking at the defender's side—adversarial training—the results are nuanced. In the absence of any specific safety training, simply increasing model size does not guarantee an improvement in robustness. However, when adversarial training is performed, larger models demonstrate better sample efficiency. For instance, Figure 5 shows that larger models are more sample-efficient (left) than smaller models when performing adversarial training on the Spam task. Conversely, larger models are noted to be less compute-efficient during this training process. Furthermore, the paper notes that larger models often generalize defense better to a new threat model than smaller models when adversarial training is applied.

## Limitations
The study focuses primarily on classification tasks, and while a generative task (StrongREJECT) was included, the core scaling arguments are drawn from classification robustness. The threat model assumes the attack does not change the ground truth label, which is guaranteed by construction for two tasks but required manual validation for others. The conclusions about the long-run defense advantage rely on extrapolating observed scaling trends, which may break down under real-world deployment conditions involving complex, non-classification objectives.

## What practitioners should do
*   Do not assume that increasing model size automatically grants superior robustness against prompt injection.
*   When defending, recognize that larger models are more sample-efficient for adversarial training but require proportionally more compute for the defense.
*   Monitor the offense-defense balance: if attack compute scaling outpaces defense compute scaling, current defenses are lagging.
*   Prioritize systematic scaling studies when benchmarking security improvements, rather than relying on fixed-compute evaluations.

## Verdict
Read this paper if you are an ML engineer or security researcher interested in the long-term viability of adversarial defenses against frontier models. If you are only interested in immediate, tactical prompt-injection defense, you might skim it, as the core takeaway is about scaling dynamics.

---

## Den's Take

The paper's focus on the offense-defense scaling balance seems overly optimistic regarding eventual defense parity. prior work argued that the only durable fix for AI security is fundamentally redesigning information exchange protocols to hide intermediate reasoning steps. [insightleak_shared_reasoning_traces_reveal_private_tasks_in] This structural necessity is completely absent from a study focused on adversarial compute curves.