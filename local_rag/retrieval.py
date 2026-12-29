from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def retrieve(question: str, chunks: list[dict], top_k: int = 5, min_similarity: float = 0.05) -> list[dict]:
    if not question.strip() or not chunks:
        return []
    try:
        vectors = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform([chunk["text"] for chunk in chunks] + [question])
    except ValueError:
        return []
    scores = cosine_similarity(vectors[-1], vectors[:-1]).ravel()
    ranked = sorted(range(len(chunks)), key=lambda index: scores[index], reverse=True)
    return [{**chunks[index], "score": float(scores[index])} for index in ranked[:top_k] if scores[index] >= min_similarity]