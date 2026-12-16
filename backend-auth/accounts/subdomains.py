"""
ALTB subdomen qoidalari (Django'ga bog'liq emas, alohida testlanadi).

- normalize():  "Behruz DD_" -> "behruz-dd"
- check_name(): (True, "") yoki (False, "invalid_name" | "reserved" | "blocked")
- suggest():    band yoki taqiqlangan nom uchun bo'sh, ruxsat etilgan muqobillar
- random_name(): "sunny-fox-42" kabi tasodifiy nom

Taqiqlangan so'zlar fishingga (bank/to'lov/brend nomi bilan soxta kirish sahifasi) va
noqonuniy kontentga qarshi faqat BIRINCHI qatlam. Asosiy himoya: login majburiyligi
(har tunnel egasi ma'lum), shikoyat sahifasi, avtomatik to'xtatish va admin bloklashi.
"""
import re
import secrets

MIN_LEN, MAX_LEN = 3, 30
_VALID = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")

# Tizim o'zi ishlatadigan yoki foydalanuvchini chalg'itadigan nomlar
RESERVED = {
    "www", "api", "app", "admin", "relay", "mail", "smtp", "ftp", "ns", "ns1", "ns2", "status",
    "docs", "help", "support", "blog", "dashboard", "auth", "login", "static", "cdn", "assets",
    "altb", "jprq", "root", "test", "dev", "staging", "prod", "abuse", "security", "billing",
}

# Nomning istalgan joyida uchrasa taqiqlanadi (uzun, boshqa so'zga tasodifan tushmaydi)
BLOCKED_SUBSTRINGS = (
    "paypal", "google", "icloud", "microsoft", "outlook", "office365", "facebook", "instagram",
    "whatsapp", "telegram", "netflix", "binance", "metamask", "coinbase", "trustwallet", "steamcommunity",
    "uzcard", "kapitalbank", "ipotekabank", "agrobank", "hamkorbank", "anorbank", "tbcbank", "payme",
    "mygov", "soliq", "phish", "porn", "casino", "darknet", "narko",
)
# Faqat "-" bilan ajratilgan alohida bo'lak bo'lsa taqiqlanadi: "bank-login" yo'q, "alphabet" bor
BLOCKED_TOKENS = {
    "apple", "amazon", "steam", "roblox", "bank", "login", "signin", "signup", "verify", "verification",
    "secure", "wallet", "account", "recovery", "password", "gov", "click", "humo", "xxx", "sex", "bet",
    "betting", "crypto", "airdrop", "giveaway",
}

_ADJ = ("sunny", "quiet", "bold", "calm", "swift", "brisk", "vivid", "lucky", "amber", "misty")
_NOUN = ("fox", "wave", "lynx", "tide", "hawk", "delta", "ridge", "cedar", "comet", "river")


def normalize(name):
    s = (name or "").strip().lower()
    s = re.sub(r"[\s_.]+", "-", s)
    s = re.sub(r"[^a-z0-9-]", "", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:MAX_LEN].strip("-")


def _is_blocked(text, label):
    return any(b in text for b in BLOCKED_SUBSTRINGS) or bool(set(label.split("-")) & BLOCKED_TOKENS)


def check_name(name):
    if not isinstance(name, str) or not (MIN_LEN <= len(name) <= MAX_LEN) or not _VALID.match(name):
        return False, "invalid_name"
    if name in RESERVED:
        return False, "reserved"
    if _is_blocked(name, name):
        return False, "blocked"
    return True, ""


def random_name(rng=None):
    rng = rng or secrets.SystemRandom()
    return f"{rng.choice(_ADJ)}-{rng.choice(_NOUN)}-{rng.randint(10, 99)}"


def suggest(base, is_taken, limit=4, rng=None):
    """
    `is_taken(name) -> bool` bazadan tekshiradi. Asos taqiqlangan bo'lsa (masalan "paypal-login")
    undan nom yasamaymiz, faqat tasodifiy nomlar beramiz.
    """
    rng = rng or secrets.SystemRandom()
    base = normalize(base)[:22].strip("-")
    candidates = []
    if base and not _is_blocked(base, base):
        if len(base) < MIN_LEN:
            base = base + "-app"
        candidates += [
            f"{base}-{rng.randint(2, 99)}", f"{base}-dev", f"{base}-uz", f"my-{base}",
            f"{base}-app", f"{base}{rng.randint(100, 999)}", f"{base}-live", f"{base}-{rng.randint(100, 999)}",
        ]
    candidates += [random_name(rng) for _ in range(8)]

    out = []
    for c in candidates:
        if len(out) >= limit:
            break
        c = normalize(c)
        parts = c.split("-")
        if len(parts) > 1 and parts[-1] == parts[-2]:        # "ali-dev-dev" emas
            continue
        if c in out or not check_name(c)[0] or is_taken(c):
            continue
        out.append(c)
    return out


DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def normalize_domain(domain):
    return (domain or "").strip().lower().rstrip(".")


def check_custom_domain(domain, public_domain):
    """Foydalanuvchining o'z domeni: to'g'ri formatda va bizning *.altb.dev ichida bo'lmasin."""
    if not isinstance(domain, str) or not DOMAIN_RE.match(domain):
        return False, "invalid_domain"
    # IDN/punycode (xn--) domenlar homograph phishing (paypaI.com kabi) uchun ishlatiladi.
    if "xn--" in domain:
        return False, "blocked"
    pd = (public_domain or "").lower()
    if pd and (domain == pd or domain.endswith("." + pd)):
        return False, "invalid_domain"
    if _is_blocked(domain, domain.split(".")[0]):
        return False, "blocked"
    return True, ""
