import type {
  CitationResponse,
  JobDescriptionContentResponse,
} from '../../../shared/api/generated/types.gen';

export function citationTargetLabel(
  citation: CitationResponse,
  jd: JobDescriptionContentResponse,
): string {
  switch (citation.target_kind) {
    case 'job_description':
      return '基本資料';
    case 'duty':
      return `主要職責 · ${jd.duties.find((item) => item.id === citation.target_id)?.name ?? '原主要職責'}`;
    case 'task':
      return `工作任務 · ${jd.tasks.find((item) => item.id === citation.target_id)?.name ?? '原工作任務'}`;
    case 'knowledge':
      return `知識 · ${jd.knowledge.find((item) => item.id === citation.target_id)?.name ?? '原知識'}`;
    case 'skill':
      return `技能 · ${jd.skills.find((item) => item.id === citation.target_id)?.name ?? '原技能'}`;
    case 'attitude':
      return `態度 · ${jd.attitudes.find((item) => item.id === citation.target_id)?.name ?? '原態度'}`;
    case 'supplementary_note':
      return `說明與補充事項 · ${jd.supplementary_notes.find((item) => item.id === citation.target_id)?.text ?? '原內容'}`;
  }
}
