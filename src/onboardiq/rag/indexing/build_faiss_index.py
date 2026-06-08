from pathlib import Path
import json

from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document

PROJECT_ROOT = Path(__file__).resolve().parents[4]
POLICY_PATH = PROJECT_ROOT / "data" / "policies" / "policies.json"
INDEX_PATH = PROJECT_ROOT / "vectorstore" / "faiss" / "policy_index"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def load_policy_docs() -> list[Document]:
    payload = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    policies = payload.get("policies", [])
    docs: list[Document] = []

    for policy in policies:
        if not isinstance(policy, dict):
            continue

        title = str(policy.get("title", "")).strip()
        content = str(policy.get("content", "")).strip()
        text = f"{title}\n{content}".strip()
        if not text:
            continue

        docs.append(
            Document(
                page_content=text,
                metadata={
                    "policy_id": policy.get("policy_id"),
                    "tags": policy.get("tags", []),
                },
            )
        )

    return docs


def build_index() -> Path:
    docs = load_policy_docs()
    if not docs:
        raise ValueError(f"No policy documents found in {POLICY_PATH}")

    embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)
    vector_store = FAISS.from_documents(docs, embeddings)
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    vector_store.save_local(str(INDEX_PATH))
    return INDEX_PATH


if __name__ == "__main__":
    saved_path = build_index()
    print(f"Policy FAISS index created at: {saved_path}")