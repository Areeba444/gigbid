# ADR 002: Plain hybrid keyword retrieval until something beats it

**Status:** accepted for now

**Decision.** Use BM25 fused with word overlap, over past projects only.

**Why.** The assignment shipped a more complex version with outcome multipliers. On 15 distinct old jobs
it scored Recall@5 of 0.73 against 0.80 for this simpler one: too few to prove a difference, and no
support for the extra complexity. Old proposals are left out because they are sales copy, not proof.

**Next.** Compare embeddings and a real cross-encoder on the hand-labelled jobs. Either one stays only
if its paired improvement is clear. With 15 projects per freelancer, it may not be.
