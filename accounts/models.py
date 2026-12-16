
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator


# Accepts common US formats, such as (863) 555-0123, 863-555-0123,
# 8635550123 and +1 863 555 0123
validate_us_phone_number = RegexValidator(
    regex=(
        r"^(?:\+?1[-. ]?)?"
        r"(?:\([2-9][0-9]{2}\)|[2-9][0-9]{2})[-. ]?"
        r"[2-9][0-9]{2}[-. ]?[0-9]{4}\Z"
    ),
    message="Enter a valid US phone number, such as (863) 555-0123.",
)


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    # Bio and profile prompt are optional; other profile inputs are required
    name = models.CharField(max_length=100)
    age = models.PositiveIntegerField(validators=[MinValueValidator(18)])
    gender = models.CharField(
        max_length=10,
        choices=[('M', 'Male'), ('F', 'Female'), ('O', 'Other')]
    )
    bio = models.TextField(blank=True)
    location = models.CharField(max_length=100)
    interested_in = models.JSONField(default=list)
    distance_preference = models.PositiveIntegerField(
        default=25,
        validators=[MinValueValidator(1)],
    )
    profile_prompt = models.CharField(max_length=300, blank=True)
    photo = models.ImageField(
        upload_to="profile_photos/",
        blank=True
    )

    # Optional contact information. Never show this to another user directly;
    # use matching.services.get_shared_phone_number, which checks access.
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        validators=[validate_us_phone_number],
    )
    share_phone_number = models.BooleanField(default=False)

    # Light/Dark appearance settings
    THEME_CHOICES = [
        ("light", "Light Mode"),
        ("dark", "Dark Mode"),
    ]

    theme = models.CharField(
        max_length=5,
        choices=THEME_CHOICES,
        default="light",
    )

    def __str__(self):
        return self.name


class FoodPreferences(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE)

    favorite_cuisine = models.CharField(max_length=100)
    disliked_cuisine = models.CharField(max_length=100, blank=True)
    dietary_restrictions = models.CharField(max_length=100, blank=True)
    favorite_food = models.CharField(max_length=100, blank=True)
    preferred_price_range = models.CharField(max_length=20)
    preferred_dining_atmosphere = models.CharField(max_length=100)
    willing_to_try_new_foods = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.profile.name}'s Food Preferences"
