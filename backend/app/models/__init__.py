# Import every model so Base.metadata (and Alembic autogenerate) sees them all.
from app.models.document import Document, DocStatus, Stage, SourceKind  # noqa: F401
from app.models.analysis import SourceSegment, AnalysisRun, Finding, Evidence, CrossAnalysis  # noqa: F401
from app.models.chat import ChatMessage  # noqa: F401
from app.models.usage import DailyUsage  # noqa: F401
from app.models.feedback import FindingFeedback  # noqa: F401
