from paperboy.dedup import deduplicate_stories, normalize_title_tokens
from paperboy.models import Candidate


def test_normalize_title_tokens_strips_prefixes_and_stopwords():
    tokens = normalize_title_tokens("Show HN: The New Linux Kernel Patch for Fast Boot!")
    assert "show" not in tokens
    assert "hn" not in tokens
    assert "the" not in tokens
    assert "for" not in tokens
    assert {"new", "linux", "kernel", "patch", "fast", "boot"} == tokens


def test_deduplicate_stories_collapses_cross_source_duplicates_and_merges_tags():
    c1 = Candidate(
        id="id000001",
        title="Microsoft engineer halves Linux SMP init time with 3 lines of code",
        url="https://www.phoronix.com/news/linux-smp",
        source="rss:phoronix",
        summary="Short blurb.",
        tags=["linux"],
    )
    c2 = Candidate(
        id="id000002",
        title="Show HN: Microsoft engineer halves Linux SMP init time with 3 lines of code",
        url="https://arstechnica.com/linux-smp",
        source="hacker_news",
        summary="Much longer detailed technical summary covering the kernel patch and boot time numbers.",
        tags=["kernel", "performance"],
        meta={"points": 240, "num_comments": 80},
    )
    c3 = Candidate(
        id="id000003",
        title="Floptini: USB Floppy Controller on a Pico 2",
        url="https://hackaday.com/floptini",
        source="rss:hackaday",
        summary="Pico 2 floppy controller project.",
        tags=["hardware"],
    )

    result = deduplicate_stories([c1, c2, c3])
    assert len(result) == 2
    by_id = {c.id: c for c in result}
    assert "id000002" in by_id  # richer HN item kept
    assert "id000003" in by_id
    # Tags from collapsed duplicate merged in.
    assert "linux" in by_id["id000002"].tags
    assert "kernel" in by_id["id000002"].tags


def test_deduplicate_stories_keeps_distinct_articles():
    c1 = Candidate(
        id="a1111111",
        title="Home Assistant 2026.12 Release Notes",
        url="https://ha.io/1",
        source="rss:ha",
        tags=["home-assistant"],
    )
    c2 = Candidate(
        id="b2222222",
        title="ESPHome Adds Matter Sensor Support",
        url="https://esphome.io/1",
        source="rss:esphome",
        tags=["esphome"],
    )
    result = deduplicate_stories([c1, c2])
    assert len(result) == 2
