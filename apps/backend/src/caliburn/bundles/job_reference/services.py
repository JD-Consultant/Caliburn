"""Host 注入公版模組的應用層用例與 Workspace 短碼。"""

from caliburn.modules.agent.plugins.services import ServiceKey
from caliburn.modules.model_references.contracts import ModelReferences
from caliburn.modules.occupation_reference.application.search import ReferenceSearch

REFERENCE_SEARCH = ServiceKey[ReferenceSearch]("occupation_reference_search")
REFERENCE_IDS = ServiceKey[ModelReferences]("occupation_reference_ids")
