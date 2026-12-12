from typing import Any, Dict, Optional


class RAGEngine:

    def __init__(self, vector_store):
        self.vector_store = vector_store

    def query(
        self,
        question: str,
        top_k: int = 5,
        project_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:

        if not question or not question.strip():
            raise ValueError("La pregunta no puede estar vacia.")

        results = self.vector_store.search(
            query=question,
            limit=top_k,
            project_id=project_id,
            filters=filters,
        )

        if not results:
            return {
                "project_id": project_id,
                "question": question,
                "answer": "No se encontro informacion relacionada en los documentos del proyecto.",
                "sources": [],
                "context": "",
                "retrieved_chunks": 0,
            }

        results = sorted(results, key=lambda item: item["score"], reverse=True)

        context_parts = []
        for index, result in enumerate(results, start=1):
            meta_line = f"Documento: {result['document_id']} ({result['source']}) | Pagina: {result['page']}"
            if result.get("jobId"):
                meta_line += f" | jobId: {result['jobId']}"
            if result.get("applicationId"):
                meta_line += f" | applicationId: {result['applicationId']}"

            context_parts.append(
                f"[Evidencia {index}]\n"
                f"{meta_line}\n"
                f"Contenido: {result['text']}"
            )

        context = "\n\n".join(context_parts)
        answer = (
            "Evidencia documental recuperada (analisis descriptivo sin puntuacion ni ranking):\n\n"
            + context
        )

        sources = [
            {
                "project_id": result.get("project_id"),
                "source_type": result.get("source_type"),
                "jobId": result.get("jobId"),
                "applicationId": result.get("applicationId"),
                "documentId": result.get("document_id"),
                "candidateName": result.get("candidateName"),
                "document": result["source"],
                "page": result["page"],
                "chunk_id": result["chunk_id"],
                "similarity": round(result["score"], 4),
            }
            for result in results
        ]

        return {
            "project_id": project_id,
            "question": question,
            "answer": answer,
            "context": context,
            "sources": sources,
            "retrieved_chunks": len(results),
        }
