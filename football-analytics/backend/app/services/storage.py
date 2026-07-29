"""Private input and revision artifact storage."""

from __future__ import annotations

from pathlib import Path

from ..settings import Settings


class AnalysisStorage:
    """Resolve safe per-analysis paths without exposing upload directories."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def input_dir(self, analysis_id: str) -> Path:
        """Return and create an analysis input directory."""
        path = self.settings.analyses_dir / analysis_id / "inputs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def revision_dir(self, analysis_id: str, revision: int) -> Path:
        """Return and create an immutable revision directory."""
        path = (
            self.settings.analyses_dir
            / analysis_id
            / "revisions"
            / str(revision)
        )
        path.mkdir(parents=True, exist_ok=True)
        return path

    def result_path(self, analysis_id: str, revision: int) -> Path:
        """Return the structured result path."""
        return self.revision_dir(analysis_id, revision) / "result.json"

    def report_path(self, analysis_id: str, revision: int) -> Path:
        """Return the Markdown report path."""
        return self.revision_dir(analysis_id, revision) / "report.md"

    def figure_path(self, analysis_id: str, revision: int, filename: str) -> Path:
        """Resolve a chart filename while preventing path traversal."""
        safe_name = Path(filename).name
        if safe_name != filename or not safe_name.endswith(".png"):
            raise ValueError("Invalid figure filename.")
        return self.revision_dir(analysis_id, revision) / "figures" / safe_name
