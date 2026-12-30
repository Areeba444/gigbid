from evals.runners.cv_eval import check, guesses_gender, mentions


def test_numbers_match_whole():
    assert mentions("cleaned 48,000 records", "48000")
    assert not mentions("cleaned 48,000 records", "48")
    assert mentions("20% cheaper", "20%") and not mentions("120%", "20%")


def test_one_project_cannot_count_as_two_pieces_of_work():
    work = {"tool": "SQL", "figure": "5", "team": True, "is_job": True}
    cv = {"cv_id": "x", "work": [{"markers": ["shop"], **work}, {"markers": ["bank"], **work}]}
    project = {"title": "Shop and bank", "description": "SQL reports with a clean layout", "result": "5 users", "skills": []}
    first, second = check(cv, {"profile": {"projects": [project]}})
    assert first["found"] and first["tool_kept"] and first["figure_kept"]
    assert not first["team_kept"] and not second["found"]


def test_a_guessed_pronoun_is_noticed_anywhere_in_the_profile():
    project = {"title": "Shop", "description": "Built the theme there", "result": "", "skills": []}
    profile = {"headline": "Developer", "bio": "Builds shops.", "projects": [project]}
    assert not guesses_gender(profile)
    assert guesses_gender({**profile, "bio": "She builds shops."})
    assert guesses_gender({**profile, "projects": [{**project, "result": "Doubled his sales"}]})
