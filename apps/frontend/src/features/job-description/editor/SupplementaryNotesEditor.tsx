import type { SupplementaryNoteResponse } from '../../../shared/api/generated/types.gen';
import * as api from '../content-api';
import { EditableText } from '../editing/EditableText';
import { useJobDescriptionEditor } from '../editing/useJobDescriptionEditor';
import { DeleteButton } from './DeleteButton';
import { CreatePanel, TextCreateForm } from './EditorForms';
import { FoldableSection } from './FoldableSection';
import { OrderControls } from './OrderControls';
import { SourceBadge } from '../sources/SourceBadge';

export function SupplementaryNotesEditor() {
  const { jobDescription: jd, blocked, execute } = useJobDescriptionEditor();
  return (
    <FoldableSection
      id="jd-notes"
      title="說明與補充事項"
      count={jd.supplementary_notes.length}
    >
      <div className="jd-collection-heading">
        <p className="jd-section-count">整個職位共通、放不進前面欄位的內容。</p>
        <CreatePanel title="新增說明與補充事項" draftKey="new:supplementary_note">
          {(close) => (
            <TextCreateForm
              draftKey="new:supplementary_note"
              label="說明與補充事項"
              disabled={blocked}
              onDone={close}
              onCreate={(text) =>
                execute((current) =>
                  api.addSupplementaryNote(
                    current.workspace_id,
                    current.job_description_id,
                    { expected_version: current.version, text },
                  ),
                )
              }
            />
          )}
        </CreatePanel>
      </div>
      <ul className="jd-editor-list" aria-label="說明與補充事項">
        {jd.supplementary_notes.map((note) => (
          <SupplementaryNoteEditor key={note.id} note={note} />
        ))}
      </ul>
    </FoldableSection>
  );
}

function SupplementaryNoteEditor({ note }: { note: SupplementaryNoteResponse }) {
  const { jobDescription: jd, blocked, editingKey, execute } = useJobDescriptionEditor();
  return (
    <li>
      <div className="jd-content-row">
        <div className="jd-content-main">
          <EditableText
            draftKey={`supplementary_notes.${note.id}.text`}
            label="說明與補充事項"
            hideLabel
            value={note.text}
            multiline
            required
            onSave={(value, current) =>
              api.updateSupplementaryNote(
                current.workspace_id,
                current.job_description_id,
                note.id,
                { expected_version: current.version, text: value },
              )
            }
          />
        </div>
        <div className="jd-item-tools">
          <SourceBadge targetKind="supplementary_note" targetId={note.id} />
          <OrderControls
            id={note.id}
            label={note.text}
            items={jd.supplementary_notes}
            disabled={blocked || editingKey !== null}
            onMove={(beforeId) =>
              execute((current) =>
                api.moveSupplementaryNote(
                  current.workspace_id,
                  current.job_description_id,
                  note.id,
                  { expected_version: current.version, before_id: beforeId },
                ),
              )
            }
          />
          <DeleteButton
            label="說明與補充事項"
            description={`將刪除：「${note.text}」。`}
            disabled={blocked || editingKey !== null}
            onDelete={() =>
              execute((current) =>
                api.deleteSupplementaryNote(
                  current.workspace_id,
                  current.job_description_id,
                  note.id,
                  current.version,
                ),
              )
            }
          />
        </div>
      </div>
    </li>
  );
}
