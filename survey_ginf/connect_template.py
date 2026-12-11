"""Generate editable Connect starters through the same checked export pipeline."""
from pathlib import Path
import subprocess
import sys

from .survey_builder import SurveyDesign, SurveyModule, Question, build_pilot


def template_design(project: SurveyDesign) -> SurveyDesign:
    # Keep this independent from the user's existing custom questions and modules.
    return SurveyDesign(title=project.title, purpose=project.purpose, author=project.author,
        capture_target='FIELD', audience='organization', accuracy=project.accuracy,
        accuracy_reason=project.accuracy_reason, manzana=project.manzana,
        manzana_reason=project.manzana_reason,
        modules=[SurveyModule(id='m_proyecto',label='Preguntas del proyecto')],
        questions=[Question(id='q_instrucciones',kind='note',required=False,module='m_proyecto',
            label='Complete este bloque con las preguntas de su proyecto en Survey123 Connect.',
            hint='Edite el XLSForm, agregue preguntas entre begin group y end group y conserve los campos de la base territorial.')])


def build_template(project: SurveyDesign, root: Path) -> dict:
    return build_pilot(template_design(project), root)


def connect_executable() -> Path | None:
    if sys.platform != 'win32':
        return None
    candidates = [Path.home()/'Applications/ArcGIS/Survey123Connect/Survey123Connect.exe',
                  Path('C:/Program Files/ArcGIS/Survey123Connect/Survey123Connect.exe')]
    return next((p for p in candidates if p.is_file()), None)


def launch_connect() -> bool:
    executable = connect_executable()
    if executable is None:
        return False
    subprocess.Popen([str(executable)], shell=False)
    return True
