class RAGEngine:

    def __init__(self, vector_store):
        self.vector_store = vector_store

    def query(self, question, top_k=5):

        if not question or not question.strip():
            raise ValueError(
                "La pregunta no puede estar vacia."
            )

        results = self.vector_store.search(
            query=question,
            limit=top_k
        )

        if not results:
            return {
                "question": question,
                "answer": (
                    "No se encontro informacion "
                    "relacionada en los documentos."
                ),
                "sources": [],
                "context": "",
                "retrieved_chunks": 0
            }

        results = sorted(
            results,
            key=lambda item: item["score"],
            reverse=True
        )

        context_parts = []

        for index, result in enumerate(
            results, start=1
        ):
            context_parts.append(
                f"[Fuente {index}]\n"
                f"Documento: {result['source']}\n"
                f"Pagina: {result['page']}\n"
                f"Contenido: {result['text']}"
            )

        context = "\n\n".join(context_parts)

        answer = (
            "Informacion recuperada de los documentos:\n\n"
            + context
        )

        sources = [
            {
                "document": result["source"],
                "page": result["page"],
                "chunk_id": result["chunk_id"],
                "similarity": round(
                    result["score"], 4
                )
            }
            for result in results
        ]

        return {
            "question": question,
            "answer": answer,
            "context": context,
            "sources": sources,
            "retrieved_chunks": len(results)
        }
