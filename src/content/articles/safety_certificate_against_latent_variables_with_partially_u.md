---
title: "Safety Certificate against Latent Variables with Partially Unidentifiable Dynamics"
date: "2026-12-30"
type: "Paper Review"
description: "Formulates invariance conditions in probability space for safety"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/safety_certificate_against_latent_variables_with_partially_u.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/jing25b/jing25b.pdf"
---

![Safety Certificate against Latent Variables with Partially Unidentifiable Dynamics](/images/news/safety_certificate_against_latent_variables_with_partially_u.jpg)

# Probabilistic Safety Certificates Against Latent Variable Dynamics

## TLDR
*   **What**: Formulates invariance conditions in probability space for safety.
*   **Who's at risk**: Autonomous control systems with unobservable state variables.
*   **Key number**: The proposed technique assures that the long-term safe probability conditioned on the initial observable state $X_0$ is not smaller than a threshold $1 - \epsilon$ for the entire episode, i.e., $\hat{\pi},\pi(\text{C}(\text{X}_t) \cap \dots \cap \text{C}(\text{X}_H)|\text{X}_0) \geq 1 - \epsilon, \forall t \in\{0, 1, \dots, H\}$, given certain initial conditions.

## The Mismatch Between Data and Dynamics

Control systems, like those guiding autonomous ground vehicles, often encounter latent variables—unobservable factors like pedestrians changing intent. These latent variables complicate safety assurance because they induce distribution shifts between the statistics observed during offline data collection ($\text{P}_{\text{offline}}$) and the statistics encountered during online operation ($\text{P}_{\text{online}}$), even if the true underlying system dynamics remain constant. Current safety techniques typically demand either complete knowledge of the system dynamics or fully observable states to verify forward invariance in the state space. When relying solely on observed statistics derived from offline data, these data-driven methods become vulnerable to "spurious" distribution shifts. Furthermore, while myopic safety checks are feasible for real-time control, they may fail to guarantee long-term safety due to the presence of irrecoverable states and the accumulation of tail-risk events over time. The core problem this work tackles is how to assure long-term safety in stochastic systems when the dynamics are partially unidentifiable because of these latent variables.

## Invariance Conditions in Probability Space

The central innovation here is shifting the focus from state-space invariance to probability-space invariance. The paper shows a relation between risk measures and marginalized value or Q-functions by employing a modified Bellman equation—adapted to account for latent variables. This allows the construction of a safety certificate based on invariance conditions formulated directly within the probability space. This probabilistic framing permits the derivation of action constraints that are sufficient to manage risk within a specified tolerance, even when the online statistics ($\text{P}_{\text{online}}$) do not match the offline statistics ($\text{P}_{\text{offline}}$). This bypasses the need for perfect mechanistic models or perfect simulators, which are typically prerequisites for existing stochastic safe control techniques.

## Causal Reinforcement Learning for Offline Constraint Learning

The framework introduces two auxiliary Markov decision processes (MDPs): one based on the online statistics ($\tilde{\text{P}}_{\text{online}}$, denoted by $\text{Y}$) and one based on the offline statistics ($\tilde{\text{P}}_{\text{offline}}$, denoted by $\bar{\text{Y}}$). In Proposition 3.1, it is shown that $V^\pi([x_T, k]_T) = \Psi_\pi(x, H-k)$. The safety certificate is then derived from the condition:
$$\mathbb{E}_{\tilde{\text{P}}_{\text{online}}}(\hat{Y}_{t+1}|\hat{Y}_t, U_t)[V^\pi(\hat{Y}_{t+1})| \hat{Y}_t, U_t] - V^\pi(\hat{Y}_t) \geq 0$$
This condition, when satisfied, guarantees the long-term safety objective (6). Based on this relation, action constraints can be obtained from observed statistics, even in the presence of distribution shifts between observed offline vs. online statistics. These conditions are then utilized to design a safety certificate that can be used by a myopic controller to guarantee long-term safety. This approach also allows the design of safety certificates to easily exploit the large existing body of literature from such domains: the risk measure can be evaluated using existing risk quantification methods, and its equivalent form in marginalized value function and Q-function can be evaluated by causal reinforcement learning technique.

## Limitations
The analysis is focused on stochastic systems with uncertainties with unbounded support and actuation limits.

## What practitioners should do
*   When designing safety certificates for systems with unobservable states, formulate invariance conditions in probability space rather than relying solely on state-space containment.
*   If using data-driven methods, explicitly differentiate between statistical models and mechanistic models to guard against spurious distribution shifts.
*   Leverage causal reinforcement learning techniques on synthetically constructed offline datasets ($\tilde{\text{D}}$) to estimate the required value functions for online safety certification.

## Verdict
Read this paper if you are working on safety-critical control systems where data collection is biased or incomplete due to latent variables; otherwise, skim it.

## Den's Take

While the paper successfully pivots the safety discussion from intractable state-space containment to measurable probability-space invariance, I find the reliance on constructing synthetic offline datasets ($\tilde{\text{D}}$) to train the required value functions to be a massive, unaddressed assumption. The paper treats the transition from $\text{P}_{\text{offline}}$ to $\text{P}_{\text{online}}$ as a statistical shift manageable by causal RL, but it glosses over the possibility that the *structure* of the latent variable distribution itself changes in ways that are non-stationary and cannot be captured by simply matching marginal statistics. This framework appears robust against distribution shifting caused by fixed dynamics, but it offers little defense against structural changes in the environment's underlying generating process. Security must focus on hardening input constraints rather than relying on complex, theoretically optimal reward model tuning, and this work, despite its probabilistic elegance, still leans too heavily on the latter.