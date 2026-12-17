"""Data models for the embeddable Ominis Verification Engine."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping

SCHEMA = "ominis.verification/1"


@dataclass(frozen=True)
class Source:
    """A custom username/profile source for embedded integrations.

    ``url`` is a profile URL template using ``{u}`` or ``{username}``
    placeholders (for example ``https://example.org/@{u}``).  Passing
    :class:`Source` objects to :class:`~ominis_engine.VerificationEngine`
    supplies both the template and its platform metadata.
    """

    name: str
    url: str
    category: str = "custom"
    reliable: bool = True

    def meta(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "url": self.url,
            "category": self.category,
            "group": "custom",
            "reliable": bool(self.reliable),
            "search_url": None,
        }


@dataclass
class ProfileFinding:
    """Normalised confirmed-profile row returned by the embeddable engine."""

    platform: str
    url: str
    handle: str = ""
    signal: str = "profile_match"
    match: str = ""
    detail: str = ""
    confidence: int = 0
    status: int = 0
    matched: bool = True
    account_verified: bool = False
    title: str = ""
    description: str = ""
    display_name: str = ""
    bio: str = ""
    avatar_url: str = ""
    has_pfp: bool | None = None
    pfp_status: str = ""
    pfp_reason: str = ""
    pfp_width: int | None = None
    pfp_height: int | None = None
    user_id: str = ""
    followers: int | None = None
    following: int | None = None
    join_date: str = ""
    location: str = ""
    external_links: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    social_handles: dict[str, str] = field(default_factory=dict)
    engine: str = ""
    source: str = ""
    source_engines: list[str] = field(default_factory=list)
    fetched_at: str = ""
    content_sha256: str = ""

    @classmethod
    def from_hit(cls, hit: Any) -> "ProfileFinding":
        return cls(
            platform=str(getattr(hit, "platform", "") or ""),
            url=str(getattr(hit, "url", "") or ""),
            handle=str(getattr(hit, "handle", "") or ""),
            signal=str(getattr(hit, "signal", "") or (
                "profile_match" if getattr(hit, "matched", False) else
                ("error" if getattr(hit, "error", "") else "not_found"))),
            match=str(getattr(hit, "match", "") or ""),
            detail=str(getattr(hit, "detail", "") or ""),
            confidence=int(getattr(hit, "confidence", 0) or 0),
            status=int(getattr(hit, "status", 0) or 0),
            matched=bool(getattr(hit, "matched", False)),
            account_verified=bool(getattr(hit, "verified", False)),
            title=str(getattr(hit, "title", "") or ""),
            description=str(getattr(hit, "description", "") or ""),
            display_name=str(getattr(hit, "display_name", "") or ""),
            bio=str(getattr(hit, "bio", "") or ""),
            avatar_url=str(getattr(hit, "avatar_url", "") or ""),
            has_pfp=getattr(hit, "has_pfp", None),
            pfp_status=str(getattr(hit, "pfp_status", "") or ""),
            pfp_reason=str(getattr(hit, "pfp_reason", "") or ""),
            pfp_width=getattr(hit, "pfp_width", None),
            pfp_height=getattr(hit, "pfp_height", None),
            user_id=str(getattr(hit, "user_id", "") or ""),
            followers=getattr(hit, "followers", None),
            following=getattr(hit, "following", None),
            join_date=str(getattr(hit, "join_date", "") or ""),
            location=str(getattr(hit, "location", "") or ""),
            external_links=list(getattr(hit, "external_links", None) or []),
            emails=list(getattr(hit, "emails", None) or []),
            social_handles=dict(getattr(hit, "social_handles", None) or {}),
            engine=str(getattr(hit, "engine", "") or ""),
            source=str(getattr(hit, "source", "") or ""),
            source_engines=list(getattr(hit, "source_engines", None) or []),
            fetched_at=str(getattr(hit, "fetched_at", "") or ""),
            content_sha256=str(getattr(hit, "content_sha256", "") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VerificationResult:
    """Stable, integration-friendly result wrapper around a verification run."""

    username: str
    profiles: list[ProfileFinding] = field(default_factory=list)
    clusters: list[dict[str, Any]] = field(default_factory=list)
    pivots: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    detections: dict[str, Any] = field(default_factory=dict)
    errors: list[dict[str, Any]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    engines_queried: list[str] = field(default_factory=list)
    started: str = ""
    finished: str = ""
    schema: str = SCHEMA
    raw_report: Any = field(default=None, repr=False, compare=False)
    plugin_findings: list[dict[str, Any]] = field(default_factory=list)

    @property
    def found(self) -> list[ProfileFinding]:
        return list(self.profiles)

    @classmethod
    def from_report(cls, report: Any,
                    plugin_findings: list[dict[str, Any]] | None = None
                    ) -> "VerificationResult":
        profiles = [ProfileFinding.from_hit(hit)
                    for hit in getattr(report, "found", []) or []]
        errors = []
        for hit in getattr(report, "errors", []) or []:
            errors.append({
                "url": str(getattr(hit, "url", "") or ""),
                "platform": str(getattr(hit, "platform", "") or ""),
                "status": int(getattr(hit, "status", 0) or 0),
                "error": str(getattr(hit, "error", "") or ""),
                "detail": str(getattr(hit, "detail", "") or ""),
            })
        return cls(
            username=str(getattr(report, "username", "") or ""),
            profiles=profiles,
            clusters=list(getattr(report, "clusters", None) or []),
            pivots=list(getattr(report, "pivots", None) or []),
            summary=dict(report.summary()) if hasattr(report, "summary") else {},
            detections=dict(report.detections())
            if hasattr(report, "detections") else {},
            errors=errors,
            failures=list(getattr(report, "failures", None) or []),
            notes=list(getattr(report, "notes", None) or []),
            engines_queried=list(getattr(report, "engines_queried", None) or []),
            started=str(getattr(report, "started", "") or ""),
            finished=str(getattr(report, "finished", "") or ""),
            raw_report=report,
            plugin_findings=list(plugin_findings or []),
        )

    def to_dict(self, include_all: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "schema": self.schema,
            "engine": "ominis-verification-engine",
            "username": self.username,
            "query": self.username,
            "started": self.started,
            "finished": self.finished,
            "summary": dict(self.summary),
            "signal_counts": dict(self.summary.get("signal_counts") or {}),
            "detections": dict(self.detections),
            "profiles": [profile.to_dict() for profile in self.profiles],
            "clusters": list(self.clusters),
            "pivots": list(self.pivots),
            "errors": list(self.errors),
            "failures": list(self.failures),
            "notes": list(self.notes),
            "engines_queried": list(self.engines_queried),
            "plugin_findings": list(self.plugin_findings),
        }
        if include_all and self.raw_report is not None:
            raw = self.raw_report
            data["hits"] = [self._hit_payload(hit) for hit in raw.hits]
            data["records"] = data["hits"]
        return data

    @staticmethod
    def _hit_payload(hit: Any) -> dict[str, Any]:
        from ominis_src import username as username_mod
        return username_mod._hit_payload(hit)

    def to_json(self, *, include_all: bool = False, indent: int = 2) -> str:
        return json.dumps(self.to_dict(include_all=include_all), indent=indent,
                          ensure_ascii=False)

    def by_signal(self, signal: str) -> list[ProfileFinding]:
        wanted = str(signal or "").strip().lower()
        return [profile for profile in self.profiles
                if profile.signal.lower() == wanted]

    def write(self, out_dir: str, formats: tuple[str, ...] | list[str] = (
            "json", "md", "html", "txt", "csv", "jsonl"),
            include_all: bool = False) -> dict[str, str]:
        """Write standard Ominis report files and return ``{format: path}``."""
        if self.raw_report is None:
            raise ValueError("this result has no backing report to write")
        from ominis_src import username as username_mod
        return username_mod.write(self.raw_report, out_dir, formats,
                                  include_all=include_all)

    def map(self, fn: Any) -> list[Any]:
        """Map an integration callback over the confirmed profile findings."""
        return [fn(profile) for profile in self.profiles]
