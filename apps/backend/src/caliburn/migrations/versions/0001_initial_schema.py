"""建立 Caliburn 的完整資料結構。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

_WHITESPACE = (
    r"U&'\0009\000a\000b\000c\000d\001c\001d\001e\001f"
    r"\0020\0085\00a0\1680\2000\2001\2002\2003\2004"
    r"\2005\2006\2007\2008\2009\200a\2028\2029\202f"
    r"\205f\3000'"
)


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("interviewee_name", sa.Text(), nullable=False),
        sa.CheckConstraint(
            f"length(btrim(interviewee_name, {_WHITESPACE})) > 0",
            name="ck_workspaces_interviewee_name_not_blank",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "interview_turns",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "sequence", sa.BigInteger(), sa.Identity(always=False), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "kind IN ('conversation', 'opening')", name="ck_interview_turns_kind"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_interview_turns_workspace",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "turn_id"),
        sa.UniqueConstraint("sequence", name="uq_interview_turns_sequence"),
    )
    op.create_index(
        "uq_interview_turns_opening",
        "interview_turns",
        ["workspace_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'opening'"),
    )
    op.create_table(
        "job_descriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("job_title", sa.Text(), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column("baseline_competency_level", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "baseline_competency_level BETWEEN 1 AND 6",
            name="ck_job_descriptions_baseline_competency_level",
        ),
        sa.CheckConstraint("version > 0", name="ck_job_descriptions_version_positive"),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_job_descriptions_workspace_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "workspace_id", name="uq_job_descriptions_id_workspace"
        ),
        sa.UniqueConstraint("workspace_id", name="uq_job_descriptions_workspace_id"),
    )
    op.create_table(
        "model_references",
        sa.Column(
            "reference_number",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("resource_kind", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "resource_kind IN ('message', 'duty', 'task', 'outcome', 'requirement', "
            "'knowledge', 'skill', 'attitude', 'supplementary_note', 'occupation', "
            "'citation')",
            name="ck_model_references_kind",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_model_references_workspace",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("reference_number"),
        sa.UniqueConstraint(
            "workspace_id",
            "resource_kind",
            "resource_id",
            name="uq_model_references_target",
        ),
    )
    op.create_table(
        "plans",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.CheckConstraint("char_length(body) <= 16000", name="ck_plans_body_length"),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 9007199254740991", name="ck_plans_version"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_plans_workspace_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id"),
    )
    op.create_table(
        "work_memories",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("published_version", sa.BigInteger(), nullable=True),
        sa.Column(
            "analysis",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "failure",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(analysis) = 'object'", name="ck_work_memories_analysis"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(failure) = 'object'", name="ck_work_memories_failure"
        ),
        sa.CheckConstraint(
            "published_version BETWEEN 1 AND version",
            name="ck_work_memories_published_version",
        ),
        sa.CheckConstraint(
            "version BETWEEN 0 AND 9007199254740991", name="ck_work_memories_version"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_work_memories_workspace",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id"),
    )
    op.create_table(
        "attitudes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(collation="C"), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(name, {_WHITESPACE}) <> ''", name="ck_attitudes_name_required"
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 255", name="ck_attitudes_name_length"
        ),
        sa.CheckConstraint("position >= 0", name="ck_attitudes_position"),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_attitudes_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "job_description_id", name="uq_attitudes_id_jd"),
        sa.UniqueConstraint(
            "job_description_id",
            "name",
            deferrable=True,
            initially="DEFERRED",
            name="uq_attitudes_name",
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_attitudes_position",
        ),
    )
    op.create_table(
        "duties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(collation="C"), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(name, {_WHITESPACE}) <> ''", name="ck_duties_name_required"
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 255", name="ck_duties_name_length"
        ),
        sa.CheckConstraint("position >= 0", name="ck_duties_position"),
        sa.CheckConstraint("weight BETWEEN 0 AND 100", name="ck_duties_weight"),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_duties_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "job_description_id", name="uq_duties_id_jd"),
        sa.UniqueConstraint(
            "job_description_id",
            "name",
            deferrable=True,
            initially="DEFERRED",
            name="uq_duties_name",
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_duties_position",
        ),
    )
    op.create_table(
        "interview_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reply_to_message_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(kind = 'answer') = (reply_to_message_id IS NOT NULL)",
            name="ck_interview_messages_reply",
        ),
        sa.CheckConstraint(
            "(kind = 'text' AND speaker IN ('app', 'employee', 'consultant')) OR "
            "(kind = 'question' AND speaker = 'consultant') OR (kind = 'answer' AND "
            "speaker = 'employee')",
            name="ck_interview_messages_kind_speaker",
        ),
        sa.CheckConstraint("position >= 0", name="ck_interview_messages_position"),
        sa.ForeignKeyConstraint(
            ["reply_to_message_id", "workspace_id", "turn_id"],
            [
                "interview_messages.id",
                "interview_messages.workspace_id",
                "interview_messages.turn_id",
            ],
            name="fk_interview_messages_reply",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "turn_id"],
            ["interview_turns.workspace_id", "interview_turns.turn_id"],
            name="fk_interview_messages_turn",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "workspace_id", "turn_id", name="uq_interview_messages_scoped_id"
        ),
        sa.UniqueConstraint("reply_to_message_id", name="uq_interview_messages_reply"),
        sa.UniqueConstraint(
            "workspace_id", "turn_id", "position", name="uq_interview_messages_position"
        ),
    )
    op.create_table(
        "job_description_snapshots",
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("restored_from_version", sa.Integer(), nullable=True),
        sa.Column("correlation_id", sa.Text(), nullable=True),
        sa.Column("reverts_correlation_id", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(kind = 'created' AND version = 1 AND restored_from_version IS NULL AND "
            "reverts_correlation_id IS NULL) OR (kind = 'edited' AND version > 1 AND "
            "restored_from_version IS NULL AND reverts_correlation_id IS NULL) OR "
            "(kind = 'restored' AND restored_from_version IS NOT NULL AND "
            "restored_from_version < version)",
            name="ck_jd_snapshots_kind",
        ),
        sa.CheckConstraint(
            "correlation_id IS NULL OR (char_length(correlation_id) <= 200 AND "
            f"btrim(correlation_id, {_WHITESPACE}) <> '')",
            name="ck_jd_snapshots_correlation_id",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(content) = 'object'", name="ck_jd_snapshots_content"
        ),
        sa.CheckConstraint(
            "reverts_correlation_id IS NULL OR (char_length(reverts_correlation_id) "
            f"<= 200 AND btrim(reverts_correlation_id, {_WHITESPACE}) <> '')",
            name="ck_jd_snapshots_reverts_correlation_id",
        ),
        sa.CheckConstraint("schema_version > 0", name="ck_jd_snapshots_schema_version"),
        sa.CheckConstraint("version > 0", name="ck_jd_snapshots_version"),
        sa.ForeignKeyConstraint(
            ["job_description_id", "restored_from_version"],
            [
                "job_description_snapshots.job_description_id",
                "job_description_snapshots.version",
            ],
            name="fk_jd_snapshots_restore_target",
        ),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_jd_snapshots_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("job_description_id", "version"),
    )
    op.create_table(
        "knowledge",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(collation="C"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(name, {_WHITESPACE}) <> ''", name="ck_knowledge_name_required"
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 255", name="ck_knowledge_name_length"
        ),
        sa.CheckConstraint("position >= 0", name="ck_knowledge_position"),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_knowledge_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "job_description_id", name="uq_knowledge_id_jd"),
        sa.UniqueConstraint(
            "job_description_id",
            "name",
            deferrable=True,
            initially="DEFERRED",
            name="uq_knowledge_name",
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_knowledge_position",
        ),
    )
    op.create_table(
        "memory_items",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(collation="C"), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_ids", postgresql.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("changed_version", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('situation', 'understanding')", name="ck_memory_items_kind"
        ),
        sa.CheckConstraint(
            "changed_version BETWEEN 1 AND 9007199254740991",
            name="ck_memory_items_changed_version",
        ),
        sa.CheckConstraint(
            "char_length(title) > 0 AND char_length(description) > 0 AND "
            "char_length(body) > 0",
            name="ck_memory_items_content",
        ),
        sa.CheckConstraint(
            "coalesce(array_ndims(source_ids), 1) = 1 AND array_position(source_ids, "
            "NULL) IS NULL",
            name="ck_memory_items_sources",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["work_memories.workspace_id"],
            name="fk_memory_items_memory",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "item_id"),
        sa.UniqueConstraint(
            "workspace_id",
            "kind",
            "title",
            deferrable=True,
            initially="DEFERRED",
            name="uq_memory_items_title",
        ),
    )
    op.create_table(
        "memory_snapshots",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("covered_through_message_id", sa.Uuid(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(content) = 'object'", name="ck_memory_snapshots_content"
        ),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 9007199254740991", name="ck_memory_snapshots_version"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["work_memories.workspace_id"],
            name="fk_memory_snapshots_memory",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "version"),
    )
    op.create_table(
        "plan_versions",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "char_length(body) <= 16000", name="ck_plan_versions_body_length"
        ),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 9007199254740991", name="ck_plan_versions_version"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["plans.workspace_id"],
            name="fk_plan_versions_workspace_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "version"),
    )
    op.create_table(
        "skills",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(collation="C"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(name, {_WHITESPACE}) <> ''", name="ck_skills_name_required"
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 255", name="ck_skills_name_length"
        ),
        sa.CheckConstraint("position >= 0", name="ck_skills_position"),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_skills_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "job_description_id", name="uq_skills_id_jd"),
        sa.UniqueConstraint(
            "job_description_id",
            "name",
            deferrable=True,
            initially="DEFERRED",
            name="uq_skills_name",
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_skills_position",
        ),
    )
    op.create_table(
        "supplementary_notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(text, {_WHITESPACE}) <> ''",
            name="ck_supplementary_notes_text_required",
        ),
        sa.CheckConstraint("position >= 0", name="ck_supplementary_notes_position"),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_supplementary_notes_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "job_description_id", name="uq_supplementary_notes_id_jd"
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_supplementary_notes_position",
        ),
    )
    op.create_table(
        "job_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("duty_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.Text(collation="C"), nullable=False),
        sa.Column("competency_level", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(name, {_WHITESPACE}) <> ''", name="ck_job_tasks_name_required"
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 255", name="ck_job_tasks_name_length"
        ),
        sa.CheckConstraint(
            "competency_level BETWEEN 1 AND 6", name="ck_job_tasks_competency_level"
        ),
        sa.CheckConstraint("position >= 0", name="ck_job_tasks_position"),
        sa.ForeignKeyConstraint(
            ["duty_id", "job_description_id"],
            ["duties.id", "duties.job_description_id"],
            name="fk_job_tasks_duty",
        ),
        sa.ForeignKeyConstraint(
            ["job_description_id"],
            ["job_descriptions.id"],
            name="fk_job_tasks_jd",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "job_description_id", name="uq_job_tasks_id_jd"),
        sa.UniqueConstraint(
            "job_description_id",
            "duty_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_job_tasks_position",
            postgresql_nulls_not_distinct=True,
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "name",
            deferrable=True,
            initially="DEFERRED",
            name="uq_job_tasks_name",
        ),
    )
    op.create_table(
        "job_description_citations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("duty_id", sa.Uuid(), nullable=True),
        sa.Column("task_id", sa.Uuid(), nullable=True),
        sa.Column("knowledge_id", sa.Uuid(), nullable=True),
        sa.Column("skill_id", sa.Uuid(), nullable=True),
        sa.Column("attitude_id", sa.Uuid(), nullable=True),
        sa.Column("supplementary_note_id", sa.Uuid(), nullable=True),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("published_version", sa.BigInteger(), nullable=True),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("jd_changed", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(message_id IS NOT NULL AND published_version IS NULL AND item_id IS "
            "NULL) OR (message_id IS NULL AND published_version IS NOT NULL AND "
            "item_id IS NOT NULL)",
            name="ck_jd_citations_source",
        ),
        sa.CheckConstraint(
            "num_nonnulls(duty_id, task_id, knowledge_id, skill_id, attitude_id, "
            "supplementary_note_id) <= 1",
            name="ck_jd_citations_target",
        ),
        sa.CheckConstraint("position >= 0", name="ck_jd_citations_position"),
        sa.CheckConstraint(
            "published_version BETWEEN 1 AND 9007199254740991",
            name="ck_jd_citations_memory_version",
        ),
        sa.ForeignKeyConstraint(
            ["attitude_id", "job_description_id"],
            ["attitudes.id", "attitudes.job_description_id"],
            name="fk_jd_citations_attitude",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["duty_id", "job_description_id"],
            ["duties.id", "duties.job_description_id"],
            name="fk_jd_citations_duty",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_description_id", "workspace_id"],
            ["job_descriptions.id", "job_descriptions.workspace_id"],
            name="fk_jd_citations_root",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_id", "job_description_id"],
            ["knowledge.id", "knowledge.job_description_id"],
            name="fk_jd_citations_knowledge",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["interview_messages.id"],
            name="fk_jd_citations_message",
            initially="DEFERRED",
            deferrable=True,
        ),
        sa.ForeignKeyConstraint(
            ["skill_id", "job_description_id"],
            ["skills.id", "skills.job_description_id"],
            name="fk_jd_citations_skill",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["supplementary_note_id", "job_description_id"],
            ["supplementary_notes.id", "supplementary_notes.job_description_id"],
            name="fk_jd_citations_supplementary_note",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "job_description_id"],
            ["job_tasks.id", "job_tasks.job_description_id"],
            name="fk_jd_citations_task",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "published_version"],
            ["memory_snapshots.workspace_id", "memory_snapshots.version"],
            name="fk_jd_citations_memory",
            initially="DEFERRED",
            deferrable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "job_description_id",
            "duty_id",
            "task_id",
            "knowledge_id",
            "skill_id",
            "attitude_id",
            "supplementary_note_id",
            "message_id",
            "published_version",
            "item_id",
            deferrable=True,
            initially="DEFERRED",
            name="uq_jd_citations_relation",
            postgresql_nulls_not_distinct=True,
        ),
        sa.UniqueConstraint(
            "job_description_id",
            "position",
            deferrable=True,
            initially="DEFERRED",
            name="uq_jd_citations_position",
        ),
    )
    op.create_table(
        "task_knowledge",
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("position >= 0", name="ck_task_knowledge_position"),
        sa.ForeignKeyConstraint(
            ["knowledge_id", "job_description_id"],
            ["knowledge.id", "knowledge.job_description_id"],
            name="fk_task_knowledge_definition",
            initially="DEFERRED",
            deferrable=True,
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "job_description_id"],
            ["job_tasks.id", "job_tasks.job_description_id"],
            name="fk_task_knowledge_task",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "knowledge_id"),
        sa.UniqueConstraint(
            "task_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_task_knowledge_position",
        ),
    )
    op.create_table(
        "task_outcomes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(text, {_WHITESPACE}) <> ''", name="ck_task_outcomes_text_required"
        ),
        sa.CheckConstraint("position >= 0", name="ck_task_outcomes_position"),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["job_tasks.id"],
            name="fk_task_outcomes_task",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_task_outcomes_position",
        ),
    )
    op.create_table(
        "task_requirements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            f"btrim(text, {_WHITESPACE}) <> ''",
            name="ck_task_requirements_text_required",
        ),
        sa.CheckConstraint("position >= 0", name="ck_task_requirements_position"),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["job_tasks.id"],
            name="fk_task_requirements_task",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_task_requirements_position",
        ),
    )
    op.create_table(
        "task_skills",
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("skill_id", sa.Uuid(), nullable=False),
        sa.Column("job_description_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("position >= 0", name="ck_task_skills_position"),
        sa.ForeignKeyConstraint(
            ["skill_id", "job_description_id"],
            ["skills.id", "skills.job_description_id"],
            name="fk_task_skills_definition",
            initially="DEFERRED",
            deferrable=True,
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "job_description_id"],
            ["job_tasks.id", "job_tasks.job_description_id"],
            name="fk_task_skills_task",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "skill_id"),
        sa.UniqueConstraint(
            "task_id",
            "position",
            deferrable=True,
            initially="IMMEDIATE",
            name="uq_task_skills_position",
        ),
    )

    op.create_foreign_key(
        "fk_work_memories_published_snapshot",
        "work_memories",
        "memory_snapshots",
        ["workspace_id", "published_version"],
        ["workspace_id", "version"],
    )
    op.execute("""
        CREATE FUNCTION preserve_memory_history() RETURNS trigger LANGUAGE plpgsql
        SET search_path FROM CURRENT AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND NOT EXISTS (
                SELECT 1 FROM workspaces WHERE id = OLD.workspace_id
            ) THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'Memory history is immutable' USING ERRCODE = '23514';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER preserve_memory_snapshots
        BEFORE UPDATE OR DELETE ON memory_snapshots
        FOR EACH ROW EXECUTE FUNCTION preserve_memory_history()
    """)


def downgrade() -> None:
    op.drop_constraint(
        "fk_work_memories_published_snapshot", "work_memories", type_="foreignkey"
    )
    op.drop_table("task_skills")
    op.drop_table("task_requirements")
    op.drop_table("task_outcomes")
    op.drop_table("task_knowledge")
    op.drop_table("job_description_citations")
    op.drop_table("job_tasks")
    op.drop_table("supplementary_notes")
    op.drop_table("skills")
    op.drop_table("plan_versions")
    op.drop_table("memory_snapshots")
    op.drop_table("memory_items")
    op.drop_table("knowledge")
    op.drop_table("job_description_snapshots")
    op.drop_table("interview_messages")
    op.drop_table("duties")
    op.drop_table("attitudes")
    op.drop_table("work_memories")
    op.drop_table("plans")
    op.drop_table("model_references")
    op.drop_table("job_descriptions")
    op.drop_index(
        "uq_interview_turns_opening",
        table_name="interview_turns",
        postgresql_where=sa.text("kind = 'opening'"),
    )
    op.drop_table("interview_turns")
    op.drop_table("workspaces")
    op.execute("DROP FUNCTION preserve_memory_history()")
