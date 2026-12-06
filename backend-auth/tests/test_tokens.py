import base64, hashlib, hmac, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import importlib.util
spec = importlib.util.spec_from_file_location("tokens", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "accounts", "tokens.py"))
tokens = importlib.util.module_from_spec(spec); spec.loader.exec_module(tokens)

S, NOW = "secret-A", 1_700_000_000
def bad(tok, secret=S, now=NOW + 5, why=""):
    try: tokens.read_token(tok, secret, now=now)
    except tokens.TokenError: return
    raise SystemExit("ACCEPTED but should be rejected: " + why)

t = tokens.make_token("  Dilnoza@Gmail.com ", S, now=NOW)
assert tokens.read_token(t, S, now=NOW + 60) == "dilnoza@gmail.com"
print("1 round trip, email trimmed + lowercased                  OK")

body, sig = t.split(".")
flip = lambda s: s[:-1] + ("A" if s[-1] != "A" else "B")
bad(flip(body) + "." + sig, why="tampered payload")
bad(body + "." + flip(sig), why="tampered signature")
other = tokens.make_token("victim@gmail.com", S, now=NOW).split(".")[0]
bad(other + "." + sig, why="payload swapped onto someone else's signature")
print("2 tampered payload / signature / swapped payload rejected OK")

bad(t, secret="secret-B", why="wrong secret")
print("3 token from another secret rejected                      OK")

assert tokens.read_token(t, S, now=NOW + tokens.DEFAULT_TTL - 1)
bad(t, now=NOW + tokens.DEFAULT_TTL, why="expired at boundary")
bad(t, now=NOW + tokens.DEFAULT_TTL + 999, why="expired")
print("4 valid until expiry, rejected at and after it            OK")

for junk in ("", "abc", "a.b.c", ".", "a.", ".b", None, 123, b"x.y", "é.é", "%%%.%%%"):
    bad(junk, why=repr(junk))
print("5 malformed input (11 shapes) rejected, never crashes     OK")

# signature without the domain prefix must not verify
raw = hmac.new(S.encode(), body.encode(), hashlib.sha256).digest()
bad(body + "." + base64.urlsafe_b64encode(raw).rstrip(b"=").decode(), why="no-prefix HMAC")
print("6 HMAC made without the domain prefix rejected            OK")

try: tokens.make_token("a@b.co", ""); raise SystemExit("made token with empty secret")
except ValueError: pass
bad(t, secret="", why="empty secret on read")
noemail = tokens._b64e(b'{"e":"nope","iat":1,"exp":9999999999}')
bad(noemail + "." + tokens._b64e(tokens._sign(noemail, S)), now=NOW, why="validly signed but not an email")
print("7 empty secret refused; signed non-email payload refused  OK")
print("ALL 7 TOKEN CHECKS PASSED")
