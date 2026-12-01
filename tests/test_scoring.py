import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import unittest
from unittest.mock import patch

from earnings_call_scorer.__main__ import main
from earnings_call_scorer.api import read_response
from earnings_call_scorer.report import MISSING_PRIOR, review, summarize


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CALL = "harbor-fy26-q2"


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((EXAMPLES / "report.json").read_text())
        self.current = (EXAMPLES / "current.txt").read_text()
        self.prior = (EXAMPLES / "prior.txt").read_text()

    def check(self):
        return review(self.report, CALL, self.current, self.prior)

    def test_sample_matches_sources(self):
        self.assertEqual(self.check()["nervousness_score_0_10"], 5)

    def test_one_decimal(self):
        self.assertEqual(summarize([{"grade": i} for i in [0, 0, 1]], "available"), 1.7)

    def test_suppressed_score_retains_units(self):
        for status in ("speaker_roles_unclear", "visibly_incomplete"):
            with self.subTest(status=status):
                self.report.update(qa_status=status, data_notes=["Only the first exchanges are attributable."])
                result = review(self.report, CALL, self.current, self.prior, finalize=True)
                self.assertIsNone(result["nervousness_score_0_10"])
                self.assertEqual(result["graded_unit_count"], 3)

    def test_outlook_without_qa(self):
        self.report.update(qa_units=[], qa_status="absent")
        result = review(self.report, CALL, self.current, self.prior, finalize=True)
        self.assertEqual(result["graded_unit_count"], 0)
        self.assertIsNone(result["nervousness_score_0_10"])
        self.assertEqual(result["business_outlook_score_0_10"], 2)

    def test_missing_prior(self):
        self.prior = None
        with self.assertRaisesRegex(ValueError, "prior-quarter"):
            self.check()
        self.report["biggest_narrative_shift_vs_prior_quarter"] = None
        result = review(self.report, CALL, self.current, None, finalize=True)
        self.assertIn(MISSING_PRIOR, result["data_notes"])

    def test_rejects_paraphrase(self):
        self.report["qa_units"][0]["answer_excerpt"] = "Orders were down twelve percent."
        with self.assertRaisesRegex(ValueError, "answer_excerpt"):
            self.check()

    def test_rejects_prior_only_quote(self):
        self.report["guidance"][0]["evidence_quote"] = "We expect FY2026 revenue of $95 million."
        with self.assertRaisesRegex(ValueError, "evidence_quote"):
            self.check()

    def test_rejects_wrong_order(self):
        units = self.report["qa_units"]
        units.reverse()
        for i, unit in enumerate(units, 1):
            unit["unit_id"] = i
        with self.assertRaisesRegex(ValueError, "question_excerpt"):
            self.check()

    def test_type_and_score_mismatch(self):
        self.report["qa_units"][0]["grade"] = True
        with self.assertRaisesRegex(ValueError, "grade"):
            self.check()
        self.report["qa_units"][0]["grade"] = 0
        self.report["nervousness_score_0_10"] = 7
        with self.assertRaisesRegex(ValueError, "should be"):
            self.check()

    def test_no_partial_api_report(self):
        with self.assertRaisesRegex(ValueError, "complete"):
            read_response({"status": "incomplete", "output": []})
        with self.assertRaisesRegex(ValueError, "declined"):
            read_response({"status": "completed", "output": [
                {"type": "message", "content": [{"type": "refusal"}]}]})

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch("earnings_call_scorer.api.urlopen")
    def test_score_command(self, send):
        self.report["graded_unit_count"] = 0
        self.report["nervousness_score_0_10"] = None
        payload = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(self.report)}]}]}
        send.return_value = io.BytesIO(json.dumps(payload).encode())
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["score", "--call-id", CALL, "--current", str(EXAMPLES / "current.txt"),
                         "--prior", str(EXAMPLES / "prior.txt")])
        self.assertEqual(code, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["graded_unit_count"], 3)
        self.assertEqual(result["nervousness_score_0_10"], 5)
        body = json.loads(send.call_args.args[0].data)
        self.assertEqual(json.loads(body["input"])["current_transcript"], self.current)
        self.assertNotIn(self.current, body["instructions"])
        self.assertTrue(body["text"]["format"]["strict"])

    @patch.dict("os.environ", {"OPENAI_API_KEY": ""})
    def test_missing_key(self):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(["score", "--call-id", CALL, "--current", str(EXAMPLES / "current.txt")])
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("OPENAI_API_KEY", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
