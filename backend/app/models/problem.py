"""
Things going wrong on the site, for the webmaster's alert emails
(docs/common/specs/problem-alerts/plan.md). One row per kind of problem.
"""

from sqlalchemy import Boolean, Column, DateTime, Integer, String

from app.database import Base


class Problem(Base):
    """
    A kind of failure, counted since it started. Times are UTC.

    The row is reused if the problem comes back after it was resolved.
    """

    __tablename__ = "problems"

    id = Column(Integer, primary_key=True)
    # What makes it the same problem again (see problem_alerts.describe)
    key = Column(String, nullable=False, unique=True)
    # The scheduled job that failed or is overdue, if it's about one
    job_id = Column(String, nullable=True, index=True)
    # Whether the job hasn't run when it should have, rather than failed
    overdue = Column(Boolean, nullable=False, default=False)
    # The latest failure, with personal details removed
    message = Column(String, nullable=False)
    # How long to wait before emailing, a key of problem_alerts.PATIENCE
    patience = Column(String, nullable=False)
    count = Column(Integer, nullable=False, default=1)
    first_seen_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, nullable=False)
    # When the webmaster was last emailed about it; null if never
    emailed_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
