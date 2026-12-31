from dataclasses import dataclass
from functools import lru_cache
from math import isfinite

from fastembed import TextEmbedding

from app.events import CompanyData


MODEL_NAME = (
    "sentence-transformers/"
    "paraphrase-multilingual-MiniLM-L12-v2"
)

EMBEDDING_DIMENSIONS = 384


@dataclass(frozen=True)
class CompanyEmbedding:
    vector: tuple[float, ...]
    source: str
    model_name: str


def select_embedding_input(
    data: CompanyData,
) -> tuple[str, str]:

    if data.nature_of_business:
        return data.nature_of_business, "description"

    if data.industry:
        return data.industry, "industry"

    return data.company_name, "company_name"


class CompanyEmbedder:

    def __init__(self):
        self.model = TextEmbedding(
            model_name=MODEL_NAME,
            threads=2,
        )

    @lru_cache(maxsize=2048)
    def _embed_text(self, text: str) -> tuple[float, ...]:
        result = next(self.model.embed([text], batch_size=1))
        vector = tuple(float(value) for value in result)

        if len(vector) != EMBEDDING_DIMENSIONS:
            raise ValueError("Unexpected embedding dimensions")

        if not all(isfinite(value) for value in vector):
            raise ValueError("Embedding contains invalid values")

        if not any(value != 0 for value in vector):
            raise ValueError("Embedding is a zero vector")

        return vector

    def embed_company(
        self, data: CompanyData
    ) -> CompanyEmbedding:

        text, source = select_embedding_input(data)

        return CompanyEmbedding(
            vector=self._embed_text(text),
            source=source,
            model_name=MODEL_NAME,
        )