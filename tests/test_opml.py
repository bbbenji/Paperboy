from paperboy.opml import parse_opml

SAMPLE_OPML = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>Subs</title></head>
  <body>
    <outline text="Self Hosted" title="Self Hosted">
      <outline text="selfh.st" title="selfh.st" type="rss" xmlUrl="https://selfh.st/rss/" />
    </outline>
    <outline text="Hackaday" type="rss" xmlUrl="https://hackaday.com/feed/" />
  </body>
</opml>
"""


def test_parse_opml_extracts_nested_folders_as_tags():
    feeds = parse_opml(SAMPLE_OPML)
    assert len(feeds) == 2
    assert feeds[0].url == "https://selfh.st/rss/"
    assert feeds[0].tags == ["self-hosted"]
    assert feeds[1].url == "https://hackaday.com/feed/"
    assert feeds[1].tags == ["rss"]
