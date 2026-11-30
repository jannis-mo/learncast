from learncast.config import SourcePolicy
from learncast.models import Candidate
from learncast.quality import classify, format_preview, rank, steer_query

P = SourcePolicy()


def c(i, url, title="t", **kw):
    return Candidate(idx=i, title=title, url=url, **kw)


def test_classify():
    assert classify("https://www.nature.com/a", P) == "academic"
    assert classify("https://economics.ethz.ch/x", P) == "academic"
    assert classify("https://www.uni-mannheim.de/x", P) == "academic"
    assert classify("https://www.bfs.admin.ch/x", P) == "official"
    assert classify("https://www.cdc.gov/x", P) == "official"
    assert classify("https://en.wikipedia.org/wiki/X", P) == "reference"
    assert classify("https://www.nzz.ch/x", P) == "media"
    assert classify("https://www.quora.com/x", P) == "blocked"
    assert classify("https://youtu.be/x", P) == "video"
    assert classify("https://youtu.be/x", P, channel="Kurzgesagt – In a Nutshell") == "video_trusted"
    assert classify("https://myblog.example/x", P) == "other"


def test_user_policy_extends_lists():
    pol = SourcePolicy(preferred_domains=["myuni.example"], blocked_domains=["spam.example"],
                       trusted_youtube_channels=["Prof X"])
    assert classify("https://www.myuni.example/a", pol) == "academic"
    assert classify("https://spam.example/a", pol) == "blocked"
    assert classify("https://youtube.com/watch?v=1", pol, channel="prof x") == "video_trusted"


def test_rank_modes():
    cands = [c(1, "https://blog.example/a"), c(2, "https://youtube.com/watch?v=1", channel="3Blue1Brown"),
             c(3, "https://www.nature.com/a"), c(4, "https://pinterest.com/x"), c(5, "https://youtube.com/watch?v=2")]
    academic = rank([x.model_copy() for x in cands], "academic", P, 2)
    assert [x.url for x in academic if x.selected] == ["https://www.nature.com/a", "https://youtube.com/watch?v=1"]
    assert all("pinterest" not in (x.url or "") for x in academic)
    popular = rank([x.model_copy() for x in cands], "popular", P, 2)
    assert popular[0].url == "https://youtube.com/watch?v=1"
    assert [x.idx for x in popular] == [1, 2, 3, 4]


def test_report_entry_always_kept_first():
    cands = [c(1, "https://blog.example/a"), c(2, None, title="Deep report", result_type=5)]
    out = rank(cands, "balanced", P, 1)
    assert out[0].kind == "report" and out[0].selected and out[0].idx == 1


def test_steer_query_and_preview_text():
    assert "peer-reviewed" in steer_query("inflation", "academic", "en")
    cands = rank([c(1, "https://www.nature.com/a", title="Paper"), c(2, "https://blog.example", title="Blog")],
                 "balanced", P, 1)
    text = format_preview("Leitzins", "abc", cands, "de")
    assert "1. ✅ [Wissenschaft] Paper — nature.com" in text and "2. ▫️ [Web] Blog" in text
    assert "ohne 3 und 5" in text
