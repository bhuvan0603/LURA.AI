
from pathlib import Path
from typing import List, Dict, Any, Optional

import numpy as np
import pymupdf

from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter


class DocumentLoader:
    def __init__(
        self,
        chunk_size: int = 300,
        chunk_overlap: int = 50
    ):
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""]
        )

        # Initialize OCR only when a scanned page is encountered.
        self._ocr_engine = None

    def load_txt(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        text = path.read_text(encoding="utf-8")

        return [{
            "text": text,
            "metadata": {
                "source": path.name,
                "file_type": "txt",
                "page": None
            }
        }]

    def _get_ocr_engine(self):
        if self._ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR

            print("[Document Loader] Initializing RapidOCR...")
            self._ocr_engine = RapidOCR()

        return self._ocr_engine

    def _extract_ocr_text(self, page) -> str:
        try:
            ocr = self._get_ocr_engine()

            pixmap = page.get_pixmap(
                dpi=200,
                alpha=False
            )

            image_array = np.frombuffer(
                pixmap.samples,
                dtype=np.uint8
            ).reshape(
                pixmap.height,
                pixmap.width,
                pixmap.n
            )

            result, _ = ocr(image_array)

            if not result:
                return ""

            extracted_lines = [
                item[1]
                for item in result
                if len(item) > 1 and item[1].strip()
            ]

            return "\n".join(extracted_lines)

        except Exception as error:
            print(f"[Document Loader] OCR failed: {error}")
            return ""

    def load_pdf(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        reader = PdfReader(str(path))
        pymupdf_document = pymupdf.open(str(path))

        documents = []

        try:
            for page_number, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""

                # Short extracted text may contain only image filenames,
                # email headers, or URLs rather than actual document content.
                if len(text.strip()) < 200:
                    print(
                        f"[Document Loader] Page {page_number}: "
                        "Insufficient text. Trying OCR..."
                    )

                    if page_number <= len(pymupdf_document):
                        ocr_text = self._extract_ocr_text(
                            pymupdf_document[page_number - 1]
                        )

                        if ocr_text.strip():
                            text = ocr_text
                            print(
                                f"[Document Loader] Page {page_number}: "
                                "OCR extraction successful."
                            )
                        else:
                            print(
                                f"[Document Loader] Page {page_number}: "
                                "OCR found no additional text."
                            )

                if text.strip():
                    documents.append({
                        "text": text,
                        "metadata": {
                            "source": path.name,
                            "file_type": "pdf",
                            "page": page_number
                        }
                    })

        finally:
            pymupdf_document.close()

        return documents

    def split_documents(
        self,
        documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:

        chunks = []

        for document in documents:
            split_texts = self.splitter.split_text(
                document["text"]
            )

            for chunk in split_texts:
                chunks.append({
                    "text": chunk,
                    "metadata": document["metadata"].copy()
                })

        return chunks

    def load_and_split(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"Document not found: {file_path}"
            )

        extension = path.suffix.lower()

        if extension == ".txt":
            documents = self.load_txt(file_path)

        elif extension == ".pdf":
            documents = self.load_pdf(file_path)

        else:
            raise ValueError(
                f"Unsupported file type: {extension}"
            )

        return self.split_documents(documents)
