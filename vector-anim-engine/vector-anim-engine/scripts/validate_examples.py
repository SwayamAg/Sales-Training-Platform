"""Check every example project JSON in examples/ against the engine's rules
(version, project, scenes, elements and animations).
"""
import json
import os
import sys

EXAMPLES_DIR = os.path.join(os.path.dirname(__file__), '..', 'examples')

def validate_project_json(file_path):
    """Check one example project file; raises AssertionError on the first problem."""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 1. Version & Project
    assert data.get('version') == '1.0', "Missing or invalid version"
    proj = data.get('project', {})
    assert proj.get('id'), "Project missing id"
    assert proj.get('title'), "Project missing title"
    assert proj.get('width') == 1920, "Project width should be 1920"
    assert proj.get('height') == 1080, "Project height should be 1080"
    assert proj.get('fps') == 30, "Project fps should be 30"

    # 2. Theme
    theme = data.get('theme', {})
    assert theme.get('name') or 'colors' in theme, "Theme missing"

    # 3. Assets
    assets = data.get('assets', {})
    assert isinstance(assets, dict), "Assets should be a dictionary"

    # 4. Scenes
    scenes = data.get('scenes', [])
    assert len(scenes) >= 1, "Project must have at least 1 scene"

    valid_easings = {'linear', 'easeIn', 'easeOut', 'easeInOut', 'spring', 'smooth'}
    valid_actions = {
        'fadeIn', 'fadeOut', 'move', 'scale', 'rotate',
        'reveal', 'draw', 'highlight', 'pulse', 'shake',
        'counter', 'typeText', 'cameraZoom', 'cameraPan'
    }

    total_duration = 0

    for scene in scenes:
        s_id = scene.get('id')
        assert s_id, "Scene missing id"
        duration = scene.get('duration', 0)
        assert duration >= 1, f"Scene {s_id} duration must be >= 1s"
        total_duration += duration

        elements = scene.get('elements', [])
        assert len(elements) <= 15, f"Scene {s_id} exceeds 15 elements max"

        elem_ids = set()
        for el in elements:
            e_id = el.get('id')
            assert e_id, f"Element in {s_id} missing id"
            assert e_id not in elem_ids, f"Duplicate element id {e_id} in {s_id}"
            elem_ids.add(e_id)

            e_type = el.get('type')
            assert e_type, f"Element {e_id} missing type"

            # Check asset references
            if e_type in ('illustration', 'customer') and 'asset' in el:
                asset_id = el['asset']
                # Built-in or declared
                built_in = {
                    'family_01', 'advisor_01', 'shield_01', 'money_01',
                    'house_01', 'hospital_01', 'calendar_01', 'education_01',
                    'retirement_01', 'document_01', 'car_01', 'risk_01',
                    'calculator_01', 'chart_01', 'heart_01', 'umbrella_01',
                    'coin_01', 'growth_01', 'family_father', 'family_mother', 'family_child'
                }
                assert asset_id in assets or asset_id in built_in, f"Asset '{asset_id}' not found in registry"

            # Check text limits
            if e_type == 'text':
                text = el.get('text', '')
                style = el.get('style', 'body')
                if style == 'title':
                    assert len(text) <= 60, f"Title in {e_id} exceeds 60 chars ({len(text)}): {text}"
                elif style == 'subtitle':
                    assert len(text) <= 120, f"Subtitle in {e_id} exceeds 120 chars ({len(text)}): {text}"
                else:
                    assert len(text) <= 300, f"Text in {e_id} exceeds 300 chars ({len(text)}): {text}"

            if e_type == 'callout':
                text = el.get('text', '')
                assert len(text) <= 200, f"Callout in {e_id} exceeds 200 chars ({len(text)}): {text}"

        animations = scene.get('animations', [])
        assert len(animations) <= 30, f"Scene {s_id} exceeds 30 animations max"

        for anim in animations:
            target = anim.get('target')
            action = anim.get('action')
            start = anim.get('start', 0)
            anim_dur = anim.get('duration', 0)

            assert action in valid_actions, f"Unknown animation action: {action}"
            assert target == 'camera' or target in elem_ids, f"Animation target '{target}' does not exist in scene elements"
            assert start >= 0, f"Animation start cannot be negative: {start}"
            assert anim_dur >= 0, f"Animation duration cannot be negative: {anim_dur}"
            assert start + anim_dur <= duration + 0.001, f"Animation on '{target}' ends at {start+anim_dur}s exceeding scene duration {duration}s"

            if 'easing' in anim:
                assert anim['easing'] in valid_easings, f"Invalid easing: {anim['easing']}"

    return len(scenes), total_duration

def main():
    """Validate every example and print a pass/fail summary."""
    print("=" * 70)
    print("  Vector Animation & Scene Engine — Automated Verification Suite")
    print("=" * 70)
    
    files = [f for f in sorted(os.listdir(EXAMPLES_DIR)) if f.endswith('.json')]
    passed = 0
    failed = 0

    for file in files:
        path = os.path.join(EXAMPLES_DIR, file)
        try:
            num_scenes, dur = validate_project_json(path)
            print(f"  [PASS] {file.ljust(30)} | {num_scenes} scenes | {dur:4.1f}s duration")
            passed += 1
        except Exception as e:
            print(f"  [FAIL] {file.ljust(30)} | ERROR: {str(e)}")
            failed += 1

    print("-" * 70)
    print(f"Results: {passed} passed, {failed} failed out of {len(files)} example projects.")
    print("=" * 70)

    if failed > 0:
        sys.exit(1)

if __name__ == '__main__':
    main()
