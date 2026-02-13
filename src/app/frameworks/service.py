from datetime import datetime, timezone
from typing import Any

import ulid

from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name
from app.frameworks.schemas import FrameworkCreate, FrameworkResponse, FrameworkUpdate


# Built-in templates from the spec
BUILTIN_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl-technical",
        "name": "Technical Interview",
        "type": "technical",
        "is_template": True,
        "competencies": [
            {"name": "Technical Depth", "weight": 30, "description": "Core technology mastery, tradeoff awareness", "behavioral_anchors": {"1": "No relevant knowledge", "3": "Adequate understanding", "5": "Expert-level, explains nuances unprompted"}},
            {"name": "Problem Solving", "weight": 25, "description": "Structured decomposition, algorithm design", "behavioral_anchors": {"1": "Cannot decompose problems", "3": "Follows standard approaches", "5": "Systematic, considers multiple approaches, optimizes"}},
            {"name": "System Design", "weight": 20, "description": "Scalability, distributed systems thinking", "behavioral_anchors": {"1": "No systems thinking", "3": "Designs basic systems", "5": "Production-grade, anticipates failures, scaling strategy"}},
            {"name": "Code Quality", "weight": 15, "description": "Clean code, testing, debugging methodology", "behavioral_anchors": {"1": "Messy, untestable code", "3": "Readable code with some tests", "5": "Clean, testable, proactive testing strategy"}},
            {"name": "Communication", "weight": 10, "description": "Technical explanation clarity", "behavioral_anchors": {"1": "Cannot explain concepts", "3": "Explains when prompted", "5": "Explains complex concepts simply, great clarifying questions"}},
        ],
    },
    {
        "id": "tpl-behavioral",
        "name": "Behavioral Interview",
        "type": "behavioral",
        "is_template": True,
        "competencies": [
            {"name": "Leadership", "weight": 25, "description": "Initiative, influence, decision-making", "behavioral_anchors": {"1": "Avoids ownership", "3": "Leads within team", "5": "Leads cross-functional, influences without authority"}},
            {"name": "Collaboration", "weight": 25, "description": "Teamwork, conflict resolution", "behavioral_anchors": {"1": "Works in isolation", "3": "Cooperates when asked", "5": "Builds bridges, resolves conflicts constructively"}},
            {"name": "Adaptability", "weight": 20, "description": "Change response, learning agility", "behavioral_anchors": {"1": "Resists change", "3": "Adapts when required", "5": "Thrives in ambiguity, learns rapidly"}},
            {"name": "Impact & Results", "weight": 20, "description": "Ownership, measurable outcomes", "behavioral_anchors": {"1": "No measurable outcomes", "3": "Meets expectations", "5": "Quantifies impact, delivers above expectations"}},
            {"name": "Communication", "weight": 10, "description": "Clarity, STAR usage, self-awareness", "behavioral_anchors": {"1": "Unclear, rambling", "3": "Structured when prompted", "5": "Perfect clarity, natural STAR, honest self-reflection"}},
        ],
    },
]


class FrameworkService:
    def __init__(self, repo: Repository):
        self.repo = repo
        self.table = get_prep_table_name()

    def create(self, org_id: str, data: FrameworkCreate) -> FrameworkResponse:
        fw_id = str(ulid.new())
        now = datetime.now(timezone.utc).isoformat()
        item = {
            "PK": keys.pk_org(org_id),
            "SK": keys.sk_framework(fw_id),
            "GSI1PK": keys.gsi1pk_type(data.type),
            "id": fw_id,
            "org_id": org_id,
            "name": data.name,
            "type": data.type,
            "competencies": [c.model_dump() for c in data.competencies],
            "is_template": False,
            "created_at": now,
            "updated_at": now,
        }
        self.repo.put(self.table, item)
        return self._to_response(item)

    def get(self, org_id: str, framework_id: str) -> FrameworkResponse:
        # Check built-in templates first
        for tpl in BUILTIN_TEMPLATES:
            if tpl["id"] == framework_id:
                return self._template_to_response(tpl)
        item = self.repo.get_or_raise(
            self.table,
            keys.pk_org(org_id),
            keys.sk_framework(framework_id),
            resource="Framework",
        )
        return self._to_response(item)

    def list(
        self, org_id: str, limit: int = 20, cursor: str | None = None, fw_type: str | None = None
    ) -> tuple[list[FrameworkResponse], str | None]:
        # Always include built-in templates at the top
        templates = [self._template_to_response(t) for t in BUILTIN_TEMPLATES]
        if fw_type:
            templates = [t for t in templates if t.type == fw_type]

        items, next_cursor = self.repo.query(
            self.table, keys.pk_org(org_id), sk_prefix="FW#", limit=limit, cursor=cursor
        )
        custom = [self._to_response(i) for i in items]
        return templates + custom, next_cursor

    def update(self, org_id: str, framework_id: str, data: FrameworkUpdate) -> FrameworkResponse:
        updates: dict = {}
        if data.name is not None:
            updates["name"] = data.name
        if data.competencies is not None:
            updates["competencies"] = [c.model_dump() for c in data.competencies]
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        item = self.repo.update(
            self.table, keys.pk_org(org_id), keys.sk_framework(framework_id), updates
        )
        return self._to_response(item)

    def _to_response(self, item: dict) -> FrameworkResponse:
        return FrameworkResponse(
            id=item["id"],
            org_id=item.get("org_id", ""),
            name=item["name"],
            type=item["type"],
            competencies=item.get("competencies", []),
            is_template=item.get("is_template", False),
            created_at=item["created_at"],
            updated_at=item["updated_at"],
        )

    def _template_to_response(self, tpl: dict) -> FrameworkResponse:
        return FrameworkResponse(
            id=tpl["id"],
            org_id="system",
            name=tpl["name"],
            type=tpl["type"],
            competencies=tpl["competencies"],
            is_template=True,
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
        )
