---
title: "Connecting Thompson Sampling and UCB: Towards More Efficient Trade-offs Between Privacy and Regret"
date: "2026-12-27"
type: "Paper Review"
description: "DP-TS-UCB connects Thompson Sampling and UCB exploration"
tags: ["Privacy"]
readingTime: 5
headerImage: "/images/news/connecting_thompson_sampling_and_ucb_towards_more_efficient_.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/hu25k/hu25k.pdf"
---

![Connecting Thompson Sampling and UCB: Towards More Efficient Trade-offs Between Privacy and Regret](/images/news/connecting_thompson_sampling_and_ucb_towards_more_efficient_.jpg)
*Figure from the paper “Connecting Thompson Sampling and UCB: Towards More Efficient Trade-offs Between Privacy and Regret” (p. 2)*

# DP-TS-UCB: Bridging Gaussian Sampling and UCB for Private Bandit Regret

## TLDR
* **What**: DP-TS-UCB connects Thompson Sampling and UCB exploration.
* **Who's at risk**: Differentially private bandit systems in clinical trials or online decision-making.
* **Key number**: Achieves $\tilde{O}(T^{0.25(1-\alpha)})$-GDP.

## The $\sqrt{T}$-GDP Barrier
Before this work, private bandit algorithms often relied on adding calibrated noise to empirical estimates to ensure Differential Privacy (DP). A key prior method, TS-Gaussian, uses Thompson Sampling with Gaussian priors. This approach achieves privacy by sampling a mean reward model from a data-dependent Gaussian distribution in *every* round for *each* arm to facilitate exploration. While this preserves the optimal problem-dependent regret bounds, Ou et al. (2024) showed that TS-Gaussian satisfies $\sqrt{T}$-GDP.

## The $\phi$ Budgeting Mechanism
The core insight of DP-TS-UCB is recognizing that the Gaussian distribution modeling an arm's mean reward only changes when that arm is pulled, as a new pull provides new data. This allows the algorithm to avoid unnecessary Gaussian sampling. DP-TS-UCB introduces a parameter $\phi$, which acts as a budget for the number of Gaussian mean reward models allowed to be drawn from the Gaussian distribution for any given arm between pulls. Instead of sampling in every round, the algorithm samples up to $\phi$ models. After the budget is exhausted, the algorithm switches to an optional phase where it reuses the highest model value observed among the previously sampled $\phi$ models. This reuse mechanism is analogous to how an Upper Confidence Bound (UCB1) functions, ensuring sufficient exploration even when new noise injection is forbidden.

## Mandatory TS-Gaussian Phase and Optional UCB Phase
The mechanism operates through an arm-specific epoch structure, which is used to control how often any single observation is used in computing empirical estimates, analogous to prior work. The algorithm alternates between two operational phases for each arm within an epoch: a mandatory TS-Gaussian phase and an optional UCB phase. In the TS-Gaussian phase (when the Gaussian sampling budget $h_i \ge 1$), the algorithm samples a new mean reward model $\theta_i(t) \sim N(\hat{\mu}_{i,n_i}, \ln^\alpha(T)/n_i)$ and decrements $h_i$. When $h_i = 0$, the algorithm enters the UCB phase, setting $\theta_i(t) = \text{MAX}_i$, where $\text{MAX}_i$ is the maximum value seen across the $\phi$ previously sampled models. The choice of $\phi$ is $O(T^{0.5(1-\alpha)} \ln^{0.5(3-\alpha)}(T))$. The resulting privacy guarantee is $\tilde{O}(T^{0.25(1-\alpha)})$-GDP, and the problem-dependent regret bound is $P_{i:\Delta_i>0} O(\ln(\phi T\Delta^2_i) \ln\alpha(T)/\Delta_i + (3-\alpha) \ln \ln(T)\ln\alpha(T)/\Delta_i)$.

## Limitations
The paper focuses on the Gaussian differential privacy (GDP) framework and does not explore the implications for classical $(\epsilon, \delta)$-DP guarantees beyond the conversion provided by Theorem 2.4. The reliance on the arm-specific epoch structure assumes that this structure is sufficient to control observation usage, which might face challenges if the adversary can exploit transitions between these epochs in complex ways. Furthermore, the complexity of calculating the optimal budget $\phi$ suggests that implementation might be sensitive to parameter tuning.

## What practitioners should do
* Calibrate the trade-off parameter $\alpha \in [0, 1]$ carefully, as it directly governs the balance between the privacy loss rate and the achievable regret bound.
* Utilize the epoch structure to ensure that each individual reward observation is utilized at most once when updating empirical estimates.
* Recognize that the algorithm functions as a hybrid, combining the randomized exploration of Thompson Sampling with the deterministic upper-bound maintenance of UCB during budget constraints.
* For the best privacy guarantee, set $\alpha=0$, which yields $\tilde{O}(T^{0.25})$-GDP and satisfies $P_{i:\Delta_i>0} O(\ln(\phi T\Delta^2_i)/ \Delta_i)$ regret bounds.

## Verdict
Read this paper if you are working on differentially private reinforcement learning or bandit problems and need to move beyond the $\sqrt{T}$-GDP barrier. Skip it if your application does not require a fine-grained trade-off between privacy and regret.

---

## Den's Take

The paper presents an interesting marriage of exploration strategies for private bandits, aiming to escape the $\sqrt{T}$-GDP ceiling inherent in basic TS implementations. However, the reliance on a fixed, calculated budget $\phi$ feels like a band-aid over a structural problem. By pre-calculating how many Gaussian samples are allowed before switching to the UCB-like reuse phase, the authors implicitly trust that this pre-set budget perfectly maps to the adversary's knowledge accumulation. This seems overly optimistic. If the adversary can infer the operational state—specifically, whether an arm is currently in the TS-Gaussian phase or the UCB phase—they may exploit the transition points or the known structure of $\phi$ to gain more information than the privacy guarantee suggests. This method risks creating a brittle system where the theoretical guarantee only holds under perfect, non-adaptive adversarial observation.