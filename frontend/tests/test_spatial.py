"""Read-only adapter contract checks. No external connections."""
import unittest
from unittest.mock import patch
import spatial


class Contracts(unittest.TestCase):
    @patch("spatial.fetch")
    def test_reject_invalid_inputs(self, fetch):
        for params in ({}, {"city": "Elsewhere"}, {"city": "Jilin", "day": "2021-02-29"}):
            with self.assertRaises(ValueError):
                spatial.tasks(params)
        fetch.assert_not_called()

    @patch("spatial.fetch", return_value={"rows": []})
    def test_fixed_query(self, fetch):
        self.assertEqual(spatial.tasks({"city": "Jilin", "day": "2021-06-08", "sql": "ignored"}), [])
        url, body = fetch.call_args.args
        self.assertEqual(url, "http://127.0.0.1:8080/warehouse/sql")
        self.assertNotIn("ignored", body["sql"])
        self.assertIn("is_valid_coord", body["sql"])
        self.assertEqual(body["max_rows"], 5000)

    @patch("spatial.fetch", side_effect=[[{"id": "one", "parameters": {"private": True}}],
                                         [{"name": "step", "state_type": "COMPLETED", "message": "private"}]])
    def test_pipeline_projection(self, fetch):
        runs = spatial.pipeline()
        self.assertNotIn("private", str(runs))
        self.assertEqual(runs[0]["tasks"][0]["state_type"], "COMPLETED")
        self.assertEqual(fetch.call_args.args[1]["flow_runs"]["id"]["any_"], ["one"])

    @patch("spatial.CITIES", {"Jilin"})
    @patch("spatial.warehouse", return_value=[])
    def test_shared_scope(self, query):
        self.assertEqual([r["city"] for r in spatial.geography()], ["Jilin"])
        with self.assertRaises(ValueError):
            spatial.tasks({"city": "Yantai", "day": "2021-06-08"})
        spatial.overview({"day": "2021-06-08", "role": "ADMIN", "city": "Yantai"})
        sql = query.call_args.args[0]
        self.assertIn("city IN ('Jilin')", sql)
        self.assertNotIn("Yantai", sql)

    @patch("spatial.warehouse", return_value=[])
    def test_filter_validation(self, query):
        for invalid in ({"hour": "25"}, {"hour": "0"}, {"task_type": "invalid"}, {"end": "2021-05-03"}):
            with self.assertRaises(ValueError):
                spatial.overview({"day": "2021-06-08", **invalid})
        query.assert_not_called()

    @patch("spatial.warehouse", return_value=[])
    def test_same_filter_for_detail_and_overview(self, query):
        params = dict(day="2021-06-08", end="2021-06-10", hour=13, task_type="delivery", city="Jilin")
        spatial.tasks(params)
        spatial.overview(params)
        for call in query.call_args_list:
            self.assertIn(spatial.window(params), call.args[0])
        self.assertIn("count(DISTINCT courier_key)", query.call_args.args[0])
