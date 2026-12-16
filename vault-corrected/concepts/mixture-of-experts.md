---
title: Mixture of Experts
type: concept
category: concept
vocabulary: corpus-vocabulary.yaml (curated)
aliases:
- Mixture-of-Experts
- MoE
article_count: 1
idf: 2.639
generic: false
processing_version: vault-corrected-v1
---
# Mixture of Experts

- Kategorie: concept
- Vokabular: corpus-vocabulary.yaml (curated)
- Varianten/Aliase: Mixture-of-Experts, MoE
- Artikel: 1 von 14 (IDF 2.64)

## Artikel (MENTIONS)

- [[articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d|Local LLM Batching as a Way Past the GPU Limits]] – 4× (zentral)
    - „Autoregressive decoding is memory-bandwidth bound: generating a single token from a 28 GB Mixture-of-Experts checkpoint means streaming more than 5.4 GB of weights through the GPU, only to multiply them by a single vector of activations.“
    - „For a Mixture-of-Experts model, the bytes per token count only the experts the router actually picks, plus every dense layer and the output head, which is why the experts’ quantization moves the ceiling so much.“
