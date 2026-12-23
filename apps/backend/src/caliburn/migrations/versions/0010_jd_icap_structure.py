"""JD 改為 iCAP 結構：加職責權重與態度，工作條件改為說明與補充事項。

刪除單位、直屬主管、職責範圍、任務說明、協作，以及知識與技能的說明。新舊欄位沒有
一對一的對應，因此只轉換結構；資料庫已有職務說明書時停止，不搬移也不刪除內容。
"""

from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision = "0010_jd_icap_structure"
down_revision = "0009_jd_citations"
branch_labels = None
depends_on = None

_WHITESPACE = (
    r"U&'\0009\000a\000b\000c\000d\001c\001d\001e\001f\0020"
    r"\0085\00a0\1680\2000\2001\2002\2003\2004\2005\2006"
    r"\2007\2008\2009\200a\2028\2029\202f\205f\3000'"
)
_NEW_TARGETS = (
    ("attitude", "attitude_id", "attitudes"),
    ("supplementary_note", "supplementary_note_id", "supplementary_notes"),
)
_OLD_TARGETS = (
    ("collaboration", "collaboration_id", "collaboration_entries"),
    ("condition", "condition_id", "job_conditions"),
)
_COMMON_KINDS = (
    "'message', 'duty', 'task', 'outcome', 'requirement', 'knowledge', 'skill'"
)


def upgrade() -> None:
    _require_no_job_descriptions()
    _create_attitudes()
    _create_supplementary_notes()
    op.add_column("duties", sa.Column("weight", sa.Integer()))
    op.create_check_constraint("ck_duties_weight", "duties", "weight BETWEEN 0 AND 100")
    _replace_citation_targets(_OLD_TARGETS, _NEW_TARGETS)
    _replace_reference_kinds("'attitude', 'supplementary_note'")
    for table in ("collaboration_entries", "job_conditions"):
        op.drop_table(table)
    op.drop_column("job_descriptions", "organization_unit")
    op.drop_column("job_descriptions", "reports_to")
    op.drop_column("duties", "scope")
    for table in ("job_tasks", "knowledge", "skills"):
        op.drop_column(table, "description")


def downgrade() -> None:
    _require_no_job_descriptions()
    op.add_column("job_descriptions", sa.Column("organization_unit", sa.Text()))
    op.add_column("job_descriptions", sa.Column("reports_to", sa.Text()))
    op.add_column("duties", sa.Column("scope", sa.Text()))
    for table in ("job_tasks", "knowledge", "skills"):
        op.add_column(table, sa.Column("description", sa.Text()))
    _create_old_tables()
    _replace_citation_targets(_NEW_TARGETS, _OLD_TARGETS)
    _replace_reference_kinds("'collaboration', 'condition'")
    op.drop_table("attitudes")
    op.drop_table("supplementary_notes")
    op.drop_constraint("ck_duties_weight", "duties", type_="check")
    op.drop_column("duties", "weight")


def _require_no_job_descriptions() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM job_descriptions)")):
        raise RuntimeError(
            "資料庫已有職務說明書，不能直接轉換結構；請改用新的資料庫，或先刪除工作區"
        )


def _owned_columns(table: str) -> tuple[sa.Column[UUID], sa.Column[UUID]]:
    return (
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "job_description_id",
            sa.Uuid(),
            sa.ForeignKey(
                "job_descriptions.id", name=f"fk_{table}_jd", ondelete="CASCADE"
            ),
            nullable=False,
        ),
    )


def _common_constraints(
    table: str, text_column: str, *position_scope: str
) -> tuple[sa.Constraint, ...]:
    return (
        sa.UniqueConstraint("id", "job_description_id", name=f"uq_{table}_id_jd"),
        sa.CheckConstraint(
            f"btrim({text_column}, {_WHITESPACE}) <> ''",
            name=f"ck_{table}_{text_column}_required",
        ),
        sa.UniqueConstraint(
            "job_description_id",
            *position_scope,
            "position",
            name=f"uq_{table}_position",
            deferrable=True,
            initially="IMMEDIATE",
        ),
        sa.CheckConstraint("position >= 0", name=f"ck_{table}_position"),
    )


def _create_attitudes() -> None:
    op.create_table(
        "attitudes",
        *_owned_columns("attitudes"),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("position", sa.Integer(), nullable=False),
        *_common_constraints("attitudes", "name"),
        sa.UniqueConstraint(
            "job_description_id",
            "name",
            name="uq_attitudes_name",
            deferrable=True,
            initially="IMMEDIATE",
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 255", name="ck_attitudes_name_length"
        ),
    )


def _create_supplementary_notes() -> None:
    op.create_table(
        "supplementary_notes",
        *_owned_columns("supplementary_notes"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        *_common_constraints("supplementary_notes", "text"),
    )


def _create_old_tables() -> None:
    op.create_table(
        "collaboration_entries",
        *_owned_columns("collaboration_entries"),
        sa.Column("collaborator_name", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text()),
        sa.Column("position", sa.Integer(), nullable=False),
        *_common_constraints("collaboration_entries", "collaborator_name"),
    )
    op.create_table(
        "job_conditions",
        *_owned_columns("job_conditions"),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        *_common_constraints("job_conditions", "text", "kind"),
        sa.CheckConstraint(
            "kind IN ('work_environment', 'schedule_travel', 'shared_authority', "
            "'shared_collaboration', 'qualification')",
            name="ck_job_conditions_kind",
        ),
    )


def _replace_citation_targets(
    old: tuple[tuple[str, str, str], ...], new: tuple[tuple[str, str, str], ...]
) -> None:
    table = "job_description_citations"
    for _, column, _ in new:
        op.add_column(table, sa.Column(column, sa.Uuid()))
    op.drop_constraint("ck_jd_citations_target", table, type_="check")
    op.drop_constraint("uq_jd_citations_relation", table, type_="unique")
    for kind, column, _ in old:
        op.drop_constraint(f"fk_jd_citations_{kind}", table, type_="foreignkey")
        op.drop_column(table, column)
    for kind, column, target in new:
        op.create_foreign_key(
            f"fk_jd_citations_{kind}",
            table,
            target,
            [column, "job_description_id"],
            ["id", "job_description_id"],
            ondelete="CASCADE",
        )
    columns = [
        "duty_id",
        "task_id",
        "knowledge_id",
        "skill_id",
        *(column for _, column, _ in new),
    ]
    op.create_check_constraint(
        "ck_jd_citations_target", table, f"num_nonnulls({', '.join(columns)}) <= 1"
    )
    op.create_unique_constraint(
        "uq_jd_citations_relation",
        table,
        ["job_description_id", *columns, "message_id", "published_version", "item_id"],
        postgresql_nulls_not_distinct=True,
        deferrable=True,
        initially="DEFERRED",
    )


def _replace_reference_kinds(kinds: str) -> None:
    table = "model_references"
    allowed = f"resource_kind IN ({_COMMON_KINDS}, {kinds}, 'occupation', 'citation')"
    op.drop_constraint("ck_model_references_kind", table, type_="check")
    op.execute(f"DELETE FROM {table} WHERE NOT ({allowed})")
    op.create_check_constraint("ck_model_references_kind", table, allowed)
