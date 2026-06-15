from __future__ import annotations

import json
import time
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import streamlit as st
import streamlit.components.v1 as components

from db import DB
from modules.benchmark.bugsinpy_loader import (
    list_bugsinpy_bug_ids,
    list_bugsinpy_projects,
    load_bugsinpy_sample,
)
from modules.debugging.autosd_engine import run_autosd
from modules.explainability.renderer import render_report
from modules.project_loader import collect_python_sources
from modules.validation.pipeline import run_validation
from modules.validation.security_checks import run_security_checks


def _decode_uploaded_text(uploaded_file) -> str:
    raw = uploaded_file.getvalue()
    for encoding in ('utf-8', 'utf-8-sig', 'latin-1'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def _collect_uploaded_project(uploaded_zip) -> tuple[str, str, int]:
    if uploaded_zip is None:
        raise FileNotFoundError('Upload a zipped Python project first.')

    chunks: list[str] = []
    with ZipFile(BytesIO(uploaded_zip.getvalue())) as zf:
        for name in sorted(zf.namelist()):
            if name.lower().endswith('.py') and not name.endswith('/'):
                text = zf.read(name).decode('utf-8', errors='replace')
                chunks.append(f'# FILE: {name}\n{text}')

    if not chunks:
        raise FileNotFoundError('The uploaded ZIP contains no Python files.')

    project_name = Path(uploaded_zip.name).stem if getattr(uploaded_zip, 'name', None) else 'uploaded-project'
    return '\n\n'.join(chunks), project_name, len(chunks)


def _init_session_state() -> None:
    defaults = {
        'auth_user': None,
        'auth_error': '',
        'latest_validation': None,
        'latest_debug': None,
        'latest_compliance': None,
        'latest_report_path': None,
        'latest_source_info': None,
        'pending_feedback': None,
        # UI state
        'project_folder_path': '',
        'requirement_text': '',
        'show_compliance': True,
        'show_debug': True,
        'show_feedback': True,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _auth_view() -> None:
    st.title('ExplainLLM Login')
    login_tab, register_tab = st.tabs(['Sign in', 'Create account'])

    with login_tab:
        with st.form('login_form'):
            email = st.text_input('Email')
            password = st.text_input('Password', type='password')
            submitted = st.form_submit_button('Sign in')
        if submitted:
            with DB() as db:
                user = db.authenticate_user(email, password)
            if user:
                st.session_state.auth_user = user
                st.session_state.auth_error = ''
                st.rerun()
            st.session_state.auth_error = 'Invalid email or password.'

    with register_tab:
        with st.form('register_form'):
            display_name = st.text_input('Display name')
            email = st.text_input('Email')
            password = st.text_input('Password', type='password')
            confirm = st.text_input('Confirm password', type='password')
            submitted = st.form_submit_button('Create account')

        if submitted:
            if password != confirm:
                st.session_state.auth_error = 'Passwords do not match.'
            else:
                try:
                    with DB() as db:
                        user = db.create_user(email, password, display_name.strip() or None)
                    st.session_state.auth_user = user
                    st.session_state.auth_error = ''
                    st.rerun()
                except ValueError as exc:
                    st.session_state.auth_error = str(exc)

    if st.session_state.auth_error:
        st.error(st.session_state.auth_error)


def _run_analysis(user_id: int) -> None:
    st.subheader('Run Analysis')

    source_mode = st.radio('Source mode', ['Folder', 'ZIP upload', 'BugsInPy sample'], horizontal=True)

    project_path = st.session_state.get('project_folder_path', '')
    uploaded_zip = None
    bugs_project = ''
    bugs_id = ''

    if source_mode == 'Folder':
        cols = st.columns([3, 1])
        project_path = cols[0].text_input('Project folder path', value=project_path, placeholder='C:/path/to/project', key='project_folder_path')
        if cols[1].button('Pick folder'):
            try:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.update()
                selected = filedialog.askdirectory(title='Select project folder')
                root.destroy()
                if selected:
                    st.session_state.project_folder_path = selected
                    st.rerun()
            except Exception:
                st.warning('Folder picker not available in this environment. Please type the path.')
    elif source_mode == 'ZIP upload':
        uploaded_zip = st.file_uploader('Project ZIP', type=['zip'])
    else:
        projects = list_bugsinpy_projects()
        if not projects:
            st.error('No BugsInPy projects found under data/bugsinpy/projects.')
            return
        bugs_project = st.selectbox('BugsInPy project', projects)
        bug_ids = list_bugsinpy_bug_ids(bugs_project)
        if not bug_ids:
            st.error('No bug ids found for selected BugsInPy project.')
            return
        bugs_id = st.selectbox('Bug id', bug_ids)

    req_cols = st.columns([3, 1])
    requirement = req_cols[0].text_area('Requirement text (for validation)', value=st.session_state.get('requirement_text', ''))
    uploaded_req = req_cols[1].file_uploader('Requirement file', type=['txt', 'md'], accept_multiple_files=False)
    if uploaded_req is not None:
        try:
            st.session_state.requirement_text = _decode_uploaded_text(uploaded_req).strip()
            st.rerun()
        except Exception:
            st.warning('Could not read the requirement file. Please paste the text instead.')
    error_message = st.text_area('Error message (for debugging)')
    mode = st.selectbox('Mode', ['validate', 'debug', 'full'], index=2)
    output_dir = st.text_input('Output directory', value='output')

    run_clicked = st.button('Generate report', type='primary')
    if not run_clicked:
        return

    started = time.time()

    try:
        if source_mode == 'Folder':
            if not project_path.strip():
                st.error('Provide a project folder path.')
                return
            source, record_id, file_count = collect_python_sources(project_path.strip())
            project_ref = project_path.strip()
        elif source_mode == 'ZIP upload':
            source, record_id, file_count = _collect_uploaded_project(uploaded_zip)
            project_ref = 'uploaded_sources'
        else:
            case = load_bugsinpy_sample(project=bugs_project, bug_id=bugs_id)
            source = case['source_code']
            record_id = case['record_id']
            file_count = 1
            project_ref = case['source_ref']
            if not requirement.strip():
                requirement = case['requirement']
            if not error_message.strip():
                error_message = case['error_message']
    except FileNotFoundError as exc:
        st.error(str(exc))
        return

    validation_report = None
    debug_report = None

    with st.spinner('Running analysis...'):
        if mode in ('validate', 'full'):
            if requirement.strip():
                validation_report = run_validation(requirement.strip(), source, record_id)
            else:
                st.warning('Validation requested but requirement text is empty.')

        if mode in ('debug', 'full'):
            if error_message.strip():
                debug_report = run_autosd(source, error_message.strip(), record_id)
            else:
                st.warning('Debug requested but error message is empty.')

        compliance_report = run_security_checks(source, record_id)

    output_path = Path(output_dir) / 'explanation_report.html'
    report_path = Path(
        render_report(
            validation_report=validation_report,
            debug_report=debug_report,
            compliance_report=compliance_report,
            output_path=str(output_path),
        )
    )

    with DB() as db:
        if validation_report and requirement.strip():
            db.save_validation_run(project_ref, requirement.strip(), source, record_id, validation_report, report_path, user_id=user_id)
        if debug_report:
            db.save_debug_run(project_ref, source, record_id, debug_report, report_path, user_id=user_id)
        db.save_compliance_run(project_ref, source, record_id, compliance_report, report_path, user_id=user_id)

    correctness_hint = 0
    if debug_report is not None:
        correctness_hint = 1 if debug_report.get('patch_verified') else 0
    elif validation_report is not None:
        correctness_hint = 1 if float(validation_report.get('conformance_score', 0.0) or 0.0) >= 0.5 else 0

    st.session_state.latest_validation = validation_report
    st.session_state.latest_debug = debug_report
    st.session_state.latest_compliance = compliance_report
    st.session_state.latest_report_path = report_path
    st.session_state.latest_source_info = {
        'record_id': record_id,
        'file_count': file_count,
        'project_path': project_ref,
    }
    st.session_state.pending_feedback = {
        'run_token': f'{record_id}_{int(time.time())}',
        'time_on_task': round(time.time() - started, 2),
        'correctness_hint': correctness_hint,
    }

    st.success(f'Analysis complete. Indexed {file_count} file(s).')


def _feedback_view(user_id: int) -> None:
    pending = st.session_state.get('pending_feedback')
    if not pending:
        return

    st.subheader('Post-run Feedback')
    st.info('Please submit feedback for this run. It is stored in UserStudyRecord.')

    with st.form('feedback_form'):
        participant_code = st.text_input('Participant code (optional)')
        years_experience = st.number_input('Years of experience', min_value=0, max_value=60, value=0)
        primary_language = st.text_input('Primary language', value='Python')
        correctness = st.selectbox(
            'Task correctness',
            [0, 1],
            index=1 if int(pending.get('correctness_hint', 0)) == 1 else 0,
        )
        sus_score = st.slider('SUS score', min_value=0.0, max_value=100.0, value=75.0, step=0.5)
        eqq_clarity = st.slider('EQQ clarity', 1, 5, 4)
        eqq_accuracy = st.slider('EQQ accuracy', 1, 5, 4)
        eqq_completeness = st.slider('EQQ completeness', 1, 5, 4)
        eqq_usefulness = st.slider('EQQ usefulness', 1, 5, 4)
        submitted = st.form_submit_button('Save feedback')

    if not submitted:
        return

    with DB() as db:
        db.record_run_feedback(
            run_token=str(pending.get('run_token')),
            condition='explainllm',
            participant_code=participant_code.strip() or None,
            years_experience=int(years_experience) if years_experience else None,
            primary_language=primary_language.strip() or 'Python',
            time_on_task=float(pending.get('time_on_task') or 0.0),
            correctness=int(correctness),
            sus_score=float(sus_score),
            eqq_clarity=int(eqq_clarity),
            eqq_accuracy=int(eqq_accuracy),
            eqq_completeness=int(eqq_completeness),
            eqq_usefulness=int(eqq_usefulness),
            user_id=user_id,
        )

    st.session_state.pending_feedback = None
    st.success('Feedback saved.')


def _results_view() -> None:
    st.subheader('Latest Results')

    source_info = st.session_state.get('latest_source_info')
    if source_info:
        st.write(f"Record: {source_info['record_id']} | Files: {source_info['file_count']} | Source: {source_info['project_path']}")

    validation_report = st.session_state.get('latest_validation')
    debug_report = st.session_state.get('latest_debug')
    compliance_report = st.session_state.get('latest_compliance')

    if validation_report is not None:
        st.markdown('### Validation')
        st.json(validation_report)
    if debug_report is not None:
        st.markdown('### Debugging')
        st.json(debug_report)
    if compliance_report is not None:
        st.markdown('### Compliance')
        st.json(compliance_report)

    report_path: Path | None = st.session_state.get('latest_report_path')
    if report_path and report_path.exists():
        st.markdown('### HTML Report')
        html = report_path.read_text(encoding='utf-8')
        st.download_button('Download HTML report', html, file_name=report_path.name, mime='text/html')
        components.html(html, height=600, scrolling=True)


def _stored_records_view(user_id: int) -> None:
    st.subheader('Stored Records')
    c1, c2, c3 = st.columns(3)
    show_comp = c1.checkbox('Compliance reports', value=st.session_state.get('show_compliance', True), key='show_compliance')
    show_dbg = c2.checkbox('Debug traces', value=st.session_state.get('show_debug', True), key='show_debug')
    show_fb = c3.checkbox('Feedback rows', value=st.session_state.get('show_feedback', True), key='show_feedback')

    with DB() as db:
        uid = int(user_id)
        if show_comp:
            st.markdown('### Compliance Reports')
            rows = db.conn.execute(
                """
                SELECT report_id, compliance_score, generated_at, html_report_path
                FROM ComplianceReport
                WHERE user_id=?
                ORDER BY report_id DESC
                LIMIT 50
                """,
                (uid,),
            ).fetchall()
            comp = [dict(r) for r in rows]
            st.dataframe(comp, use_container_width=True)

        if show_dbg:
            st.markdown('### Debug Traces')
            rows = db.conn.execute(
                """
                SELECT trace_id, confidence_score, created_at, html_report_path
                FROM ExplanationTrace
                WHERE module='debugging' AND user_id=?
                ORDER BY trace_id DESC
                LIMIT 50
                """,
                (uid,),
            ).fetchall()
            dbg = [dict(r) for r in rows]
            st.dataframe(dbg, use_container_width=True)

        if show_fb:
            st.markdown('### Feedback Rows')
            rows = db.conn.execute(
                """
                SELECT usr.study_id, p.participant_code, t.task_code, usr.condition,
                       usr.correctness, usr.sus_score, usr.eqs_score, usr.recorded_at
                FROM UserStudyRecord usr
                JOIN Participant p ON p.participant_id = usr.participant_id
                JOIN StudyTask t  ON t.task_id = usr.task_id
                WHERE usr.user_id=?
                ORDER BY usr.study_id DESC
                LIMIT 50
                """,
                (uid,),
            ).fetchall()
            fb = [dict(r) for r in rows]
            st.dataframe(fb, use_container_width=True)


def _sidebar(user: dict) -> None:
    with st.sidebar:
        st.markdown('## ExplainLLM')
        st.write(user.get('display_name') or user.get('email'))
        if st.button('Logout'):
            st.session_state.auth_user = None
            st.session_state.auth_error = ''
            st.rerun()

        with DB() as db:
            uid = int(user['user_id'])
            val_count = db.conn.execute('SELECT COUNT(*) FROM ComplianceReport WHERE user_id=?', (uid,)).fetchone()[0]
            dbg_count = db.conn.execute("SELECT COUNT(*) FROM ExplanationTrace WHERE module='debugging' AND user_id=?", (uid,)).fetchone()[0]
            fb_count = db.conn.execute('SELECT COUNT(*) FROM UserStudyRecord WHERE user_id=?', (uid,)).fetchone()[0]

        st.markdown('### Stored Records')
        st.write(f'Compliance reports: {val_count}')
        st.write(f'Debug traces: {dbg_count}')
        st.write(f'Feedback rows: {fb_count}')


def main() -> None:
    st.set_page_config(page_title='ExplainLLM', page_icon='EL', layout='wide')
    _init_session_state()

    if not st.session_state.auth_user:
        _auth_view()
        return

    user = st.session_state.auth_user
    _sidebar(user)

    st.title('ExplainLLM Framework')
    st.caption('Validation, debugging, compliance, and post-run explainability feedback.')

    _run_analysis(int(user['user_id']))
    _feedback_view(int(user['user_id']))
    _results_view()
    _stored_records_view(int(user['user_id']))


if __name__ == '__main__':
    main()
