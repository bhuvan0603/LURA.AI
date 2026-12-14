
import csv
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pymupdf
from PIL import Image
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter


class DocumentLoader:
    def __init__(self, chunk_size: int = 300, chunk_overlap: int = 50):
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        self._ocr_engine = None

    # -------------------------------------
    # COMMON HELPERS
    # -------------------------------------

    def _make_document(
        self,
        text: str,
        source: str,
        file_type: str,
        **extra_metadata: Any,
    ) -> Dict[str, Any]:
        metadata = {
            "source": source,
            "file_type": file_type,
            "page": None,
        }
        metadata.update(extra_metadata)

        return {
            "text": text,
            "metadata": metadata,
        }

    def _get_ocr_engine(self):
        if self._ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR

            print("[Document Loader] Initializing RapidOCR...")
            self._ocr_engine = RapidOCR()

        return self._ocr_engine

    def _extract_image_ocr(self, image: Image.Image) -> str:
        try:
            ocr = self._get_ocr_engine()

            image_array = np.array(image.convert("RGB"))
            result, _ = ocr(image_array)

            if not result:
                return ""

            lines = [
                item[1]
                for item in result
                if len(item) > 1 and item[1].strip()
            ]

            return "\n".join(lines)

        except Exception as error:
            print(f"[Document Loader] Image OCR failed: {error}")
            return ""

    # -------------------------------------
    # TEXT FILES
    # -------------------------------------

    def load_txt(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        text = None

        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = path.read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            raise ValueError("Could not decode the text file.")

        return [
            self._make_document(
                text,
                path.name,
                path.suffix.lower().lstrip("."),
            )
        ]

    # -------------------------------------
    # CSV FILES
    # -------------------------------------

    def load_csv(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        rows = []

        try:
            with path.open(
                "r",
                encoding="utf-8-sig",
                newline="",
            ) as file:
                reader = csv.reader(file)

                for row in reader:
                    values = [str(value).strip() for value in row]

                    if any(values):
                        rows.append(" | ".join(values))

        except UnicodeDecodeError:
            raise ValueError("Could not decode the CSV file.")

        text = "\n".join(rows)

        return [
            self._make_document(text, path.name, "csv")
        ]

    # -------------------------------------
    # PDF FILES
    # -------------------------------------

    def _extract_ocr_text(self, page) -> str:
        try:
            pixmap = page.get_pixmap(dpi=200, alpha=False)

            image_array = np.frombuffer(
                pixmap.samples,
                dtype=np.uint8,
            ).reshape(
                pixmap.height,
                pixmap.width,
                pixmap.n,
            )

            result, _ = self._get_ocr_engine()(image_array)

            if not result:
                return ""

            return "\n".join(
                item[1]
                for item in result
                if len(item) > 1 and item[1].strip()
            )

        except Exception as error:
            print(f"[Document Loader] PDF OCR failed: {error}")
            return ""

    def load_pdf(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        with path.open("rb") as file:
            if not file.read(5).startswith(b"%PDF-"):
                raise ValueError(
                    "This file is not a valid PDF. Please upload a genuine PDF file."
                )

        try:
            reader = PdfReader(str(path))
            pdf_document = pymupdf.open(str(path))
        except Exception as error:
            raise ValueError(
                f"Could not open this PDF file: {error}"
            ) from error

        documents = []

        try:
            for page_number, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""

                if len(text.strip()) < 200:
                    print(
                        f"[Document Loader] Page {page_number}: "
                        "Trying OCR..."
                    )

                    if page_number <= len(pdf_document):
                        ocr_text = self._extract_ocr_text(
                            pdf_document[page_number - 1]
                        )

                        if ocr_text.strip():
                            text = ocr_text

                if text.strip():
                    documents.append(
                        self._make_document(
                            text,
                            path.name,
                            "pdf",
                            page=page_number,
                        )
                    )

        finally:
            pdf_document.close()

        return documents

    # -------------------------------------
    # WORD DOCUMENTS
    # -------------------------------------

    def load_docx(self, file_path: str) -> List[Dict[str, Any]]:
        from docx import Document

        path = Path(file_path)
        document = Document(str(path))

        content = []

        for paragraph in document.paragraphs:
            if paragraph.text.strip():
                content.append(paragraph.text.strip())

        for table in document.tables:
            for row in table.rows:
                cells = [
                    cell.text.strip()
                    for cell in row.cells
                ]

                if any(cells):
                    content.append(" | ".join(cells))

        return [
            self._make_document(
                "\n".join(content),
                path.name,
                "docx",
            )
        ]

    # -------------------------------------
    # EXCEL WORKBOOKS
    # -------------------------------------

    def load_xlsx(self, file_path: str) -> List[Dict[str, Any]]:
        from openpyxl import load_workbook

        path = Path(file_path)

        workbook = load_workbook(
            filename=str(path),
            read_only=True,
            data_only=True,
        )

        documents = []

        try:
            for worksheet in workbook.worksheets:
                rows = []

                for row in worksheet.iter_rows(values_only=True):
                    values = [
                        str(value).strip()
                        for value in row
                        if value is not None
                    ]

                    if values:
                        rows.append(" | ".join(values))

                text = "\n".join(rows)

                if text.strip():
                    documents.append(
                        self._make_document(
                            text,
                            path.name,
                            "xlsx",
                            sheet=worksheet.title,
                        )
                    )

        finally:
            workbook.close()

        return documents

    def load_xls(self, file_path: str) -> List[Dict[str, Any]]:
        import xlrd

        path = Path(file_path)
        workbook = xlrd.open_workbook(str(path))

        documents = []

        for worksheet in workbook.sheets():
            rows = []

            for row_index in range(worksheet.nrows):
                values = [
                    str(value).strip()
                    for value in worksheet.row_values(row_index)
                    if str(value).strip()
                ]

                if values:
                    rows.append(" | ".join(values))

            text = "\n".join(rows)

            if text.strip():
                documents.append(
                    self._make_document(
                        text,
                        path.name,
                        "xls",
                        sheet=worksheet.name,
                    )
                )

        return documents

    # -------------------------------------
    # POWERPOINT PRESENTATIONS
    # -------------------------------------

    def load_pptx(self, file_path: str) -> List[Dict[str, Any]]:
        from pptx import Presentation

        path = Path(file_path)
        presentation = Presentation(str(path))

        documents = []

        for slide_number, slide in enumerate(
            presentation.slides,
            start=1,
        ):
            content = []

            for shape in slide.shapes:
                if shape.has_text_frame:
                    text = shape.text.strip()

                    if text:
                        content.append(text)

                if shape.has_table:
                    for row in shape.table.rows:
                        cells = [
                            cell.text.strip()
                            for cell in row.cells
                        ]

                        if any(cells):
                            content.append(" | ".join(cells))

            slide_text = "\n".join(content)

            if slide_text.strip():
                documents.append(
                    self._make_document(
                        slide_text,
                        path.name,
                        "pptx",
                        slide=slide_number,
                    )
                )

        return documents

    # -------------------------------------
    # IMAGE FILES
    # -------------------------------------

    def load_image(self, file_path: str) -> List[Dict[str, Any]]:
        path = Path(file_path)

        try:
            with Image.open(path) as image:
                image.verify()

            with Image.open(path) as image:
                text = self._extract_image_ocr(image)

        except Exception as error:
            raise ValueError(
                f"Could not read this image file: {error}"
            ) from error

        if not text.strip():
            raise ValueError(
                "No readable text was found in this image."
            )

        return [
            self._make_document(
                text,
                path.name,
                path.suffix.lower().lstrip("."),
            )
        ]

    # -------------------------------------
    # LEGACY OFFICE FILES
    # Requires LibreOffice installed
    # -------------------------------------

    def load_legacy_office_file(
        self,
        file_path: str,
    ) -> List[Dict[str, Any]]:
        path = Path(file_path)

        libreoffice = (
            shutil.which("libreoffice")
            or shutil.which("soffice")
        )

        if not libreoffice:
            raise ValueError(
                f"{path.suffix.upper()} files require LibreOffice "
                "to be installed on the server. Please convert this "
                "file to DOCX or PPTX and upload it again."
            )

        with tempfile.TemporaryDirectory() as temp_directory:
            try:
                subprocess.run(
                    [
                        libreoffice,
                        "--headless",
                        "--convert-to",
                        "txt:Text",
                        "--outdir",
                        temp_directory,
                        str(path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )

            except Exception as error:
                raise ValueError(
                    f"Could not convert this legacy Office file: {error}"
                ) from error

            converted_file = (
                Path(temp_directory) / f"{path.stem}.txt"
            )

            if not converted_file.exists():
                raise ValueError(
                    "Office conversion did not produce readable text."
                )

            text = converted_file.read_text(
                encoding="utf-8",
                errors="replace",
            )

        return [
            self._make_document(
                text,
                path.name,
                path.suffix.lower().lstrip("."),
            )
        ]

    # -------------------------------------
    # DOCUMENT SPLITTING
    # -------------------------------------

    def split_documents(
        self,
        documents: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        chunks = []

        for document in documents:
            text = document["text"].strip()

            if not text:
                continue

            split_texts = self.splitter.split_text(text)

            for chunk in split_texts:
                chunks.append(
                    {
                        "text": chunk,
                        "metadata": document["metadata"].copy(),
                    }
                )

        return chunks

    # -------------------------------------
    # MAIN LOADER
    # -------------------------------------

    def load_and_split(
        self,
        file_path: str,
    ) -> List[Dict[str, Any]]:
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"Document not found: {file_path}"
            )

        extension = path.suffix.lower()

        loaders = {
            ".txt": self.load_txt,
            ".md": self.load_txt,
            ".csv": self.load_csv,
            ".pdf": self.load_pdf,
            ".docx": self.load_docx,
            ".xlsx": self.load_xlsx,
            ".xls": self.load_xls,
            ".pptx": self.load_pptx,
            ".jpg": self.load_image,
            ".jpeg": self.load_image,
            ".png": self.load_image,
            ".doc": self.load_legacy_office_file,
            ".ppt": self.load_legacy_office_file,
        }

        loader = loaders.get(extension)

        if loader is None:
            raise ValueError(
                f"Unsupported file type: {extension}"
            )

        documents = loader(str(path))

        if not documents:
            raise ValueError(
                "No readable text could be extracted from this file."
            )

        chunks = self.split_documents(documents)

        if not chunks:
            raise ValueError(
                "The file contains no readable text to index."
            )

        return chunks
