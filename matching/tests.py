from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, SimpleTestCase
from django.urls import reverse

from accounts.models import FoodPreferences, Profile
from .models import Interaction, Match
from .services import (
    get_shared_phone_number,
    record_interaction,
    score_food_preferences,
)


User = get_user_model()


# Like/Pass and Mutual Matching Tests

class MatchingTests(TestCase):

    def setUp(self):
        # Create two sample users for each test
        self.alice = User.objects.create_user(
            email="alice@example.com",
            password="testpassword123",
        )

        self.bob = User.objects.create_user(
            email="bob@example.com",
            password="testpassword123",
        )

    def test_single_like_does_not_create_match(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)

        self.assertEqual(Interaction.objects.count(), 1)
        self.assertEqual(Match.objects.count(), 0)

    def test_mutual_likes_create_one_match(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)
        record_interaction(self.bob, self.alice, Interaction.LIKE)

        self.assertEqual(Interaction.objects.count(), 2)
        self.assertEqual(Match.objects.count(), 1)

        match = Match.objects.first()

        self.assertEqual(
            {match.user1, match.user2},
            {self.alice, self.bob},
        )

    def test_pass_does_not_create_match(self):
        record_interaction(self.alice, self.bob, Interaction.PASS)
        record_interaction(self.bob, self.alice, Interaction.LIKE)

        self.assertEqual(Match.objects.count(), 0)

    def test_cannot_interact_with_self(self):
        with self.assertRaises(ValidationError):
            record_interaction(
                self.alice,
                self.alice,
                Interaction.LIKE,
            )

        self.assertEqual(Interaction.objects.count(), 0)

    def test_duplicate_interaction_rejected(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)

        with self.assertRaises(ValidationError):
            record_interaction(
                self.alice,
                self.bob,
                Interaction.LIKE,
            )

        self.assertEqual(Interaction.objects.count(), 1)
        self.assertEqual(Match.objects.count(), 0)

    def test_invalid_action_rejected(self):
        with self.assertRaises(ValidationError):
            record_interaction(
                self.alice,
                self.bob,
                "maybe",
            )

        self.assertEqual(Interaction.objects.count(), 0)

    def test_duplicate_match_rejected(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)
        record_interaction(self.bob, self.alice, Interaction.LIKE)

        match = Match.objects.first()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Match.objects.create(
                    user1=match.user1,
                    user2=match.user2,
                )

        self.assertEqual(Match.objects.count(), 1)

    def test_reversed_match_rejected(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)
        record_interaction(self.bob, self.alice, Interaction.LIKE)

        match = Match.objects.first()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Match.objects.create(
                    user1=match.user2,
                    user2=match.user1,
                )

        self.assertEqual(Match.objects.count(), 1)

    def test_duplicate_like_after_match(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)
        record_interaction(self.bob, self.alice, Interaction.LIKE)

        with self.assertRaises(ValidationError):
            record_interaction(
                self.alice,
                self.bob,
                Interaction.LIKE,
            )

        self.assertEqual(Interaction.objects.count(), 2)
        self.assertEqual(Match.objects.count(), 1)


# Food Compatibility Tests

class FoodCompatibilityTest(SimpleTestCase):

    def make_preferences(self, **overrides):
        values = {
            "favorite_cuisine": "Italian",
            "disliked_cuisine": "",
            "dietary_restrictions": "",
            "favorite_food": "Pizza",
            "preferred_price_range": "$$",
            "preferred_dining_atmosphere": "Casual",
            "willing_to_try_new_foods": True,
        }
        values.update(overrides)
        return FoodPreferences(**values)

    def test_matching_preference_score_100(self):
        first = self.make_preferences()
        second = self.make_preferences()
        result = score_food_preferences(first, second)

        self.assertEqual(result["score"], 100)
        self.assertIsNone(result["reason"])
        self.assertEqual(len(result["breakdown"]), 5)
        self.assertTrue(
            all(item["matched"] for item in result["breakdown"].values())
        )

    def test_matching_preference_score_0(self):
        first = self.make_preferences()
        second = self.make_preferences(
            favorite_cuisine="Japanese",
            favorite_food="Sushi",
            preferred_price_range="$$$",
            preferred_dining_atmosphere="Quiet",
            willing_to_try_new_foods=False,
        )

        result = score_food_preferences(first, second)
        self.assertEqual(result["score"], 0)

    def test_price_and_atmosphere_mismatch(self):
        first = self.make_preferences()
        second = self.make_preferences(
            preferred_price_range="$$$",
            preferred_dining_atmosphere="Quiet",
        )

        result = score_food_preferences(first, second)
        self.assertEqual(result["score"], 60)
        self.assertFalse(
            result["breakdown"]["preferred_price_range"]["matched"]
        )
        self.assertFalse(
            result["breakdown"]["preferred_dining_atmosphere"]["matched"]
        )

    def test_missing_preferences(self):
        preferences = self.make_preferences()

        for first, second in (
            (preferences, None),
            (None, preferences),
            (None, None),
        ):
            with self.subTest(first=first, second=second):
                result = score_food_preferences(first, second)
                self.assertIsNone(result["score"])
                self.assertTrue(result["reason"])
                self.assertEqual(result["breakdown"], {})

    def test_blank_optional_fields(self):
        first = self.make_preferences(favorite_food="")
        second = self.make_preferences()

        result = score_food_preferences(first, second)
        self.assertEqual(result["score"], 100)
        self.assertNotIn("favorite_food", result["breakdown"])

    def test_false_is_a_valid_answer(self):
        first = self.make_preferences(willing_to_try_new_foods=False)
        second = self.make_preferences(willing_to_try_new_foods=False)

        result = score_food_preferences(first, second)
        self.assertEqual(result["score"], 100)
        self.assertTrue(
            result["breakdown"]["willing_to_try_new_foods"]["matched"]
        )

    def test_no_compareable_fields(self):
        first = self.make_preferences(
            favorite_cuisine="",
            favorite_food="",
            preferred_price_range="",
            preferred_dining_atmosphere="",
            willing_to_try_new_foods=None,
        )
        second = self.make_preferences()

        result = score_food_preferences(first, second)
        self.assertIsNone(result["score"])
        self.assertTrue(result["reason"])
        self.assertEqual(result["breakdown"], {})

    def test_cuisine_conflict(self):
        first = self.make_preferences()
        second = self.make_preferences(
            favorite_cuisine="Japanese",
            disliked_cuisine="Italian",
        )

        result = score_food_preferences(first, second)
        reversed_result = score_food_preferences(second, first)

        self.assertEqual(result["score"], 50)
        self.assertEqual(result["cuisine_conflicts"], 1)
        self.assertEqual(result, reversed_result)


# Sprint 4 - My Matches and Match Detail Tests

class MatchPageTests(TestCase):

    def setUp(self):
        # Create three sample users
        self.alice = User.objects.create_user(
            email="alice@example.com",
            password="testpassword123",
        )

        self.bob = User.objects.create_user(
            email="bob@example.com",
            password="testpassword123",
        )

        self.charlie = User.objects.create_user(
            email="charlie@example.com",
            password="testpassword123",
        )

        # Alice and Bob mutually like each other
        record_interaction(self.alice, self.bob, Interaction.LIKE)
        record_interaction(self.bob, self.alice, Interaction.LIKE)

        self.match = Match.objects.get()

    def test_matches_page_requires_login(self):
        # Logged-out users should be redirected
        response = self.client.get(reverse("matches"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.url)

    def test_match_detail_requires_login(self):
        response = self.client.get(
            reverse("match_detail", args=[self.match.id])
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.url)

    def test_matches_page_shows_own_match(self):
        # Alice should see her match with Bob
        self.client.force_login(self.alice)

        response = self.client.get(reverse("matches"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "matching/matches.html")
        self.assertEqual(len(response.context["matches"]), 1)

        match_item = response.context["matches"][0]

        self.assertEqual(match_item["match"], self.match)
        self.assertEqual(match_item["other_user"], self.bob)

    def test_other_user_sees_same_match(self):
        # Bob should also see the match with Alice
        self.client.force_login(self.bob)

        response = self.client.get(reverse("matches"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["matches"]), 1)

        match_item = response.context["matches"][0]

        self.assertEqual(match_item["match"], self.match)
        self.assertEqual(match_item["other_user"], self.alice)

    def test_unrelated_user_cannot_see_match(self):
        # Charlie should not see Alice and Bob's match
        self.client.force_login(self.charlie)

        response = self.client.get(reverse("matches"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["matches"]), 0)
        self.assertNotContains(
            response,
            reverse("match_detail", args=[self.match.id]),
        )

    def test_empty_matches_state(self):
        # Charlie has no matches
        self.client.force_login(self.charlie)

        response = self.client.get(reverse("matches"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No matches yet!")
        self.assertContains(response, "Explore Profiles")

    def test_match_detail_access_for_alice(self):
        self.client.force_login(self.alice)

        response = self.client.get(
            reverse("match_detail", args=[self.match.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "matching/match_detail.html",
        )
        self.assertEqual(response.context["match"], self.match)
        self.assertEqual(response.context["other_user"], self.bob)

    def test_match_detail_access_for_bob(self):
        self.client.force_login(self.bob)

        response = self.client.get(
            reverse("match_detail", args=[self.match.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["other_user"], self.alice)

    def test_unrelated_user_cannot_open_match(self):
        # Charlie should receive a 404
        self.client.force_login(self.charlie)

        response = self.client.get(
            reverse("match_detail", args=[self.match.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_nonexistent_match_returns_404(self):
        self.client.force_login(self.alice)

        response = self.client.get(
            reverse("match_detail", args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_matches_page_links_to_detail(self):
        self.client.force_login(self.alice)

        response = self.client.get(reverse("matches"))

        self.assertContains(
            response,
            reverse("match_detail", args=[self.match.id]),
        )
        self.assertContains(response, "View Match")

    def test_match_detail_links_to_restaurants(self):
        # Verify Caroline's restaurant recommendation URL
        self.client.force_login(self.alice)

        response = self.client.get(
            reverse("match_detail", args=[self.match.id])
        )

        expected_url = (
            f"/restaurants/recommendations/{self.match.id}/"
        )

        self.assertContains(response, expected_url)
        self.assertContains(
            response,
            "Find Restaurants for Us",
        )

    def test_match_detail_links_back_to_matches(self):
        self.client.force_login(self.alice)

        response = self.client.get(
            reverse("match_detail", args=[self.match.id])
        )

        self.assertContains(response, reverse("matches"))
        self.assertContains(response, "Back to My Matches")


# Contact Sharing Tests


class ContactSharingTests(TestCase):

    PHONE_NUMBER = "(863) 555-0123"
    NOT_SHARED = "Your match hasn't shared a phone number yet."

    def setUp(self):
        self.alice = self.create_user("alice", "F", ["M"])
        self.bob = self.create_user("bob", "M", ["F"])
        self.charlie = self.create_user("charlie", "M", ["F"])

        # Bob shares his number with mutual matches
        self.bob.profile.phone_number = self.PHONE_NUMBER
        self.bob.profile.share_phone_number = True
        self.bob.profile.save()

    def create_user(self, name, gender, interested_in):
        user = User.objects.create_user(
            email=f"{name}@example.com",
            password="testpassword123",
        )
        profile = Profile.objects.create(
            user=user,
            name=name.title(),
            age=21,
            gender=gender,
            location="Lakeland",
            interested_in=interested_in,
        )
        FoodPreferences.objects.create(
            profile=profile,
            favorite_cuisine="Italian",
            preferred_price_range="$$",
            preferred_dining_atmosphere="Casual",
        )
        return user

    def create_match(self):
        record_interaction(self.alice, self.bob, Interaction.LIKE)
        record_interaction(self.bob, self.alice, Interaction.LIKE)
        return Match.objects.get()

    def view_match(self, user, match):
        self.client.force_login(user)
        return self.client.get(reverse("match_detail", args=[match.pk]))

    def assert_number_hidden(self, response):
        # The last seven digits appear in both the link and displayed number
        self.assertNotContains(response, "555-0123")
        self.assertNotContains(response, "5550123")

    def test_mutual_match_can_view_shared_number(self):
        response = self.view_match(self.alice, self.create_match())

        self.assertContains(response, "Get in Touch")
        self.assertContains(response, self.PHONE_NUMBER)
        self.assertContains(response, 'href="tel:+18635550123"')
        self.assertIn("no-store", response["Cache-Control"])

    def test_sharing_is_one_directional(self):
        # Alice has no number, and Bob should not be shown his own
        response = self.view_match(self.bob, self.create_match())

        self.assertContains(response, self.NOT_SHARED)
        self.assert_number_hidden(response)

    def test_withdrawing_consent_removes_access(self):
        match = self.create_match()
        self.assertContains(
            self.view_match(self.alice, match),
            self.PHONE_NUMBER,
        )

        self.bob.profile.share_phone_number = False
        self.bob.profile.save()

        response = self.view_match(self.alice, match)
        self.assertContains(response, self.NOT_SHARED)
        self.assertNotContains(response, "tel:")
        self.assert_number_hidden(response)

    def test_removing_number_removes_access(self):
        match = self.create_match()

        self.bob.profile.phone_number = ""
        self.bob.profile.save()

        response = self.view_match(self.alice, match)
        self.assertContains(response, self.NOT_SHARED)
        self.assertNotContains(response, "tel:")

    def test_match_without_a_profile_still_loads(self):
        match = self.create_match()
        self.bob.profile.delete()

        response = self.view_match(self.alice, match)
        self.assertContains(response, self.NOT_SHARED)

    def test_user_outside_match_cannot_access_number(self):
        match = self.create_match()

        response = self.view_match(self.charlie, match)
        self.assertEqual(response.status_code, 404)

        # The backend check also refuses users outside the match
        self.assertIsNone(get_shared_phone_number(self.charlie, match))
        self.assertIsNone(get_shared_phone_number(AnonymousUser(), match))

    def test_logged_out_user_cannot_access_number(self):
        match = self.create_match()

        response = self.client.get(reverse("match_detail", args=[match.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_discovery_does_not_show_number(self):
        self.client.force_login(self.alice)

        response = self.client.get(reverse("discover"))
        self.assertContains(response, "Bob")
        self.assert_number_hidden(response)

    def test_incoming_likes_do_not_show_number(self):
        record_interaction(self.bob, self.alice, Interaction.LIKE)
        self.client.force_login(self.alice)

        response = self.client.get(reverse("Liked_You"))
        self.assertContains(response, "Bob")
        self.assert_number_hidden(response)

    def test_matches_list_does_not_show_number(self):
        self.create_match()
        self.client.force_login(self.alice)

        response = self.client.get(reverse("matches"))
        self.assertContains(response, "Bob")
        self.assert_number_hidden(response)

    @patch("restaurants.views.search_restaurants")
    def test_restaurant_recommendations_still_work(self, search_restaurants):
        search_restaurants.return_value = [{
            "name": "Test Trattoria",
            "location": "Lakeland",
            "cuisine": "Italian Restaurant",
            "price_range": "$$",
            "website": None,
            "maps_url": "https://example.com/",
        }]
        match = self.create_match()
        self.client.force_login(self.alice)

        response = self.client.get(
            reverse("match_restaurant_recommendations", args=[match.pk])
        )

        search_restaurants.assert_called_once_with(
            "Italian restaurants in Lakeland"
        )
        self.assertContains(response, "Test Trattoria")
        self.assert_number_hidden(response)


# Liked You Page Tests

class LikedYouTests(TestCase):

    def setUp(self):
        self.alice = User.objects.create_user(
            email="alice@example.com",
            password="testpassword123",
        )
        self.bob = User.objects.create_user(
            email="bob@example.com",
            password="testpassword123",
        )

        # Bob likes Alice, and Alice has not responded yet
        record_interaction(self.bob, self.alice, Interaction.LIKE)
        self.incoming_like = Interaction.objects.get()

        self.url = reverse("Liked_You")
        self.client.force_login(self.alice)

    def test_page_loads_with_pending_like(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'action="{self.url}"')
        self.assertContains(response, "Accept")

    def test_accepting_creates_match(self):
        response = self.client.post(self.url, {
            "interaction_id": self.incoming_like.pk,
            "action": Interaction.LIKE,
        })

        self.assertRedirects(response, self.url)
        self.assertEqual(Match.objects.count(), 1)

    def test_denying_does_not_create_match(self):
        response = self.client.post(self.url, {
            "interaction_id": self.incoming_like.pk,
            "action": Interaction.PASS,
        })

        self.assertRedirects(response, self.url)
        self.assertEqual(Match.objects.count(), 0)

    def test_invalid_action_redirects_back(self):
        response = self.client.post(self.url, {
            "interaction_id": self.incoming_like.pk,
            "action": "maybe",
        })

        self.assertRedirects(response, self.url)
        self.assertEqual(Match.objects.count(), 0)
