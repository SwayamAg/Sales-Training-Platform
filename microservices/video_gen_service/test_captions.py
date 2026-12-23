"""Tests for the burned-in captions: line length and balance, timing, and the subtitle file."""
from microservices.video_gen_service import captions

TEXT = ("Here's a question you will hear again and again. A father says, I want to save for my daughter's "
        "education, but what if something happens to me before she gets there?")


def test_captions_are_at_most_two_short_lines_and_never_join_two_sentences():
    """Captions have at most two short lines and never join two sentences."""
    parts = captions.chunks(TEXT, line_chars=40)
    assert parts[0] == "Here's a question you will\\Nhear again and again."  # the first sentence alone, lines balanced
    for p in parts:
        lines = p.split("\\N")
        assert len(lines) <= 2 and all(len(line) <= 40 for line in lines)
    assert " ".join(p.replace("\\N", " ") for p in parts) == TEXT  # every word, in order


def test_a_two_line_caption_never_leaves_one_word_on_its_own_line():
    """A two-line caption splits its words evenly, never leaving one word alone."""
    assert captions.chunks("Guaranteed Sum Assured of ten lakh rupees.", line_chars=40) == [
        "Guaranteed Sum Assured\\Nof ten lakh rupees."]
    assert captions.chunks("Short and sweet.", line_chars=40) == ["Short and sweet."]  # one line stays one line
    for p in captions.chunks(TEXT, line_chars=40):
        lines = p.split("\\N")
        if len(lines) == 2:
            assert abs(len(lines[0]) - len(lines[1])) <= 14  # the two lines are roughly even


def test_captions_follow_the_voice_of_each_clip():
    """Caption times follow each clip's speech; silent clips get none."""
    clips = [{"text": TEXT, "start": 10.0, "seconds": 8.0}, {"text": "Silent scene.", "start": 20.0, "seconds": 0}]
    cue_list = captions.cues(clips, lead=0.25, line_chars=40)
    assert cue_list[0][0] == 10.25 and abs(cue_list[-1][1] - 18.25) < 0.01  # from the first word to the last
    assert all(a[1] == b[0] for a, b in zip(cue_list, cue_list[1:]))  # back to back, no gaps or overlaps
    assert not any(c[0] >= 20 for c in cue_list)  # a clip with no speech has no captions


def test_the_subtitle_file_keeps_clear_of_the_presenter(tmp_path):
    """The subtitle file keeps captions clear of the presenter and escapes braces."""
    path = captions.write_ass([(0.25, 2.5, "Hello {there}")], tmp_path / "c.ass", 1920, 1080, 54, clear_right=400)
    text = path.read_text(encoding="utf-8")
    assert "PlayResX: 1920" in text and ",Arial,54," in text
    assert ",134,534,38,1" in text  # right margin = side margin + the presenter's corner
    assert "Dialogue: 0,0:00:00.25,0:00:02.50,Caption,,0,0,0,,Hello (there)" in text
