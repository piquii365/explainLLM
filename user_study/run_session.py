# user_study/run_session.py
import json, time
from pathlib import Path
from sus_calculator import QUESTIONS, calculate, interpret

TASKS = [
    {'id': 'T1', 'label': 'Easy   — off-by-one bug',        'file': 'tasks\\task1_easy.py'},
    {'id': 'T2', 'label': 'Medium — logic error in loop',    'file': 'tasks\\task2_medium.py'},
    {'id': 'T3', 'label': 'Hard   — requirement mismatch',   'file': 'tasks\\task3_hard.py'},
]

def run(pid: str):
    session = {'participant_id': pid, 'tasks': [], 'eqq': [], 'sus': {}}

    for task in TASKS:
        print(f'\n{'='*55}')
        print(f" TASK {task['id']}: {task['label']}")
        print(f"  Open: {task['file']}")
        print(f"  Use ExplainLLM to find and fix the bug.")
        input('  Press ENTER to start timing...')
        t0 = time.time()
        correct = input('  Fixed it? (y/n): ').strip().lower() == 'y'
        elapsed = round(time.time() - t0, 1)

        print('  Rate the explanation (1=Very Poor  5=Excellent):')
        eqq = {
            'task': task['id'],
            'clarity':      int(input('    Clarity: ')),
            'accuracy':     int(input('    Accuracy: ')),
            'completeness': int(input('    Completeness: ')),
            'usefulness':   int(input('    Usefulness: ')),
        }
        eqq['mean'] = round(sum([eqq[k] for k in
            ['clarity','accuracy','completeness','usefulness']]) / 4, 2)
        session['tasks'].append({'task':task['id'],'time_sec':elapsed,'correct':correct})
        session['eqq'].append(eqq)

    print('\n--- SUS QUESTIONNAIRE (1=Strongly Disagree  5=Strongly Agree) ---')
    resp = [int(input(f'Q{i+1}: {q}\n  > ')) for i,q in enumerate(QUESTIONS)]
    score = calculate(resp)
    session['sus'] = {'responses':resp,'score':score,'interpretation':interpret(score)}

    out = Path(f'results\\{pid}.json')
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(session, indent=2), encoding='utf-8')
    print(f'\nSUS Score: {score:.1f}  ({interpret(score)})')
    print(f'Session saved to {out}')

if __name__ == '__main__':
    pid = input('Participant ID (e.g. P01): ').strip()
    run(pid)
