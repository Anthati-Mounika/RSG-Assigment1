import unittest

from app.parser import clean, parse_html, parse_json_ld
from tests.helpers import html


class ParserTests(unittest.TestCase):
    def parse(self, doc):
        return parse_html(doc, "https://example.com/p")

    def test_title_and_description_are_extracted(self):
        page = self.parse(html("My title", "My description"))
        self.assertEqual(page.title, "My title")
        self.assertEqual(page.description, "My description")

    def test_whitespace_is_collapsed(self):
        page = self.parse("<title>  Hello \n   world\t! </title>")
        self.assertEqual(page.title, "Hello world !")
        self.assertEqual(clean(None), "")

    def test_missing_title_and_description(self):
        page = self.parse("<html><body><p>hi</p></body></html>")
        self.assertIsNone(page.title)
        self.assertIsNone(page.description)

    def test_svg_title_is_not_the_page_title(self):
        page = self.parse("<html><head></head><body><svg><title>Icon label</title></svg></body></html>")
        self.assertIsNone(page.title)

    def test_multiple_titles_are_all_recorded_first_is_used(self):
        page = self.parse("<head><title>One</title><title>Two</title></head>")
        self.assertEqual(page.titles, ["One", "Two"])
        self.assertEqual(page.title, "One")

    def test_meta_name_is_case_insensitive(self):
        page = self.parse("<meta NAME='Description' content='Hello there'>")
        self.assertEqual(page.description, "Hello there")

    def test_meta_description_without_content_is_empty_string(self):
        page = self.parse("<meta name='description'>")
        self.assertEqual(page.description, "")

    def test_og_description_is_not_the_meta_description(self):
        page = self.parse("<meta property='og:description' content='social text'>")
        self.assertIsNone(page.description)

    def test_robots_meta_and_canonical(self):
        page = self.parse("<meta name='robots' content='NoIndex, follow'><link rel='canonical' href=' /x '>")
        self.assertEqual(page.robots_meta, "noindex, follow")
        self.assertEqual(page.canonical, "/x")

    def test_headings_levels_and_h1_texts(self):
        page = self.parse("<h1>A</h1><h2>B</h2><h3>C</h3><h2>D</h2><h1> </h1>")
        self.assertEqual(page.heading_levels, [1, 2, 3, 2, 1])
        self.assertEqual(page.h1_texts, ["A", ""])

    def test_hrefs_are_collected_raw(self):
        page = self.parse("<a href='/a'>1</a><a href='#x'>2</a><a>no href</a><a href='mailto:x@y.z'>3</a>")
        self.assertEqual(page.hrefs, ["/a", "#x", "mailto:x@y.z"])

    def test_base_tag_changes_link_base(self):
        page = self.parse("<head><base href='https://example.com/docs/'></head><a href='x'>x</a>")
        self.assertEqual(page.base_url, "https://example.com/docs/")

    def test_broken_or_empty_html_does_not_crash(self):
        for doc in ["", "<<<>>>", "<title>unclosed", "plain text only", "\x00\x01"]:
            with self.subTest(doc=doc):
                self.assertIsNotNone(self.parse(doc))

    def test_unicode_length_counts_characters_not_bytes(self):
        page = self.parse("<title>" + "é" * 40 + "</title>")
        self.assertEqual(len(page.title), 40)


class JsonLdTests(unittest.TestCase):
    def test_valid_single_type(self):
        block = parse_json_ld('{"@context":"https://schema.org","@type":"Product","name":"x"}')
        self.assertTrue(block.valid)
        self.assertEqual(block.types, ["Product"])

    def test_graph_and_list_types(self):
        block = parse_json_ld('{"@graph":[{"@type":"Organization"},{"@type":["WebSite","Thing"]}]}')
        self.assertEqual(block.types, ["Organization", "Thing", "WebSite"])

    def test_top_level_array(self):
        self.assertEqual(parse_json_ld('[{"@type":"FAQPage"}]').types, ["FAQPage"])

    def test_invalid_json_is_flagged_not_raised(self):
        block = parse_json_ld('{"@type": "Product",')
        self.assertFalse(block.valid)
        self.assertIn("invalid JSON", block.error)

    def test_json_without_type_is_not_valid_structured_data(self):
        block = parse_json_ld('{"name":"no type"}')
        self.assertFalse(block.valid)

    def test_page_level_extraction(self):
        doc = ('<script type="application/ld+json">{"@type":"Product"}</script>'
               '<script type="application/ld+json">{bad</script><script>var a=1</script>')
        page = parse_html(doc, "https://example.com/")
        self.assertEqual([b.valid for b in page.json_ld], [True, False])


if __name__ == "__main__":
    unittest.main()
