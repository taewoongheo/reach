import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.planning.formats.comparison import COMPARISON
from app.planning.formats.schema import Format
from app.tables import FormatRow

BUILT_IN = [COMPARISON]


async def save_built_in(session: AsyncSession) -> None:
    """Write the formats in the code to the database, over what was there under the same name."""
    for format in BUILT_IN:
        values = format.model_dump(mode="json")
        await session.execute(
            insert(FormatRow)
            .values(id=uuid.uuid4(), **values)
            .on_conflict_do_update(index_elements=[FormatRow.name], set_=values)
        )


async def load_all(session: AsyncSession) -> dict[uuid.UUID, Format]:
    rows = await session.scalars(select(FormatRow).order_by(FormatRow.created_at))
    return {row.id: _format_of(row) for row in rows}


def _format_of(row: FormatRow) -> Format:
    return Format(**{name: getattr(row, name) for name in Format.model_fields})
