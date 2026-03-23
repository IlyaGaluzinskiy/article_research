"""
ScorerAgent — computes relevance score as cosine similarity between
paper abstract embedding and topic description embedding.

Since both vectors are already L2-normalised by the embedder,
cosine similarity == dot product.
"""
import numpy as np

from app.agents.base import ScoreAdvisory, ScorerInput


class ScorerAgent:
    async def run(self, input: ScorerInput) -> ScoreAdvisory:  # noqa: A002
        paper_vec = np.array(input.paper_embedding, dtype=np.float32)
        topic_vec = np.array(input.topic_embedding, dtype=np.float32)

        # Dot product of normalised vectors == cosine similarity
        raw = float(np.dot(paper_vec, topic_vec))
        # Clamp to [0, 1] — cosine can be negative; we map it to relevance
        score = max(0.0, min(1.0, (raw + 1.0) / 2.0))

        return ScoreAdvisory(
            score=score,
            reasoning=f"cosine_raw={raw:.4f} → normalised_score={score:.4f}",
            agent_version="v1",
        )


_scorer: ScorerAgent | None = None


def get_scorer() -> ScorerAgent:
    global _scorer
    if _scorer is None:
        _scorer = ScorerAgent()
    return _scorer
