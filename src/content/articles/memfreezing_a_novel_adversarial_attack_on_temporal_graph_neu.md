---
title: "MemFreezing: A Novel Adversarial Attack on Temporal Graph Neural Networks under Limited Future Knowledge"
date: "2026-12-18"
type: "Paper Review"
description: "Induces node memories into a stable 'frozen state.'"
tags: ["Adversarial Attacks"]
readingTime: 5
headerImage: "/images/news/memfreezing_a_novel_adversarial_attack_on_temporal_graph_neu.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/dai25j/dai25j.pdf"
---

![MemFreezing: A Novel Adversarial Attack on Temporal Graph Neural Networks under Limited Future Knowledge](/images/news/memfreezing_a_novel_adversarial_attack_on_temporal_graph_neu.jpg)
*Figure from the paper “MemFreezing: A Novel Adversarial Attack on Temporal Graph Neural Networks under Limited Future Knowledge” (p. 6)*

# MemFreezing: Inducing Stable Node Memories to Disrupt Temporal Graph Neural Networks

## TLDR
* **What**: Induces node memories into a stable "frozen state."
* **Who's at risk**: Temporal Graph Neural Networks (TGNNs) in dynamic graph applications.
* **Key number**: Experimental results show that MemFreezing persistently degrades TGNN performance across various tasks.

## The Unseen Future in Dynamic Graph Attacks
Dynamic graphs are common across social media and knowledge graph applications, and TGNNs are the state-of-the-art for handling their temporal evolution. Existing adversarial attack research often operates under a simplifying assumption: that the attacker knows the entire graph structure, including all future events, at the time of the attack. This assumption breaks down in practical deployment. Real-world adversaries, unable to track every future change, can only observe the graph up to the moment of their intervention. This limited future knowledge presents a major hurdle, as adversarial noise applied now can be quickly diluted or overwhelmed by subsequent, unknown graph updates. Furthermore, the evolving nature means that noise applied to currently seen nodes struggles to affect nodes that appear later.

## Cross-Freezing Loss
The core concept of MemFreezing pivots away from traditional loss maximization. Instead of trying to maximize immediate prediction errors—a goal limited by unknown future dynamics—this attack aims to achieve a state of memory stability. The paper establishes that if a node's memory vector remains similar and unchanged across consecutive updates, it ceases to convey meaningful temporal information, thereby disrupting predictions. To enforce this stability within a connected group of victim nodes, the authors introduce Cross-Freezing. This mechanism forces a victim node's memory to remain close to the stable state of its chosen support neighbors, and simultaneously forces the support neighbors' memories to stabilize around the victim node's state. This dual-sided constraint is formalized by the objective:

$$L_{\text{freeze}}^u = \sum_{k\in N_{\text{supp}}(u)} \left( L_{\text{mse}}(s^*_k, s^+_k) + L_{\text{mse}}(s^+_u, s^+_k) \right)$$

This loss drives the system toward a mutually locked, stable memory configuration.

## Simulating Future Neighbors
A second challenge addressed is the inability to affect nodes that appear after the attack. MemFreezing tackles this by leveraging the principle of homophily—the tendency for neighbors in real-world graphs to be similar. For a targeted victim node $u$, the attack simulates its potential future neighbors to encourage the propagation of the frozen state. This simulation is a two-stage process. First, the existing neighborhood $N(u)$ is augmented by introducing "presented fake future neighbors" by sampling recent neighbors and injecting Gaussian noise into their memories. Second, "newly presented fake future neighbors" are initialized with zero memories to account for entirely novel nodes. By forcing the victim nodes to update their memories using these simulated future neighbors, the attack attempts to bleed the stable, frozen state into elements of the graph that the attacker cannot actually observe.

## Limitations
The attack relies on the assumption that nodes with similar memories will converge to a stable state, which may not hold if the underlying TGNN architecture is highly sensitive to small perturbations from dissimilar neighbors. Furthermore, the effectiveness of propagating the frozen state is predicated on the degree of homophily in the target graph, which can vary widely.

## What practitioners should do
* Prioritize robustness testing against attacks that assume limited future knowledge, rather than only worst-case, full-knowledge scenarios.
* Recognize that memory stabilization, not just immediate loss spiking, is a viable vector for long-term disruption in TGNNs.
* When deploying TGNNs, consider monitoring for persistent, low-variance memory states in critical nodes, as this may indicate a successful freeze attack.
* Plan for the potential need to manage neighbor similarity profiles to counter state propagation attacks.

## Verdict
Read this paper if you are researching adversarial resilience in time-series or dynamic graph systems; otherwise, skip it.

---

## Den's Take

The paper correctly identifies that assuming full future knowledge in dynamic graph attacks is unrealistic for deployment. However, the focus on inducing a stable, frozen memory state feels like an over-engineered way to achieve denial of service rather than a novel vulnerability class. The concept of forcing mutual memory lock between victim and support nodes, driven by $L_{\text{freeze}}^u$, is interesting, but it seems primarily designed to create a persistent, low-information sink in the graph. If the attack's success hinges on the empirical assumption of homophily for propagating the frozen state, its real-world applicability outside of highly clustered, predictable social graphs is questionable.