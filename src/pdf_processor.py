import fitz


def extract_and_chunk_pdf(
    pdf_bytes: bytes,
    chunk_size: int = 500,
    overlap: int = 50
):
    if not pdf_bytes:
        raise ValueError("El PDF esta vacio.")

    if chunk_size <= 0:
        raise ValueError("chunk_size debe ser positivo.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("El overlap debe ser menor que chunk_size.")

    try:
        doc = fitz.open(
            stream=pdf_bytes,
            filetype="pdf"
        )
    except Exception as error:
        raise ValueError(
            f"No se pudo abrir el PDF: {error}"
        )

    chunks = []
    chunk_id = 0
    step = chunk_size - overlap

    try:
        for page_num, page in enumerate(doc, start=1):

            text = page.get_text("text").strip()

            if not text:
                continue

            words = text.split()

            for i in range(0, len(words), step):

                fragment = " ".join(
                    words[i:i + chunk_size]
                )

                if fragment.strip():

                    chunks.append({
                        "chunk_id": f"c_{chunk_id}",
                        "page": page_num,
                        "text": fragment
                    })

                    chunk_id += 1

    finally:
        doc.close()

    return chunks
