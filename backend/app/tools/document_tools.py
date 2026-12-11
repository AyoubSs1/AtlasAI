from langchain.tools import tool
from langchain_core.tools import BaseTool

from app.repositories.document_repository import DocumentMatch
from app.services.document_service import DocumentService


def build_document_search_tool(service: DocumentService) -> BaseTool:
    @tool
    def search_documents(question: str) -> list[DocumentMatch]:
        """Find relevant passages in the indexed documents with their source locations."""
        return service.search(question)

    return search_documents
