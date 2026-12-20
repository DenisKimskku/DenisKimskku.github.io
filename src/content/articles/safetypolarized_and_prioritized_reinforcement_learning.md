---
title: "Safety-Polarized and Prioritized Reinforcement Learning"
date: "2026-12-21"
type: "Paper Review"
description: "MAXSAFE minimizes unsafe probability before maximizing reward"
tags: ["AI Security"]
readingTime: 5
headerImage: "/images/news/safetypolarized_and_prioritized_reinforcement_learning.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/fan25i/fan25i.pdf"
---

![Safety-Polarized and Prioritized Reinforcement Learning](/images/news/safetypolarized_and_prioritized_reinforcement_learning.jpg)
*Figure from the paper “Safety-Polarized and Prioritized Reinforcement Learning” (p. 8)*

# MAXSAFE: A Chance-Constrained Bi-Level Framework for Minimal Unsafe Probability RL

## TLDR
*   **What**: MAXSAFE minimizes unsafe probability before maximizing reward.
*   **Who's at risk**: Systems requiring strict safety, like autonomous driving.
*   **Key number**: Experiments on diverse autonomous driving and safe control tasks show that our methods achieve near-maximal safety and an optimal reward-safety trade-off.

## Sub-State Reachability Estimation (SA-REF)
The prevailing approach in safe Reinforcement Learning (RL) often relies on Constrained Markov Decision Processes (CMDPs), which constrain the *expected discounted* cumulative safety cost to a fixed budget $d$. While this provides a practical safety boundary, it fails in safety-critical settings where a single, high-consequence unsafe action can cause failure, regardless of the expected discounted cost. Furthermore, many existing action-masking methods, such as those using a fixed threshold $\epsilon$, are state-agnostic and cannot differentiate between actions with varying levels of risk. This paper attacks this by reframing the problem into a chance-constrained bi-level optimization objective:
$$\max_\pi E_{s_0\sim\rho}[V^\pi_r(s_0)] \quad \text{s.t.} \quad \pi \in\arg\min_\pi \Pr_{s_0\sim\rho, \tau\sim(\pi,P)} [\exists s_t\in\tau : s_t\in S_u].$$
This shifts the focus from expected cost to minimizing the *probability* of ever entering an unsafe state $S_u$. The paper introduces the State-Action Reachability Estimation function ($\psi^\pi: S \times A \to [0, 1]$), defined as:
$$\psi^\pi(s, a) := E_{\tau\sim(\pi,P)^h} \max_{s_t\in\tau} I[s_t \in S_u] \quad \text{s.t.} \quad s_0 = s, a_0 = a.$$
This $\psi^\pi(s, a)$ serves as the undiscounted safety cost estimate, which is theoretically shown to converge to the unsafe probability of the optimal policy $\pi^*$ via backward induction (Theorem 4.3).

## Safety Polarization for Q-Functions
To make the theoretically optimal action mask $C_\zeta(s)$ learnable in practice, the authors introduce "safety polarization" as a soft masking technique. Instead of using a hard mask, which is difficult to implement in deep RL, they redefine the policy selection by modifying the Q-function itself based on the estimated unsafe probability $\psi_t(s, a)$. The core idea is to penalize actions associated with high unsafe probabilities. This is formalized using a polarization function $f_{\text{pol}} : [0, 1] \to [-\infty, 0]$, which must be monotonically increasing and satisfy $f_{\text{pol}}(1) = 0$ and $f_{\text{pol}}(0) = \lim_{x\to 0^+} f_{\text{pol}}(x) = -\infty$.
This allows the policy to be expressed as:
$$\pi_t(s) := \arg\max_{a\in A} \left[ Q_t(s, a) + f_{\text{pol}}(1 - \Gamma_{\zeta_t(s)}(\psi_t(s, a))) \right].$$
When implemented by composing $Q_t$ with $\psi_t$ through $f_{\text{pol}}$, the intuition is that if $\psi_t(s, a)$ is close to 1 (unsafe), then $1 - \psi_t(s, a)$ is close to 0, driving $f_{\text{pol}}(\cdot)$ towards $-\infty$, thus discouraging action $a$. The choice of $f_{\text{pol}}$ dictates the balance: faster convergence of $f_{\text{pol}}$ to $-\infty$ encourages greater safety conservatism.

## Safety Prioritized Experience Replay
The reliance on learning $\psi^*$ via backward induction is computationally intensive. To address the sparse cost signals inherent in safety-critical tasks, the authors integrate a tailored version of Prioritized Experience Replay (PER) specifically for training the $\psi$-network. Traditional PER prioritizes transitions based on Q-function TD errors; here, the priority $p_i$ is derived from the $\psi$-TD error:
$$\delta_i = \max\{I[s_i \in S_u], \min_{a\in A} \psi_t(s_{i+1}, a)\} - \psi_t(s_i, a_i).$$
The priority is set as $p_i = |\delta_i| + \epsilon$. Since this prioritization alters the sampling distribution, importance sampling (IS) weights $w_i$ are calculated to correct this bias during the $\psi$ network update:
$$w_i = \left( \frac{1}{N} \cdot \frac{1}{P(i)} \right)^\theta.$$
This mechanism allows the algorithm to focus training efforts on transitions where the estimated unsafe probability $\psi$ changes the most, thereby accelerating the learning of the critical safety boundaries.

## Limitations
The framework assumes the existence of a sufficiently large policy space that includes policies with minimal (e.g., zero) unsafe probability, an assumption that may not hold in all deployed systems. Furthermore, the convergence guarantees are established for tabular MDPs; scaling these theoretical results to complex, high-dimensional continuous state spaces found in real-world autonomous driving deployment remains an open question.

## What practitioners should do
*   If deploying RL in safety-critical domains, consider frameworks that prioritize minimizing unsafe probability over simply bounding expected cost.
*   When implementing action masking, investigate soft masking techniques like polarization functions to avoid hard constraints that impede exploration.
*   If cost signals are sparse, investigate tailoring PER mechanisms to prioritize samples based on the error of the *safety estimation function* ($\psi$), not just the Q-function.
*   Be mindful of the assumption that a safe policy exists; if you cannot guarantee this, the MAXSAFE objective may be ill-posed.

## Verdict
Read for RL researchers and safety engineers working on high-stakes control problems; this paper offers a rigorous framework for moving beyond expected cost constraints to chance-constrained safety guarantees.

## Den's Take

The focus on chance-constrained optimization is necessary, but the framework's reliance on backward induction to establish $\psi^\pi(s, a)$ feels like a significant theoretical hurdle for practical application. For high-dimensional, continuous state spaces, the computational cost of reliably estimating the true probability of entering $S_u$ via this method is likely prohibitive, even with tailored PER.