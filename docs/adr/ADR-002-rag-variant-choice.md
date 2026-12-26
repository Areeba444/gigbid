# ADR 002: Embeddings plus BM25, without a reranker

**Status:** accepted

**Decision.** Rank past projects by fusing BM25 with a small local embedding model (`bge-small-en-v1.5`).

**Why.** Five methods were compared on 40 test jobs, against the projects Gemini would mention:

| Method | Recall@5 |
| :--- | :--- |
| Word overlap | 0.58 |
| BM25 and word overlap (used before) | 0.67 |
| Embeddings | 0.76 |
| **BM25 and embeddings** | **0.77** |
| The same, then a cross-encoder | 0.78 |

The gain over the earlier method is 0.10 (paired 95% interval 0.02 to 0.20). The cross-encoder's extra
0.01 is within noise, and it is slower, so it is not used.

**Cost.** The model adds about 210 MB of memory and 5 seconds at startup. A search takes about 9 ms.

**Limits.** The reference answers are a model's opinion. The method was picked on the same jobs it is reported
on, and embeddings alone did about as well. Old proposals stay out, because they are sales copy, not proof.
