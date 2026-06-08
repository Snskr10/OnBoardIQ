from pathlib import Path
from typing import List, Tuple

from langchain_core.documents import Document
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings

PROJECT_ROOT = Path(__file__).resolve().parents[4]
INDEX_PATH = PROJECT_ROOT / "vectorstore" / "faiss" / "policy_index"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class PolicyRetriever:
    def __init__(self) -> None:
        if not INDEX_PATH.exists():
            raise FileNotFoundError(
                f"Policy index not found at {INDEX_PATH}. Run build_faiss_index.py first."
            )

        embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)
        self._vector_store = FAISS.load_local(
            str(INDEX_PATH),
            embeddings,
            allow_dangerous_deserialization=True,
        )

    def retrieve(self, query: str, k: int = 3) -> List[Tuple[Document, float]]:
        return self._vector_store.similarity_search_with_score(query, k=k)
