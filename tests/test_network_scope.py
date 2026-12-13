#!/usr/bin/env python3
"""Destination policy regressions; fake scanners, optional real WhatWeb on loopback."""
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODULES = [
    "10_network_discovery", "20_portscan_nmap", "30_vuln_nmap_nse",
    "40_service_enum", "60_smb_enum", "70_http_enum",
]


def record(ip, ports="80/open/tcp//http///"):
    return f"Host: {ip} ()\tPorts: {ports}\n"


class NetworkScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.fakebin = self.base / "bin"
        self.fakebin.mkdir()
        self.calls = self.base / "calls.jsonl"
        self.env = dict(os.environ, PATH=f"{self.fakebin}:{os.environ['PATH']}",
                        RUN_DIR=str(self.base / "output"), TARGETS="192.168.1.0/24",
                        PROFILE="fast", OPTS_NO_UDP="1", ALLOW_PUBLIC="0",
                        CALLS=str(self.calls), NMAP_OUTPUT=record("192.168.1.10"))
        self.stub("nmap", """import json, os, sys
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps({"tool": "nmap", "args": sys.argv[1:]}) + "\\n")
print(os.environ.get("NMAP_OUTPUT", ""), end="")
sys.exit(int(os.environ.get("NMAP_RC", "0")))
""")
        self.stub("whatweb", """import json, os, sys
args = sys.argv[1:]
name = args[args.index("-i") + 1]
with open(name) as f:
    targets = f.read().splitlines()
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps({"tool": "whatweb", "args": args, "targets": targets}) + "\\n")
sys.exit(int(os.environ.get("WHATWEB_RC", "0")))
""")

    def stub(self, name, code):
        p = self.fakebin / name
        p.write_text("#!/usr/bin/env python3\n" + code)
        p.chmod(0o755)

    def run_module(self, name="70_http_enum"):
        return subprocess.run(
            ["bash", "-c", 'set -Eeuo pipefail; emit() { :; }; '
             'module_mark_partial() { :; }; source "$1"; mod_run',
             "_", str(ROOT / "modules" / f"{name}.sh")],
            cwd=ROOT, env=self.env, text=True, capture_output=True, timeout=20)

    def invocations(self, tool):
        if not self.calls.exists():
            return []
        return [x for line in self.calls.read_text().splitlines()
                if (x := json.loads(line))["tool"] == tool]

    def reset_calls(self):
        self.calls.unlink(missing_ok=True)

    def test_each_network_module_rejects_invalid_or_public_targets_before_nmap(self):
        for module in MODULES:
            for target in ("--script=evil", "example.invalid", "8.8.8.8",
                           "192.168.1.1\n8.8.8.8", "192.168.1.1\r8.8.8.8"):
                with self.subTest(module=module, target=repr(target)):
                    self.reset_calls()
                    self.env["TARGETS"] = target
                    result = self.run_module(module)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.invocations("nmap"), [])
                    self.assertEqual(self.invocations("whatweb"), [])

    def test_each_network_module_preserves_valid_targets_without_reverse_dns(self):
        self.env["TARGETS"] = "192.168.1.0/24,10.2.3.4"
        for module in MODULES:
            with self.subTest(module=module):
                self.reset_calls()
                result = self.run_module(module)
                self.assertEqual(result.returncode, 0, result.stderr)
                args = self.invocations("nmap")[0]["args"]
                self.assertIn("-n", args)
                self.assertEqual(args[-2:], ["192.168.1.0/24", "10.2.3.4"])

    def test_rejects_entire_derived_batch_before_whatweb(self):
        for ip in ("192.168.2.1", "8.8.8.8", "192.168.1.999", "192.168.001.2",
                   "example.invalid", "--help", "127.0.0.1", "::1", "3232235786",
                   "192.168.1.10/24", "user@192.168.1.10"):
            with self.subTest(ip=ip):
                self.reset_calls()
                self.env["NMAP_OUTPUT"] = record("192.168.1.10") + record(ip)
                result = self.run_module()
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.invocations("whatweb"), [])

    def test_allow_public_does_not_expand_explicit_scope(self):
        self.env.update(ALLOW_PUBLIC="1", TARGETS="203.0.113.9/32")
        for ip, accepted in (("203.0.113.9", True), ("203.0.113.10", False)):
            with self.subTest(ip=ip):
                self.reset_calls()
                self.env["NMAP_OUTPUT"] = record(ip)
                result = self.run_module()
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                self.assertEqual(len(self.invocations("whatweb")), int(accepted))

    def test_cidr_edges_and_multiple_ranges(self):
        self.env["TARGETS"] = "192.168.1.5/30,10.0.0.1"
        for ip, accepted in (("192.168.1.4", True), ("192.168.1.7", True),
                             ("192.168.1.3", False), ("192.168.1.8", False),
                             ("10.0.0.1", True), ("10.0.0.2", False)):
            with self.subTest(ip=ip):
                self.reset_calls()
                self.env["NMAP_OUTPUT"] = record(ip)
                result = self.run_module()
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                self.assertEqual(len(self.invocations("whatweb")), int(accepted))

    def test_only_open_tcp_http_https_services_and_deduplicated(self):
        self.env["NMAP_OUTPUT"] = (
            "# Nmap scan with --open\n"
            "Host: 192.168.1.10 (open.example.invalid)\tStatus: Up\n" +
            record("192.168.1.10", "80/open/tcp//http///, 443/open/tcp//ssl|http///") +
            record("192.168.1.10") +
            record("192.168.1.11", "443/open/tcp//ssl|http///") +
            record("192.168.1.12", "80/closed/tcp//http///, 443/open|filtered/tcp//https///") +
            record("192.168.1.13", "80/open/udp//http///, 8080/open/tcp//http///"))
        result = self.run_module()
        self.assertEqual(result.returncode, 0, result.stderr)
        call = self.invocations("whatweb")[0]
        self.assertEqual(call["targets"], ["http://192.168.1.10:80/",
                                         "https://192.168.1.10:443/",
                                         "https://192.168.1.11:443/"])
        self.assertIn("--follow-redirect=never", call["args"])
        self.assertIn("--max-redirects=0", call["args"])
        self.assertIn("--aggression=1", call["args"])
        self.assertEqual(call["args"][call["args"].index("-i") + 1], "/dev/stdin")

    def test_empty_or_no_open_services_do_not_call_whatweb(self):
        for output in ("", "# complete\n", record("192.168.1.10", "80/closed/tcp//http///")):
            with self.subTest(output=output):
                self.reset_calls()
                self.env["NMAP_OUTPUT"] = output
                result = self.run_module()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.invocations("whatweb"), [])

    def test_nmap_failure_never_starts_whatweb(self):
        self.env["NMAP_RC"] = "7"
        result = self.run_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.invocations("whatweb"), [])

    def test_whatweb_failure_propagates(self):
        self.env["WHATWEB_RC"] = "8"
        self.assertNotEqual(self.run_module().returncode, 0)

    def test_malformed_nmap_output_cancels_batch(self):
        self.env["NMAP_OUTPUT"] = record("192.168.1.10") + "unexpected open data\n"
        self.assertNotEqual(self.run_module().returncode, 0)
        self.assertEqual(self.invocations("whatweb"), [])

    def test_mutating_saved_targets_cannot_change_whatweb_input(self):
        original = (self.fakebin / "whatweb").read_text()
        mutation = ('from pathlib import Path\n'
                    'Path(os.environ["RUN_DIR"], "70_http_enum", "http_targets.txt")'
                    '.write_text("http://203.0.113.99/\\n")\n')
        (self.fakebin / "whatweb").write_text(original.replace("args = sys.argv[1:]", mutation + "args = sys.argv[1:]"))
        result = self.run_module()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.invocations("whatweb")[0]["targets"], ["http://192.168.1.10:80/"])

    def test_validator_does_not_ignore_control_characters_or_octal_prefixes(self):
        for target in ("192.168.1.1\n8.8.8.8", "192.168.1.1\r8.8.8.8",
                       "10.0.0.0/08", "10.0.0.0/09", "192.168.1.0/024"):
            with self.subTest(target=repr(target)):
                result = subprocess.run(
                    ["bash", "-c", 'source core/lib_validate.sh; validate_targets "$1" 0',
                     "_", target], cwd=ROOT, capture_output=True, text=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)

    @unittest.skipUnless(shutil.which("whatweb"), "real WhatWeb is not installed")
    def test_real_whatweb_does_not_follow_http_or_meta_redirects(self):
        real_whatweb = shutil.which("whatweb")
        hits = []
        mode = {"kind": "http", "status": 302}
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append((self.server.server_address[0], self.path))
                destination = f"http://127.0.0.2:{sink.server_port}/outside"
                if self.server is sink:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"<title>redirect sink</title>")
                elif mode["kind"] == "http":
                    self.send_response(mode["status"])
                    self.send_header("Location", destination)
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(
                        f'<meta http-equiv="refresh" content="0; url={destination}">'.encode())
            def log_message(self, *_args):
                pass
        origin = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        sink = http.server.ThreadingHTTPServer(("127.0.0.2", 0), Handler)
        for server in (origin, sink):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        # Adapt the fixture's standard port to an unprivileged loopback port.
        # Forward the module's exact WhatWeb flags to the installed binary.
        self.stub("whatweb", """import os, subprocess, sys
args = sys.argv[1:]
name = args[args.index("-i") + 1]
with open(name) as f:
    targets = f.read().splitlines()
args[args.index("-i") + 1] = "/dev/stdin"
data = "\\n".join("http://127.0.0.1:" + os.environ["ORIGIN_PORT"] + "/"
                 for _ in targets) + "\\n"
result = subprocess.run([os.environ["REAL_WHATWEB"], *args], input=data, text=True)
sys.exit(result.returncode)
""")
        self.env.update(TARGETS="127.0.0.1", NMAP_OUTPUT=record("127.0.0.1"),
                        ORIGIN_PORT=str(origin.server_port), REAL_WHATWEB=real_whatweb)
        for kind, status in (("http", 301), ("http", 302), ("http", 303),
                             ("http", 307), ("http", 308), ("meta", 200)):
            with self.subTest(kind=kind, status=status):
                hits.clear()
                mode.update(kind=kind, status=status)
                result = self.run_module()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(hits, [("127.0.0.1", "/")], result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
