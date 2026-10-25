"""Extractor regression tests — profile form fields must reach scoring.

Regression test for a live-found defect: the profile form's primary
"Skills" input writes to ``skills_summary``, but the extractor never
parsed it, so that input contributed ZERO to match scores. Changing
skills_summary never moved any score (verified live: top score stayed
31/100 across a total skills rewrite).

These tests construct in-memory ORM objects — no database needed.
"""

from __future__ import annotations

from app.matching.extractor import (
    OpportunityFeatures,
    extract_profile_features,
)
from app.matching.scorer import score_match
from app.models.profile import Profile


def _profile(**kwargs) -> Profile:
    """Build an unsaved Profile with minimal required fields."""
    defaults = dict(name="Test User", email="test@example.com")
    defaults.update(kwargs)
    return Profile(**defaults)


class TestSkillsSummaryExtraction:
    def test_skills_summary_parsed_into_features(self):
        profile = _profile(
            skills_summary="python, fastapi, react, kubernetes"
        )
        features = extract_profile_features(profile)
        assert "python" in features.skills_summary_skills
        assert "fastapi" in features.skills_summary_skills
        assert "react" in features.skills_summary_skills
        assert "kubernetes" in features.skills_summary_skills

    def test_skills_summary_included_in_all_skills(self):
        # The text extractor is keyword-based (curated tech list), so use
        # keywords it knows: python, react, docker.
        profile = _profile(skills_summary="python, react, docker")
        features = extract_profile_features(profile)
        assert "python" in features.all_skills
        assert "react" in features.all_skills
        assert "docker" in features.all_skills

    def test_skills_summary_affects_match_score(self):
        """An opportunity matching skills_summary must score above one that doesn't."""
        profile = _profile(skills_summary="python, fastapi, react")

        matching = extract_profile_features(profile)
        result_match = score_match(
            matching,
            OpportunityFeatures(
                title="Backend Engineer", type="FULL_TIME",
                description_skills={"python", "fastapi", "react"},
            ),
        )
        result_miss = score_match(
            matching,
            OpportunityFeatures(
                title="Backend Engineer", type="FULL_TIME",
                description_skills={"cobol", "mainframe"},
            ),
        )
        assert result_match.skill_overlap_score > result_miss.skill_overlap_score
        assert len(result_match.matched_skills) >= 3

    def test_changing_skills_summary_changes_score(self):
        """Live regression: rewriting skills must move the score."""
        opp = OpportunityFeatures(
            title="Python Engineer", type="FULL_TIME",
            description_skills={"python", "django"},
        )
        python_profile = extract_profile_features(
            _profile(skills_summary="python, django")
        )
        art_profile = extract_profile_features(
            _profile(skills_summary="calligraphy, art history")
        )
        assert (score_match(python_profile, opp).score
                > score_match(art_profile, opp).score)

    def test_empty_skills_summary_is_safe(self):
        profile = _profile(skills_summary=None)
        features = extract_profile_features(profile)
        assert features.skills_summary_skills == set()
        assert features.all_skills == set()

    def test_empty_string_skills_summary_is_safe(self):
        profile = _profile(skills_summary="")
        features = extract_profile_features(profile)
        assert features.skills_summary_skills == set()


class TestPreferenceFieldExtraction:
    def test_preferences_extracted(self):
        profile = _profile(
            preferred_role_types="FULL_TIME",
            geographic_preference="Remote",
            current_city="Chennai",
            preferred_cities="Bangalore, Chennai",
        )
        features = extract_profile_features(profile)
        assert features.preferred_role_types == "FULL_TIME"
        assert features.geographic_preference == "Remote"
        assert features.current_city == "Chennai"
        assert features.preferred_cities == "Bangalore, Chennai"

    def test_role_preference_changes_type_fit(self):
        opp = OpportunityFeatures(title="Backend Engineer", type="FULL_TIME")
        full_time_pref = extract_profile_features(
            _profile(preferred_role_types="FULL_TIME")
        )
        research_pref = extract_profile_features(
            _profile(preferred_role_types="RESEARCH")
        )
        assert (score_match(full_time_pref, opp).type_fit_score
                > score_match(research_pref, opp).type_fit_score)
