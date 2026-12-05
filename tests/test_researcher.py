import unittest
from unittest import mock
import urllib.error
from datetime import datetime, timedelta, timezone

import researcher


class ResearcherTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 6, 0, 0, tzinfo=timezone.utc)
        self.cutoff = self.now - timedelta(days=30)

    def base_item(self, source="Hacker News", title="Monthly invoicing workflow", text=None, thread_id="thread-1"):
        return {
            "source": source,
            "source_label": "Hacker News comment" if source == "Hacker News" else "Stack Overflow question",
            "title": title,
            "text": text or "Our small business spends hours manually compiling invoices in several spreadsheets. I wish there were a better way.",
            "url": "https://example.com/item",
            "created": int(self.now.timestamp()),
            "engagement": 1,
            "thread_id": thread_id,
            "author_id": "author-1",
            "tags": [],
        }

    def test_stackexchange_old_items_are_outside_window(self):
        old = self.now - timedelta(days=31)
        recent = self.now - timedelta(days=2)
        self.assertFalse(researcher.is_recent(int(old.timestamp()), self.cutoff, self.now))
        self.assertTrue(researcher.is_recent(int(recent.timestamp()), self.cutoff, self.now))

    def test_missing_or_invalid_date_is_not_recent(self):
        self.assertFalse(researcher.is_recent(None, self.cutoff, self.now))
        self.assertFalse(researcher.is_recent("not-a-date", self.cutoff, self.now))

    def test_generic_ai_news_is_not_a_problem_candidate(self):
        item = self.base_item(
            title="AI is inevitable",
            text="There is no way to stop progress. Pricing is confusing and customers should adapt to new technology.",
        )
        result = researcher.analyse_item(item)
        self.assertFalse(result["actionable"])
        self.assertFalse(result["payment_signal"])

    def test_generic_pricing_does_not_count_as_buying_intent(self):
        item = self.base_item(text="I find the pricing expensive, but this is only a general discussion.")
        result = researcher.analyse_item(item)
        self.assertFalse(result["payment_signal"])

    def test_explicit_would_pay_is_a_commercial_signal(self):
        item = self.base_item(text="We manually compile invoices in Excel. This takes hours every week. I would pay for a reliable tool to automate it.")
        result = researcher.analyse_item(item)
        self.assertTrue(result["actionable"])
        self.assertTrue(result["payment_signal"])
        self.assertIn("spreadsheet", result["workarounds"])

    def test_problem_candidate_records_user_task_and_workaround(self):
        result = researcher.analyse_item(self.base_item())
        self.assertTrue(result["actionable"])
        self.assertEqual(result["category"], "Small-business operations")
        self.assertEqual(result["possible_user"], "small-business operator")
        self.assertGreaterEqual(result["evidence_score"], 5)

    def test_specific_problem_families_split_same_broad_area(self):
        build_issue = self.base_item(
            source="Stack Overflow",
            title="Developer cannot get Gradle build to finish",
            text="I can't get our Android project to build because Gradle dependency resolution keeps failing. I have tried manually clearing the cache.",
            thread_id="build-issue",
        )
        sync_issue = self.base_item(
            source="Stack Overflow",
            title="Developer cannot keep API data in sync between tools",
            text="I can't keep data synced between two apps because the API integration is unreliable. I manually export the CSV every day.",
            thread_id="sync-issue",
        )
        analysed = [researcher.analyse_item(build_issue), researcher.analyse_item(sync_issue)]
        self.assertEqual(analysed[0]["category"], "Developer workflows")
        self.assertEqual(analysed[1]["category"], "Developer workflows")
        clusters = researcher.make_clusters(analysed)
        self.assertEqual(len(clusters), 2)
        self.assertEqual(
            {cluster["problem_family"] for cluster in clusters},
            {"Developer build and dependency failures", "API integration and data synchronisation"},
        )

    def test_problem_statement_is_selected_from_source_text(self):
        item = self.base_item(
            text="The tool has several settings. I spend hours every week manually copying invoice data into a spreadsheet, and it is tedious. The dashboard is blue.",
        )
        result = researcher.analyse_item(item)
        self.assertEqual(
            result["problem_statement"],
            "I spend hours every week manually copying invoice data into a spreadsheet, and it is tedious.",
        )

    def test_unclassified_problem_threads_are_not_merged(self):
        first = self.base_item(
            title="Manual process for sorting physical notes",
            text="I keep struggling with a manual process for sorting my physical notes. It is frustrating.",
            thread_id="notes-1",
        )
        second = self.base_item(
            title="Manual process for organising printed sketches",
            text="I keep struggling with a manual process for organising my printed sketches. It is frustrating.",
            thread_id="notes-2",
        )
        clusters = researcher.make_clusters([
            researcher.analyse_item(first),
            researcher.analyse_item(second),
        ])
        self.assertEqual(len(clusters), 2)
        self.assertTrue(all(not cluster["family_specific"] for cluster in clusters))

    def test_hn_replies_in_same_story_count_as_one_thread(self):
        first = researcher.analyse_item(self.base_item(thread_id="same-story", text="Our shop manually compiles invoices in Excel. It is tedious and takes hours."))
        second = researcher.analyse_item(self.base_item(thread_id="same-story", text="I have to copy-paste all the sales data into a spreadsheet every week. It is frustrating."))
        result = researcher.deduplicate_threads([first, second])
        self.assertEqual(len(result), 1)

    def test_priority_index_does_not_saturate_for_small_sample(self):
        items = [researcher.analyse_item(self.base_item(thread_id=f"thread-{n}")) for n in range(3)]
        score = researcher.priority_index(items)
        self.assertGreater(score, 0)
        self.assertLess(score, 100)

    def test_confidence_never_claims_high_market_confidence(self):
        items = [researcher.analyse_item(self.base_item(thread_id=f"thread-{n}", text=f"Our small shop manually makes invoices in Excel and it is tedious every week. I need a better process. {n}")) for n in range(10)]
        clusters = researcher.make_clusters(items)
        self.assertTrue(clusters)
        self.assertNotEqual(clusters[0]["confidence"], "High")

    def test_report_and_dashboard_render_with_candidate_evidence(self):
        item = researcher.analyse_item(self.base_item())
        clusters = researcher.make_clusters([item])
        metrics = {"Hacker News": {"queries": 8, "items": 1, "threads": 1}}
        report = researcher.markdown_report(
            [item], clusters, metrics, [], self.now, self.cutoff,
            raw_count=1, excluded_count=0,
        )
        page = researcher.html_page(
            [item], clusters, metrics, [], self.now, self.cutoff,
            raw_count=1, excluded_count=0,
        )
        self.assertIn("Explicit buying-language evidence", report)
        self.assertIn("does not prove demand", report)
        self.assertIn("Research priority ranking", page)
        self.assertIn("No direct buying language", page)
        self.assertIn("Specific problem family", page)
        self.assertIn("Source problem statement", page)
        self.assertIn("research.md", page)

    def test_fetch_json_retries_http_429_and_honours_retry_after(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"ok": true}'

        throttled = urllib.error.HTTPError(
            "https://example.com", 429, "Too Many Requests", {"Retry-After": "0"}, None
        )
        with mock.patch.object(researcher.urllib.request, "urlopen", side_effect=[throttled, FakeResponse()]) as urlopen:
            with mock.patch.object(researcher.time, "sleep") as sleep:
                result = researcher.fetch_json("https://example.com")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(0.0)

    def test_fetch_json_does_not_retry_non_transient_http_error(self):
        not_found = urllib.error.HTTPError(
            "https://example.com", 404, "Not Found", {}, None
        )
        with mock.patch.object(researcher.urllib.request, "urlopen", side_effect=not_found) as urlopen:
            with self.assertRaises(urllib.error.HTTPError):
                researcher.fetch_json("https://example.com")
        self.assertEqual(urlopen.call_count, 1)

    def test_retry_delay_respects_long_server_wait_without_shortening_it(self):
        self.assertEqual(researcher._retry_delay("180", 0), 180.0)

    def test_throttle_without_retry_after_uses_slower_pause(self):
        throttled = urllib.error.HTTPError(
            "https://example.com", 429, "Too Many Requests", {}, None
        )
        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"ok": true}'
        with mock.patch.object(researcher.urllib.request, "urlopen", side_effect=[throttled, FakeResponse()]):
            with mock.patch.object(researcher.time, "sleep") as sleep:
                researcher.fetch_json("https://example.com")
        sleep.assert_called_once_with(15.0)


if __name__ == "__main__":
    unittest.main()
