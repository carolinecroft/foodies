from django import forms
from .models import Profile, FoodPreferences, validate_us_phone_number


CUISINE_CHOICES = [
    ("Asian", [
        ("Chinese", "Chinese"),
        ("Japanese", "Japanese"),
        ("Korean", "Korean"),
        ("Thai", "Thai"),
        ("Indian", "Indian"),
        ("Vietnamese", "Vietnamese"),
    ]),
    ("African", [
        ("Ethiopian", "Ethiopian"),
        ("Nigerian", "Nigerian"),
        ("Ghanaian", "Ghanaian"),
        ("Moroccan", "Moroccan"),
    ]),
    ("Caribbean", [
        ("Jamaican", "Jamaican"),
        ("Haitian", "Haitian"),
        ("Trinidadian", "Trinidadian"),
        ("Cuban", "Cuban"),
    ]),
    ("European", [
        ("Italian", "Italian"),
        ("French", "French"),
        ("Greek", "Greek"),
        ("Spanish", "Spanish"),
    ]),
    ("The Americas", [
        ("American", "American"),
        ("Mexican", "Mexican"),
        ("Brazilian", "Brazilian"),
        ("Peruvian", "Peruvian"),
    ]),
    ("Middle Eastern & Mediterranean", [
        ("Lebanese", "Lebanese"),
        ("Turkish", "Turkish"),
        ("Persian", "Persian"),
        ("Mediterranean", "Mediterranean"),
    ]),
]



class ProfileForm(forms.ModelForm):
    interested_in = forms.MultipleChoiceField(
        choices=Profile._meta.get_field("gender").choices,
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label="Interested in",
    )


    class Meta:
        model = Profile
        fields = [
            "name",
            "age",
            "gender",
            "bio",
            "location",
            "interested_in",
            "distance_preference",
            "profile_prompt",
            "photo",
            "phone_number",
            "share_phone_number",
            "theme",
        ]

        labels = {
            "name": "Display name",
            "distance_preference": "Maximum distance (miles)",
            "profile_prompt": "What would your ideal first date look like?",
            "share_phone_number": "Share my phone number with mutual matches.",
        }

        help_texts = {
            "share_phone_number": (
                "Your number will only be visible to your mutual matches, "
                "and only while sharing is enabled. "
                "You can turn this off at any time."
            ),
        }

        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
            "profile_prompt": forms.Textarea(attrs={"rows": 3}),
            "theme": forms.RadioSelect,
            "phone_number": forms.TelInput(attrs={
                "autocomplete": "tel",
                "placeholder": "(863) 555-0123",
            }),
        }

    def clean_phone_number(self):
        # Save every valid number in the same format
        phone_number = self.cleaned_data["phone_number"]

        if not phone_number:
            return ""

        # Validate before formatting, because model validators run afterwards
        validate_us_phone_number(phone_number)

        digits = "".join(filter(str.isdigit, phone_number))[-10:]
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"

    def clean(self):
        cleaned_data = super().clean()

        # Removing a number also withdraws consent, so a number added later
        # is not shared until the user opts in again
        if not cleaned_data.get("phone_number"):
            cleaned_data["share_phone_number"] = False

        return cleaned_data


class FoodPreferencesForm(forms.ModelForm):
    favorite_cuisine = forms.ChoiceField(
        choices=[("", "Select a cuisine")] + CUISINE_CHOICES,
        required=True,
    )

    disliked_cuisine = forms.ChoiceField(
        choices=[("", "None")] + CUISINE_CHOICES,
        required=False,
    )

    preferred_price_range = forms.ChoiceField(
        choices=[
            ("", "Select a price range"),
            ("$", "$"),
            ("$$", "$$"),
            ("$$$", "$$$"),
        ],
        required=True,
    )

    preferred_dining_atmosphere = forms.ChoiceField(
        choices=[
            ("", "Select an atmosphere"),
            ("Casual", "Casual"),
            ("Quiet", "Quiet"),
            ("Social", "Social"),
        ],
        required=True,
    )

    willing_to_try_new_foods = forms.TypedChoiceField(
        choices=[
            ("True", "Yes"),
            ("False", "No"),
        ],
        coerce=lambda value: value == "True",
        widget=forms.RadioSelect,
        required=True,
    )

    class Meta:
        model = FoodPreferences
        fields = [
            "favorite_cuisine",
            "disliked_cuisine",
            "dietary_restrictions",
            "favorite_food",
            "preferred_price_range",
            "preferred_dining_atmosphere",
            "willing_to_try_new_foods",
        ]
