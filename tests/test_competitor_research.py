import unittest
import urllib.error
import competitor_research as cr


class CompetitorResearchTests(unittest.TestCase):
    def test_extracts_three_specific_families_and_skips_unclassified(self):
        report = """## Research priority ranking

| Specific problem family | Broad area | Priority |
|---|---|---:|
| Unclassified — review manually | Developer workflows | 40 |
| Spreadsheet and CSV data cleanup | Data | 37 |
| Scheduling and appointment coordination | Personal | 29 |
| Invoice creation and payment follow-up | Small business | 25 |
| Inventory and stock tracking | Small business | 20 |

## Candidate problems
"""
        self.assertEqual(cr.extract_top_families(report), [
            "Spreadsheet and CSV data cleanup",
            "Scheduling and appointment coordination",
            "Invoice creation and payment follow-up",
        ])

    def test_missing_table_returns_no_families(self):
        self.assertEqual(cr.extract_top_families("# Empty"), [])

    def test_search_is_bounded_to_three_families(self):
        calls = []
        def fake(url):
            calls.append(url)
            return {"items": []}
        families = list(cr.SEARCHES)
        _, errors, successful = cr.collect_alternatives(families, fake, lambda _: None)
        self.assertEqual(len(calls), 3)
        self.assertEqual(successful, 3)
        self.assertEqual(errors, [])
        self.assertIn("per_page=6", calls[0])

    def test_filters_archived_forks_and_irrelevant_results(self):
        def repo(i, name, desc, **kw):
            value = {"id": i, "full_name": name, "html_url": f"https://github.com/{name}",
                     "description": desc, "stargazers_count": 7, "language": "Python",
                     "license": {"spdx_id": "MIT"}, "pushed_at": "2026-12-01T00:00:00Z"}
            value.update(kw)
            return value
        data = {"items": [repo(1, "acme/csv-cleaner", "CSV data cleanup"),
                           repo(2, "acme/old", "CSV cleanup", archived=True),
                           repo(3, "acme/fork", "CSV cleanup", fork=True),
                           repo(4, "acme/calendar", "Calendar tool")]}
        found, errors, successful = cr.collect_alternatives(["Spreadsheet and CSV data cleanup"], lambda _: data, lambda _: None)
        self.assertEqual([r["id"] for r in found], ["1"])
        self.assertEqual(errors, [])
        self.assertEqual(successful, 1)

    def test_deduplicates_repository_across_families(self):
        item = {"id": 1, "full_name": "acme/invoice-csv", "html_url": "https://github.com/acme/invoice-csv",
                "description": "Invoice and CSV data cleanup", "stargazers_count": 1}
        found, _, _ = cr.collect_alternatives(["Spreadsheet and CSV data cleanup", "Invoice creation and payment follow-up"],
                                               lambda _: {"items": [item]}, lambda _: None)
        self.assertEqual(len(found), 1)

    def test_stops_after_rate_limit(self):
        calls = []
        error = urllib.error.HTTPError("https://api.github.com", 403, "rate limit", {}, None)
        def fake(url):
            calls.append(url)
            raise error
        found, errors, successful = cr.collect_alternatives(list(cr.SEARCHES)[:3], fake, lambda _: None)
        self.assertEqual(found, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(errors), 1)
        self.assertEqual(successful, 0)

    def test_section_replacement_is_idempotent(self):
        md = cr.render_markdown([], [], [], 0)
        once = cr.replace_block("# Report", md, False)
        twice = cr.replace_block(once, md, False)
        self.assertEqual(twice.count(cr.START), 1)
        self.assertEqual(twice.count(cr.END), 1)
        page = '<main><section class="panel"><h2>Commercial evidence</h2></section></main>'
        html_block = cr.render_html([], [], [], 0)
        once = cr.replace_block(page, html_block, True)
        twice = cr.replace_block(once, html_block, True)
        self.assertEqual(twice.count(cr.START), 1)
        self.assertEqual(twice.count(cr.END), 1)

    def test_html_escapes_repository_text(self):
        r = {"id": "1", "family": "Spreadsheet and CSV data cleanup", "name": "acme/csv-cleaner",
             "url": "https://github.com/acme/csv-cleaner", "description": "CSV cleanup & alert(1)",
             "stars": 1, "language": "Python", "license": "MIT", "pushed": "2026-12-01"}
        page = cr.render_html([r["family"]], [r], [], 1)
        self.assertIn("&amp;", page)
        self.assertNotIn("<script>", page)


if __name__ == "__main__":
    unittest.main()
