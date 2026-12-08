from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Credit, DiscRelease, Genre, Movie, Person, Rating, ReleaseDate, StreamingAvailability
from library.models import LibraryEntry


class SeedDemoTests(TestCase):
    def test_seed_demo_is_offline_complete_and_idempotent(self):
        output = StringIO()
        with patch("httpx.Client.request", side_effect=AssertionError("seed_demo must not use the network")):
            call_command("seed_demo", stdout=output)

        movie_count = Movie.objects.filter(tmdb_id__gte=900001, tmdb_id__lte=900183).count()
        self.assertEqual(movie_count, 183)
        self.assertGreaterEqual(Credit.objects.count(), movie_count * 6)
        self.assertGreaterEqual(Rating.objects.count(), movie_count * 18)
        self.assertGreaterEqual(ReleaseDate.objects.count(), movie_count * 9)
        self.assertGreaterEqual(DiscRelease.objects.count(), movie_count * 2)
        self.assertGreaterEqual(StreamingAvailability.objects.count(), movie_count * 6)
        self.assertIn("No network requests were made", output.getvalue())

        seeded_counts = (
            Movie.objects.count(),
            Genre.objects.count(),
            Person.objects.count(),
            Credit.objects.count(),
            Rating.objects.count(),
            ReleaseDate.objects.count(),
            DiscRelease.objects.count(),
            StreamingAvailability.objects.count(),
        )
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(seeded_counts, (
            Movie.objects.count(),
            Genre.objects.count(),
            Person.objects.count(),
            Credit.objects.count(),
            Rating.objects.count(),
            ReleaseDate.objects.count(),
            DiscRelease.objects.count(),
            StreamingAvailability.objects.count(),
        ))
        self.assertEqual(Movie.objects.filter(tmdb_id__gte=900001, tmdb_id__lte=900183).count(), 183)
        self.assertEqual(Rating.objects.filter(movie__tmdb_id__gte=900001, movie__tmdb_id__lte=900183).count(), movie_count * 19)

        expected_shelves = ["In cinemas now", "New on digital", "New on disc", "Coming soon"]
        for country in ("uz", "ru", "us"):
            response = self.client.get(reverse("home"), {"country": country})
            self.assertEqual(response.status_code, 200)
            self.assertEqual([shelf[0] for shelf in response.context["shelves"]], expected_shelves)
            for title, movies, shelf_country in response.context["shelves"]:
                with self.subTest(country=country, shelf=title):
                    self.assertTrue(movies)
                    self.assertEqual(shelf_country, country)
                    self.assertTrue(movies[0].rating_strip)

        movie = Movie.objects.get(tmdb_id=900001)
        detail = self.client.get(reverse("movie-detail", args=[movie.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.context["imdb_history_count"], 3)
        self.assertEqual(detail.context["imdb_chart"]["scores"], [
            float(score) / 10
            for score in movie.ratings.filter(source=Rating.Source.IMDB)
            .order_by("fetched_at").values_list("score", flat=True)
        ])
        self.assertEqual(detail.context["release_dates"].count(), 9)
        self.assertEqual(detail.context["disc_releases"].count(), 2)
        self.assertContains(detail, "Release timeline")
        self.assertContains(detail, "Disc editions")
        self.assertContains(detail, "HDR · Audio")
        self.assertContains(detail, 'id="imdb-history-data"')

        user = get_user_model().objects.create_user(username="demo-viewer", password="demo-password")
        LibraryEntry.objects.create(
            user=user,
            movie=movie,
            status=LibraryEntry.Status.WATCHED,
            watched_at=timezone.localdate(),
        )
        self.client.force_login(user)
        library = self.client.get(reverse("library"))
        self.assertEqual(library.status_code, 200)
        self.assertEqual(library.context["watched_chart"]["values"], [1])
        self.assertTrue(library.context["genre_chart"]["labels"])
        self.assertContains(library, 'id="watched-chart-data"')
        self.assertContains(library, 'id="genre-chart-data"')