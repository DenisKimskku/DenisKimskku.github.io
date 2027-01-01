---
title: "A Cognac Shot To Forget Bad Memories: Corrective Unlearning for Graph Neural Networks"
date: "2027-01-02"
type: "Paper Review"
description: "A Cognac Shot To Forget Bad Memories: Corrective Unlearning for Graph Neural Networks"
tags: ["Adversarial Attacks", "Machine Unlearning"]
readingTime: 5
headerImage: "/images/news/a_cognac_shot_to_forget_bad_memories_corrective_unlearning_f.jpg"
paperUrl: "https://raw.githubusercontent.com/mlresearch/v267/main/assets/kolipaka25a/kolipaka25a.pdf"
---

![A Cognac Shot To Forget Bad Memories: Corrective Unlearning for Graph Neural Networks](/images/news/a_cognac_shot_to_forget_bad_memories_corrective_unlearning_f.jpg)
*Figure from the paper “A Cognac Shot To Forget Bad Memories: Corrective Unlearning for Graph Neural Networks” (p. 5)*

# Cognac: Corrective Unlearning for GNNs with Partial Deletion Knowledge

## TLDR
* **What:** Cognac unlearns manipulation effects in GNNs from small deletion sets.
* **Who's at risk:** GNNs deployed on large, potentially compromised graph datasets.
* **Key number:** It recovers most of the performance of an oracle with only 5% of the manipulated set identified, and is 8x more efficient.

## The Failure of Full Knowledge in Graph Unlearning
Graph Neural Networks (GNNs) are widely employed for tasks like node classification on graph data. A core issue arises because GNNs rely on message passing, meaning data points do not follow the independent and identically distributed (i.i.d.) assumption. Adversarial manipulations—such as adding spurious edges or flipping node labels—can propagate across the graph, degrading overall model performance. Corrective Unlearning seeks to mitigate this by removing the adverse effects of manipulated entities post-training. Current graph unlearning methods fail to achieve this goal, even when the entire set of manipulated entities is known. This failure is exacerbated in real-world scenarios where identifying the full scope of manipulation is prohibitively expensive. The paper focuses specifically on targeted binary class confusion attacks on both edges and nodes, where the goal is to restore accuracy on the affected distribution ($\text{Accaff}$) while maintaining performance on the remaining entities ($\text{Accrem}$).

## Contrastive unlearning on Graph Neighborhoods ($\text{CoGN}$)
The primary hurdle in GNN unlearning is that message passing causes the influence of a manipulated entity to spread to its neighbors. Cognac addresses this propagation by first identifying the nodes whose representations are affected by the deletion set ($\text{Vf}$). This identification leverages the locality property of GNNs: a node $s$ can only affect a node $v$ if $v$ is within the $n$-hop neighborhood of $s$. To narrow the search space beyond the full $n$-hop neighborhood, the authors employ a heuristic: they invert the features of nodes in $\text{Vf}$ (using the transformation $\vec{1} - X_v$) and select the top $k\%$ of neighboring nodes exhibiting the largest change ($\Delta\chi = |M(\chi') - M(\chi)|$) in their final output logits. Once the affected set ($\text{Vaff}$) is identified, $\text{CoGN}$ enforces separation between $\text{Vaff}$ and $\text{Vf}$ using a log-based loss function: $L_{v,p,n} = -\log(\sigma(z^T_v z^p)) - \log(\sigma(-z^T_v z^n))$. This loss provides stronger penalization for small margins compared to raw similarity difference, ensuring $\text{Vaff}$ stays close to its unaffected neighbors ($\text{Vpos}$) while moving away from $\text{Vf}$.

## Ascent Descent de coupled ($\text{AC DC}$)
The second necessary step is undoing the explicit influence of the task loss ($\text{Ltask}$) that trained the GNN to fit potentially incorrect labels in the manipulated set ($\text{Sm}$). $\text{AC DC}$ tackles this by alternating optimization steps on the original GNN $M$. Specifically, it performs gradient ascent on the deletion set ($\text{Vf}$), defined as $L_a = -\text{Ltask}(\text{Vf})$, which aggressively maximizes the training loss with respect to the old labels. To prevent this ascent from causing arbitrary forgetting, it is balanced by gradient descent on the remaining data ($\text{Vr}$), defined as $L_d = \text{Ltask}(\text{Vr})$. The overall iteration alternates between these two steps. This coupled strategy is distinct because it uses two separate optimizer instances and tuned learning rates for ascent and descent. Crucially, the authors show that the combined effect of $\text{CoGN}$ and $\text{AC DC}$ is necessary, as individual components perform notably worse than the final method.

## Limitations
The study focuses on targeted binary class confusion attacks and applies to node and edge unlearning; its applicability to multi-class or stealthy attacks is not demonstrated. A key assumption is that the identified deletion set ($\text{Sf}$) is a representative subset of the total manipulated set ($\text{Sm}$), which may not hold true in highly adversarial production environments. Furthermore, the empirical identification heuristic, while efficient, is an approximation of the true affected set.

## What practitioners should do
* Do not rely on existing GNN unlearning methods if you suspect data contamination, as they fail even with full knowledge.
* Implement representation separation techniques like $\text{CoGN}$ to mitigate message-passing effects on neighbors of known bad data.
* Combine neighborhood representation fixing ($\text{CoGN}$) with label correction ($\text{AC DC}$) for robust corrective unlearning.
* Treat retraining from scratch as a benchmark, but recognize that Cognac's efficiency gains are substantial when deletion sets are small.

## Verdict
Read this paper if you work on data integrity or robustness for GNNs; otherwise, skip it.

## Den's Take

The paper’s reliance on an empirical heuristic to narrow the search space ($\text{Vaff}$) is a point of weakness I find concerning. Assuming that the top $k\%$ of neighbors showing the largest logit change ($\Delta\chi$) accurately captures the full propagation effect is a significant shortcut. In practice, an adversary might engineer a subtle, low-magnitude signal that propagates widely but does not spike the logits dramatically, thus bypassing the heuristic entirely. This suggests that while $\text{CoGN}$ offers an efficiency gain over full neighborhood scans, it trades theoretical completeness for practical tractability, which is a dangerous exchange when integrity is the goal. prior work argued that security must focus on redesigning information exchange protocols to obscure opaque internal reasoning paths, not just verifying final outputs, and this heuristic represents a failure to obscure the propagation path entirely, instead approximating it.