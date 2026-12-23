import * as api from '../content-api';

export type CatalogKind = 'knowledge' | 'skills';
export type DefinitionKind = CatalogKind | 'attitudes';

export const catalogOperations = {
  knowledge: {
    label: '知識',
    marker: 'K',
    add: api.addKnowledge,
    update: api.updateKnowledge,
    remove: api.deleteKnowledge,
    move: api.moveKnowledge,
    link: api.linkKnowledge,
    createAndLink: api.createAndLinkKnowledge,
    unlink: api.unlinkKnowledge,
    moveReference: api.moveKnowledgeReference,
    referenceField: 'knowledge_ids' as const,
  },
  skills: {
    label: '技能',
    marker: 'S',
    add: api.addSkill,
    update: api.updateSkill,
    remove: api.deleteSkill,
    move: api.moveSkill,
    link: api.linkSkill,
    createAndLink: api.createAndLinkSkill,
    unlink: api.unlinkSkill,
    moveReference: api.moveSkillReference,
    referenceField: 'skill_ids' as const,
  },
};

/** 清單編輯共用的操作；知識與技能只有名稱，態度另有說明且不連到任務。 */
export const definitionOperations = {
  knowledge: {
    ...catalogOperations.knowledge,
    targetKind: 'knowledge' as const,
    descriptionLabel: null,
  },
  skills: {
    ...catalogOperations.skills,
    targetKind: 'skill' as const,
    descriptionLabel: null,
  },
  attitudes: {
    label: '態度',
    marker: 'A',
    add: api.addAttitude,
    update: api.updateAttitude,
    remove: api.deleteAttitude,
    move: api.moveAttitude,
    referenceField: null,
    targetKind: 'attitude' as const,
    descriptionLabel: '態度說明',
  },
};
