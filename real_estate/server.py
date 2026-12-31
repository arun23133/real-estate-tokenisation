"""REST API on stdlib http.server. JSON in/out; errors {"error":{code,message}}.
  GET /api/health /api/stats /api/properties /api/properties/{id}
  GET /api/properties/{id}/analytics   POST /api/properties
  POST /api/investors  POST /api/investors/{id}/kyc  POST /api/investors/{id}/deposit
  POST /api/buy  POST /api/transfer  POST /api/rent
  GET /api/portfolio/{investor}  GET /api/audit  GET / (web demo UI)
Demo seed data is loaded by default and labelled as demo in the UI."""
from __future__ import annotations
import json, logging, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from .demo_data import seed_demo
from .errors import NotFoundError, RealEstateError, ValidationError
from .platform import RealEstatePlatform

log = logging.getLogger("real_estate.server")
WEB = Path(__file__).resolve().parent.parent / "web" / "index.html"

def make_handler(platform: RealEstatePlatform):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, fmt, *args): log.info("%s %s", self.command, self.path)
        def _send(self, status, body, ctype="application/json"):
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers(); self.wfile.write(raw)
        def _body(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError as exc:
                raise ValidationError("invalid Content-Length") from exc
            if length < 0 or length > 1_000_000: raise ValidationError("request body too large")
            raw = self.rfile.read(length) if length else b"{}"
            try: data = json.loads(raw or b"{}")
            except json.JSONDecodeError as exc: raise ValidationError("body must be valid JSON") from exc
            if not isinstance(data, dict): raise ValidationError("body must be a JSON object")
            return data
        def _route(self, method):
            parsed = urlparse(self.path); parts = [unquote(x) for x in parsed.path.split("/") if x]
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}; p = platform
            if method == "GET" and parsed.path in ("/", "/index.html"):
                return self._send(200, WEB.read_bytes() if WEB.exists() else b"<h1>Real Estate Tokenisation</h1>", "text/html; charset=utf-8")
            if parts[:1] != ["api"]: raise NotFoundError("route not found")
            rest = parts[1:]
            if method == "GET" and rest == ["health"]: return self._send(200, {"status": "ok", "demo_data": True})
            if method == "GET" and rest == ["stats"]: return self._send(200, p.stats())
            if method == "GET" and rest == ["properties"]:
                return self._send(200, {"properties": [x.to_dict() for x in p.properties.values()]})
            if method == "POST" and rest == ["properties"]:
                d = self._body()
                prop = p.list_property(d["property_id"], d["name"], d["city"], d["country"], d["valuation"],
                    d["total_shares"], d["annual_rent"], d.get("annual_expenses", "0"),
                    d.get("currency", "INR"), d.get("min_investment_shares", 1),
                    d.get("max_holding_percent", "25"), d.get("lockup_days", 90),
                    d.get("occupancy_percent", "100"))
                return self._send(201, prop.to_dict())
            if method == "GET" and len(rest) == 2 and rest[0] == "properties":
                return self._send(200, p.get_property(rest[1]).to_dict())
            if method == "GET" and len(rest) == 3 and rest[0] == "properties" and rest[2] == "analytics":
                try:
                    years = int(q.get("years", 5))
                except ValueError as exc:
                    raise ValidationError("years must be an integer") from exc
                return self._send(200, p.property_analytics(rest[1], years,
                                                            q.get("exit_valuation")))
            if method == "POST" and rest == ["investors"]:
                d = self._body()
                inv = p.register_investor(d["investor_id"], d["name"], d["country"],
                                          d.get("email", ""), d.get("accredited", False))
                return self._send(201, inv.to_dict())
            if method == "POST" and len(rest) == 3 and rest[0] == "investors" and rest[2] == "kyc":
                d = self._body()
                if d.get("action") == "verify":
                    return self._send(200, p.verify_investor(rest[1], d.get("expires_on", "2099-12-31")).to_dict())
                return self._send(200, p.kyc_transition(rest[1], d["target"], d.get("expires_on", "")).to_dict())
            if method == "POST" and len(rest) == 3 and rest[0] == "investors" and rest[2] == "deposit":
                d = self._body(); return self._send(200, {"investor_id": rest[1],
                                                          "cash": str(p.deposit_cash(rest[1], d["amount"]))})
            if method == "POST" and rest == ["buy"]:
                d = self._body(); return self._send(200, p.buy_primary(d["property_id"], d["investor_id"], d["shares"]))
            if method == "POST" and rest == ["transfer"]:
                d = self._body()
                return self._send(200, p.transfer_shares(d["property_id"], d["sender"], d["recipient"],
                                                         d["shares"], d.get("price_per_share")))
            if method == "POST" and rest == ["rent"]:
                d = self._body()
                dist = p.distribute_rent(d["property_id"], d["period"], d["gross_rent"],
                                         d.get("expenses", "0"), d.get("withholding_percent", "10"))
                return self._send(201, dist.to_dict())
            if method == "GET" and len(rest) == 2 and rest[0] == "portfolio":
                return self._send(200, p.portfolio(rest[1]))
            if method == "GET" and rest == ["audit"]:
                return self._send(200, {"valid": p.audit.verify(),
                                        "entries": [e.to_dict() for e in p.audit.entries]})
            raise NotFoundError(f"no route for {method} {parsed.path}")
        def _handle(self, method):
            try: self._route(method)
            except RealEstateError as exc:
                self._send(exc.http_status, {"error": {"code": exc.code, "message": str(exc)}})
            except KeyError as exc:
                self._send(422, {"error": {"code": "validation_error", "message": f"missing field {exc}"}})
            except Exception:
                log.exception("unhandled error"); self._send(500, {"error": {"code": "internal", "message": "internal error"}})
        def do_GET(self): self._handle("GET")
        def do_POST(self): self._handle("POST")
    return Handler

def serve(host="127.0.0.1", port=8766, platform=None):
    platform = platform if platform is not None else seed_demo()
    server = ThreadingHTTPServer((host, port), make_handler(platform))
    print(f"Real Estate Tokenisation demo API on http://{host}:{port} (demo data)")
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    serve(os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8766")))
