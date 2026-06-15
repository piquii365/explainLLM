from pathlib import Path
from datetime import datetime
from jinja2 import Environment, FileSystemLoader

TEMPLATE_DIR = Path('modules/explainability/templates')
_env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))

def render_report(validation_report=None, debug_report=None,
                  compliance_report=None,
                  output_path='output\\explanation_report.html'):
    record_id = (validation_report or debug_report or {}).get('record_id','unknown')
    html = _env.get_template('report.html.jinja').render(
        record_id=record_id,
        timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        validation=validation_report,
        debug=debug_report,
        compliance=compliance_report,
    )
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(html, encoding='utf-8')
    print(f'Report saved: {output_path}')
    return output_path
