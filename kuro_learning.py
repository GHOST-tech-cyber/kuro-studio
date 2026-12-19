"""KURO Phase 4: simple exercise coaching and source-backed content lookup.

No movie availability is invented. Content availability comes only from an
injected provider adapter. Exercise instructions are a small offline starter
library; video links open a search page so the user chooses what to watch.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Protocol
from urllib.parse import urlencode
import re
from urllib.parse import urlsplit


class DiscoveryStatus(str, Enum):
    RESULTS = "RESULTS"
    NO_VERIFIED_RESULTS = "NO_VERIFIED_RESULTS"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"


@dataclass(frozen=True)
class ContentListing:
    title: str
    provider: str
    region: str
    availability_note: str
    url: str
    checked_at: str


@dataclass(frozen=True)
class ContentDiscoveryResult:
    status: DiscoveryStatus
    query: str
    region: str
    listings: tuple[ContentListing, ...] = ()
    message: str = ""


class ContentAvailabilityProvider(Protocol):
    def search(self, title: str, region: str) -> list[ContentListing]:
        """Return source-backed, recently checked availability records."""
        ...


def _https_url(url: str) -> bool:
    if not isinstance(url, str) or len(url) > 2048 or any(ord(ch) < 32 for ch in url) or "\\" in url:
        return False
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and port in (None, 443)
    )


class ContentDiscovery:
    def __init__(self, provider: ContentAvailabilityProvider | None = None, max_results: int = 10, max_age_days: int = 7) -> None:
        if isinstance(max_results, bool) or not isinstance(max_results, int) or not 1 <= max_results <= 30:
            raise ValueError("max_results must be between 1 and 30")
        if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or not 1 <= max_age_days <= 30:
            raise ValueError("max_age_days must be between 1 and 30")
        self._provider = provider
        self._max_results = max_results
        self._max_age_days = max_age_days

    def find(self, title: str, region: str) -> ContentDiscoveryResult:
        if not isinstance(title, str) or not title.strip() or len(title) > 160:
            raise ValueError("Content title must contain 1-160 characters")
        if not isinstance(region, str) or not re.fullmatch(r"[A-Z]{2}", region):
            raise ValueError("Region must be a two-letter uppercase country code")
        if self._provider is None:
            return ContentDiscoveryResult(
                DiscoveryStatus.PROVIDER_UNAVAILABLE, title.strip(), region,
                message="No live availability provider is configured. KURO will not guess which service has this title.",
            )
        try:
            rows = self._provider.search(title.strip(), region)
        except Exception:
            return ContentDiscoveryResult(
                DiscoveryStatus.PROVIDER_UNAVAILABLE, title.strip(), region,
                message="The availability provider could not complete the lookup. No availability claim was made.",
            )
        if not isinstance(rows, (tuple, list)):
            rows = []
        verified: list[ContentListing] = []
        for row in rows[: self._max_results]:
            if not isinstance(row, ContentListing):
                continue
            if not all(isinstance(value, str) for value in (
                row.title, row.provider, row.region, row.availability_note, row.checked_at, row.url
            )):
                continue
            if row.region != region or not row.title.strip() or not row.provider.strip() or not row.availability_note.strip():
                continue
            if not row.checked_at.strip() or not _https_url(row.url):
                continue
            try:
                checked_at = datetime.fromisoformat(row.checked_at.replace("Z", "+00:00"))
            except ValueError:
                continue
            now = datetime.now(timezone.utc)
            if checked_at.tzinfo is None or checked_at > now + timedelta(minutes=5):
                continue
            if now - checked_at.astimezone(timezone.utc) > timedelta(days=self._max_age_days):
                continue
            verified.append(row)
        if not verified:
            return ContentDiscoveryResult(
                DiscoveryStatus.NO_VERIFIED_RESULTS, title.strip(), region,
                message="The provider returned no usable, region-matched availability records.",
            )
        return ContentDiscoveryResult(
            DiscoveryStatus.RESULTS, title.strip(), region, tuple(verified),
            "These are provider-supplied availability records. Check the service before subscribing or paying.",
        )


@dataclass(frozen=True)
class ExerciseGuide:
    exercise_id: str
    name: str
    aliases: tuple[str, ...]
    steps: tuple[str, ...]
    form_cues: tuple[str, ...]
    common_mistakes: tuple[str, ...]
    safety_note: str


class ExerciseCoach:
    """Provides short beginner-friendly form instructions for common movements."""

    def __init__(self) -> None:
        self._guides = {
            "squat": ExerciseGuide(
                "squat", "Bodyweight squat", ("squats", "bodyweight squats"),
                ("Stand with feet about shoulder-width apart.",
                 "Brace your middle gently and send your hips back as you bend your knees.",
                 "Lower only as far as you can while keeping your heels down and balance steady.",
                 "Push through your whole foot to stand tall again."),
                ("Keep knees tracking in the same direction as your toes.",
                 "Keep your chest comfortable and spine neutral.",
                 "Use a chair behind you as a depth target while learning."),
                ("Letting the knees collapse inward.",
                 "Lifting the heels or forcing extra depth.",
                 "Rushing or bouncing at the bottom."),
                "Use a pain-free range. Stop if you feel sharp pain, dizziness or unusual shortness of breath.",
            ),
            "plank": ExerciseGuide(
                "plank", "Forearm plank", ("planks", "front plank"),
                ("Place forearms on the floor with elbows under shoulders.",
                 "Step feet back and make a straight line from head to heels.",
                 "Gently tighten your abdomen and glutes while breathing normally.",
                 "Hold only while you can keep a steady position, then lower your knees."),
                ("Do not let your lower back sag.",
                 "Keep neck relaxed and look at the floor.",
                 "Start with knees down or hands elevated if needed."),
                ("Holding your breath.",
                 "Letting hips sag or rise high.",
                 "Continuing after form breaks."),
                "Stop if you feel back, shoulder or wrist pain. A shorter, controlled hold is better than straining.",
            ),
            "pushup": ExerciseGuide(
                "pushup", "Push-up", ("push ups", "push-ups", "press up"),
                ("Start in a high plank with hands slightly wider than shoulders.",
                 "Keep your body in one line and brace your middle.",
                 "Bend elbows and lower under control to a comfortable depth.",
                 "Press the floor away to return to the start."),
                ("Keep elbows angled slightly back rather than straight out to the sides.",
                 "Keep head, hips and heels aligned.",
                 "Use a wall, bench or knees-down variation to make it easier."),
                ("Allowing the hips to sag.",
                 "Flaring elbows very wide.",
                 "Dropping quickly or forcing a painful range."),
                "Stop if you feel sharp pain or dizziness. Choose an easier variation that lets you keep good form.",
            ),
            "glute_bridge": ExerciseGuide(
                "glute_bridge", "Glute bridge", ("glute bridges", "hip bridge"),
                ("Lie on your back with knees bent and feet flat about hip-width apart.",
                 "Gently brace your abdomen and press through your feet.",
                 "Lift your hips until shoulders, hips and knees form a comfortable line.",
                 "Squeeze your glutes briefly, then lower slowly."),
                ("Keep ribs relaxed rather than arching your lower back.",
                 "Keep knees pointing in line with your feet.",
                 "Use a smaller lift if your back takes over."),
                ("Pushing into the neck.",
                 "Overarching the lower back.",
                 "Letting knees fall inward."),
                "Stop if the movement causes pain, numbness or dizziness. Move gently and use a comfortable range.",
            ),
            "wall_glute_bridge": ExerciseGuide(
                "wall_glute_bridge", "Wall glute bridge", ("wall glute bridges", "feet on wall glute bridge"),
                ("Lie on your back facing a wall and place both feet on it, with knees comfortably bent.",
                 "Position your feet about hip-width apart and keep your arms relaxed by your sides.",
                 "Gently brace your abdomen and press your feet into the wall.",
                 "Lift your hips a small, controlled distance, pause briefly, then lower slowly."),
                ("Keep knees pointing in the same direction as your toes.",
                 "Avoid arching your lower back to lift higher.",
                 "Start with a small range and keep your neck relaxed."),
                ("Placing feet too high or too low to feel stable.",
                 "Pushing through the neck.",
                 "Forcing the hips into a high arch."),
                "Use a stable wall and a pain-free range. Stop if you feel pain, numbness or dizziness.",
            ),
        }
        self._lookup: dict[str, str] = {}
        for key, guide in self._guides.items():
            for label in (guide.name, key, *guide.aliases):
                self._lookup[self._normalise(label)] = key

    @staticmethod
    def _normalise(value: str) -> str:
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", value.lower()).split())

    def explain(self, exercise_name: str) -> ExerciseGuide | None:
        if not isinstance(exercise_name, str) or len(exercise_name) > 100:
            return None
        key = self._lookup.get(self._normalise(exercise_name))
        return self._guides.get(key) if key else None

    def video_search_url(self, exercise_name: str) -> str:
        guide = self.explain(exercise_name)
        if guide is None:
            raise ValueError("Exercise is not in the built-in guide library")
        query = f"{guide.name} correct form beginner demonstration"
        return "https://www.youtube.com/results?" + urlencode({"search_query": query})
