"""
Whether caller ID works in the DJ studio, as the DJ pages report it
(docs/pass-giveaway/specs/caller-id/plan.md, decision 14). One row.
"""

from sqlalchemy import Column, DateTime, Integer, String

from app.database import Base


class StudioAgentStatus(Base):
    __tablename__ = "studio_agent_status"

    id = Column(Integer, primary_key=True)
    # The state the DJ pages report now ("ok", "agent_unreachable", ...)
    reported_state = Column(String, nullable=False, default="ok")
    # Since when they've reported it, and what they said about it
    reported_since = Column(DateTime, nullable=True)
    detail = Column(String, nullable=True)
    # The state the webmaster was last told about (after it lasted 5 minutes)
    notified_state = Column(String, nullable=False, default="ok")
    # The version of the studio agent the DJ pages last connected to
    agent_version = Column(String, nullable=True)
    last_report_at = Column(DateTime, nullable=True)
