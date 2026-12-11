import argparse
import sys
from pathlib import Path

from groq import GroqError
from langchain_core.messages import HumanMessage
from sqlalchemy.exc import SQLAlchemyError

from app.agents.document_agent import build_document_agent
from app.database.base import Base
from app.database.connection import engine
from app.database.models.document import DocumentChunk, DocumentSource
from app.services.document_embeddings import EmbeddingError
from app.services.document_service import build_document_service
from app.services.document_text import DocumentExtractionError


def main() -> int:
    parser = argparse.ArgumentParser(description="Indexation et recherche documentaire AtlasAI.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Créer les tables de l’index documentaire.")
    ingest = commands.add_parser("ingest", help="Indexer un ou plusieurs fichiers locaux.")
    ingest.add_argument("files", nargs="+", type=Path)
    ask = commands.add_parser("ask", help="Poser une question sur les documents indexés.")
    ask.add_argument("question")
    args = parser.parse_args()

    try:
        if args.command == "init":
            Base.metadata.create_all(engine, tables=[DocumentSource.__table__, DocumentChunk.__table__])
            print("Index documentaire initialisé.")
        elif args.command == "ingest":
            service = build_document_service()
            for path in args.files:
                result = service.ingest(path)
                print(f"{result['source_name']} — {result['chunk_count']} passage(s) indexé(s).")
        else:
            messages = build_document_agent().invoke({
                "messages": [HumanMessage(content=args.question)]
            })["messages"]
            print(messages[-1].text)
    except (DocumentExtractionError, EmbeddingError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except (SQLAlchemyError, GroqError) as error:
        print(f"Service documentaire indisponible ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
