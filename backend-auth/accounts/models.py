"""
jprq — Email Verification Code model
------------------------------------
6 xonali kodni email va muddat bilan saqlaydi.
Bu faylni asosiy Django app'ingdagi models.py'ga qo'sh (masalan accounts/models.py).
"""

import secrets
from django.db import models
from django.utils import timezone
from datetime import timedelta

# Rejadagi bepul manzillar soni (admin bunga +7 tagacha qo'sha oladi).
PLAN_NAME_LIMITS = {"free": 7, "pro": 5, "team": 20}
MAX_BONUS_NAMES = 7


class EmailVerificationCode(models.Model):
    email = models.EmailField(db_index=True)
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)  # noto'g'ri urinishlar soni
    ip_address = models.GenericIPAddressField(null=True, blank=True)  # spam'ni kuzatish uchun

    class Meta:
        indexes = [
            models.Index(fields=["email", "code"]),
            models.Index(fields=["ip_address", "created_at"]),
        ]

    @staticmethod
    def generate_code():
        # Kriptografik tasodifiy: Mersenne Twister (random) kuzatilib,
        # keyingi kodlarni bashorat qilish mumkin edi.
        return str(secrets.randbelow(900000) + 100000)

    @classmethod
    def create_for_email(cls, email, ip_address=None):
        # Eski, ishlatilmagan kodlarni bekor qilamiz (bir email uchun faqat oxirgi kod ishlaydi)
        cls.objects.filter(email=email, is_used=False).update(is_used=True)

        code = cls.generate_code()
        return cls.objects.create(
            email=email,
            code=code,
            expires_at=timezone.now() + timedelta(minutes=10),
            ip_address=ip_address,
        )

    def is_valid(self):
        return not self.is_used and timezone.now() < self.expires_at and self.attempts < 5

    def __str__(self):
        return f"{self.email} — {self.code} ({'used' if self.is_used else 'active'})"


class License(models.Model):
    PLAN_CHOICES = [
        ("pro", "Pro"),
        ("team", "Team"),
    ]

    key = models.CharField(max_length=29, unique=True, db_index=True)  # ALTB-XXXX-XXXX-XXXX
    email = models.EmailField(db_index=True)
    plan = models.CharField(max_length=10, choices=PLAN_CHOICES, default="pro")

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()  # oylik obuna — 30 kundan keyin tugaydi

    # Litsenziya qaysi qurilmada faollashtirilgani (ixtiyoriy, ko'p qurilmali
    # tarqatishning oldini olish uchun)
    activated_device_id = models.CharField(max_length=128, blank=True, null=True)
    activated_at = models.DateTimeField(blank=True, null=True)

    # To'lov haqida eslatma (admin uchun, masalan "Humo ...1234 dan o'tkazma")
    payment_note = models.CharField(max_length=255, blank=True)

    class Meta:
        indexes = [models.Index(fields=["key", "is_active"])]

    @staticmethod
    def generate_key():
        # ALTB-XXXX-XXXX-XXXX formatida, katta harf+raqam
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # chalkashtiruvchi harflar olib tashlangan (0,O,1,I)
        parts = ["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3)]
        return "ALTB-" + "-".join(parts)

    @classmethod
    def create_license(cls, email, plan="pro", days=30, payment_note=""):
        return cls.objects.create(
            key=cls.generate_key(),
            email=email,
            plan=plan,
            expires_at=timezone.now() + timedelta(days=days),
            payment_note=payment_note,
        )

    def is_valid(self):
        return self.is_active and timezone.now() < self.expires_at

    def tunnel_limit(self):
        return {"pro": 4, "team": 9999}.get(self.plan, 1)

    def __str__(self):
        return f"{self.key} — {self.email} ({self.plan})"


class Referral(models.Model):
    """
    Har bir foydalanuvchi (email tasdiqlangandan keyin) o'ziga xos
    taklif kodiga ega bo'ladi. 3 kishi shu kod orqali ro'yxatdan
    o'tsa, taklif qilgan odamga avtomatik 1 oylik bepul Pro beriladi.
    """
    owner_email = models.EmailField(unique=True, db_index=True)
    code = models.CharField(max_length=10, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Oxirgi qancha taklifda mukofot berilgani (har 3 tada bittadan) —
    # bir xil bosqichda ikki marta litsenziya berib qo'yishning oldini oladi
    last_rewarded_at_count = models.PositiveIntegerField(default=0)

    REFERRALS_NEEDED_FOR_REWARD = 3
    REWARD_DAYS = 30

    class Meta:
        indexes = [models.Index(fields=["code"])]

    @staticmethod
    def generate_code():
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        return "".join(secrets.choice(alphabet) for _ in range(6))

    @classmethod
    def get_or_create_for_email(cls, email):
        referral, created = cls.objects.get_or_create(
            owner_email=email,
            defaults={"code": cls._unique_code()},
        )
        return referral

    @classmethod
    def _unique_code(cls):
        code = cls.generate_code()
        while cls.objects.filter(code=code).exists():
            code = cls.generate_code()
        return code

    def redeemed_count(self):
        return self.referred_users.count()

    def __str__(self):
        return f"{self.owner_email} → {self.code} ({self.redeemed_count()} redeemed)"


class ReferredUser(models.Model):
    """
    Kimdir boshqasining taklif kodi orqali ro'yxatdan o'tganda, shu
    yerga yoziladi — bir email faqat bir marta "taklif qilingan"
    hisoblanadi (o'zini o'zi ko'p marta hisoblab, mukofot yig'ib
    olishning oldini olish uchun).
    """
    referral = models.ForeignKey(Referral, on_delete=models.CASCADE, related_name="referred_users")
    referred_email = models.EmailField(unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.referred_email} via {self.referral.code}"


class TunnelAccount(models.Model):
    """
    Har bir email uchun ALTB manzil holati.

    Free tarifda 7 ta manzil bepul (muddatsiz). Admin har bir foydalanuvchiga
    yana 7 tagacha qo'shimcha (bonus) manzil bera oladi.
    trial_started_at faqat statistika uchun saqlanadi.
    """
    TRIAL_DAYS = 7

    email = models.EmailField(unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    trial_started_at = models.DateTimeField(null=True, blank=True)
    is_banned = models.BooleanField(default=False)
    ban_reason = models.CharField(max_length=255, blank=True)
    last_ip = models.GenericIPAddressField(null=True, blank=True)
    # Admin panel orqali beriladigan qo'shimcha bepul manzillar (0..7)
    bonus_names = models.PositiveSmallIntegerField(default=0)

    def trial_ends_at(self):
        return self.trial_started_at + timedelta(days=self.TRIAL_DAYS) if self.trial_started_at else None

    def __str__(self):
        return f"{self.email}{' (banned)' if self.is_banned else ''}"


class Subdomain(models.Model):
    """Egasi bor nom: altb turi uchun "behruz" (=> behruz.jprq.run yoki behruz.altb.live),
    custom uchun to'liq domen. `domain` bo'sh bo'lsa, ALTB_PUBLIC_DOMAIN ishlatiladi."""
    KIND_CHOICES = [("altb", "ALTB subdomain"), ("custom", "Custom domain")]

    name = models.CharField(max_length=253, unique=True, db_index=True)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default="altb")
    domain = models.CharField(max_length=253, blank=True, default="")
    owner_email = models.EmailField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    is_online = models.BooleanField(default=False)
    requests_total = models.PositiveBigIntegerField(default=0)
    is_suspended = models.BooleanField(default=False)
    suspend_reason = models.CharField(max_length=255, blank=True)

    # Shuncha kun ishlatilmagan nom boshqa foydalanuvchiga o'tishi mumkin
    STALE_DAYS = 30

    def __str__(self):
        return f"{self.name} — {self.owner_email}"


class AbuseReport(models.Model):
    """Ommaviy shikoyat (fishing, zararli dastur, noqonuniy kontent va h.k.)."""
    REASON_CHOICES = [
        ("phishing", "Phishing / fake login"),
        ("malware", "Malware"),
        ("scam", "Scam / fraud"),
        ("illegal", "Illegal content"),
        ("copyright", "Copyright"),
        ("spam", "Spam"),
        ("other", "Other"),
    ]
    STATUS_CHOICES = [("open", "Open"), ("resolved", "Resolved"), ("dismissed", "Dismissed")]

    url = models.CharField(max_length=500)
    subdomain = models.CharField(max_length=253, db_index=True, blank=True)
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, default="other")
    details = models.TextField(max_length=2000, blank=True)
    contact_email = models.EmailField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="open")

    class Meta:
        indexes = [models.Index(fields=["subdomain", "created_at"]), models.Index(fields=["ip_address", "created_at"])]

    def __str__(self):
        return f"{self.subdomain or self.url} — {self.reason} ({self.status})"

