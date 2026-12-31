import io, json, threading, unittest, urllib.request, urllib.error
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from real_estate.server import make_handler
from real_estate.demo_data import seed_demo
from real_estate import cli

class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(seed_demo()))
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def call(self, path, payload=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type": "application/json"},
            method="POST" if payload is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
    def test_health_stats_properties(self):
        self.assertEqual(self.call("/api/health")[1]["status"], "ok")
        self.assertGreaterEqual(len(self.call("/api/properties")[1]["properties"]), 2)
        self.assertTrue(self.call("/api/stats")[1]["audit_valid"])
    def test_analytics_endpoint(self):
        s, a = self.call("/api/properties/prop-belagavi-01/analytics?years=5&exit_valuation=65000000")
        self.assertEqual(s, 200); self.assertIsNotNone(a["projected_irr_percent"])
    def test_investor_kyc_buy_flow(self):
        s, _ = self.call("/api/investors", {"investor_id": "api-inv", "name": "API Inv", "country": "IN"})
        self.assertEqual(s, 201)
        s, body = self.call("/api/buy", {"property_id": "prop-belagavi-01",
                                         "investor_id": "api-inv", "shares": 10})
        self.assertEqual(s, 403)  # KYC not verified yet
        self.call("/api/investors/api-inv/kyc", {"action": "verify"})
        self.call("/api/investors/api-inv/deposit", {"amount": "500000"})
        s, out = self.call("/api/buy", {"property_id": "prop-belagavi-01",
                                        "investor_id": "api-inv", "shares": 10})
        self.assertEqual(s, 200); self.assertEqual(out["shares"], 10)
    def test_portfolio_and_404(self):
        self.assertEqual(self.call("/api/portfolio/investor-demo-1")[1]["investor_id"], "investor-demo-1")
        s, body = self.call("/api/properties/nope")
        self.assertEqual(s, 404); self.assertEqual(body["error"]["code"], "not_found")
    def test_audit_endpoint(self): self.assertTrue(self.call("/api/audit")[1]["valid"])

class TestCLI(unittest.TestCase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf): code = cli.main(argv)
        return code, buf.getvalue()
    def test_demo(self):
        code, out = self.run_cli(["demo"]); self.assertEqual(code, 0); self.assertIn("DEMO DATA", out)
    def test_analyse_and_portfolio(self):
        self.assertIn("net_yield_percent", self.run_cli(["analyse"])[1])
        self.assertIn("investor-demo-1", self.run_cli(["portfolio"])[1])
if __name__ == "__main__": unittest.main()
