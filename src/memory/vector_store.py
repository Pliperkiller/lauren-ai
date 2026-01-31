"""Vector store using ChromaDB for semantic code search."""

import hashlib
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from loguru import logger
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer


class CodeChunk(BaseModel):
    """A chunk of code for indexing."""

    content: str
    file_path: str
    line_start: int
    line_end: int
    chunk_index: int
    chunk_type: str  # function, class, module, comment
    language: str = "python"

    @property
    def content_hash(self) -> str:
        """Get hash of content."""
        return hashlib.sha256(self.content.encode()).hexdigest()

    @property
    def vector_id(self) -> str:
        """Get unique vector ID."""
        return f"{self.file_path}:{self.chunk_index}:{self.content_hash[:8]}"


class SearchResult(BaseModel):
    """Search result from vector store."""

    content: str
    file_path: str
    line_start: int
    line_end: int
    similarity: float
    metadata: dict[str, Any]


class VectorStore:
    """Vector store for semantic code search using ChromaDB."""

    def __init__(self, persist_directory: str | None = None):
        """
        Initialize vector store.

        Args:
            persist_directory: Directory to persist ChromaDB data
        """
        if persist_directory is None:
            persist_directory = str(Path.home() / ".ai-agent" / "vectordb")

        # Ensure directory exists
        Path(persist_directory).mkdir(parents=True, exist_ok=True)

        self.persist_directory = persist_directory

        # Initialize ChromaDB client
        self.client = chromadb.Client(
            Settings(
                persist_directory=persist_directory,
                anonymized_telemetry=False,
            )
        )

        # Initialize embedding model (local, no API needed)
        logger.info("Loading embedding model (this may take a moment)...")
        try:
            # Try loading with local files only first (faster, works offline)
            self.embedder = SentenceTransformer(
                "all-MiniLM-L6-v2",
                local_files_only=True
            )
        except Exception:
            # If not cached locally, try downloading
            logger.info("Model not cached, attempting download...")
            self.embedder = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info(f"Initialized VectorStore at: {persist_directory}")

    def get_or_create_collection(self, project_name: str):
        """
        Get or create collection for a project.

        Args:
            project_name: Name of the project

        Returns:
            ChromaDB collection
        """
        # Sanitize project name for collection name
        collection_name = f"project_{project_name.replace('/', '_').replace(' ', '_')}"

        try:
            collection = self.client.get_collection(name=collection_name)
            logger.debug(f"Using existing collection: {collection_name}")
        except Exception:
            collection = self.client.create_collection(
                name=collection_name,
                metadata={"project_name": project_name},
            )
            logger.info(f"Created new collection: {collection_name}")

        return collection

    def index_chunks(
        self, project_name: str, chunks: list[CodeChunk], batch_size: int = 100
    ) -> int:
        """
        Index code chunks in vector store.

        Args:
            project_name: Name of the project
            chunks: List of code chunks to index
            batch_size: Batch size for indexing

        Returns:
            Number of chunks indexed
        """
        if not chunks:
            return 0

        collection = self.get_or_create_collection(project_name)

        indexed = 0
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]

            # Prepare data for batch
            contents = [chunk.content for chunk in batch]
            ids = [chunk.vector_id for chunk in batch]
            metadatas = [
                {
                    "file_path": chunk.file_path,
                    "line_start": chunk.line_start,
                    "line_end": chunk.line_end,
                    "chunk_type": chunk.chunk_type,
                    "language": chunk.language,
                }
                for chunk in batch
            ]

            # Generate embeddings
            embeddings = self.embedder.encode(contents).tolist()

            # Add to collection
            try:
                collection.add(
                    embeddings=embeddings,
                    documents=contents,
                    metadatas=metadatas,
                    ids=ids,
                )
                indexed += len(batch)
                logger.debug(f"Indexed batch of {len(batch)} chunks")
            except Exception as e:
                logger.error(f"Error indexing batch: {e}")
                # Try to add individually to identify problematic chunks
                for j, chunk in enumerate(batch):
                    try:
                        collection.add(
                            embeddings=[embeddings[j]],
                            documents=[contents[j]],
                            metadatas=[metadatas[j]],
                            ids=[ids[j]],
                        )
                        indexed += 1
                    except Exception as e2:
                        logger.warning(
                            f"Failed to index chunk {chunk.vector_id}: {e2}"
                        )

        logger.info(f"Indexed {indexed}/{len(chunks)} chunks for {project_name}")
        return indexed

    def search_similar(
        self,
        project_name: str,
        query: str,
        top_k: int = 5,
        filter_file: str | None = None,
        filter_type: str | None = None,
    ) -> list[SearchResult]:
        """
        Search for similar code chunks.

        Args:
            project_name: Name of the project
            query: Search query
            top_k: Number of results to return
            filter_file: Optional file path filter
            filter_type: Optional chunk type filter

        Returns:
            List of search results
        """
        try:
            collection = self.get_or_create_collection(project_name)
        except Exception as e:
            logger.error(f"Error accessing collection: {e}")
            return []

        # Check if collection is empty
        if collection.count() == 0:
            logger.debug(f"Collection for {project_name} is empty (not indexed yet)")
            return []

        # Generate query embedding
        query_embedding = self.embedder.encode([query])[0].tolist()

        # Build where filter
        where = {}
        if filter_file:
            where["file_path"] = filter_file
        if filter_type:
            where["chunk_type"] = filter_type

        # Search
        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(top_k, collection.count()),
                where=where if where else None,
            )

            # Parse results
            search_results = []
            if results and results["documents"] and results["documents"][0]:
                for i, doc in enumerate(results["documents"][0]):
                    metadata = results["metadatas"][0][i]
                    distance = results["distances"][0][i] if "distances" in results else 0

                    # Convert distance to similarity (lower distance = higher similarity)
                    similarity = 1.0 / (1.0 + distance)

                    search_results.append(
                        SearchResult(
                            content=doc,
                            file_path=metadata.get("file_path", ""),
                            line_start=metadata.get("line_start", 0),
                            line_end=metadata.get("line_end", 0),
                            similarity=similarity,
                            metadata=metadata,
                        )
                    )

            return search_results

        except Exception as e:
            logger.error(f"Error searching: {e}")
            return []

    def delete_file_chunks(self, project_name: str, file_path: str) -> int:
        """
        Delete all chunks from a specific file.

        Args:
            project_name: Name of the project
            file_path: Path to file

        Returns:
            Number of chunks deleted
        """
        try:
            collection = self.get_or_create_collection(project_name)

            # Get all chunks for this file
            results = collection.get(where={"file_path": file_path})

            if results and results["ids"]:
                # Delete by IDs
                collection.delete(ids=results["ids"])
                deleted = len(results["ids"])
                logger.info(f"Deleted {deleted} chunks from {file_path}")
                return deleted

            return 0

        except Exception as e:
            logger.error(f"Error deleting chunks: {e}")
            return 0

    def clear_project(self, project_name: str) -> bool:
        """
        Clear all data for a project.

        Args:
            project_name: Name of the project

        Returns:
            True if successful
        """
        collection_name = f"project_{project_name.replace('/', '_').replace(' ', '_')}"

        try:
            self.client.delete_collection(name=collection_name)
            logger.info(f"Cleared collection: {collection_name}")
            return True
        except Exception as e:
            logger.error(f"Error clearing collection: {e}")
            return False

    def get_collection_stats(self, project_name: str) -> dict[str, Any]:
        """
        Get statistics for a project's collection.

        Args:
            project_name: Name of the project

        Returns:
            Dictionary with statistics
        """
        try:
            collection = self.get_or_create_collection(project_name)

            count = collection.count()

            # Get sample to analyze types
            sample = collection.get(limit=min(100, count))

            chunk_types = {}
            if sample and sample["metadatas"]:
                for metadata in sample["metadatas"]:
                    chunk_type = metadata.get("chunk_type", "unknown")
                    chunk_types[chunk_type] = chunk_types.get(chunk_type, 0) + 1

            return {
                "total_chunks": count,
                "chunk_types": chunk_types,
                "collection_name": collection.name,
            }

        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {"total_chunks": 0, "chunk_types": {}, "error": str(e)}
