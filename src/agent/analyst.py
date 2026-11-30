"""Grounded AI Security Analyst Agent with configurable LLM and offline fallback."""

from collections import Counter
from dataclasses import dataclass
import json
from typing import Literal, Protocol, Sequence

import requests

from src.agent.retriever import EvidenceBundle, EvidenceFrame, EvidenceQuery, SQLiteEvidenceRetriever
from src.config import AppConfig, get_config
from src.context.zone_repository import FacilityZoneRepository
from src.database.repository import SQLiteRepository
from src.events.models import SecurityEventRecord
from src.indexing.aggregation import SessionAnalyticsService

AnalystMode = Literal["llm", "offline_fallback"]

SYSTEM_PROMPT = """You are SkyGuard AI, a strict, evidence-grounded drone security analyst.
Rules you MUST follow:
1. Use ONLY the provided JSON evidence from SQLite. Never invent frames, objects, events, timestamps, or zones.
2. Cite exact frame_ids, event_ids, and timestamps from the evidence.
3. Clearly distinguish AI object detections from verified security breaches. Never claim an object is suspicious solely because YOLO detected it.
4. If has_simulated_telemetry is true, explicitly state that drone GPS and zone assignments are simulated and do not verify real-world locations.
5. Do not count uncertain detections as confirmed detections.
6. If the evidence is empty or insufficient to answer the question, state that clearly.
7. When asked why an alert or security event was generated, cite the exact triggered_rule, explanation, object_labels, confidence_scores, frame_ids, and timestamps, and distinguish confirmed rule triggers from unverified real-world breaches.
8. Always distinguish Total Frame Detections (repeated observations across frames), Unique Tracked Objects (distinct track_ids scoped per session), and Untracked Detections. Never state that N frame detections mean N different physical objects."""


@dataclass(frozen=True)
class AnalystResponse:
    """Structured, evidence-grounded response produced by the AI Security Analyst."""

    answer: str
    referenced_event_ids: tuple[str, ...]
    referenced_frame_ids: tuple[str, ...]
    mode: AnalystMode = "offline_fallback"
    model_used: str = "deterministic-sqlite-fallback"
    evidence_frames: tuple[EvidenceFrame, ...] = ()
    evidence_events: tuple[SecurityEventRecord, ...] = ()
    has_simulated_telemetry: bool = False
    fallback_reason: str | None = None


class SecurityAnalystAgent(Protocol):
    """Interface for conversational and investigative security analysis."""

    def ask(self, question: str) -> AnalystResponse:
        """Answer an operator's security question using indexed telemetry and events."""
        ...


class LLMClient(Protocol):
    """Minimal protocol for pluggable LLM providers."""

    @property
    def model_name(self) -> str:
        ...

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        ...


class OpenAICompatibleLLMClient:
    """OpenAI Chat Completions REST client (no extra SDK required)."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini", timeout_sec: int = 20) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_sec

    @property
    def model_name(self) -> str:
        return self._model

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self._model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()


class GeminiLLMClient:
    """Google Gemini REST API client."""

    def __init__(
        self, api_key: str, model: str = "gemini-3.5-flash-lite", timeout_sec: int = 20
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_sec

    @property
    def model_name(self) -> str:
        return self._model

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        resp = requests.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self._api_key,
            },
            json={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        candidate = data["candidates"][0]
        text = str(candidate["content"]["parts"][0]["text"]).strip()
        if candidate.get("finishReason") == "MAX_TOKENS":
            text += "\n\n*(Note: Response was truncated at the output limit; showing highest-priority evidence.)*"
        return text


def _is_usable_key(value: str) -> bool:
    cleaned = value.strip()
    return bool(cleaned) and not cleaned.lower().startswith("your_")


def build_configured_llm_client(config: AppConfig) -> LLMClient | None:
    """Instantiate an LLM client from config if provider & key are available."""
    provider = config.llm_provider.lower()
    if provider == "offline":
        return None
    if provider in ("openai", "auto") and _is_usable_key(config.openai_api_key):
        return OpenAICompatibleLLMClient(
            api_key=config.openai_api_key,
            model=config.llm_model,
        )
    if provider in ("gemini", "auto") and _is_usable_key(config.google_api_key):
        if provider == "gemini" and config.llm_model and config.llm_model != "gpt-4o-mini":
            model = config.llm_model
        elif "gemini" in config.llm_model.lower():
            model = config.llm_model
        elif "gemini" in config.vlm_model.lower():
            model = config.vlm_model
        else:
            model = "gemini-3.5-flash-lite"
        return GeminiLLMClient(api_key=config.google_api_key, model=model)
    return None


class GroundedSecurityAnalystAgent:
    """SQLite-grounded Security Analyst Agent with configurable LLM & offline fallback."""

    def __init__(
        self,
        db_repository: SQLiteRepository,
        config: AppConfig | None = None,
        llm_client: LLMClient | None = None,
        retriever: SQLiteEvidenceRetriever | None = None,
    ) -> None:
        self.db_repository = db_repository
        self.config = config or get_config()
        self.retriever = retriever or SQLiteEvidenceRetriever(db_repository)
        self.llm_client: LLMClient | None = (
            llm_client if llm_client is not None else build_configured_llm_client(self.config)
        )

    def ask(
        self, question: str, session_id: str | None = None
    ) -> AnalystResponse:
        """Retrieve real SQLite evidence and answer using LLM or offline fallback."""
        cleaned = question.strip()
        if not cleaned:
            return AnalystResponse(
                answer="Please enter a question about your patrol videos, detections, or security events.",
                referenced_event_ids=(),
                referenced_frame_ids=(),
                mode="offline_fallback",
                model_used="deterministic-sqlite-fallback",
            )

        query = self._parse_question_to_query(cleaned, explicit_session_id=session_id)
        bundle = self.retriever.retrieve(query)
        bundle = self._apply_question_post_filters(cleaned, bundle)

        ref_frames = tuple(f.frame_id for f in bundle.frames)
        ref_events = tuple(e.event_id for e in bundle.events)

        if self.llm_client is not None:
            try:
                prompt = self._build_llm_user_prompt(cleaned, bundle)
                llm_answer = self.llm_client.generate(SYSTEM_PROMPT, prompt)
                return AnalystResponse(
                    answer=llm_answer,
                    referenced_event_ids=ref_events,
                    referenced_frame_ids=ref_frames,
                    mode="llm",
                    model_used=self.llm_client.model_name,
                    evidence_frames=tuple(bundle.frames),
                    evidence_events=tuple(bundle.events),
                    has_simulated_telemetry=bundle.has_simulated_telemetry,
                )
            except Exception as exc:
                fallback_text = self._build_offline_answer(cleaned, bundle)
                return AnalystResponse(
                    answer=fallback_text,
                    referenced_event_ids=ref_events,
                    referenced_frame_ids=ref_frames,
                    mode="offline_fallback",
                    model_used="deterministic-sqlite-fallback",
                    evidence_frames=tuple(bundle.frames),
                    evidence_events=tuple(bundle.events),
                    has_simulated_telemetry=bundle.has_simulated_telemetry,
                    fallback_reason=f"LLM unavailable ({exc.__class__.__name__}); used offline fallback.",
                )

        return AnalystResponse(
            answer=self._build_offline_answer(cleaned, bundle),
            referenced_event_ids=ref_events,
            referenced_frame_ids=ref_frames,
            mode="offline_fallback",
            model_used="deterministic-sqlite-fallback",
            evidence_frames=tuple(bundle.frames),
            evidence_events=tuple(bundle.events),
            has_simulated_telemetry=bundle.has_simulated_telemetry,
        )

    def _parse_question_to_query(
        self, question: str, explicit_session_id: str | None = None
    ) -> EvidenceQuery:
        q_lower = question.lower()
        target_session = explicit_session_id

        if target_session is None and "latest" in q_lower:
            sessions = self.db_repository.list_sessions()
            if sessions:
                target_session = sessions[0].session_id

        object_label = None
        for candidate in ("person", "truck", "car", "bus", "motorcycle", "bicycle"):
            if candidate in q_lower:
                object_label = candidate
                break
        if object_label is None and ("people" in q_lower or "pedestrian" in q_lower):
            object_label = "person"

        zone_repo = FacilityZoneRepository(self.db_repository)
        zone_names = [z.name for z in zone_repo.list_zones()]
        matched_zone = None
        for zname in zone_names:
            if zname.lower() in q_lower:
                matched_zone = zname
                break
        if matched_zone is None and "main gate" in q_lower:
            matched_zone = "Main Gate"

        return EvidenceQuery(
            session_id=target_session,
            object_label=object_label,
            zone=matched_zone,
            limit=25,
        )

    @staticmethod
    def _apply_question_post_filters(
        question: str, bundle: EvidenceBundle
    ) -> EvidenceBundle:
        q_lower = question.lower()
        frames = list(bundle.frames)
        events = list(bundle.events)

        if "vehicle" in q_lower and bundle.query.object_label is None:
            veh = {"car", "truck", "bus", "motorcycle", "bicycle"}
            frames = [
                f for f in frames if any(d.label.lower() in veh for d in f.detections)
            ]
            events = [
                e for e in events if any(lbl.lower() in veh for lbl in e.object_labels)
            ]

        if "restricted" in q_lower:
            events = [e for e in events if "RESTRICTED" in e.event_type]

        if "review" in q_lower or "suspicious" in q_lower:
            events = [e for e in events if e.status in ("NEW", "REVIEWING")]

        conf_cnt = sum(1 for f in frames for d in f.detections if not d.uncertain)
        unc_cnt = sum(1 for f in frames for d in f.detections if d.uncertain)

        return bundle.model_copy(
            update={
                "frames": frames,
                "events": events,
                "total_confident_detections": conf_cnt,
                "total_uncertain_detections": unc_cnt,
            }
        )

    @staticmethod
    def _build_llm_user_prompt(question: str, bundle: EvidenceBundle) -> str:
        vlm_frames = [f for f in bundle.frames if f.vlm_description]
        non_vlm_frames = [f for f in bundle.frames if not f.vlm_description]
        selected_frames = (vlm_frames[:8] + non_vlm_frames)[:15]
        selected_frames.sort(key=lambda f: (f.timestamp, -f.frame_number), reverse=True)

        tracked_dets_cnt = sum(
            1 for f in bundle.frames for d in f.detections if not d.uncertain and d.track_id is not None
        )
        untracked_dets_cnt = sum(
            1 for f in bundle.frames for d in f.detections if not d.uncertain and d.track_id is None
        )
        unique_tids = sorted(
            {d.track_id for f in bundle.frames for d in f.detections if not d.uncertain and d.track_id is not None}
        )
        session_scoped_unique = {
            (f.session_id, d.track_id)
            for f in bundle.frames
            for d in f.detections
            if not d.uncertain and d.track_id is not None
        }
        compact_evidence = {
            "sessions": [
                {"session_id": s.session_id, "name": s.name, "is_simulated": s.is_simulated}
                for s in bundle.sessions
            ],
            "has_simulated_telemetry": bundle.has_simulated_telemetry,
            "unique_tracked_objects_count": len(session_scoped_unique),
            "total_frame_detections": bundle.total_confident_detections,
            "total_uncertain_detections": bundle.total_uncertain_detections,
            "tracked_detections_count": tracked_dets_cnt,
            "untracked_detections_count": untracked_dets_cnt,
            "unique_track_ids": unique_tids,
            "frames": [
                {
                    "frame_id": f.frame_id,
                    "timestamp": f.timestamp,
                    "zone": f.zone,
                    "is_simulated_telemetry": f.is_simulated_telemetry,
                    "vlm_description": f.vlm_description,
                    "yolo_vlm_disagreement": f.yolo_vlm_disagreement,
                    "disagreement_note": f.disagreement_note,
                    "confident_detections": [
                        {"label": d.label, "confidence": d.confidence, "track_id": d.track_id}
                        for d in f.detections
                        if not d.uncertain
                    ],
                    "uncertain_detections": [
                        {"label": d.label, "confidence": d.confidence}
                        for d in f.detections
                        if d.uncertain
                    ],
                }
                for f in selected_frames
            ],
            "security_events": [
                {
                    "event_id": e.event_id,
                    "event_type": e.event_type,
                    "triggered_rule": e.triggered_rule,
                    "severity": e.severity,
                    "status": e.status,
                    "zone": e.zone,
                    "zone_source": e.zone_source,
                    "start_timestamp": e.start_timestamp,
                    "object_labels": e.object_labels,
                    "confidence_scores": e.confidence_scores,
                    "title": e.title,
                    "explanation": e.explanation,
                    "frame_ids": e.frame_ids,
                }
                for e in bundle.events[:15]
            ],
        }
        return (
            f"Operator Question: {question}\n\n"
            f"Retrieved SQLite Evidence:\n{json.dumps(compact_evidence, indent=2)}"
        )

    @staticmethod
    def _build_offline_answer(question: str, bundle: EvidenceBundle) -> str:
        if not bundle.frames and not bundle.events:
            return (
                "Insufficient evidence in SQLite to answer this question: "
                "no matching frames, detections, or security events were found."
            )

        lines: list[str] = []
        conf_counts: Counter[str] = Counter()
        for f in bundle.frames:
            for d in f.detections:
                if not d.uncertain:
                    conf_counts[d.label] += 1

        if bundle.frames:
            timestamps = sorted({f.timestamp for f in bundle.frames})
            zones = sorted({f.zone for f in bundle.frames})
            unique_tracks = {
                (f.session_id, d.track_id)
                for f in bundle.frames
                for d in f.detections
                if not d.uncertain and d.track_id is not None
            }
            untracked_cnt = sum(
                1
                for f in bundle.frames
                for d in f.detections
                if not d.uncertain and d.track_id is None
            )
            obj_summary = (
                ", ".join(f"{cnt} {lbl}" for lbl, cnt in sorted(conf_counts.items()))
                if conf_counts
                else "0 confident detections"
            )
            lines.append(
                f"Found **{len(bundle.frames)} matching frame(s)** across zone(s) "
                f"[{', '.join(zones)}] between `{timestamps[0]}` and `{timestamps[-1]}`: "
                f"**{len(unique_tracks)} unique tracked object(s)**, "
                f"**{bundle.total_confident_detections} total frame detection(s)** ({obj_summary}), "
                f"**{untracked_cnt} untracked detection(s)**, and "
                f"**{bundle.total_uncertain_detections} uncertain detection(s)**."
            )
            sample_fids = ", ".join(f.frame_id for f in bundle.frames[:5])
            lines.append(f"- **Cited Frame IDs:** `{sample_fids}`")

            vlm_frames = [f for f in bundle.frames if f.vlm_description]
            if vlm_frames:
                lines.append(
                    f"- **Visual Descriptions (VLM available for {len(vlm_frames)}/{len(bundle.frames)} frame(s)):**"
                )
                for vf in vlm_frames[:3]:
                    conflict_flag = (
                        f" **[CONFLICT: {vf.disagreement_note}]**"
                        if vf.yolo_vlm_disagreement and vf.disagreement_note
                        else ""
                    )
                    lines.append(
                        f"  - `{vf.frame_id}` ({vf.timestamp}): {vf.vlm_description}{conflict_flag}"
                    )
            else:
                lines.append(
                    "- *Note: No VLM visual descriptions are stored for these frames yet; "
                    "answering from YOLO detections, telemetry, and security events.*"
                )

        if bundle.events:
            needs_review = [e for e in bundle.events if e.status in ("NEW", "REVIEWING")]
            lines.append(
                f"Found **{len(bundle.events)} security event(s)** "
                f"({len(needs_review)} requiring human review):"
            )
            for ev in bundle.events[:5]:
                lines.append(
                    f"  - `{ev.event_id}` [{ev.severity} | {ev.status}] {ev.title} at `{ev.start_timestamp}` "
                    f"(Rule: `{ev.triggered_rule}`; Frames: `{', '.join(ev.frame_ids)}`) — {ev.explanation}"
                )
        else:
            lines.append(
                "No security events matched this query (note: YOLO object detections alone "
                "are not confirmed security violations)."
            )

        if bundle.has_simulated_telemetry:
            lines.append(
                "\n*Disclaimer: Drone GPS coordinates and zone assignments in these records "
                "come from simulated telemetry and do not verify real-world intrusion.*"
            )
        return "\n".join(lines)
