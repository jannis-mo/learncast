"""Source quality: classify and rank research results by domain (and YouTube channel).

Heuristic, transparent and user-extensible (config `sources:`). It does not judge
content, it only prefers source types that are usually reliable for learning.
"""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlparse

import httpx

from .config import SourcePolicy
from .models import Candidate, SourceQuality

log = logging.getLogger(__name__)

ACADEMIC_DOMAINS = {
    "nature.com", "science.org", "sciencedirect.com", "springer.com", "link.springer.com", "wiley.com",
    "onlinelibrary.wiley.com", "jstor.org", "arxiv.org", "ncbi.nlm.nih.gov", "pubmed.ncbi.nlm.nih.gov",
    "plos.org", "journals.plos.org", "frontiersin.org", "tandfonline.com", "sagepub.com", "academic.oup.com",
    "cambridge.org", "ssrn.com", "papers.ssrn.com", "nber.org", "aeaweb.org", "ieee.org", "ieeexplore.ieee.org",
    "acm.org", "dl.acm.org", "cell.com", "thelancet.com", "bmj.com", "nejm.org", "pnas.org", "mdpi.com",
    "semanticscholar.org", "scholar.archive.org", "plato.stanford.edu", "ocw.mit.edu", "khanacademy.org",
    "econlib.org", "voxeu.org", "cepr.org", "ethz.ch", "uzh.ch", "unisg.ch", "epfl.ch", "unibe.ch", "unibas.ch",
}
OFFICIAL_DOMAINS = {
    "admin.ch", "snb.ch", "bfs.admin.ch", "europa.eu", "ecb.europa.eu", "who.int", "oecd.org", "imf.org",
    "worldbank.org", "bis.org", "un.org", "federalreserve.gov", "bundesbank.de", "destatis.de",
    "ourworldindata.org", "ipcc.ch", "wto.org", "ilo.org", "cdc.gov", "nih.gov", "nasa.gov", "esa.int",
}
REFERENCE_DOMAINS = {
    "wikipedia.org", "britannica.com", "investopedia.com", "dwds.de", "bpb.de", "hls-dhs-dss.ch",
    "scholarpedia.org", "mathworld.wolfram.com", "brilliant.org",
}
MEDIA_DOMAINS = {
    "nzz.ch", "srf.ch", "tagesanzeiger.ch", "republik.ch", "economist.com", "ft.com", "nytimes.com", "bbc.com",
    "bbc.co.uk", "reuters.com", "apnews.com", "spiegel.de", "zeit.de", "faz.net", "sueddeutsche.de",
    "theguardian.com", "washingtonpost.com", "theatlantic.com", "quantamagazine.org", "scientificamerican.com",
    "newscientist.com", "wired.com", "arstechnica.com", "deutschlandfunk.de", "tagesschau.de", "dw.com",
}
VIDEO_DOMAINS = {"youtube.com", "youtu.be", "m.youtube.com", "ted.com", "vimeo.com"}
BLOCKED_DOMAINS = {
    "quora.com", "pinterest.com", "brainly.com", "brainly.de", "chegg.com", "coursehero.com", "studocu.com",
    "scribd.com", "slideshare.net", "answers.com", "ask.com", "ehow.com", "wikihow.com", "gutefrage.net",
    "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com", "linkedin.com",
}
TRUSTED_YOUTUBE_CHANNELS = {
    "kurzgesagt – in a nutshell", "kurzgesagt - in a nutshell", "dinge erklärt – kurzgesagt", "3blue1brown",
    "veritasium", "crashcourse", "khan academy", "mit opencourseware", "ted-ed", "ted", "vsauce",
    "minutephysics", "numberphile", "computerphile", "smarter every day", "sabine hossenfelder",
    "economics explained", "marginal revolution university", "the royal institution", "pbs space time",
    "mailab", "maithink x", "terra x lesch & co", "terra x history", "simplicissimus", "mrwissen2go",
    "the organic chemistry tutor", "statquest with josh starmer", "two minute papers", "lex fridman",
    "stanford", "yale courses", "harvard university", "ethz", "eth zürich", "cgp grey", "wendover productions",
    "real engineering", "practical engineering", "steve mould", "tom scott", "domain of science",
}

# score per kind, per quality mode (0 = excluded)
SCORES: dict[str, dict[str, int]] = {
    "academic": {"academic": 100, "official": 95, "reference": 60, "media": 45, "video_trusted": 40,
                 "video": 10, "other": 25, "blocked": 0},
    "balanced": {"academic": 90, "official": 90, "reference": 75, "media": 70, "video_trusted": 75,
                 "video": 40, "other": 40, "blocked": 0},
    "popular": {"academic": 55, "official": 60, "reference": 80, "media": 75, "video_trusted": 100,
                "video": 60, "other": 40, "blocked": 0},
}

QUERY_HINTS: dict[str, dict[str, str]] = {
    "academic": {"de": "wissenschaftliche Quellen, Fachartikel, Universitäten, offizielle Stellen",
                 "en": "peer-reviewed research, university and official sources"},
    "balanced": {"de": "verlässliche, gut erklärende Quellen", "en": "reliable, well-explained sources"},
    "popular": {"de": "gut erklärte, renommierte Erklärvideos und Artikel",
                "en": "well-regarded explainer videos and articles"},
}

KIND_LABEL = {
    "de": {"academic": "Wissenschaft", "official": "Behörde", "reference": "Nachschlagewerk", "media": "Medien",
           "video_trusted": "Video ★", "video": "Video", "other": "Web", "report": "Research-Bericht"},
    "en": {"academic": "Academic", "official": "Official", "reference": "Reference", "media": "Media",
           "video_trusted": "Video ★", "video": "Video", "other": "Web", "report": "Research report"},
}


def _host(url: str | None) -> str:
    if not url:
        return ""
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _matches(host: str, domains: set[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def classify(url: str | None, policy: SourcePolicy, channel: str | None = None) -> str:
    host = _host(url)
    if not host:
        return "other"
    if _matches(host, BLOCKED_DOMAINS | set(policy.blocked_domains)):
        return "blocked"
    if _matches(host, VIDEO_DOMAINS):
        trusted = TRUSTED_YOUTUBE_CHANNELS | {c.lower() for c in policy.trusted_youtube_channels}
        return "video_trusted" if channel and channel.lower() in trusted else "video"
    if _matches(host, set(policy.preferred_domains)):
        return "academic"
    if _matches(host, ACADEMIC_DOMAINS) or host.endswith((".edu", ".ac.uk", ".ac.at")) or ".uni-" in host \
            or host.startswith("uni-"):
        return "academic"
    if _matches(host, OFFICIAL_DOMAINS) or host.endswith((".gov", ".gv.at", ".admin.ch", ".int")):
        return "official"
    if _matches(host, REFERENCE_DOMAINS):
        return "reference"
    if _matches(host, MEDIA_DOMAINS):
        return "media"
    return "other"


def steer_query(query: str, quality: SourceQuality, language: str) -> str:
    hint = QUERY_HINTS[quality]["de" if language.lower().startswith("de") else "en"]
    return f"{query} ({hint})"[:500]


async def _youtube_channel(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        r = await client.get("https://www.youtube.com/oembed", params={"url": url, "format": "json"})
        if r.is_success:
            return (r.json().get("author_name") or "").strip() or None
    except Exception as exc:  # best effort only
        log.debug("oembed failed for %s: %s", url, exc)
    return None


async def enrich_channels(cands: list[Candidate]) -> None:
    videos = [c for c in cands if c.url and _matches(_host(c.url), {"youtube.com", "youtu.be", "m.youtube.com"})]
    if not videos:
        return
    async with httpx.AsyncClient(timeout=8.0) as client:
        names = await asyncio.gather(*(_youtube_channel(client, c.url) for c in videos))
    for c, name in zip(videos, names):
        c.channel = name


def rank(cands: list[Candidate], quality: SourceQuality, policy: SourcePolicy, max_sources: int) -> list[Candidate]:
    """Score, drop blocked, sort, mark the top `max_sources` as selected; re-number 1..n."""
    table = SCORES[quality]
    reports = [c for c in cands if c.result_type == 5]
    web = [c for c in cands if c.result_type != 5]
    for c in reports:
        c.kind, c.score, c.selected = "report", 100, True
    for pos, c in enumerate(web):
        c.kind = classify(c.url, policy, c.channel)
        # tiny tie-breaker that keeps NotebookLM's own relevance order
        c.score = table[c.kind] * 10 - pos if table[c.kind] else 0
    kept = sorted((c for c in web if c.score > 0), key=lambda c: c.score, reverse=True)
    for i, c in enumerate(kept):
        c.selected = i < max_sources
    ordered = reports + kept
    for i, c in enumerate(ordered, 1):
        c.idx = i
    return ordered


def format_preview(title: str, job_id: str, cands: list[Candidate], language: str, limit: int = 15) -> str:
    de = language.lower().startswith("de")
    labels = KIND_LABEL["de" if de else "en"]
    head = (f"🔎 Quellen für «{title}» (Job {job_id})" if de else f"🔎 Sources for “{title}” (job {job_id})")
    lines = [head]
    for c in cands[:limit]:
        mark = "✅" if c.selected else "▫️"
        who = f"{c.channel}: " if c.channel else ""
        where = f" — {_host(c.url)}" if c.url else ""
        lines.append(f"{c.idx}. {mark} [{labels.get(c.kind, c.kind)}] {who}{c.title[:90]}{where}")
    if len(cands) > limit:
        lines.append(f"… +{len(cands) - limit}")
    lines.append(
        "Antworte z.B.: «Quellen OK», «ohne 3 und 5», «nimm auch 9»."
        if de
        else "Reply e.g.: “sources OK”, “without 3 and 5”, “also take 9”."
    )
    return "\n".join(lines)
