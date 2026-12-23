/** 唯讀 JD 的連續文件；資料與排序由已驗證的 API 回覆提供。 */
import { ChevronDown } from 'lucide-react';
import { useEffect, useId, useState, type ReactNode } from 'react';
import type { JobDescriptionResponse } from '../../shared/api/generated/types.gen';
import { TaskList } from './TaskList';
import { dutyWeightSummary } from './labels';
import './job-description.css';

const sections = [
  { key: 'basic', label: '基本資料' },
  { key: 'duties', label: '主要職責與工作任務' },
  { key: 'competencies', label: '知識、技能與態度' },
  { key: 'notes', label: '說明與補充事項' },
] as const;

export function JobDescriptionDocument({
  jobDescription,
  idPrefix = 'jd',
}: {
  jobDescription: JobDescriptionResponse;
  idPrefix?: string;
}) {
  const headingId = (key: string) => `${idPrefix}-${key}`;
  useEffect(() => {
    const targetId = window.location.hash.slice(1);
    if (!sections.some((section) => `${idPrefix}-${section.key}` === targetId)) return;
    const heading = document.getElementById(targetId);
    heading?.scrollIntoView();
    heading?.focus({ preventScroll: true });
  }, [idPrefix]);
  const knowledgeNames = new Map(
    jobDescription.knowledge.map((item) => [item.id, item.name]),
  );
  const skillNames = new Map(jobDescription.skills.map((item) => [item.id, item.name]));
  const unclassifiedTasks = jobDescription.tasks.filter((task) => task.duty_id === null);
  const basicFields = [
    { label: '職稱', value: jobDescription.job_title },
    {
      label: '基準級別',
      value:
        jobDescription.baseline_competency_level === null
          ? null
          : `第 ${String(jobDescription.baseline_competency_level)} 級`,
    },
    { label: '工作描述', value: jobDescription.purpose, fullWidth: true },
  ];

  return (
    <div className="jd-reader">
      <nav aria-label="JD 章節" className="jd-outline">
        <div className="jd-outline-links">
          {sections.map((section) => (
            <a
              key={section.key}
              href={`#${headingId(section.key)}`}
              onClick={() => {
                document
                  .getElementById(headingId(section.key))
                  ?.focus({ preventScroll: true });
              }}
            >
              {section.label}
            </a>
          ))}
        </div>
        <span className="jd-reading-label">閱讀文件</span>
      </nav>

      <article className="jd-document" aria-labelledby={headingId('title')}>
        <header className="jd-document-heading">
          <p className="jd-eyebrow">JOB DESCRIPTION</p>
          <h1 id={headingId('title')} tabIndex={-1}>
            {jobDescription.job_title ?? '職務說明書'}
          </h1>
          <p className="jd-document-meta">
            職務說明書 <span aria-hidden="true">·</span> 版本 {jobDescription.version}
          </p>
        </header>

        <section className="jd-section" aria-labelledby={headingId('basic')}>
          <h2 id={headingId('basic')} tabIndex={-1}>
            基本資料
          </h2>
          <dl className="jd-basic-fields">
            {basicFields.map(({ label, value, fullWidth }) => (
              <div
                key={label}
                className={fullWidth ? 'jd-field jd-field-wide' : 'jd-field'}
              >
                <dt>{label}</dt>
                <dd>
                  {value !== null ? value : <span className="jd-empty">尚未填寫</span>}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="jd-section" aria-labelledby={headingId('duties')}>
          <div className="jd-section-heading">
            <h2 id={headingId('duties')} tabIndex={-1}>
              主要職責與工作任務
            </h2>
            <p className="jd-section-count">
              {jobDescription.duties.length} 項主要職責 <span aria-hidden="true">·</span>{' '}
              {jobDescription.tasks.length} 項工作任務
              {jobDescription.duty_weight_total !== null &&
                ` · ${dutyWeightSummary(jobDescription.duty_weight_total)}`}
            </p>
          </div>
          {jobDescription.duties.length === 0 && jobDescription.tasks.length === 0 && (
            <p className="jd-empty">尚未建立主要職責與工作任務。</p>
          )}
          {jobDescription.duties.map((duty) => (
            <DutySection key={duty.id} name={duty.name} weight={duty.weight}>
              <TaskList
                tasks={jobDescription.tasks.filter((task) => task.duty_id === duty.id)}
                knowledgeNames={knowledgeNames}
                skillNames={skillNames}
              />
            </DutySection>
          ))}
          {unclassifiedTasks.length > 0 && (
            <DutySection name="未分類工作任務">
              <TaskList
                tasks={unclassifiedTasks}
                knowledgeNames={knowledgeNames}
                skillNames={skillNames}
              />
            </DutySection>
          )}
        </section>

        <section className="jd-section" aria-labelledby={headingId('competencies')}>
          <h2 id={headingId('competencies')} tabIndex={-1}>
            知識、技能與態度
          </h2>
          <div className="jd-catalogs">
            <CompetencyCatalog
              title="知識 K"
              items={jobDescription.knowledge}
              emptyText="尚未填寫知識。"
            />
            <CompetencyCatalog
              title="技能 S"
              items={jobDescription.skills}
              emptyText="尚未填寫技能。"
            />
            <CompetencyCatalog
              title="態度 A"
              items={jobDescription.attitudes}
              emptyText="尚未填寫態度。"
            />
          </div>
        </section>

        <section className="jd-section" aria-labelledby={headingId('notes')}>
          <h2 id={headingId('notes')} tabIndex={-1}>
            說明與補充事項
          </h2>
          {jobDescription.supplementary_notes.length === 0 ? (
            <p className="jd-empty">尚未填寫說明與補充事項。</p>
          ) : (
            <ol className="jd-notes" aria-label="說明與補充事項">
              {jobDescription.supplementary_notes.map((note) => (
                <li key={note.id}>{note.text}</li>
              ))}
            </ol>
          )}
        </section>
      </article>
    </div>
  );
}

function DutySection({
  name,
  weight,
  children,
}: {
  name: string;
  weight?: number | null;
  children: ReactNode;
}) {
  const [expanded, setExpanded] = useState(true);
  const id = useId();
  const titleId = `${id}-title`;
  const tasksId = `${id}-tasks`;

  return (
    <div className="jd-duty">
      <h3>
        <button
          id={titleId}
          type="button"
          className="jd-duty-toggle"
          aria-expanded={expanded}
          aria-controls={tasksId}
          onClick={() => setExpanded(!expanded)}
        >
          <ChevronDown aria-hidden="true" size={18} />
          <span>{name}</span>
        </button>
      </h3>
      {weight !== undefined && (
        <p className={weight !== null ? 'jd-duty-weight' : 'jd-duty-weight jd-empty'}>
          {weight !== null ? `權重 ${String(weight)}%` : '尚未填寫權重。'}
        </p>
      )}
      <div id={tasksId} role="region" aria-labelledby={titleId} hidden={!expanded}>
        {children}
      </div>
    </div>
  );
}

function CompetencyCatalog({
  title,
  items,
  emptyText,
}: {
  title: string;
  items: readonly { id: string; name: string; description?: string | null }[];
  emptyText: string;
}) {
  return (
    <div className="jd-catalog">
      <h3>{title}</h3>
      {items.length === 0 ? (
        <p className="jd-empty">{emptyText}</p>
      ) : (
        <ol className="jd-catalog-list">
          {items.map((item) => (
            <li key={item.id}>
              <h4>{item.name}</h4>
              {item.description !== undefined && (
                <p className={item.description !== null ? '' : 'jd-empty'}>
                  {item.description !== null ? item.description : '尚未填寫說明。'}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
