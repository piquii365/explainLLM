# main.py
import argparse
import json
import time
from pathlib import Path

from db import DB
from modules.benchmark.bugsinpy_loader import load_bugsinpy_sample
from modules.explainability.renderer import render_report
from modules.project_loader import collect_python_sources
from modules.validation.security_checks import run_security_checks


def _prompt_for_path(prompt: str) -> str:
    value = input(prompt).strip()
    if not value:
        raise SystemExit('No path selected.')
    return value


def _select_file(title: str, filetypes: list[tuple[str, str]], prompt: str) -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.update()
        selected = filedialog.askopenfilename(title=title, filetypes=filetypes)
        root.destroy()
        if selected:
            return selected
    except Exception:
        pass

    return _prompt_for_path(prompt)


def _select_directory(title: str, prompt: str) -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.update()
        selected = filedialog.askdirectory(title=title)
        root.destroy()
        if selected:
            return selected
    except Exception:
        pass

    return _prompt_for_path(prompt)


def _resolve_project_path(args: argparse.Namespace) -> Path:
    if args.project:
        return Path(args.project)
    if args.select_project:
        return Path(
            _select_directory(
                title='Select project folder',
                prompt='Enter the path to the project folder: ',
            )
        )
    raise SystemExit('Provide --project (or --code) or use --select-project.')


def _prompt_int_range(prompt: str, min_value: int, max_value: int, default: int | None = None) -> int:
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
        except ValueError:
            print(f'Please enter an integer between {min_value} and {max_value}.')
            continue
        if min_value <= value <= max_value:
            return value
        print(f'Please enter an integer between {min_value} and {max_value}.')


def _prompt_float_range(prompt: str, min_value: float, max_value: float, default: float | None = None) -> float:
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print(f'Please enter a number between {min_value} and {max_value}.')
            continue
        if min_value <= value <= max_value:
            return value
        print(f'Please enter a number between {min_value} and {max_value}.')


def _collect_feedback(correctness_hint: int | None = None) -> dict:
    print('\nPost-run feedback (stored in UserStudyRecord)')
    try:
        participant_code = input('Participant code (optional, e.g. P01): ').strip()
    except EOFError:
        return {
            'participant_code': None,
            'years_experience': None,
            'primary_language': 'Python',
            'correctness': correctness_hint if correctness_hint is not None else 0,
            'sus_score': 70.0,
            'eqq_clarity': 3,
            'eqq_accuracy': 3,
            'eqq_completeness': 3,
            'eqq_usefulness': 3,
        }

    years_experience = None
    raw_years = input('Years of experience (optional): ').strip()
    if raw_years:
        try:
            years_experience = int(raw_years)
        except ValueError:
            years_experience = None

    primary_language = input('Primary language [Python]: ').strip() or 'Python'
    correctness = _prompt_int_range(
        'Task correctness (0/1) [auto]: ',
        0,
        1,
        default=correctness_hint if correctness_hint is not None else 0,
    )
    sus_score = _prompt_float_range('SUS score (0-100): ', 0.0, 100.0)
    eqq_clarity = _prompt_int_range('EQQ clarity (1-5): ', 1, 5)
    eqq_accuracy = _prompt_int_range('EQQ accuracy (1-5): ', 1, 5)
    eqq_completeness = _prompt_int_range('EQQ completeness (1-5): ', 1, 5)
    eqq_usefulness = _prompt_int_range('EQQ usefulness (1-5): ', 1, 5)

    return {
        'participant_code': participant_code or None,
        'years_experience': years_experience,
        'primary_language': primary_language,
        'correctness': correctness,
        'sus_score': sus_score,
        'eqq_clarity': eqq_clarity,
        'eqq_accuracy': eqq_accuracy,
        'eqq_completeness': eqq_completeness,
        'eqq_usefulness': eqq_usefulness,
    }


def _resolve_requirement(args: argparse.Namespace) -> str:
    if args.requirement:
        return args.requirement
    if args.requirement_file:
        return Path(args.requirement_file).read_text(encoding='utf-8').strip()
    if args.select_project:
        requirement_path = _select_file(
            title='Select requirement text file',
            filetypes=[('Text files', '*.txt'), ('Markdown files', '*.md'), ('All files', '*.*')],
            prompt='Enter the path to the requirement text file: ',
        )
        return Path(requirement_path).read_text(encoding='utf-8').strip()
    return ''


def main():
    ap = argparse.ArgumentParser(description='ExplainLLM Framework')
    ap.add_argument('--mode', choices=['validate','debug','full'], default='full')
    ap.add_argument('--requirement', type=str, default='')
    ap.add_argument('--requirement-file', type=str, default='',
                    help='Path to a text file containing the requirement')
    ap.add_argument('--project', '--code', dest='project', type=str, default='',
                    help='Path to a project folder (preferred) or a single Python source file')
    ap.add_argument('--select-project', '--select-files', dest='select_project', action='store_true',
                    help='Open selectors for project folder and requirement file')
    ap.add_argument('--error', type=str, default='',
                    help='Failing test error message (for debug mode)')
    ap.add_argument('--use-bugsinpy', action='store_true',
                    help='Load source and default requirement/error from a BugsInPy case')
    ap.add_argument('--bugsinpy-project', type=str, default='',
                    help='Optional BugsInPy project name (e.g. pandas)')
    ap.add_argument('--bugsinpy-bug', type=str, default='',
                    help='Optional BugsInPy bug id (e.g. 1)')
    ap.add_argument('--out',   type=str, default='output',
                    help='Output folder for all reports')
    args = ap.parse_args()
    started = time.perf_counter()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    requirement = _resolve_requirement(args)
    project_path: Path

    if args.use_bugsinpy:
        case = load_bugsinpy_sample(
            project=args.bugsinpy_project or None,
            bug_id=args.bugsinpy_bug or None,
        )
        source = case['source_code']
        rid = case['record_id']
        file_count = 1
        project_path = Path(case['source_ref'])
        if not requirement:
            requirement = case['requirement']
        if not args.error:
            args.error = case['error_message']
        print(f"Loaded BugsInPy case: {case['project']}-{case['bug_id']} from {project_path}")
    else:
        project_path = _resolve_project_path(args)
        try:
            source, rid, file_count = collect_python_sources(project_path)
        except FileNotFoundError as exc:
            raise SystemExit(str(exc)) from exc
        print(f'Loaded {file_count} Python file(s) from: {project_path}')

    val_report = dbg_report = compliance_report = None

    if args.mode in ('validate', 'full') and requirement:
        from modules.validation.pipeline import run_validation

        val_report = run_validation(requirement, source, rid)
        (out / 'conformance_report.json').write_text(
            json.dumps(val_report, indent=2), encoding='utf-8')

    if args.mode in ('debug', 'full') and args.error:
        from modules.debugging.autosd_engine import run_autosd

        dbg_report = run_autosd(source, args.error, rid)
        (out / 'debug_report.json').write_text(
            json.dumps(dbg_report, indent=2, default=str), encoding='utf-8')

    compliance_report = run_security_checks(source, rid)
    (out / 'compliance_report.json').write_text(
        json.dumps(compliance_report, indent=2, default=str), encoding='utf-8')

    html = render_report(
        validation_report=val_report,
        debug_report=dbg_report,
        compliance_report=compliance_report,
        output_path=str(out / 'explanation_report.html')
    )
    correctness_hint = None
    if dbg_report is not None:
        correctness_hint = 1 if dbg_report.get('patch_verified') else 0
    elif val_report is not None:
        correctness_hint = 1 if float(val_report.get('conformance_score', 0.0) or 0.0) >= 0.5 else 0

    with DB() as db:
        system_user_id = db.get_or_create_system_user()['user_id']
        if val_report and requirement:
            db.save_validation_run(project_path, requirement, source, rid, val_report, html, user_id=system_user_id)
        if dbg_report:
            db.save_debug_run(project_path, source, rid, dbg_report, html, user_id=system_user_id)
        if compliance_report:
            db.save_compliance_run(project_path, source, rid, compliance_report, html, user_id=system_user_id)

        feedback = _collect_feedback(correctness_hint=correctness_hint)
        db.record_run_feedback(
            run_token=f'{rid}_{int(time.time())}',
            condition='explainllm',
            participant_code=feedback['participant_code'],
            years_experience=feedback['years_experience'],
            primary_language=feedback['primary_language'],
            time_on_task=round(time.perf_counter() - started, 2),
            correctness=feedback['correctness'],
            sus_score=feedback['sus_score'],
            eqq_clarity=feedback['eqq_clarity'],
            eqq_accuracy=feedback['eqq_accuracy'],
            eqq_completeness=feedback['eqq_completeness'],
            eqq_usefulness=feedback['eqq_usefulness'],
            user_id=system_user_id,
        )
    print(f'Done. Open this file in your browser: {html}')

if __name__ == '__main__':
    main()

