# SPDX-License-Identifier: AGPL-3.0-only
"""Replay contracts: real core semantics, closed inputs and complete artifacts."""
import asyncio
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from demo import generate as replay
from tools import build_public_demo as site

class ReplayCoreTests(unittest.TestCase):
    def test_deterministic_real_core_execution(self):
        original = replay.probes.probe_chunk
        with patch.object(replay.probes, "probe_chunk", wraps=original) as called:
            first = replay.generate_sync()
        self.assertEqual(called.call_count, 21)
        self.assertEqual(first, replay.generate_sync())
        self.assertEqual(first["originalSample"]["bytes"], 40)
        self.assertFalse(first["network"])
        self.assertFalse(first["notificationDelivery"])

    def test_window_unknown_and_recovery_are_distinct(self):
        steps = replay.generate_sync()["scenarios"][0]["steps"]
        self.assertEqual([len(s["notifications"]) for s in steps], [0, 0, 1, 0, 0, 1])
        self.assertEqual(steps[2]["notifications"][0]["kind"], "fire")
        self.assertEqual(steps[5]["notifications"][0]["kind"], "recover")
        key = next(iter(steps[2]["state"]["entries"]))
        self.assertEqual(steps[3]["state"]["entries"][key], steps[2]["state"]["entries"][key])
        self.assertEqual(steps[3]["counts"]["unknown"], 1)
        self.assertEqual(steps[3]["counts"]["firing"], 1)
        self.assertEqual(steps[3]["inputs"]["requests"], [])

    def test_success_status_does_not_replace_range_contract(self):
        steps = replay.generate_sync()["scenarios"][1]["steps"]
        self.assertEqual(steps[0]["inputs"]["responseStatus"], 200)
        self.assertEqual(steps[0]["results"][0]["probe"], replay.probes.PROBE_RANGE)
        self.assertFalse(steps[0]["results"][0]["ok"])
        self.assertEqual(steps[1]["notifications"][0]["kind"], "fire")
        self.assertEqual(steps[-1]["notifications"][0]["kind"], "recover")

    def test_manifest_suppresses_only_its_downstream_notification(self):
        steps = replay.generate_sync()["scenarios"][2]["steps"]
        self.assertEqual(steps[1]["counts"]["firing"], 2)
        self.assertEqual(len(steps[1]["notifications"]), 1)
        self.assertEqual(steps[1]["notifications"][0]["result"]["probe"], replay.probes.PROBE_MANIFEST)
        self.assertEqual(steps[2]["notifications"], [])
        self.assertEqual([n["kind"] for n in steps[3]["notifications"]], ["recover", "fire"])
        self.assertEqual(steps[3]["notifications"][1]["result"]["probe"], replay.probes.PROBE_CHUNK)

    def test_mute_keeps_failure_state_without_claiming_delivery(self):
        steps = replay.generate_sync()["scenarios"][3]["steps"]
        self.assertTrue(steps[1]["muted"])
        self.assertEqual(steps[1]["counts"]["firing"], 1)
        self.assertEqual(steps[1]["notifications"], [])
        self.assertFalse(steps[2]["muted"])
        self.assertEqual(steps[2]["notifications"][0]["kind"], "fire")
        self.assertEqual(steps[-1]["notifications"][0]["kind"], "recover")
        self.assertTrue(all("离线样例" in text for s in steps for text in s["messages"]))

    def test_unknown_routes_and_streaming_fail_closed(self):
        client = replay.FixedClient({})
        with self.assertRaises(AssertionError):
            asyncio.run(client.fetch("https://unknown.example.test/sample.bin"))
        with self.assertRaises(AssertionError):
            asyncio.run(client.digest("https://line.example.test/sample.bin"))

    def test_build_process_refuses_network_even_if_requested(self):
        code = ("import socket,sys; from demo.generate import deny_network; "
                "sys.addaudithook(deny_network); socket.getaddrinfo('example.test',443)")
        result = subprocess.run([sys.executable, "-c", code], cwd=site.ROOT,
                                text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Offline replay build refuses network access", result.stderr)

class ReplayArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.output = Path(cls.temp.name)/"site"
        cls.source = site.git("rev-parse", "HEAD")
        cls.result = site.build(cls.output, cls.source, review=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def rehash(self):
        manifest = json.loads((self.output/"asset-manifest.json").read_bytes())
        manifest["files"] = [{"path":p.relative_to(self.output).as_posix(),
                             "bytes":p.stat().st_size, "sha256":site.sha(p.read_bytes())}
                            for p in sorted(self.output.rglob("*"))
                            if p.is_file() and p.name != "asset-manifest.json"]
        (self.output/"asset-manifest.json").write_bytes(site.encoded(manifest))

    def test_review_cannot_be_verified_as_release(self):
        self.assertTrue(self.result["testBuild"])
        with self.assertRaises(ValueError):
            site.verify(self.output,self.source)
        self.assertTrue(site.verify(self.output,self.source,allow_review=True)["ok"])

    def test_all_generated_routes_have_exact_canonical_and_fallback(self):
        routes = site.documentation_routes()
        self.assertEqual(len(routes), 17)
        self.assertEqual(routes["en/docs/contracts.html"], site.DOCS+"en/docs/contracts")
        self.assertNotIn("index.html", routes)
        for name,target in routes.items():
            text = (self.output/name).read_text()
            self.assertIn('rel="canonical" href="'+target+'"', text)
            self.assertIn('id="fallback" href="'+target+'"', text)
        self.assertNotIn("location.replace", (self.output/"404.html").read_text())

    def test_rehashed_unauthorized_domain_is_rejected(self):
        p = self.output/"CNAME"; old = p.read_bytes()
        try:
            p.write_text("other.example.test\n"); self.rehash()
            with self.assertRaises(ValueError): site.verify(self.output,self.source,True)
        finally: p.write_bytes(old); self.rehash()

    def test_rehashed_modified_python_result_is_rejected(self):
        p = self.output/"replay-data.json"; old=p.read_bytes()
        try:
            data=json.loads(old);data["scenarios"][0]["steps"][1]["results"][0]["ok"]=True
            p.write_bytes(site.encoded(data));self.rehash()
            with self.assertRaises(ValueError): site.verify(self.output,self.source,True)
        finally:p.write_bytes(old);self.rehash()

    def test_rehashed_extra_file_is_rejected(self):
        p=self.output/"unexpected.json"
        try:
            p.write_text("{}");self.rehash()
            with self.assertRaises(ValueError):site.verify(self.output,self.source,True)
        finally:p.unlink();self.rehash()

    def test_modified_license_and_script_are_rejected_even_after_rehash(self):
        for relative in ("licenses/LICENSE","assets/app.js"):
            p=self.output/relative;old=p.read_bytes()
            try:
                p.write_bytes(old+b"\nchanged\n");self.rehash()
                with self.assertRaises(ValueError):site.verify(self.output,self.source,True)
            finally:p.write_bytes(old);self.rehash()

if __name__=="__main__":
    unittest.main()
